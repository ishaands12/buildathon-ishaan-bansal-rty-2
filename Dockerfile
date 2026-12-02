FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" openai python-dotenv \
    && useradd --create-home drizzy && mkdir -p /data/notes /data/forged
COPY games games
COPY harness harness
COPY skills skills
COPY prompts prompts
COPY dashboard dashboard
COPY evals evals
COPY state/forged /data/forged
RUN chown -R drizzy:drizzy /data /app/skills
USER drizzy
ENV DRIZZY_DATA_DIR=/data DRIZZY_NOTES_DIR=/data/notes PORT=8000 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn dashboard.server:app --host 0.0.0.0 --port \"$PORT\""]
