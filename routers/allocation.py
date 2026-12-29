"""Capacity previews, approved allocations and project decision history."""
from datetime import date, datetime
import json
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, lazyload
from database import (get_db, Project, Task, User, Membership, TeamProfile, TimeOff, WorkEstimate,
                      CapacityReservation, TaskReservation, ProjectDecision, DeliveryPlan)
from security import Identity, digest, identity, membership, project_access, mutation_limit, now
from routers.planning import Strict
from allocation import scenarios

router = APIRouter(prefix='/api/projects/{project_id}/allocation', tags=['allocation'])


TaskID = Annotated[int, Field(strict=True, ge=1)]
Rationale = Annotated[str, Field(max_length=4000, pattern=r"\S")]


class Preview(Strict):
    start: date
    end: date
    task_ids: list[TaskID] = Field(min_length=1, max_length=40)

    @model_validator(mode='after')
    def valid_range(self):
        if not 0 <= (self.end-self.start).days <= 61:
            raise ValueError('Choose an inclusive window of 1–62 days')
        if len(set(self.task_ids)) != len(self.task_ids):
            raise ValueError('Select distinct positive task IDs')
        return self


class Approval(Preview):
    request_id: UUID
    preview_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    rationale: Rationale


class Decision(Strict):
    request_id: UUID
    kind: Literal['Scope', 'Staffing', 'Schedule', 'Technical']
    title: str = Field(max_length=160, pattern=r"\S")
    rationale: Rationale
    plan_id: UUID | None = None
    task_ids: list[TaskID] = Field(default_factory=list, max_length=40)


def read_snapshot(db, project, body):
    # One query loads a bounded cross-project workload; do not fetch meeting text.
    project_ids = select(Project.id).where(Project.workspace_id == project.workspace_id)
    tasks = list(db.scalars(select(Task).options(lazyload(Task.source_proposal)).where(Task.project_id.in_(project_ids)).order_by(Task.id).limit(2001)))
    if len(tasks) > 2000:
        raise HTTPException(422, 'Allocation previews currently support up to 2,000 tasks per workspace')
    available = {t.id for t in tasks if t.project_id == project.id}
    if not set(body.task_ids).issubset(available):
        raise HTTPException(422, 'Selected tasks must belong to this project')
    estimates = {e.task_id: {'data': e.data, 'updated_at': e.updated_at} for e in db.scalars(select(WorkEstimate).where(WorkEstimate.task_id.in_([t.id for t in tasks])))}
    profiles = {p.user_id: p.data for p in db.scalars(select(TeamProfile).where(TeamProfile.workspace_id == project.workspace_id))}
    leave = {}
    for off in db.scalars(select(TimeOff).where(TimeOff.workspace_id == project.workspace_id, TimeOff.day >= body.start, TimeOff.day <= body.end)):
        leave.setdefault(off.user_id, []).append(off.day.isoformat())
    people = [{'id': u.id, 'name': u.name, 'workspace_role': role, 'profile': profiles.get(u.id), 'leave': leave.get(u.id, [])}
              for u, role in db.execute(select(User, Membership.role).join(Membership).where(Membership.workspace_id == project.workspace_id).order_by(User.id))]
    reservations = list(db.scalars(select(CapacityReservation).where(CapacityReservation.workspace_id == project.workspace_id,
                        CapacityReservation.day >= body.start, CapacityReservation.day <= body.end).limit(20001)))
    committed = list(db.scalars(select(TaskReservation).where(
        TaskReservation.workspace_id == project.workspace_id,
        TaskReservation.day.between(body.start, body.end)).limit(20001)))
    if len(reservations) + len(committed) > 20000:
        raise HTTPException(422, 'Too many reservations for one preview; choose a shorter window')
    payload = {'people': people, 'estimates': estimates,
               'tasks': [{k: getattr(t, k) for k in ('id', 'project_id', 'assignee_id', 'owner', 'status', 'priority', 'due_date')} for t in tasks],
               'reservations': [{'user_id': r.user_id, 'project_id': r.project_id, 'day': r.day.isoformat(), 'minutes': r.minutes} for r in reservations]}
    payload['task_reservations'] = [
        {'task_id': r.task_id, 'user_id': r.user_id, 'day': r.day.isoformat(), 'minutes': r.minutes}
        for r in committed
    ]
    return payload, {t.id: t for t in tasks if t.id in body.task_ids}


def proposal(payload, body, timestamp, review_tasks):
    result = scenarios(payload, body.task_ids, body.start, body.end, timestamp)
    # Bind approval to the displayed upper scenario, task text and project window.
    review = [result['start'], result['end'], result['upper_estimate'], review_tasks]
    result['preview_token'] = digest(json.dumps(review, sort_keys=True, separators=(',', ':')))
    result['task_titles'] = {tid: data['title'] for tid, data in review_tasks.items()}
    return result


