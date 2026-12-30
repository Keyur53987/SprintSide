"""Authenticated scheduling and cancellation of our own meeting participant."""
from datetime import datetime
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from database import get_db, MeetingAgentHost, MeetingAgentRun
from security import Identity, identity, membership, project_access, mutation_limit, now, digest
from routers.planning import Strict

router = APIRouter(prefix='/api/projects/{project_id}/meeting-agent', tags=['meeting agent'])
ACTIVE = ('Joining', 'Waiting', 'Recording', 'Transcribing')


class Schedule(Strict):
    request_id: UUID
    meeting_url: str = Field(pattern=r'^https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}$')
    title: str = Field(min_length=1, max_length=160, pattern=r'\S')
    scheduled_at: datetime
    max_minutes: int = Field(strict=True, ge=1, le=120)
    consent_confirmed: Literal[True]


def run_json(row):
    return {k: getattr(row, k) for k in ('id', 'title', 'meeting_code', 'scheduled_at', 'max_minutes',
            'status', 'cancel_requested', 'created_at', 'updated_at', 'data')}


@router.get('')
def status(project_id: str, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project, _ = project_access(db, project_id, auth.user.id)
    available = bool(db.scalar(select(MeetingAgentHost.id).where(MeetingAgentHost.workspace_id == project.workspace_id,
                           MeetingAgentHost.last_seen > now()-30, MeetingAgentHost.state.in_(('Ready','Busy'))).limit(1)))
    return {'worker_available': available, 'runs': [run_json(r) for r in db.scalars(select(MeetingAgentRun)
            .where(MeetingAgentRun.project_id == project_id).order_by(MeetingAgentRun.created_at.desc(), MeetingAgentRun.id).limit(50))]}


@router.post('', status_code=201)
def schedule(project_id: str, body: Schedule, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    mutation_limit(db, auth.user.id)
    project, _ = project_access(db, project_id, auth.user.id)
    membership(db, project.workspace_id, auth.user.id, {'Admin'}, lock=True)
    receipt = digest(body.model_dump_json())
    previous = db.get(MeetingAgentRun, str(body.request_id))
    if previous:
        if previous.project_id != project_id or previous.requested_by != auth.user.id or previous.request_hash != receipt:
            raise HTTPException(409, 'Request ID is already used')
        return run_json(previous)
    if body.scheduled_at.tzinfo is None:
        raise HTTPException(422, 'Choose a start time with a timezone')
    scheduled = int(body.scheduled_at.timestamp())
    if not now()-60 <= scheduled <= now()+30*86400:
        raise HTTPException(422, 'Choose now or a start time within 30 days')
    if not db.scalar(select(MeetingAgentHost.id).where(MeetingAgentHost.workspace_id == project.workspace_id,
                     MeetingAgentHost.last_seen > now()-30, MeetingAgentHost.state.in_(('Ready','Busy'))).limit(1)):
        raise HTTPException(503, 'The meeting agent worker is offline. Connect the self-hosted runtime first.')
    if db.scalar(select(func.count()).select_from(MeetingAgentRun).where(
            MeetingAgentRun.project_id == project_id, MeetingAgentRun.status.in_(('Scheduled',)+ACTIVE))) >= 20:
        raise HTTPException(409, 'This project already has 20 pending agent runs')
    duration = body.max_minutes*60+300
    # One meeting per workspace prevents overlapping use of a shared bot account.
    from database import Project
    pending = db.scalars(select(MeetingAgentRun).join(Project).where(
        Project.workspace_id == project.workspace_id, MeetingAgentRun.status.in_(('Scheduled',)+ACTIVE)))
    if any(scheduled < r.scheduled_at+r.max_minutes*60+300 and scheduled+duration > r.scheduled_at for r in pending):
        raise HTTPException(409, 'Another agent meeting overlaps this time in the workspace')
    row = MeetingAgentRun(id=str(body.request_id), project_id=project_id, requested_by=auth.user.id,
        request_hash=receipt, meeting_code=body.meeting_url.rsplit('/',1)[-1], title=body.title,
        scheduled_at=scheduled, max_minutes=body.max_minutes, status='Scheduled',
        created_at=now(), updated_at=now(), data={'consent_attested_by':auth.user.id, 'meeting_id':None, 'plan_id':None, 'error':''})
    db.add(row); db.commit()
    return run_json(row)


@router.post('/{run_id}/stop', status_code=204)
def stop(project_id: str, run_id: UUID, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    mutation_limit(db, auth.user.id)
    project, _ = project_access(db, project_id, auth.user.id)
    membership(db, project.workspace_id, auth.user.id, {'Admin'}, lock=True)
    row = db.get(MeetingAgentRun, str(run_id))
    if not row or row.project_id != project_id:
        raise HTTPException(404, 'Agent run not found')
    if row.status in ('Completed','Failed','Cancelled'):
        return
    row.cancel_requested = 1
    if row.status == 'Scheduled': row.status = 'Cancelled'
    row.updated_at = now()
    db.commit()
