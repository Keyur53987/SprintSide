"""Offline safety/cleanup tests. They do not prove Google Meet compatibility."""
import argparse
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import MagicMock, patch
import wave

import agent
from transcribe import timestamp


@contextmanager
def fake_playwright():
    # Offline tests do not require the optional browser runtime on app/CI hosts.
    mocked = MagicMock()
    package = ModuleType("playwright")
    package.__path__ = []
    module = ModuleType("playwright.sync_api")
    module.sync_playwright = mocked
    package.sync_api = module
    with patch.dict(sys.modules, {"playwright": package, "playwright.sync_api": module}):
        yield mocked


class AgentTests(unittest.TestCase):
    def test_meeting_url_restricts_destination(self):
        value = "https://meet.google.com/abc-defg-hij"
        self.assertEqual(agent.meeting_url(value), value)
        for bad in ["http://meet.google.com/abc-defg-hij", "https://meet.google.com.evil/abc-defg-hij",
                    "https://user@meet.google.com/abc-defg-hij", value + "?authuser=0",
                    value + "#fragment", "https://meet.google.com/abc-defg-hij/",
                    "https://localhost/abc-defg-hij", "https://meet.google.com:443/abc-defg-hij"]:
            with self.subTest(bad=bad), self.assertRaises(argparse.ArgumentTypeError):
                agent.meeting_url(bad)

    def test_requires_explicit_consent(self):
        with patch("sys.stderr"), self.assertRaises(SystemExit):
            agent.args_parser().parse_args(["--meeting-url", "https://meet.google.com/abc-defg-hij"])

    def test_join_only_does_not_require_recording_consent(self):
        args = agent.args_parser().parse_args([
            "--meeting-url", "https://meet.google.com/abc-defg-hij", "--join-only"])
        self.assertTrue(args.join_only)
        self.assertFalse(args.consent_confirmed)

    def test_join_only_cannot_enable_recording(self):
        with patch("sys.stderr"), self.assertRaises(SystemExit):
            agent.args_parser().parse_args([
                "--meeting-url", "https://meet.google.com/abc-defg-hij",
                "--join-only", "--consent-confirmed"])

    def test_join_only_never_starts_audio_or_notice(self):
        args = argparse.Namespace(meeting_url="https://meet.google.com/abc-defg-hij",
                                  join_timeout=15, max_minutes=1, join_only=True,
                                  browser_channel="chrome")
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(agent, "preflight") as preflight, \
                patch.object(agent, "audio_sink") as sink, \
                fake_playwright() as playwright, \
                patch.object(agent, "request_admission"), \
                patch.object(agent, "turn_devices_off"), \
                patch.object(agent, "admitted", return_value=True), \
                patch.object(agent, "send_notice") as notice, \
                patch.object(agent.subprocess, "Popen") as capture:
            (Path(temp) / "STOP").touch()
            agent.run(args, Path(temp))
            preflight.assert_not_called()
            sink.assert_not_called()
            notice.assert_not_called()
            capture.assert_not_called()
            record = json.loads((Path(temp) / "manifest.json").read_text())
            self.assertEqual(record["state"], "join_test_finished")
            self.assertFalse(record["recording_enabled"])
            browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
            browser.close.assert_called_once()

    def test_duration_bounds(self):
        for value in ("0", "121"):
            with self.assertRaises(argparse.ArgumentTypeError):
                agent.bounded_int(1, 120)(value)

    def test_dedicated_audio_only_and_no_overwrite(self):
        command = agent.capture_command("sprintside_unique", Path("audio.wav"), 60)
        self.assertIn("sprintside_unique.monitor", command)
        self.assertNotIn("default", command)
        self.assertIn("-n", command)
        self.assertNotIn("-y", command)
        self.assertEqual(command[command.index("-t") + 1], "60")

    def test_sink_always_unloaded(self):
        with patch.object(agent.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "123\n", "")
            with self.assertRaises(RuntimeError), agent.audio_sink():
                raise RuntimeError("interrupted")
            self.assertEqual(run.call_args.args[0], ["pactl", "unload-module", "123"])

    def test_invalid_sink_not_used(self):
        with patch.object(agent.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 1, "", "")
            with self.assertRaises(agent.AgentError), agent.audio_sink():
                self.fail("Invalid sink must never be used")

    def test_capture_terminated_and_killed_if_stuck(self):
        process = MagicMock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("ffmpeg", 10), 0]
        with self.assertRaises(agent.AgentError):
            agent.stop_capture(process)
        process.send_signal.assert_called_once()
        process.kill.assert_called_once()

    def test_missing_media_controls_fail_closed(self):
        page = MagicMock()
        page.get_by_role.return_value.count.return_value = 0
        with self.assertRaises(agent.AgentError):
            agent.turn_devices_off(page)
        page.get_by_role.return_value.click.assert_not_called()

    def test_access_refusal_never_requests_admission(self):
        page = MagicMock()
        name = MagicMock()
        blocked = MagicMock()
        blocked.count.return_value = 1
        blocked.is_visible.return_value = True
        page.get_by_role.side_effect = lambda role, **kw: blocked if role == "heading" else name
        with self.assertRaisesRegex(agent.AgentError, "refused guest entry"):
            agent.request_admission(page, agent.JOIN_NAME)
        name.fill.assert_not_called()
        name.click.assert_not_called()

    def test_no_capture_if_notice_cannot_be_sent(self):
        args = argparse.Namespace(meeting_url="https://meet.google.com/abc-defg-hij",
                                  join_timeout=15, max_minutes=1)
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(agent, "preflight"), \
                patch.object(agent, "audio_sink", return_value=nullcontext("dedicated")), \
                fake_playwright() as playwright, \
                patch.object(agent, "request_admission"), \
                patch.object(agent, "turn_devices_off"), \
                patch.object(agent, "admitted", return_value=True), \
                patch.object(agent, "send_notice", side_effect=agent.AgentError("No chat")), \
                patch.object(agent.subprocess, "Popen") as capture:
            with self.assertRaises(agent.AgentError):
                agent.run(args, Path(temp))
            capture.assert_not_called()
            browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
            browser.close.assert_called_once()

    def test_no_capture_if_admission_fails(self):
        args = argparse.Namespace(meeting_url="https://meet.google.com/abc-defg-hij",
                                  join_timeout=15, max_minutes=1)
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(agent, "preflight"), \
                patch.object(agent, "audio_sink", return_value=nullcontext("dedicated")), \
                fake_playwright() as playwright, \
                patch.object(agent, "request_admission", side_effect=agent.AgentError("No guest access")), \
                patch.object(agent, "admitted", return_value=False), \
                patch.object(agent, "send_notice") as notice, \
                patch.object(agent.subprocess, "Popen") as capture:
            with self.assertRaises(agent.AgentError):
                agent.run(args, Path(temp))
            notice.assert_not_called()
            capture.assert_not_called()
            browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
            browser.close.assert_called_once()

    def test_success_path_orders_notice_before_capture(self):
        args = argparse.Namespace(meeting_url="https://meet.google.com/abc-defg-hij",
                                  join_timeout=15, max_minutes=1)
        order = []
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(agent, "preflight"), \
                patch.object(agent, "audio_sink", return_value=nullcontext("dedicated")), \
                fake_playwright(), \
                patch.object(agent, "request_admission"), \
                patch.object(agent, "turn_devices_off"), \
                patch.object(agent, "admitted", return_value=True), \
                patch.object(agent, "send_notice", side_effect=lambda page: order.append("notice")), \
                patch.object(agent, "inspect_audio", return_value=60.0), \
                patch.object(agent.subprocess, "Popen") as capture:
            process = MagicMock()
            process.poll.return_value = 0
            process.returncode = 0
            capture.side_effect = lambda *a, **kw: (order.append("capture") or process)
            agent.run(args, Path(temp))
            self.assertEqual(order, ["notice", "capture"])
            record = json.loads((Path(temp) / "manifest.json").read_text())
            self.assertEqual(record["state"], "captured_unverified")
            self.assertFalse(record["speech_capture_verified"])

    def test_manifest_preserves_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            agent.write_manifest(directory, "created", consent_attested=True)
            agent.write_manifest(directory, "failed", error="fixed message")
            record = json.loads((directory / "manifest.json").read_text())
            self.assertTrue(record["consent_attested"])
            self.assertEqual(record["state"], "failed")

    def test_audio_validation_and_timestamp(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "audio.wav"
            with wave.open(str(path), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(bytes(32000))
            self.assertEqual(agent.inspect_audio(path), 1.0)
            self.assertEqual(timestamp(3661.125), "01:01:01.125")
            with self.assertRaises(agent.AgentError):
                agent.inspect_audio(Path(temp) / "missing.wav")


if __name__ == "__main__":
    unittest.main()
