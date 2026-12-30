"""Start the container's private audio server, then run the meeting worker."""
import os
from pathlib import Path
import subprocess
import sys
from dotenv import load_dotenv

environment_file = os.getenv('MEETING_AGENT_ENV_FILE')
if environment_file:
    if not Path(environment_file).is_file():
        raise SystemExit('The configured private agent environment file is missing')
    load_dotenv(environment_file, override=True)

subprocess.run(['pulseaudio','--start','--exit-idle-time=-1'],check=True,timeout=15)
worker = str(Path(__file__).with_name('meeting_agent_worker.py'))
os.execv(sys.executable,[sys.executable,worker,*sys.argv[1:]])
