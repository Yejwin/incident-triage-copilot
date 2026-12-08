# Incident-Triage Copilot

Multi-agent RAG that turns the logs of a failed Hadoop job into ranked, evidence-cited root-cause hypotheses, with a
two-layer verifier (deterministic citation checks + LLM entailment) that rejects unsupported claims.

> Work in progress: the full README (architecture, results summary, limitations, demo GIF) comes in the next phase.

- Results, each number with the command that produced it: [docs/results.md](docs/results.md)
- Data and model licences: [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)
- Running, Docker and deployment: [docs/DEPLOY.md](docs/DEPLOY.md)

The public demo replays stored runs from the held-out test set and labels every result as **REPLAYED**.

## Data notice

Log lines in `demo_cache/` and `labels/` come from the Loghub Hadoop dataset (https://github.com/logpai/loghub),
free for research or academic work. Please cite: Jieming Zhu, Shilin He, Pinjia He, Jinyang Liu, Michael R. Lyu.
Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics. In ISSRE, 2023. Licence text:
[demo_cache/LOGHUB_LICENSE.txt](demo_cache/LOGHUB_LICENSE.txt). Documentation passages are from Apache Hadoop
(Apache License 2.0).
