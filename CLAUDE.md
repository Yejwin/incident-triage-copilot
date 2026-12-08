# Incident-Triage Copilot

Multi-agent RAG that turns failing-system logs into ranked, evidence-cited root-cause hypotheses.
Full brief: PROJECT_BRIEF.md. Data licences: docs/DATA_SOURCES.md.

# Project rules
- Never invent metrics. Every number comes from a script and lands in docs/results.md with its command.
- Verify dataset licences before use; record them in docs/DATA_SOURCES.md.
- Split by incident/session before tuning; touch the test set once at the end; audit duplicates across the split.
- Cache all LLM calls on disk; no test calls a live LLM.
- Free-first: local embeddings, local or free-tier LLM. No secrets in git.
- Never label a replayed demo as live.
- State sample sizes and 95% bootstrap CIs. Report limitations plainly.
- Ask me before irreversible or costly decisions.

# Environment
- Python venv: `.venv` (Python 3.13). Run things as `.venv/Scripts/python.exe ...`.
- Settings: config/config.yaml. Secrets: .env (never committed); see .env.example.
- Local LLM: Ollama at http://127.0.0.1:11434, model qwen3:4b. Hosted: Gemini API free tier.
- Raw data in data/raw/ and processed data in data/processed/ are gitignored; fetch with scripts/download_data.py.