@router.post('/preview')
def preview(project_id: str, body: Preview, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    mutation_limit(db, auth.user.id)
    project, member = project_access(db, project_id, auth.user.id)
    if member.role == 'Admin':
        # Multiple snapshot queries must see the same committed state for review.
        membership(db, project.workspace_id, auth.user.id, {'Admin'}, lock=True)
    payload, tasks = read_snapshot(db, project, body)
    review_tasks = review_context(tasks, payload)
    db.rollback()
    return proposal(payload, body, now(), review_tasks)


def review_context(tasks, payload):
    return {tid: {'title': task_reference(t)['title'], 'description': t.description, 'due_date': t.due_date,
                  'priority': t.priority, 'estimate': payload['estimates'].get(tid)} for tid, t in tasks.items()}


def decision_json(row):
    return {'id': row.id, 'kind': row.kind, 'title': row.title, 'rationale': row.rationale,
            'plan_id': row.plan_id, 'actor_name': row.actor_name, 'created_at': row.created_at,
            'tasks': row.details['tasks'], 'allocations': row.details.get('allocations', [])}


def decision_context(db, project_id, body, auth, action):
    mutation_limit(db, auth.user.id)
    project, _ = project_access(db, project_id, auth.user.id)
    membership(db, project.workspace_id, auth.user.id, {'Admin'}, lock=True)
    receipt = digest(json.dumps([action, body.model_dump(mode='json')], sort_keys=True))
    existing = db.get(ProjectDecision, (str(body.request_id), project_id))
    if existing and (existing.actor_id != auth.user.id or existing.details['receipt'] != receipt):
        raise HTTPException(409, 'Request ID already used for a different decision')
    return project, receipt, existing


def save_decision(db, project_id, body, auth, *, kind, title, plan_id, details):
    row = ProjectDecision(id=str(body.request_id), project_id=project_id, kind=kind, title=title,
                          rationale=body.rationale.strip(), plan_id=plan_id, actor_id=auth.user.id,
                          actor_name=auth.user.name, created_at=now(), details=details)
    db.add(row)
    response = decision_json(row)
    db.commit()
    return response


def task_reference(task):
    return {'id': task.id, 'title': task.description.split('\n', 1)[0][:160], 'plan_id': task.delivery_plan_id}


@router.post('/approve')
def approve(project_id: str, body: Approval, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project, receipt, existing = decision_context(db, project_id, body, auth, 'approve')
    if existing:
        return decision_json(existing)
    payload, tasks = read_snapshot(db, project, body)
    timestamp = now()
    result = proposal(payload, body, timestamp, review_context(tasks, payload))
    if result['preview_token'] != body.preview_token:
        raise HTTPException(409, 'The allocation changed. Compare allocations again before approving.')
    rows = [r for r in result['upper_estimate'] if r['status'] == 'Proposed']
    if not rows:
        raise HTTPException(422, 'There are no feasible upper-effort recommendations to approve')
    if any(r['start'] < datetime.fromtimestamp(timestamp, ZoneInfo(r['timezone'])).date().isoformat() for r in rows):
        raise HTTPException(409, 'The allocation starts in the past for a teammate. Compare a new date window.')
    for row in rows:
        task = tasks[row['task_id']]
        task.assignee_id, task.owner = row['user_id'], row['name']
        for entry in row['daily']:
            db.add(TaskReservation(task_id=task.id, day=date.fromisoformat(entry['day']),
                                   workspace_id=project.workspace_id, user_id=row['user_id'], minutes=entry['minutes']))
    references = [task_reference(tasks[r['task_id']]) for r in rows]
    plans = {t['plan_id'] for t in references}
    allocations = [{k: r[k] for k in ('task_id', 'user_id', 'name', 'start', 'end', 'timezone', 'daily')} for r in rows]
    return save_decision(db, project_id, body, auth, kind='Staffing', title='Allocation approved',
                         plan_id=next(iter(plans)) if len(plans) == 1 else None,
                         details={'receipt': receipt, 'tasks': references, 'allocations': allocations})


@router.post('/decisions', status_code=201)
def create_decision(project_id: str, body: Decision, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    _, receipt, existing = decision_context(db, project_id, body, auth, 'decision')
    if existing:
        return decision_json(existing)
    plan_id = str(body.plan_id) if body.plan_id else None
    if plan_id and not db.scalar(select(DeliveryPlan.id).where(DeliveryPlan.id == plan_id,
                  DeliveryPlan.project_id == project_id, DeliveryPlan.status == 'Published')):
        raise HTTPException(422, 'Choose a published delivery plan in this project')
    ids = set(body.task_ids)
    tasks = list(db.scalars(select(Task).options(lazyload(Task.source_proposal)).where(
        Task.project_id == project_id, Task.id.in_(ids)).order_by(Task.id)))
    if len(tasks) != len(ids):
        raise HTTPException(422, 'Affected tasks must belong to this project')
    return save_decision(db, project_id, body, auth, kind=body.kind, title=body.title.strip(), plan_id=plan_id,
                         details={'receipt': receipt, 'tasks': [task_reference(t) for t in tasks]})


@router.get('/decisions')
def decisions(project_id: str, before: UUID | None = None, limit: int = Query(25, ge=1, le=50),
              auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project_access(db, project_id, auth.user.id)
    query = select(ProjectDecision).where(ProjectDecision.project_id == project_id)
    if before:
        cursor = db.get(ProjectDecision, (str(before), project_id))
        if not cursor:
            raise HTTPException(404, 'Decision not found')
        query = query.where(or_(ProjectDecision.created_at < cursor.created_at,
                               and_(ProjectDecision.created_at == cursor.created_at, ProjectDecision.id < cursor.id)))
    rows = list(db.scalars(query.order_by(ProjectDecision.created_at.desc(), ProjectDecision.id.desc()).limit(limit + 1)))
    return {'decisions': [decision_json(r) for r in rows[:limit]], 'next_cursor': rows[limit-1].id if len(rows) > limit else None}
