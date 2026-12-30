"""Verify sandboxed Chromium and isolated audio using a generated test tone."""
from array import array
import os
from pathlib import Path
import subprocess
import tempfile
import time
import wave
from playwright.sync_api import sync_playwright
from agent import audio_sink, capture_command, inspect_audio, preflight


def main():
    preflight()
    with tempfile.TemporaryDirectory(prefix='sprintside-runtime-') as folder, audio_sink() as sink:
        output = Path(folder)/'probe.wav'
        tone = Path(folder)/'tone.wav'
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin',
            '-f','lavfi','-i','sine=frequency=440:duration=2','-ac','1','-ar','16000',str(tone)],
            check=True,timeout=10,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        with subprocess.Popen(capture_command(sink,output,6),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as capture:
            try:
                time.sleep(.5)
                subprocess.run(['paplay','--device='+sink,str(tone)],
                    check=True,timeout=10,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                capture.wait(timeout=10)
                if capture.returncode:
                    raise RuntimeError('Isolated audio probe failed')
            finally:
                if capture.poll() is None:
                    capture.terminate();capture.wait(timeout=5)
        inspect_audio(output)
        from faster_whisper.audio import decode_audio
        if not decode_audio(str(output)).size:
            raise RuntimeError('Whisper audio decoding produced an empty signal')
        with wave.open(str(output),'rb') as recording:
            samples=array('h',recording.readframes(recording.getnframes()))
        if not samples or max(abs(value) for value in samples)<100:
            raise RuntimeError('The dedicated audio sink produced silence')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=False,chromium_sandbox=True,env={**os.environ,'PULSE_SINK':sink})
            try:
                page=browser.new_page()
                page.goto('data:text/plain,SprintSide runtime check')
                if page.locator('body').inner_text()!='SprintSide runtime check':
                    raise RuntimeError('Browser probe failed')
            finally:
                browser.close()
    print('Sandboxed browser and isolated audio probe passed. Google Meet attendance remains unverified.')


if __name__=='__main__':
    main()
