# Self-hosted SprintSide Google Meet agent

The agent runs a browser under SprintSide's control. It requests admission as **SprintSide Recording Assistant**, posts a recording notice, records the browser's isolated audio output and transcribes with a local Whisper model. It then creates a meeting source and a reviewable delivery draft in the chosen project.

No third-party meeting-bot or hosted transcription vendor is used. If AI planning is enabled, the imported transcript enters the existing Gemini planning flow.

## Runtime

### Zero additional hosting subscription

For the current prototype, keep the existing free web app and database and run the meeting worker on the owner's computer. Users can schedule from another device through SprintSide. The worker polls the shared database, so the worker host does not need an incoming public port.

The worker computer must remain online during scheduled meetings and processing. Free-service quotas and availability still apply. This setup adds no cloud-worker subscription, while using the owner's hardware, connection and electricity. It is a prototype deployment choice.

The Windows host initially failed because Docker could not write its configuration directory. A scoped administrator-approved repair granted the existing account Modify access while preserving the other rules. Docker's Linux engine now starts. No paid worker has been created.

Use a dedicated Linux host or Linux Docker engine. The worker needs Chromium with its sandbox, FFmpeg, PulseAudio, Xvfb, local faster-whisper model files and the same PostgreSQL database as the web application. Keep the worker continuously running for scheduled attendance.

The public web service remains responsible for authenticated scheduling and stopping. The meeting worker runs separately with database credentials. Run one worker per dedicated bot environment. Its workspace ID limits which workspace it serves.

The local Windows Docker permission failure was repaired with administrator approval. The Linux engine now starts. The local image and model are being provisioned and tested. Real meeting capture remains an acceptance gate.

### Windows launchers

The local setup downloads the multilingual Whisper tiny model for an initial CPU test. Meeting accuracy needs real-speech review. Recordings and transcripts stay private to the local capture volume and exported run directory.

For an admission-only test, run scripts/capture_local_meeting.ps1 with -MeetingUrl and -JoinOnly. For capture followed by local transcription, use -MeetingUrl, -MaxMinutes and -ConsentConfirmed. The host must admit the agent and the organizer must arrange participant permissions. This standalone path works before database sync is configured.

For automatic project handoff, fill the private, Git-ignored .env.agent file from .env.agent.example using the existing DATABASE_URL and DATABASE_SSL_CA. The file's access is restricted to the Windows account, Administrators and SYSTEM. The explicit private file supplies the container configuration. Start scripts/start_local_agent.ps1 with the workspace UUID. The matching agent API and database migration must be deployed before this queue worker starts.

The launchers use the local image tag sprintside-meeting-agent:local and keep a persistent host UUID under the ignored test-results directory. They expose no incoming network port.

## Start the worker

Apply the matching migration, `0008_meet_agent`, before starting the matching web and job processes. The branch includes the Phase 6 schema as a dependency.

Build the image from the repository root on a Linux Docker host:

```bash
docker build -f experiments/meet_agent/Dockerfile -t sprintside-meeting-agent .
```

Provision compatible faster-whisper model files into a private local directory. Model weights are not automatically downloaded when a meeting starts.

Set DATABASE_URL securely in the operator environment, then run:

```bash
docker run --rm --init --shm-size=1g \
  --security-opt seccomp=experiments/meet_agent/seccomp_profile.json \
  --env DATABASE_URL \
  --mount type=bind,src=/absolute/path/to/whisper-model,dst=/models/whisper,readonly \
  --mount type=volume,src=sprintside-captures,dst=/captures \
  sprintside-meeting-agent \
  --workspace-id WORKSPACE_UUID --host-id UNIQUE_HOST_UUID \
  --model-path /models/whisper --output /captures
```

Use a stable unique host UUID. The worker verifies its runtime dependencies before advertising availability. The capture volume must be writable by container UID 1000. Enable AI_ENABLED and configure GEMINI_API_KEY in this worker only if imported transcripts should immediately queue AI requirements generation. The normal delivery worker processes those queued plans.

For an already provisioned Linux user environment, run `python scripts/meeting_agent_worker.py` with the same arguments after starting the user's PulseAudio server and installing both optional requirements files under experiments/meet_agent.

The container runs as an unprivileged user with Chromium's sandbox enabled. The supplied Playwright seccomp profile retains a deny-by-default syscall policy and permits the user-namespace operations needed by Chromium. Host kernel support remains required. The profile is from Playwright v1.66.0 and its license is retained in experiments/meet_agent/seccomp.LICENSE. See [Playwright's container guidance](https://playwright.dev/python/docs/docker).

## Schedule from SprintSide

Open **Delivery planner → SprintSide meeting agent**. An admin enters the Meet link, title, start time and maximum capture duration, then confirms organizer permission and participant notice. Times are converted from the browser's local timezone.

Scheduling is available when the workspace worker has a recent heartbeat. The worker requests admission at the scheduled time and waits up to three minutes. The host must admit the participant and the meeting's access policy must allow its account.

For meetings requiring a signed-in participant, provision a dedicated bot profile on the Linux host with `python experiments/meet_agent/setup_profile.py --profile-dir /private/bot-profile`. Sign in manually using a dedicated bot account whose visible name is **SprintSide Recording Assistant**. Pass `--browser-profile /private/bot-profile` to the worker. The worker uses that profile and the normal admission controls. Authentication restrictions and denied entry surface as failed runs.

Keep the profile private and use it exclusively for this worker. A container needs the same compatible profile mounted read/write at the specified path. Account sign-in and the signed-in Meet flow require a live test.

Microphone and camera remain off. Capture begins after admission and a visible chat notice. If controls or the notice cannot be verified, the run fails. A chat notice is not proof of participant agreement.

The worker stops after the duration limit, operator cancellation, removal from the meeting, process failure or lost authorization. Stopping a run cancels its upload as well. A run that misses its start window by more than five minutes fails instead of joining a later conversation.

The queue rejects overlapping scheduled meetings in a workspace. A crashed run is marked failed when its lease expires, and does not automatically rejoin. Schedule a fresh run after inspecting the failure.

## Automatic project handoff

Captured audio is transcribed locally. An empty speech result fails the run. A completed transcript is imported with timestamps and linked to a new delivery draft. The database transaction checks access, cancellation, retention limits and run ownership immediately before import.

Repeated handoff does not create a second source or plan. Transcript speaker identities and accuracy require review. A local transcription result does not prove every participant was captured.

Private capture directories and worker logs remain on the operator's volume for debugging. They contain sensitive meeting data. The operator is responsible for deletion and disk capacity in this prototype. The app shows public run state and fixed error messages, with no filesystem paths or raw logs.

## Required live acceptance

- Admit the visible agent into a disposable real meeting and test denied admission.
- Speak a known phrase and verify it in both audio and the imported transcript.
- Verify the notice, microphone/camera state, stopping, removal and duration limit.
- Verify the correct project and a single source/draft after repeated handoff.
- Interrupt the worker and verify failure recovery, cancellation and private-file cleanup.
- Measure CPU, RAM, transcription delay and disk use on the intended host.

Google UI changes, organization access policies and audio-host configuration can break attendance. These are live acceptance gates. The existing transcript connector remains available while this browser agent is being validated.
