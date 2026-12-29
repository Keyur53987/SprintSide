"""Review changes to published tasks before altering commitments."""
import json
from datetime import date
from typing import Literal
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, lazyload
from database import (get_db, DeliveryChange, DeliveryPlan, ProjectDecision, Task, WorkEstimate,
                      TaskReservation, ProjectProfile)
from routers.planning import Strict, EstimateData, check_graph
from routers.tasks import TaskUpdate, writable
from security import Identity, identity, project_access, membership, mutation_limit, now, digest

router = APIRouter(prefix='/api/projects/{project_id}/changes', tags=['delivery changes'])


class TaskChange(Strict):
    request_id: UUID
    task_id: int = Field(strict=True, ge=1)
    reason: str = Field(min_length=1, max_length=4000, pattern=r'\S')
    fields: TaskUpdate
    estimate: EstimateData | None = None
    decision_ids: list[UUID] = Field(default_factory=list, max_length=20)

    @model_validator(mode='after')
    def valid_change(self):
        fields = self.fields.model_dump(exclude_unset=True)
        if {'assignee_id', 'owner'} & fields.keys():
            raise ValueError('Staffing changes use allocation review')
        if any(v is None for v in fields.values()):
            raise ValueError('Changed fields need valid values')
        if fields.get('due_date'):
            if date.fromisoformat(fields['due_date']).isoformat() != fields['due_date']:
                raise ValueError('Use YYYY-MM-DD for a revised deadline')
        if not fields and self.estimate is None:
            raise ValueError('Provide task fields or an estimate to revise')
        return self


class ScopeAcceptance(Strict):
    client_reference: str = Field(min_length=1, max_length=200, pattern=r'\S')
    evidence: str = Field(min_length=1, max_length=4000, pattern=r'\S')


class ApplyChange(Strict):
    acknowledge_impact: Literal[True]


def task_state(task):
    return {k: getattr(task, k) for k in ('id', 'description', 'status', 'priority', 'due_date', 'assignee_id', 'owner')}


def review_state(db, project):
    tasks = list(db.scalars(select(Task).options(lazyload(Task.source_proposal)).where(
        Task.project_id == project.id).order_by(Task.id).limit(501)))
    if len(tasks) > 500:
        raise HTTPException(422, 'Change review supports up to 500 project tasks')
    ids = [t.id for t in tasks]
    estimates = {e.task_id: {'version': e.version, 'data': e.data} for e in db.scalars(
        select(WorkEstimate).where(WorkEstimate.task_id.in_(ids)))}
    reservations = [{'task_id': r.task_id, 'user_id': r.user_id, 'day': r.day.isoformat(), 'minutes': r.minutes}
                    for r in db.scalars(select(TaskReservation).where(TaskReservation.task_id.in_(ids))
                                        .order_by(TaskReservation.task_id, TaskReservation.day).limit(20001))]
    if len(reservations) > 20000:
        raise HTTPException(422, 'Change review supports up to 20,000 project reservations')
    profile = db.get(ProjectProfile, project.id)
    state = {'tasks': [task_state(t) for t in tasks], 'estimates': estimates, 'reservations': reservations,
             'profile_version': profile.version if profile else 0}
    return tasks, state, digest(json.dumps(state, sort_keys=True))


def find_change(db, project_id, change_id):
    row = db.get(DeliveryChange, (str(change_id), project_id), populate_existing=True)
    if not row:
        raise HTTPException(404, 'Change proposal not found')
    return row


def result(row):
    return {'id': row.id, 'plan_id': row.plan_id, 'status': row.status, 'created_at': row.created_at,
            **{k: v for k, v in row.data.items() if k not in ('receipt', 'fingerprint')}}


def write_context(db, project_id, auth):
    mutation_limit(db, auth.user.id)
    project = writable(db, project_id, auth.user.id)
    membership(db, project.workspace_id, auth.user.id, {'Admin'})
    return project


