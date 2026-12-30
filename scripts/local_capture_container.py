"""Run a standalone local capture with optional transcription."""
from pathlib import Path
import os
import subprocess
import sys

subprocess.run(['pulseaudio','--start','--exit-idle-time=-1'],check=True,timeout=15)
agent = str(Path(__file__).resolve().parents[1]/'experiments/meet_agent/agent.py')
os.execvp('xvfb-run',['xvfb-run','-a',sys.executable,agent,*sys.argv[1:]])
