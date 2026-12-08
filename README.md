# Incident-Triage Copilot

A multi-agent RAG system that reads the logs of a failed Hadoop job and returns ranked root-cause hypotheses.
Every hypothesis must cite the log lines it rests on (and a documentation passage for any suggested fix), and a
two-layer verifier rejects hypotheses whose citations do not check out or whose claim the evidence does not support.

**Demo (replays of held-out test runs, labelled as such):**
https://incident-triage-copilot-ent4wqbqqupmzc4rgwgniy.streamlit.app/
(the free host sleeps after 12 h without visitors; the first load can take a minute)

<!-- Demo GIF goes here once recorded: ![demo](docs/demo.gif) (see docs/DEMO_SCRIPT.md) -->

## How it works

```mermaid
flowchart LR
    L[Raw job logs] --> P["1. Log Parser<br/>Drain3 templates, rarity vs normal jobs<br/>(no LLM)"]
    P -->|top clusters + line_ids| R["2. Retriever<br/>BM25 + dense (bge-small), RRF,<br/>cross-encoder rerank, FAISS"]
    K[(12,008 Apache Hadoop<br/>doc passages)] --> R
    R -->|passages + passage_ids| H["3. Hypothesis agent (LLM)<br/>up to 3 ranked hypotheses,<br/>JSON schema, may abstain"]
    H --> V["4. Verifier<br/>layer 1: deterministic citation checks<br/>layer 2: LLM entailment"]
    V --> O["5. Report<br/>accepted (ranked) + rejected with reasons"]
```

- **Log Parser** (deterministic): mines templates with Drain3, gives every line a stable `line_id`, and ranks
  templates by how unusual they are compared with normal dev jobs.
- **Retriever**: hybrid search over the Apache Hadoop docs, release notes and default-config files
  (Apache-2.0), queried with the top clusters.
- **Hypothesis agent**: an LLM (Gemini 3.5 Flash-Lite free tier by default, or qwen3:4b locally via Ollama)
  proposes up to 3 hypotheses in a fixed JSON schema: cause category, claim, cited `line_id`s with verbatim quotes,
  cited passages, a fix copied from a passage, and confidence. It may say "insufficient evidence".
- **Verifier**, layer 1: cited lines exist and were shown to the model, quotes match verbatim, error names in the
  claim occur in the cited lines, passages exist and were retrieved, the fix is traceable to its passage.
  Layer 2: an LLM judges whether the cited evidence supports the claim (supported / partial / unsupported).
  A fix that fails layer 1 is removed with a warning; the diagnosis is still checked.
- **Single-agent baseline**: the same prompt and inputs, one call, no verifier, to measure what the verifier adds.

Orchestration: LangGraph. Backend: FastAPI (`/health`, `/samples`, `/triage`, `/results`). UI: Streamlit.
Every LLM call is cached on disk, so all results replay exactly; tests never call a live LLM.

## Results (held-out test set, evaluated once)

Every number below is copied from [docs/results.md](docs/results.md), where each section gives the command that
produced it. Brackets are 95% bootstrap CIs (1000 resamples, seed 42). **The samples are small: 28 failed test jobs.**

**Root cause.** The reference is the Loghub label of each job (the injected fault: machine down, network
disconnection or disk full), not a hand-written diagnosis, and the model chooses from these known categories.

| Test, 28 failed jobs | Top-1 matches label | Top-3 contains label | Abstained | Top-1 wrong cause |
|---|---|---|---|---|
| Gemini, multi-agent (verifier) | 53.6% [35.7, 71.4] | 53.6% [35.7, 71.4] | 25.0% [10.7, 39.3] | 21.4% [7.1, 35.7] |
| Gemini, single-agent | 53.6% [35.7, 71.4] | 53.6% [35.7, 71.4] | 25.0% [10.7, 39.3] | 21.4% [7.1, 35.7] |
| qwen3:4b, multi-agent (verifier) | 39.3% [21.4, 60.7] | 64.3% [46.4, 82.1] | 7.1% [0.0, 17.9] | 53.6% [35.7, 71.4] |
| qwen3:4b, single-agent | 39.3% [21.4, 60.7] | 82.1% [67.9, 96.4] | 0.0% [0.0, 0.0] | 60.7% [39.3, 78.6] |

