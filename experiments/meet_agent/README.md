# SprintSide Google Meet participant prototype

**Experimental, not live-validated.** This is a separate operator-run agent, not
the deployed SprintSide connector and not a production attendance guarantee.
Zoom is outside this prototype. The Google Meet Media API is not used.

## What is implemented

- Open an exact Google Meet URL in a fresh Chromium session as
  **SprintSide Recording Assistant**.
- Use the regular guest-name and Ask to join / Join now controls. Wait for the
  Leave call control to confirm admission. Stop if ordinary guest access is
  unavailable; there is no Google sign-in automation, CAPTCHA handling, stealth
  mode, or attempt to override host/organization controls.
- Verify microphone and camera are off and post a visible chat notice before
  recording. Chat or device-control failures prevent recording.
- Route this Chromium process to a dedicated PulseAudio sink and record only
  that sink's monitor through FFmpeg, rather than the desktop's default output.
- Save a bounded mono 16 kHz WAV and status manifest in a private per-run folder.
  Stop on operator request, departure/removal, capture failure, or duration limit.
- Optional CPU transcription with a locally provisioned faster-whisper model;
  no meeting-bot vendor, hosted transcription endpoint, or automatic model download.

## Requirements

For an **attendance-only test on Windows**, no Linux, PulseAudio, FFmpeg or
transcription model is needed. With Python, the optional Playwright dependency,
and Google Chrome installed, run from the repository root:

```powershell
.\.venv\Scripts\python.exe experiments/meet_agent/agent.py --meeting-url https://meet.google.com/aaa-bbbb-ccc --join-only --browser-channel chrome --max-minutes 10
```

This joins as **SprintSide Meeting Assistant** in a fresh Chrome session. The
host must admit it. No recording notice is sent and no capture/transcription
process is started. Ctrl+C or the printed STOP-file path ends attendance. This
does not grant an email-invitation address or calendar scheduling capability.

For **audio capture**, the following Linux requirements still apply:

Use a dedicated Linux desktop or Linux/WSL2 environment with a functioning
graphical display, a user PulseAudio-compatible server, FFmpeg with PulseAudio
input, and Chromium's sandbox available. This prototype does not yet implement
Windows-native audio capture. Render's sleeping free web service is not an
attendance host. No extra hosted service is created by these files.

The current Windows development machine has Docker CLI installed, but the
Docker Linux engine is stopped. A subsequent WSL check outside the sandbox found
only the stopped `docker-desktop` distribution, not a configured Linux user
environment for this agent. Consequently Linux audio routing, the browser
sandbox, and real guest admission have **not** been tested here. Resolve the
runtime requirement before depending on this for a scheduled meeting. The
prototype does not alter WSL, start Docker Desktop or create paid infrastructure.

Example installation on a suitable Debian/Ubuntu user machine:

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg pulseaudio pulseaudio-utils xvfb xauth
python3 -m venv .meet-agent-venv
. .meet-agent-venv/bin/activate
pip install -r experiments/meet_agent/requirements.txt
python -m playwright install --with-deps chromium
pulseaudio --check || pulseaudio --start
```

These are operator instructions, not commands that were executed on your machine.
Do not disable Chromium's sandbox to get a failing host working; use a suitable
Linux runtime instead.

## Run a consented test

The organizer must obtain the required participant permissions before capture.
`--consent-confirmed` is the operator's attestation, not a mechanism that collects
or independently verifies participant agreement. The bot's chat notice alone is
not consent. The operator must monitor participant changes and stop when needed.

```bash
python experiments/meet_agent/agent.py \
  --meeting-url https://meet.google.com/aaa-bbbb-ccc \
  --consent-confirmed --max-minutes 5 --join-timeout 180
```

For an operator machine without a physical display, replace `python` above with
`xvfb-run -a python`. The bot remains a visible meeting participant even when its
browser display runs in Xvfb. The browser UI is English; changed labels or a
different guest flow are expected compatibility failures, not silently ignored.

The CLI prints its output directory. The host admits the participant normally.
Use Ctrl+C to terminate, or create a file named `STOP` in that exact run directory:

```bash
touch test-results/meet-agent/RUN_ID/STOP
```

Ctrl+C/SIGTERM attempts browser/audio cleanup and marks the run interrupted.
Unexpected host termination cannot guarantee a finalized WAV. Private files are
retained for operator inspection; delete them when no longer needed. They are
under the repository's ignored `test-results` path by default. Do not commit
recordings, transcripts, browser profiles, or consent evidence to Git.

## Local transcription and project handoff

Provision a compatible faster-whisper model directory on the operator's machine
separately, then install the optional library and transcribe the completed capture:

```bash
pip install -r experiments/meet_agent/requirements-transcription.txt
python experiments/meet_agent/transcribe.py \
  test-results/meet-agent/RUN_ID --model-path /path/to/local/model
```

`transcript.txt` contains timestamps, not guaranteed speaker identities. Review
the actual speech, timestamps and missing/overlapping speech. Import the reviewed
text through SprintSide's existing meeting-source interface when using this
standalone CLI. The integrated worker now automates capture, local transcription
and authorized project handoff. See [worker instructions](../../docs/MEETING_AGENT.md).
Real attendance and audio acceptance remain unverified.

## Test-day checklist

1. First test in a short disposable meeting before the real client session.
2. Test ordinary guest admission and a denied/expired admission. Authenticated-only
   meetings are unsupported by this first version.
3. Have a participant speak a known sentence and verify it in playback and the
   transcript; a valid WAV file can still contain silence.
4. Confirm the chat notice, muted microphone/camera, STOP, host removal and the
   duration limit. Verify no capture starts when notice cannot be posted.
5. Record memory/CPU, audio continuity and the exact account/host settings. Do not
   generalize one passing test to every Google Meet organization or account.
6. Keep existing transcript intake/manual notes as the fallback. The prototype
   must not be the only record of an important meeting while unverified.

## Offline verification

```bash
python -m unittest discover -s experiments/meet_agent -p test_agent.py -v
```

Offline tests validate destination restrictions, consent gating, muted-device
checks, notification-before-capture, dedicated audio commands and cleanup. They
do **not** test Meet's current UI, real admission, real audio or transcription.

## First live join-only attempt

The prototype launched installed Google Chrome on Windows and reached Meet's
"Continue without microphone and camera" prompt. After handling that prompt,
Meet displayed "You can't join this video call" before showing a guest-name
field or allowing an admission request. Attendance was not established; no
recording or transcription ran. The refusal does not identify its exact cause.
Confirm host presence and ordinary guest admission for the test meeting before
retrying. This result is not evidence of successful joining or a supported
production integration.

References: [Playwright browser launch](https://playwright.dev/python/docs/api/class-browsertype),
[FFmpeg PulseAudio input](https://ffmpeg.org/ffmpeg-devices.html#pulse).
