"""Start the container's private audio server, then run the meeting worker."""
import os
from pathlib import Path
import subprocess
import sys

subprocess.run(['pulseaudio','--start','--exit-idle-time=-1'],check=True,timeout=15)
worker = str(Path(__file__).with_name('meeting_agent_worker.py'))
os.execv(sys.executable,[sys.executable,worker,*sys.argv[1:]])