- **The multi-agent design did not improve the top-1 match.** The verifier rejected 0 of Gemini's 23
  hypotheses. With qwen3:4b it rejected 26 of 84: this turned 2 wrong top-1 answers into abstentions (wrong cause
  60.7% to 53.6%) but also removed correct lower-ranked guesses (top-3 82.1% to 64.3%). None of these differences
  is shown at this sample size.
- **Gemini vs qwen3:4b (paired, same jobs):** Gemini named a wrong cause 32.1 points less often
  [-50.0, -14.2], mostly by abstaining more; its +14.3 point top-1 lead has a CI of [+0.0, +32.1], so it is not
  shown on this sample.
- **Cost per job** (mean LLM time of the original calls; price 0, free tier / local): Gemini 14.3 s multi-agent
  vs 6.9 s single; qwen3:4b on a 6 GB laptop GPU 86.2 s vs 46.3 s.

**Verifier, seeded-fault test** (judge qwen3:4b; 624 broken and 81 correct hypotheses built from 16 test jobs):
caught 593/624 faults, 95.0% [92.7, 97.7]. All 462 citation faults (fabricated or unseen line, misquote, missing
error name, swapped passage, untraceable fix) were caught by layer 1. Of the faults only layer 2 can catch,
131/162, 80.9% [71.5, 91.4]: a wrong claim 80/81, but evidence that does not support the claim only 51/81,
63.0% [45.1, 83.3]. False alarms: 4/81 correct hypotheses rejected, 4.9% [1.1, 10.7].

**Retrieval** (hit = a relevant passage in the top k; relevance graded by an LLM, not a human):
hybrid + rerank Hit@3 39.3% [21.4, 57.1], MRR@10 0.283 [0.153, 0.408], vs BM25 alone Hit@3 17.9% [3.6, 32.1].
Only 7.1% of jobs got a passage graded "directly explains it" in the top 3, which suggests the docs rarely explain these failures directly.

**Detection** (flagging failing sessions): on HDFS (460,048 test blocks) the rarity detector reached
F1 85.0% [84.5, 85.4], against 10.8% for "flag any WARN/ERROR line"; on test blocks whose template sequence never
occurs in dev, F1 91.8% [91.2, 92.4]. On Hadoop the result is uninformative: every detector flagged all 35 test
jobs (precision = the 80% share of failed jobs), with a threshold chosen on only 4 normal dev jobs.

## Limitations

The short version (full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md); worked failure examples:
[docs/FAILURE_ANALYSIS.md](docs/FAILURE_ANALYSIS.md)):

- 28 failed test jobs; most CIs are wide, and the multi-agent and single-agent systems are not distinguishable.
- The reference cause is a dataset label from 3 known categories given to the model, not a hand-labelled
  diagnosis, so this is not an open-ended root-cause accuracy.
- The verifier checks whether evidence supports a claim, not whether the claim is true: in the most common error
  (machine down read as a network fault) the wrong claim is well supported by connection-retry lines.
- Dev and test jobs come from the same 7 cluster runs, so they are related even though no job is in both.
- Relevance labels came from LLMs; a corpus addition was made after seeing dev retrieval results.

## Run it

```bash
python -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m streamlit run app/streamlit_app.py          # UI (replays work with no data)
.venv/Scripts/python.exe -m uvicorn src.api.app:app --port 8000         # API
.venv/Scripts/python.exe -m pytest -m "not slow"                        # tests (no LLM, no downloads)
```

Reproducing the evaluation needs the data (`scripts/download_data.py`, `prepare_data.py`, `fetch_corpus.py`,
`build_corpus.py`, `build_index.py`) and then `scripts/run_eval.py --split dev`; the test split runs only with
`--final`. Docker, live mode and deployment: [docs/DEPLOY.md](docs/DEPLOY.md).

## Data and licences

Details and dates checked: [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

- Logs: Loghub Hadoop and HDFS_v1 (https://github.com/logpai/loghub), free for research or academic work. Log
  lines in `demo_cache/` and `labels/` come from Loghub. Please cite: Jieming Zhu, Shilin He, Pinjia He, Jinyang
  Liu, Michael R. Lyu. Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics. In ISSRE,
  2023. Licence text: [demo_cache/LOGHUB_LICENSE.txt](demo_cache/LOGHUB_LICENSE.txt).
- Knowledge corpus: Apache Hadoop documentation (Apache License 2.0).
- Models: BAAI/bge-small-en-v1.5 (MIT), cross-encoder/ms-marco-MiniLM-L6-v2 (Apache-2.0), qwen3:4b (Apache-2.0),
  Gemini API free tier.
