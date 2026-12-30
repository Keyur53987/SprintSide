"""Self-hosted Linux meeting worker. Run separately from the public web service."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from uuid import UUID, uuid5, NAMESPACE_URL

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config
import database
from sqlalchemy import select, func, text
from database import (MeetingAgentHost, MeetingAgentRun, Workspace, Project, Membership,
                      Meeting, DeliveryPlan)
from security import now, digest
from routers.meeting_agent import ACTIVE
from routers.delivery import snapshot, audit
from delivery_schema import PlanData


def lock_workspace(db, workspace_id):
    # Share the lock used by task, membership and allocation mutations.
    from sqlalchemy import update
    if db.bind.dialect.name == 'sqlite':
        db.execute(update(Workspace).where(Workspace.id == workspace_id).values(name=Workspace.name))
    else:
        db.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())


def heartbeat(db, host_id, workspace_id, state):
    host = db.get(MeetingAgentHost, host_id)
    if host and host.workspace_id != workspace_id:
        raise RuntimeError('Host ID is already assigned to another workspace')
    if host is None:
        host = MeetingAgentHost(id=host_id, workspace_id=workspace_id)
        db.add(host)
    host.last_seen, host.state = now(), state


def claim(host_id, workspace_id):
    with database.SessionLocal() as db:
        lock_workspace(db, workspace_id)
        heartbeat(db, host_id, workspace_id, 'Ready')
        active = list(db.scalars(select(MeetingAgentRun).join(Project).where(
            Project.workspace_id == workspace_id, MeetingAgentRun.status.in_(ACTIVE))))
        for row in active:
            if row.lease_until < now():
                row.status = 'Failed'
                row.data = {**row.data, 'error':'Agent worker lost contact. Inspect partial capture before scheduling another run.'}
                row.updated_at = now()
            else:
                heartbeat(db, host_id, workspace_id, 'Busy')
                db.commit()
                return None
        row = db.scalar(select(MeetingAgentRun).join(Project).where(
            Project.workspace_id == workspace_id, MeetingAgentRun.status == 'Scheduled',
            MeetingAgentRun.scheduled_at <= now()).order_by(MeetingAgentRun.scheduled_at, MeetingAgentRun.id).limit(1))
        if row:
            member = db.get(Membership, (workspace_id, row.requested_by)) if row.requested_by else None
            if row.cancel_requested or not member or member.role != 'Admin' or row.scheduled_at < now()-300:
                row.status = 'Cancelled' if row.cancel_requested else 'Failed'
                row.data = {**row.data, 'error':'Meeting missed its start window or the requester no longer has Admin access.'}
                row.updated_at = now()
                db.commit()
                return None
            row.status, row.host_id, row.lease_until, row.updated_at = 'Joining', host_id, now()+60, now()
            heartbeat(db, host_id, workspace_id, 'Busy')
            result = {k:getattr(row,k) for k in ('id','meeting_code','max_minutes')}
        else:
            result = None
        db.commit()
        return result


def renew(host_id, workspace_id, run_id, state=None):
    with database.SessionLocal() as db:
        lock_workspace(db, workspace_id)
        row = db.get(MeetingAgentRun, run_id, populate_existing=True)
        if not row or row.host_id != host_id or row.status not in ACTIVE or row.lease_until < now():
            return False
        member = db.get(Membership, (workspace_id, row.requested_by)) if row.requested_by else None
        if row.cancel_requested or not member or member.role != 'Admin':
            return False
        if state:
            row.status = state
        row.lease_until, row.updated_at = now()+60, now()
        heartbeat(db, host_id, workspace_id, 'Busy')
        db.commit()
        return True


def finish(host_id, workspace_id, run_id, error):
    with database.SessionLocal() as db:
        lock_workspace(db, workspace_id)
        row = db.get(MeetingAgentRun, run_id)
        if row and row.host_id == host_id and row.status in ACTIVE:
            row.status = 'Cancelled' if row.cancel_requested else 'Failed'
            row.data = {**row.data, 'error':error}
            row.lease_until, row.updated_at = 0, now()
        heartbeat(db, host_id, workspace_id, 'Ready')
        db.commit()


def import_transcript(host_id, workspace_id, run_id, source):
    if not 10 <= len(source) <= 100000 or '\x00' in source:
        raise RuntimeError('Transcript exceeds the supported size or contains invalid content')
    with database.SessionLocal() as db:
        lock_workspace(db, workspace_id)
        row = db.get(MeetingAgentRun, run_id, populate_existing=True)
        if row and row.status == 'Completed':
            return
        member = db.get(Membership, (workspace_id, row.requested_by)) if row and row.requested_by else None
        if not row or row.host_id != host_id or row.cancel_requested or row.status != 'Transcribing' or row.lease_until < now() or not member or member.role != 'Admin':
            raise RuntimeError('Agent run changed or access was revoked before import')
        project = db.get(Project, row.project_id)
        if project.workspace_id != workspace_id:
            raise RuntimeError('Project workspace changed')
        if db.scalar(select(func.count()).select_from(Meeting).where(Meeting.project_id == row.project_id)) >= 200:
            raise RuntimeError('Project meeting retention limit reached')
        if db.scalar(select(func.count()).select_from(Meeting).join(Project).where(Project.workspace_id == workspace_id)) >= 500:
            raise RuntimeError('Workspace meeting retention limit reached')
        if db.scalar(select(func.count()).select_from(DeliveryPlan).where(DeliveryPlan.project_id == row.project_id)) >= 100:
            raise RuntimeError('Project plan retention limit reached')
        source_id = str(uuid5(NAMESPACE_URL, 'sprintside-agent:'+run_id))
        meeting = Meeting(id=source_id, project_id=row.project_id, title=row.title,
            meeting_date=datetime.fromtimestamp(row.scheduled_at,timezone.utc).date(), timezone='UTC',
            source_type='transcript', source_filename='SprintSide agent capture', source_text=source,
            created_by=row.requested_by, created_at=now(), request_id=source_id, input_hash=digest(source))
        db.add(meeting); db.flush()
        plan = DeliveryPlan(id=str(uuid5(NAMESPACE_URL, 'sprintside-agent-plan:'+run_id)), project_id=row.project_id,
            meeting_id=source_id, created_by=row.requested_by, job_actor_id=row.requested_by, title=row.title,
            source_text=source, context=snapshot(db,row.project_id,[]), data=PlanData().model_dump(),
            status='Queued' if config.AI_ENABLED else 'Draft', stage='requirements',
            created_at=now(), updated_at=now(), version=1, attempt=0, lease_until=0, error='')
        db.add(plan); db.flush(); audit(db,plan,row.requested_by)
        row.status, row.lease_until, row.updated_at = 'Completed', 0, now()
        row.data = {**row.data, 'meeting_id':source_id, 'plan_id':plan.id, 'error':'',
                    'transcription':'Local automatic transcription; review speech accuracy and speaker attribution.'}
        heartbeat(db,host_id,workspace_id,'Ready')
        db.commit()


def stop_child(child):
    if child.poll() is not None:
        return
    os.killpg(child.pid, signal.SIGTERM)
    try:
        child.wait(timeout=25)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.wait(timeout=5)


def execute(command, directory, host_id, workspace_id, run_id, stopping, timeout, *, recording=False):
    started = time.monotonic()
    with (directory.parent / (run_id+'.worker.log')).open('ab') as log:
        child = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=log, start_new_session=True)
        try:
            while True:
                state = None
                manifest = directory / 'manifest.json'
                if recording and manifest.exists():
                    data = json.loads(manifest.read_text(encoding='utf8'))
                    state = {'waiting_for_admission':'Waiting','recording':'Recording'}.get(data.get('state'))
                if stopping() or time.monotonic()-started > timeout or not renew(host_id,workspace_id,run_id,state):
                    if directory.exists(): (directory/'STOP').touch()
                    raise RuntimeError('Agent stopped, access changed, or execution timed out')
                result = child.poll()
                if result is not None:
                    if result:
                        raise RuntimeError('Browser or transcription process failed; inspect the private worker log')
                    return
                time.sleep(5)
        finally:
            stop_child(child)


def process_run(job, host_id, workspace_id, output, model_path, stopping, browser_profile=None):
    directory = output / job['id']
    try:
        command = ['xvfb-run','-a',sys.executable,str(ROOT/'experiments/meet_agent/agent.py'),
                 '--meeting-url','https://meet.google.com/'+job['meeting_code'],
                 '--output',str(output),'--run-id',job['id'],'--consent-confirmed',
                 '--max-minutes',str(job['max_minutes'])]
        if browser_profile:
            command.extend(['--browser-profile',str(browser_profile)])
        execute(command,directory,host_id,workspace_id,job['id'],stopping,job['max_minutes']*60+360,recording=True)
        if not renew(host_id,workspace_id,job['id'],'Transcribing'):
            raise RuntimeError('Agent stopped before transcription')
        execute([sys.executable,str(ROOT/'experiments/meet_agent/transcribe.py'),str(directory),
                 '--model-path',str(model_path)],
                directory,host_id,workspace_id,job['id'],stopping,3600)
        transcript = directory/'transcript.txt'
        if transcript.stat().st_size > 400000:
            raise RuntimeError('Transcript exceeds the supported size')
        import_transcript(host_id,workspace_id,job['id'],transcript.read_text(encoding='utf8'))
    except Exception:
        # Provider, browser and DB exception payloads may include private content.
        finish(host_id,workspace_id,job['id'],
               'Attendance, audio capture or transcription did not complete. Inspect the private worker log. A new run requires explicit scheduling.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace-id', required=True, type=UUID)
    parser.add_argument('--host-id', required=True, type=UUID)
    parser.add_argument('--model-path', required=True, type=Path)
    parser.add_argument('--output', type=Path, default=ROOT/'test-results/meet-agent')
    parser.add_argument('--browser-profile', type=Path, default=None)
    args = parser.parse_args()
    if sys.platform != 'linux':
        parser.error('Audio capture worker requires Linux with PulseAudio and Chromium')
    if not args.model_path.is_dir():
        parser.error('Provision a local Whisper model directory before starting the worker')
    if not os.getenv('DATABASE_URL'):
        parser.error('Set DATABASE_URL for the same database used by SprintSide')
    if args.browser_profile and not args.browser_profile.is_dir():
        parser.error('Provision a dedicated bot profile interactively before using it')
    for binary in ('pactl','ffmpeg','xvfb-run'):
        if not shutil.which(binary): parser.error('Missing runtime dependency: '+binary)
    from importlib.util import find_spec
    if not find_spec('playwright') or not find_spec('faster_whisper'):
        parser.error('Install the meeting-agent and local transcription requirements')
    from faster_whisper import WhisperModel
    # Validate local weights before exposing scheduling as available.
    try:
        model = WhisperModel(str(args.model_path.resolve()), device='cpu', compute_type='int8', local_files_only=True)
        del model
    except Exception:
        parser.error('The local Whisper model could not be loaded')
    if subprocess.run(['pactl','info'],capture_output=True,timeout=10).returncode:
        parser.error('Start the user PulseAudio server before starting the worker')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        if not Path(p.chromium.executable_path).is_file():
            parser.error('Install the Playwright Chromium browser')
    probe=subprocess.run(['xvfb-run','-a',sys.executable,str(ROOT/'experiments/meet_agent/runtime_check.py')],
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
    if probe.returncode:
        parser.error('Sandboxed browser or isolated audio probe failed. Run runtime_check.py to diagnose the host.')
    os.umask(0o077)
    args.output = args.output.resolve()
    args.output.mkdir(parents=True,exist_ok=True,mode=0o700)
    with database.engine.connect() as connection:
        if connection.execute(text('SELECT version_num FROM alembic_version')).scalar() != '0008_meet_agent':
            parser.error('Apply the matching database migrations first')
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGINT,stop)
    workspace_id,host_id = str(args.workspace_id),str(args.host_id)
    with database.SessionLocal() as db:
        if not db.get(Workspace,workspace_id): parser.error('Workspace does not exist')
    while not stopping:
        try:
            job = claim(host_id,workspace_id)
            if job:
                process_run(job,host_id,workspace_id,args.output,args.model_path.resolve(),lambda:stopping,
                            args.browser_profile.resolve() if args.browser_profile else None)
            else:
                time.sleep(5)
        except Exception:
            print('Meeting worker unavailable; retrying without exposing private payloads.',flush=True)
            time.sleep(5)
    with database.SessionLocal.begin() as db:
        host = db.get(MeetingAgentHost,host_id)
        if host: host.state='Offline'; host.last_seen=now()


if __name__ == '__main__':
    main()
