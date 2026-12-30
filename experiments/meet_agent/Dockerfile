FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright AI_ENABLED=false
WORKDIR /app
COPY requirements.txt /app/requirements.txt
COPY experiments/meet_agent/requirements.txt /app/agent-requirements.txt
COPY experiments/meet_agent/requirements-transcription.txt /app/transcription-requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg pulseaudio pulseaudio-utils xvfb xauth \
    && pip install --no-cache-dir -r requirements.txt -r agent-requirements.txt -r transcription-requirements.txt \
    && python -m playwright install --with-deps chromium \
    && useradd --create-home --uid 1000 sprintside \
    && mkdir -p /captures && chown sprintside:sprintside /captures \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=sprintside:sprintside . /app
USER sprintside
ENTRYPOINT ["python", "scripts/meeting_agent_container.py"]