def current(db, project, row):
    tasks, state, fingerprint = review_state(db, project)
    if fingerprint != row.data['fingerprint']:
        raise HTTPException(409, 'Project work or reserved capacity changed. Create a fresh change proposal.')
    return next(t for t in tasks if t.id == row.data['task_id']), state


@router.post('', status_code=201)
def propose(project_id: str, body: TaskChange, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project = write_context(db, project_id, auth)
    receipt = digest(body.model_dump_json())
    existing = db.get(DeliveryChange, (str(body.request_id), project_id))
    if existing:
        if existing.created_by != auth.user.id or existing.data['receipt'] != receipt:
            raise HTTPException(409, 'Request ID already used for a different proposal')
        return result(existing)
    if db.scalar(select(func.count()).select_from(DeliveryChange).where(DeliveryChange.project_id == project_id)) >= 200:
        raise HTTPException(409, 'Change history limit reached (200 per project)')
    tasks, state, fingerprint = review_state(db, project)
    task = next((t for t in tasks if t.id == body.task_id), None)
    if not task or not task.delivery_plan_id:
        raise HTTPException(422, 'Choose a task linked to a published delivery plan')
    plan = db.get(DeliveryPlan, task.delivery_plan_id)
    if plan.status != 'Published':
        raise HTTPException(422, 'The delivery plan must be published')
    decisions = list(db.scalars(select(ProjectDecision).where(ProjectDecision.project_id == project_id,
        ProjectDecision.id.in_(list(map(str, body.decision_ids))))))
    if len(decisions) != len(set(body.decision_ids)):
        raise HTTPException(422, 'Linked decisions must belong to this project')
    fields = body.fields.model_dump(exclude_unset=True)
    before = task_state(task)
    after = {**before, **fields}
    old_estimate = state['estimates'].get(task.id)
    new_estimate = body.estimate.model_dump(mode='json') if body.estimate else (old_estimate or {}).get('data')
    if after == before and new_estimate == (old_estimate or {}).get('data'):
        raise HTTPException(422, 'The proposal needs a change from current values')
    if new_estimate:
        edges = {tid: e['data']['depends_on'] for tid, e in state['estimates'].items()}
        edges[task.id] = new_estimate['depends_on']
        if not set(new_estimate['depends_on']).issubset({t.id for t in tasks} - {task.id}):
            raise HTTPException(422, 'Dependencies must refer to other tasks in this project')
        check_graph(edges)
        if after['status'] == 'Done' and any(t.status != 'Done' for t in tasks if t.id in new_estimate['depends_on']):
            raise HTTPException(422, 'Resolve unfinished prerequisites before completing this task')
    affected = {task.id}
    while True:
        expanded = affected | {tid for tid, e in state['estimates'].items() if set(e['data']['depends_on']) & affected}
        if expanded == affected:
            break
        affected = expanded
    held = [r for r in state['reservations'] if r['task_id'] in affected]
    # Changed effort, scope or progress invalidates the old delivery assumption.
    row = DeliveryChange(id=str(body.request_id), project_id=project_id, plan_id=plan.id,
        status='Proposed', created_at=now(), created_by=auth.user.id,
        data={'receipt': receipt, 'fingerprint': fingerprint, 'task_id': task.id, 'reason': body.reason,
              'before': before, 'after': after, 'estimate_before': (old_estimate or {}).get('data'),
              'estimate_after': new_estimate, 'estimate_supplied': body.estimate is not None, 'fields': fields,
              'decisions': [{'id': d.id, 'title': d.title, 'rationale': d.rationale} for d in decisions],
              'impact': {'dependent_tasks': [{'id': t.id, 'description': t.description[:160], 'status': t.status,
                                             'assignee_id': t.assignee_id, 'due_date': t.due_date}
                                            for t in tasks if t.id in affected - {task.id}],
                         'reservations_to_release': [r for r in held if r['task_id'] == task.id],
                         'dependent_reservations': [r for r in held if r['task_id'] != task.id],
                         'requires_allocation_review': bool(held)},
              'scope_acceptance': None, 'applied': None, 'cancelled': None})
    if len(json.dumps(row.data).encode()) > 100000:
        raise HTTPException(422, 'The impact review exceeds 100,000 bytes. Review dependent commitments before proposing this change.')
    db.add(row)
    db.commit()
    return result(row)


@router.get('')
def list_changes(project_id: str, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project_access(db, project_id, auth.user.id)
    return [result(r) for r in db.scalars(select(DeliveryChange).where(DeliveryChange.project_id == project_id)
            .order_by(DeliveryChange.created_at.desc(), DeliveryChange.id).limit(50))]


@router.post('/{change_id}/accept-scope')
def accept_scope(project_id: str, change_id: UUID, body: ScopeAcceptance,
                 auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project = write_context(db, project_id, auth)
    row = find_change(db, project_id, change_id)
    record = {'actor_id': auth.user.id, 'actor_name': auth.user.name, **body.model_dump()}
    if row.status in ('Scope accepted', 'Applied') and all(row.data['scope_acceptance'][k] == v for k, v in record.items()):
        return result(row)
    if row.status != 'Proposed':
        raise HTTPException(409, 'Scope can only be accepted for a proposed change')
    current(db, project, row)
    row.data = {**row.data, 'scope_acceptance': {**record, 'at': now()}}
    row.status = 'Scope accepted'
    db.commit()
    return result(row)


@router.post('/{change_id}/apply')
def apply(project_id: str, change_id: UUID, body: ApplyChange,
          auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    project = write_context(db, project_id, auth)
    row = find_change(db, project_id, change_id)
    if row.status == 'Applied':
        return result(row)
    if row.status != 'Scope accepted':
        raise HTTPException(409, 'Record client scope acceptance before internal approval')
    task, _ = current(db, project, row)
    # Dependent commitments need their own coordinated review before scope can move.
    if row.data['impact']['dependent_reservations']:
        raise HTTPException(409, 'Dependent tasks have reserved capacity. Review and release their allocations before proposing this change.')
    for key, value in row.data['fields'].items():
        setattr(task, key, value)
    db.execute(delete(TaskReservation).where(TaskReservation.task_id == task.id))
    if row.data['estimate_supplied']:
        estimate = db.get(WorkEstimate, task.id)
        if estimate is None:
            estimate = WorkEstimate(task_id=task.id, version=0)
            db.add(estimate)
        estimate.data = row.data['estimate_after']
        estimate.version += 1
        estimate.updated_at, estimate.updated_by = now(), auth.user.id
    elif 'description' in row.data['fields']:
        estimate = db.get(WorkEstimate, task.id)
        if estimate:
            estimate.updated_at = 0
            estimate.version += 1
    applied = {'actor_id': auth.user.id, 'actor_name': auth.user.name, 'at': now()}
    row.data = {**row.data, 'applied': applied}
    row.status = 'Applied'
    db.add(ProjectDecision(id=str(uuid4()), project_id=project_id, plan_id=row.plan_id, kind='Scope',
        title='Published task revised', rationale=row.data['reason'], actor_id=auth.user.id,
        actor_name=auth.user.name, created_at=now(),
        details={'tasks': [{'id': task.id, 'title': task.description.split('\n')[0][:160], 'plan_id': row.plan_id}],
                 'change_id': row.id}))
    db.commit()
    return result(row)


@router.post('/{change_id}/cancel', status_code=204)
def cancel(project_id: str, change_id: UUID, auth: Identity = Depends(identity), db: Session = Depends(get_db)):
    write_context(db, project_id, auth)
    row = find_change(db, project_id, change_id)
    if row.status == 'Applied':
        raise HTTPException(409, 'Applied changes require a new revision')
    if row.status == 'Cancelled':
        return
    row.data = {**row.data, 'cancelled': {'actor_id': auth.user.id, 'actor_name': auth.user.name, 'at': now()}}
    row.status = 'Cancelled'
    db.commit()
