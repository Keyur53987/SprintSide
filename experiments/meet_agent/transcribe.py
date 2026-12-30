"""Transcribe an experimental capture with a locally provisioned Whisper model.

No hosted transcription API or automatic upload into project data is used.
"""
import argparse
import json
import os
from pathlib import Path

from agent import AgentError, inspect_audio


def timestamp(seconds):
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    seconds, ms = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{ms:03}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Private directory containing manifest.json and audio.wav")
    parser.add_argument("--model-path", required=True, type=Path, help="Existing local faster-whisper model directory")
    parser.add_argument("--language", default=None, help="Optional language code; omitted means detect")
    args = parser.parse_args(argv)
    directory = args.capture.resolve(strict=True)
    if not args.model_path.is_dir():
        parser.error("Provide an already provisioned model directory. This command does not download models.")
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("state") != "captured_unverified":
        parser.error("Only completed captures can be transcribed. Inspect interrupted captures manually.")
    try:
        inspect_audio(directory / "audio.wav")
    except AgentError as error:
        parser.error(str(error))
    from faster_whisper import WhisperModel

    os.umask(0o077)
    model = WhisperModel(str(args.model_path.resolve()), device="cpu", compute_type="int8",
                         local_files_only=True)
    segments, info = model.transcribe(str(directory / "audio.wav"), language=args.language,
                                      vad_filter=True, beam_size=5)
    text = [f"Language: {info.language}", "Speaker identities are not inferred.", ""]
    speech = 0
    for segment in segments:
        content = segment.text.strip()
        if content:
            speech += 1
            text.append(f"[{timestamp(segment.start)} – {timestamp(segment.end)}] {content}")
    if not speech:
        raise AgentError("No speech was transcribed. No transcript will be imported.")
    # A failed transcription never leaves a complete-looking transcript.
    temporary = directory / "transcript.tmp"
    temporary.write_text("\n".join(text) + "\n", encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(directory / "transcript.txt")
    print("Saved transcript.txt. Verify the speech and timestamps before importing into a project.")


if __name__ == "__main__":
    main()
