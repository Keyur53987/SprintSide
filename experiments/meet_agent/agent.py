"""Operator-run Google Meet attendance experiment, not a production connector.

Join-only works with a supported desktop browser; capture needs Linux audio.
Uses normal guest admission, never
authentication bypasses. Does not alter SprintSide's database or hosted service.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from urllib.parse import urlsplit
from uuid import UUID, uuid4
import wave

NAME = "SprintSide Recording Assistant"
JOIN_NAME = "SprintSide Meeting Assistant"
NOTICE = (
    "SprintSide Recording Assistant is about to record meeting audio for "
    "transcription and project planning, with the organizer's confirmed permission. "
    "Ask the organizer to stop recording or remove this participant at any time."
)


class AgentError(Exception):
    """Fixed, operator-facing failure; do not log browser/provider payloads."""


def meeting_url(value: str) -> str:
    parts = urlsplit(value)
    if (parts.scheme != "https" or parts.netloc != "meet.google.com"
            or not re.fullmatch(r"/[a-z]{3}-[a-z]{4}-[a-z]{3}", parts.path)
            or parts.query or parts.fragment):
        raise argparse.ArgumentTypeError(
            "Use a plain https://meet.google.com/aaa-bbbb-ccc meeting URL."
        )
    return value


def bounded_int(lower, upper):
    def parse(value):
        number = int(value)
        if not lower <= number <= upper:
            raise argparse.ArgumentTypeError(f"Must be between {lower} and {upper}.")
        return number
    return parse


def args_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meeting-url", required=True, type=meeting_url)
    parser.add_argument("--output", type=Path, default=Path("test-results/meet-agent"))
    parser.add_argument("--run-id", type=UUID, default=None,
                        help="Optional queue run ID for automated project handoff.")
    parser.add_argument("--join-timeout", type=bounded_int(15, 600), default=180)
    parser.add_argument("--max-minutes", type=bounded_int(1, 120), default=30)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--join-only", action="store_true",
                      help="Test guest attendance only. Never starts audio capture or transcription.")
    mode.add_argument("--consent-confirmed", action="store_true",
                      help="Enable recording: organizer has obtained required permissions and participant notice.")
    parser.add_argument("--browser-channel", choices=("chromium", "chrome"), default="chromium",
                        help="Use chrome to launch an installed Google Chrome in a fresh session.")
    parser.add_argument("--inspect-failure", action="store_true",
                        help="Join-only: retain a failed browser screen briefly for operator inspection.")
    parser.add_argument("--browser-profile", type=Path, default=None,
                        help="Dedicated bot profile provisioned interactively on this host.")
    parser.add_argument("--transcribe-model", type=Path, default=None,
                        help="After a successful standalone capture, transcribe with these local model files.")
    return parser


def write_manifest(directory, state, **fields):
    path = directory / "manifest.json"
    previous = json.loads(path.read_text()) if path.exists() else {}
    previous.update(state=state, updated_at=datetime.now(timezone.utc).isoformat(), **fields)
    temporary = directory / "manifest.tmp"
    temporary.write_text(json.dumps(previous, indent=2), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)
    print(state, flush=True)


def preflight():
    if sys.platform != "linux":
        raise AgentError("Run the capture prototype on Linux or WSL2 with a graphical display.")
    if not os.getenv("DISPLAY"):
        raise AgentError("A graphical display is required; use a desktop or xvfb-run.")
    for executable in ("pactl", "ffmpeg"):
        if not shutil.which(executable):
            raise AgentError(f"Missing required executable: {executable}.")
    if subprocess.run(["pactl", "info"], capture_output=True, timeout=10).returncode:
        raise AgentError("PulseAudio is unavailable; start your user audio server first.")


@contextmanager
def audio_sink():
    name = "sprintside_" + uuid4().hex
    result = subprocess.run(
        ["pactl", "load-module", "module-null-sink", "sink_name=" + name,
         "sink_properties=device.description=SprintSide"],
        capture_output=True, text=True, timeout=10,
    )
    module = result.stdout.strip()
    if result.returncode or not module.isdigit():
        raise AgentError("Could not create the dedicated meeting audio sink.")
    try:
        yield name
    finally:
        subprocess.run(["pactl", "unload-module", module], capture_output=True, timeout=10)


def visible(locator):
    return locator.count() == 1 and locator.is_visible()


def admitted(page):
    return visible(page.get_by_role("button", name="Leave call", exact=True))


def turn_devices_off(page):
    # If a device is on, the accessible action says "Turn off ...". Never toggle
    # an already-off device. A missing control fails closed instead of guessing.
    for device in ("microphone", "camera"):
        off = page.get_by_role("button", name=re.compile(r"^Turn off " + device, re.I))
        on = page.get_by_role("button", name=re.compile(r"^Turn on " + device, re.I))
        if visible(off):
            off.click(timeout=3000)
        if not visible(on):
            raise AgentError("Cannot verify that the bot's microphone and camera are off.")


def request_admission(page, name=NAME):
    guest_name = page.get_by_role("textbox", name="Your name", exact=True)
    without_devices = page.get_by_role("button", name="Continue without microphone and camera", exact=True)
    blocked = page.get_by_role("heading", name="You can't join this video call", exact=True)
    ask = page.get_by_role("button", name="Ask to join", exact=True)
    join = page.get_by_role("button", name="Join now", exact=True)
    guest_name.or_(without_devices).or_(blocked).or_(ask).or_(join).first.wait_for(timeout=30000)
    if visible(blocked):
        raise AgentError("Google Meet refused guest entry. Ask the host to check this meeting's access settings; no admission request was sent.")
    if visible(without_devices):
        without_devices.click(timeout=5000)
    guest_name.or_(blocked).or_(ask).or_(join).first.wait_for(timeout=30000)
    if visible(blocked):
        raise AgentError("Google Meet refused guest entry after the device prompt. No admission request was sent.")
    if visible(guest_name):
        guest_name.fill(name)
    turn_devices_off(page)
    ask = page.get_by_role("button", name="Ask to join", exact=True)
    join = page.get_by_role("button", name="Join now", exact=True)
    if visible(ask):
        ask.click(timeout=5000)
    elif visible(join):
        join.click(timeout=5000)
    else:
        raise AgentError("Guest joining is unavailable. No sign-in or access restrictions were bypassed.")


def send_notice(page):
    chat = page.get_by_role("button", name=re.compile(r"^Chat with everyone", re.I))
    if not visible(chat):
        raise AgentError("Meeting chat is unavailable; no recording started.")
    chat.click(timeout=5000)
    box = page.get_by_role("textbox", name="Send a message", exact=True)
    box.wait_for(timeout=5000)
    box.fill(NOTICE)
    page.get_by_role("button", name="Send a message", exact=True).click(timeout=5000)
    # Confirm a rendered outgoing message; do not count the composer text.
    page.get_by_text(NOTICE, exact=True).wait_for(timeout=5000)


def capture_command(sink, output, seconds):
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
            "-f", "pulse", "-i", sink + ".monitor", "-t", str(seconds),
            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(output)]


def stop_capture(process):
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
            raise AgentError("Audio capture did not stop cleanly; inspect the partial recording.")


def inspect_audio(path):
    try:
        with wave.open(str(path), "rb") as audio:
            frames, rate = audio.getnframes(), audio.getframerate()
            if rate != 16000 or audio.getnchannels() != 1 or frames == 0:
                raise AgentError("The recording is empty or has an unexpected format.")
            return round(frames / rate, 3)
    except (OSError, EOFError, wave.Error):
        raise AgentError("A valid audio file was not produced.") from None


def run(args, directory):
    # Imported only when executing a real run, keeping the CLI/test helpers light.
    from playwright.sync_api import sync_playwright

    join_only = getattr(args, "join_only", False)
    if not join_only:
        preflight()
    with (nullcontext(None) if join_only else audio_sink()) as sink, sync_playwright() as playwright:
        options = dict(headless=False, chromium_sandbox=True,
                       channel=getattr(args, "browser_channel", "chromium"),
                       env={**os.environ, **({"PULSE_SINK": sink} if sink else {})},
                       args=["--lang=en-US"])
        profile = getattr(args, "browser_profile", None)
        if profile:
            browser = playwright.chromium.launch_persistent_context(
                str(profile.resolve()), locale="en-US", permissions=[], **options)
        else:
            browser = playwright.chromium.launch(**options)
        process = None
        page = None
        try:
            context = browser if profile else browser.new_context(locale="en-US", permissions=[])
            # Media permissions remain denied. An optional dedicated bot profile
            # provides its existing account session through normal admission.
            page = context.new_page()
            write_manifest(directory, "joining", meeting_url=args.meeting_url)
            page.goto(args.meeting_url, wait_until="domcontentloaded", timeout=45000)
            request_admission(page, JOIN_NAME if join_only else NAME)
            write_manifest(directory, "waiting_for_admission")
            deadline = time.monotonic() + args.join_timeout
            while not admitted(page):
                if (directory / "STOP").exists():
                    write_manifest(directory, "stopped_before_recording")
                    return
                if page.is_closed() or time.monotonic() >= deadline:
                    raise AgentError("Admission was not confirmed within the timeout.")
                page.wait_for_timeout(500)
            write_manifest(directory, "admitted")
            turn_devices_off(page)
            if join_only:
                write_manifest(directory, "joined_no_capture", recording_enabled=False)
                deadline = time.monotonic() + args.max_minutes * 60
                while time.monotonic() < deadline:
                    if (directory / "STOP").exists():
                        reason = "operator_stop"
                        break
                    if page.is_closed() or not admitted(page):
                        reason = "left_or_removed"
                        break
                    page.wait_for_timeout(500)
                else:
                    reason = "duration_limit"
                write_manifest(directory, "join_test_finished", stop_reason=reason,
                               recording_enabled=False)
                return
            send_notice(page)
            # Operator consent is required by CLI; a sent notice alone is not
            # evidence of participant agreement. No audio is captured before it.
            write_manifest(directory, "notice_sent")
            output = directory / "audio.wav"
            with (directory / "capture.log").open("wb") as log:
                process = subprocess.Popen(
                    capture_command(sink, output, args.max_minutes * 60),
                    stdout=subprocess.DEVNULL, stderr=log,
                )
                write_manifest(directory, "recording")
                reason = "duration_limit"
                while process.poll() is None:
                    if (directory / "STOP").exists():
                        reason = "operator_stop"
                        break
                    if page.is_closed() or not admitted(page):
                        reason = "left_or_removed"
                        break
                    page.wait_for_timeout(500)
                completed_naturally = process.poll() is not None
                stop_capture(process)
                if completed_naturally and process.returncode != 0:
                    raise AgentError("Audio capture failed. Inspect the private capture.log.")
            seconds = inspect_audio(output)
            write_manifest(directory, "captured_unverified", stop_reason=reason,
                           audio_seconds=seconds, audio_file="audio.wav",
                           speech_capture_verified=False)
        except Exception as error:
            if join_only and getattr(args, "inspect_failure", False) and page is not None and not page.is_closed():
                write_manifest(directory, "join_inspection", error_kind=type(error).__name__,
                               recording_enabled=False)
                page.wait_for_timeout(120000)
            raise
        finally:
            try:
                if process is not None:
                    stop_capture(process)
            finally:
                try:
                    if page is not None and not page.is_closed() and admitted(page):
                        page.get_by_role("button", name="Leave call", exact=True).click(timeout=3000)
                finally:
                    browser.close()


def main(argv=None):
    args = args_parser().parse_args(argv)
    os.umask(0o077)
    directory = args.output.resolve() / (str(args.run_id) if args.run_id else uuid4().hex)
    directory.mkdir(parents=True, mode=0o700)
    write_manifest(directory, "created", consent_attested=args.consent_confirmed,
                   recording_enabled=not args.join_only,
                   bot_name=JOIN_NAME if args.join_only else NAME)
    print(f"Private output: {directory}\nTo stop: create {directory / 'STOP'}", flush=True)
    previous = signal.getsignal(signal.SIGTERM)

    def terminate(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, terminate)
    try:
        run(args, directory)
        if args.transcribe_model and not args.join_only:
            state = json.loads((directory / "manifest.json").read_text())['state']
            if state == 'captured_unverified':
                from transcribe import main as transcribe
                transcribe([str(directory), '--model-path', str(args.transcribe_model)])
                write_manifest(directory, 'transcribed_unverified', transcript_file='transcript.txt')
        return 0
    except KeyboardInterrupt:
        write_manifest(directory, "interrupted", partial_audio_possible=not args.join_only)
        return 130
    except Exception as error:
        message = str(error) if isinstance(error, AgentError) else "Browser or runtime failed; live compatibility is unverified."
        write_manifest(directory, "failed", error=message, error_kind=type(error).__name__,
                       partial_audio_possible=not args.join_only)
        return 1
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    raise SystemExit(main())
