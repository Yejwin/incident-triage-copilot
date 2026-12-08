# Replay-only demo image: Streamlit UI (default) or the FastAPI backend. No data, model or API key inside.
#   docker build -t triage-demo .
#   docker run -p 7860:7860 triage-demo                                   # UI  -> http://localhost:7860
#   docker run -p 8000:8000 triage-demo uvicorn src.api.app:app --host 0.0.0.0 --port 8000   # API
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# Non-root user (uid 1000, as Hugging Face Spaces expects)
RUN useradd -m -u 1000 app
WORKDIR /home/app/triage

COPY app/requirements.txt app/requirements.txt
RUN pip install -r app/requirements.txt fastapi==0.165.2 uvicorn==0.56.0 pydantic==2.14.4

COPY --chown=app:app config/ config/
COPY --chown=app:app src/ src/
COPY --chown=app:app app/ app/
COPY --chown=app:app demo_cache/ demo_cache/
COPY --chown=app:app docs/results.md docs/results.md
USER app

EXPOSE 7860
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:7860/_stcore/health')" || exit 1
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.port=7860", "--server.address=0.0.0.0", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
