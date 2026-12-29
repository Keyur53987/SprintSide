"""Controlled revisions use real sessions, database locks and published tasks."""
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select, func
from database import (DeliveryPlan, DeliveryChange, Task, WorkEstimate, TaskReservation,
                      ProjectDecision, Membership)
from security import now


@pytest.fixture
def published(project, store):
    user, workspace, p = project
    with store.begin() as db:
        plan = DeliveryPlan(id=str(uuid4()), project_id=p['id'], created_by=user['id'],
            title='Delivery', source_text='Build order tracking.', context={}, data={}, status='Published',
            stage='tasks', created_at=now(), updated_at=now())
        db.add(plan); db.flush()
        task = Task(project_id=p['id'], description='Build tracking UI', delivery_plan_id=plan.id, plan_item_key='T1')
        db.add(task); db.flush()
        db.add(WorkEstimate(task_id=task.id, version=1, updated_at=now(), data={
            'remaining_min_minutes':60, 'remaining_max_minutes':120,
            'required_role':'Frontend SDE', 'required_skills':[], 'depends_on':[]}))
        return user, workspace, p, plan.id, task.id


def proposal(client, published, **changes):
    base = f"/api/projects/{published[2]['id']}/changes"
    body = dict(request_id=str(uuid4()), task_id=published[4], reason='Client requires accessible status feedback.',
                fields={'description':'Build accessible tracking UI'})
    body.update(changes)
    response = client.post(base, json=body)
    assert response.status_code == 201, response.text
    return base, response.json(), body


def accept(client, base, change):
    response = client.post(base+'/'+change['id']+'/accept-scope', json={
        'client_reference':'Client approval on review call', 'evidence':'Client accepted accessible feedback in the launch scope.'})
    assert response.status_code == 200, response.text


def test_scope_then_internal_approval_preserves_history_and_releases_capacity(client, published, store):
    from datetime import date
    user, w, _, _, tid = published
    with store.begin() as db:
        db.add(TaskReservation(task_id=tid, day=date(2027,1,5), workspace_id=w['id'], user_id=user['id'], minutes=120))
    base, change, body = proposal(client, published)
    assert change['before']['description'] == 'Build tracking UI'
    assert change['impact']['reservations_to_release'][0]['minutes'] == 120
    with store() as db: assert db.get(Task, tid).description == 'Build tracking UI'
    assert client.post(base, json=body).json() == change
    path = base+'/'+change['id']+'/apply'
    assert client.post(path, json={'acknowledge_impact':True}).status_code == 409
    accept(client, base, change)
    response = client.post(path, json={'acknowledge_impact':True})
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'Applied'
    assert client.post(path, json={'acknowledge_impact':True}).json() == response.json()
    with store() as db:
        assert db.get(Task, tid).description == 'Build accessible tracking UI'
        assert db.get(WorkEstimate, tid).updated_at == 0
        assert db.scalar(select(func.count()).select_from(TaskReservation)) == 0
        assert db.scalar(select(func.count()).select_from(ProjectDecision)) == 1
        assert db.get(DeliveryPlan, published[3]).status == 'Published'
    decision = client.get(f"/api/projects/{published[2]['id']}/allocation/decisions").json()['decisions'][0]
    collision = client.post(f"/api/projects/{published[2]['id']}/allocation/decisions", json={
        'request_id':decision['id'], 'kind':'Scope', 'title':'Another decision', 'rationale':'A different request'})
    assert collision.status_code == 409


def test_stale_change_requires_new_proposal_and_cancel_does_not_write(client, published, store):
    base, change, _ = proposal(client, published)
    accept(client, base, change)
    with store.begin() as db: db.get(Task, published[4]).status = 'In Progress'
    assert client.post(base+'/'+change['id']+'/apply', json={'acknowledge_impact':True}).status_code == 409
    assert client.post(base+'/'+change['id']+'/cancel').status_code == 204
    assert client.post(base+'/'+change['id']+'/apply', json={'acknowledge_impact':True}).status_code == 409
    with store() as db: assert db.get(Task, published[4]).description == 'Build tracking UI'


def test_changed_dependency_blocks_apply_and_input_cannot_reassign(client, published, store):
    from datetime import date
    user, w, p, _, tid = published
    with store.begin() as db:
        dependent = Task(project_id=p['id'], description='Verify tracking')
        db.add(dependent); db.flush()
        db.add(WorkEstimate(task_id=dependent.id, version=1, updated_at=now(), data={
            'remaining_min_minutes':60, 'remaining_max_minutes':120, 'depends_on':[tid]}))
        db.add(TaskReservation(task_id=dependent.id, workspace_id=w['id'], user_id=user['id'], day=date(2027,1,6), minutes=120))
    base, change, body = proposal(client, published)
    assert len(change['impact']['dependent_tasks']) == 1
    accept(client, base, change)
    assert client.post(base+'/'+change['id']+'/apply', json={'acknowledge_impact':True}).status_code == 409
    assert client.post(base, json={**body, 'request_id':str(uuid4()), 'fields':{'assignee_id':user['id']}}).status_code == 422


def test_concurrent_apply_is_idempotent_and_roles_are_checked(client, published, store, account):
    base, change, _ = proposal(client, published)
    accept(client, base, change)
    path = base+'/'+change['id']+'/apply'
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(path,json={'acknowledge_impact':True}), range(2)))
    assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
    with store() as db: assert db.scalar(select(func.count()).select_from(ProjectDecision)) == 1
    viewer = account('viewer@example.com')
    with store.begin() as db: db.add(Membership(workspace_id=published[1]['id'], user_id=viewer['id'], role='Viewer'))
    assert client.get(base).status_code == 200
    assert client.post(path, json={'acknowledge_impact':True}).status_code == 403
    account('outside@example.com')
    assert client.get(base).status_code == 404


def test_estimate_review_is_atomic_and_cycles_are_rejected(client, published, store):
    tid = published[4]
    estimate = {'remaining_min_minutes':180, 'remaining_max_minutes':240,
                'required_role':'Frontend SDE', 'required_skills':['Accessibility'],
                'depends_on':[], 'rationale':'Keyboard and screen reader verification'}
    base, change, body = proposal(client, published, estimate=estimate)
    invalid = {**body, 'request_id':str(uuid4()), 'estimate':{**estimate, 'depends_on':[tid]}}
    assert client.post(base, json=invalid).status_code == 422
    accept(client, base, change)
    applied = client.post(base+'/'+change['id']+'/apply', json={'acknowledge_impact':True})
    assert applied.status_code == 200, applied.text
    with store() as db:
        saved = db.get(WorkEstimate, tid)
        assert saved.data == estimate and saved.version == 2 and saved.updated_at > 0
