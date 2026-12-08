# Running and deploying the demo

The public demo is **replay-only**: it serves the stored final-test runs in `demo_cache/` and says "REPLAYED RUN"
on every result. It needs no dataset, model, GPU or API key. Live runs are a local feature (below).

## Run locally

```bash
# UI (replay; add live runs with TRIAGE_ALLOW_LIVE=1, see below)
.venv/Scripts/python.exe -m streamlit run app/streamlit_app.py
# API: GET /health /samples /results, POST /triage {"session_id", "provider": "local"|"hosted", "mode": "replay"|"live"}
.venv/Scripts/python.exe -m uvicorn src.api.app:app --port 8000      # docs at http://localhost:8000/docs
```

Live mode (`TRIAGE_ALLOW_LIVE=1`) also needs the processed data and index (`scripts/download_data.py`,
`scripts/prepare_data.py`, `scripts/build_corpus.py`, `scripts/build_index.py`) and either Ollama with `qwen3:4b`
running, or `GEMINI_API_KEY` in `.env`. A live result says how many of its LLM calls came from the on-disk cache.
Never set `TRIAGE_ALLOW_LIVE` on a public deployment: visitors would spend your API quota.

To rebuild the replays after a new final evaluation: `.venv/Scripts/python.exe scripts/build_replays.py`
(offline: fails on any cache miss, and checks each replay against the scored run).

## Docker

```bash
docker build -t triage-demo .
docker run -p 7860:7860 triage-demo                     # UI at http://localhost:7860
docker run -p 8000:8000 triage-demo uvicorn src.api.app:app --host 0.0.0.0 --port 8000   # API
```

CI builds this image and smoke-tests both entry points on every push (`.github/workflows/ci.yml`).

## Free hosting (checked 2026-12-08)

| Host | Free tier, as documented | Notes |
|---|---|---|
| Streamlit Community Cloud (**recommended**) | about 2.7 GB memory, up to 2 CPU cores; apps sleep after 12 h without traffic and wake on visit ([docs](https://docs.streamlit.io/knowledge-base/deploy/resource-limits), [sleep](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)) | Deploys from a public GitHub repo; installs `app/requirements.txt` (next to the entrypoint), which is small. |
| Hugging Face Spaces, Docker SDK | docs list free "CPU basic" (2 vCPU, 16 GB) that sleeps after 48 h ([docs](https://huggingface.co/docs/hub/en/spaces-overview)) | Several mid-2026 forum reports say new free accounts hit a "CPU-basic quota limit" error. Not confirmed by an official notice; check your account before relying on it. Use the Dockerfile (port 7860). |

### Streamlit Community Cloud steps

1. Push this repo to GitHub (public).
2. Sign in at https://share.streamlit.io with GitHub, then **Create app** > **Deploy a public app from GitHub**.
3. Repository: your repo; branch: `main`; main file path: `app/streamlit_app.py`.
4. **Advanced settings**: Python 3.13. Add no secrets (the demo needs none).
5. **Deploy**. Then open the URL, pick a sample, click **Run triage**, and check that the banner says REPLAYED RUN.

### Hugging Face Spaces steps (alternative)

1. Create a Space with SDK **Docker** (blank template), hardware CPU basic.
2. The Space reads its settings from YAML at the top of `README.md`: `sdk: docker` and `app_port: 7860`.
   Push this repo to the Space's git remote (it builds the `Dockerfile`; the app listens on 7860).
3. Add no secrets.
