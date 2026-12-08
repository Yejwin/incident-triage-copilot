# PROJECT BRIEF: Incident-Triage Copilot (multi-agent RAG for software failures)

Owner: Yejwin (final-year B.Tech CSE AI/ML, VIT-AP). Purpose: a resume project for AI Engineer / software internships.
Read this whole file before writing any code. Follow "Hard rules" at all times.

---

## 1. What this project is (plain words)

Input: the logs from a failing software system.
Output: a ranked list of likely root causes. Each cause cites the exact log lines that support it, and
links to the fix from past incident write-ups / runbooks. A human engineer still decides what to do.
This is a diagnosis assistant. It does NOT fix anything automatically.

One-line pitch for interviews:
"It reads the logs from a failing system, compares them with past incidents and runbooks, and suggests the
likely cause with evidence, so engineers find the problem faster."

It must NOT be a "chat with your documents" app. The differentiator is measured evidence: every claim is
verified against the log lines it cites, and the verifier itself is tested with seeded faults.

## 2. Hard rules (non-negotiable)

1. **Never invent a number.** Every metric on the README, results page, or resume bullet must be computed by a
   script in this repo, from real data, and written to `docs/results.md` with the command that produced it.
   If something cannot be computed, say so and why.
2. **Verify before you use.** Before using any dataset or document source, check its licence and terms and
   record them in `docs/DATA_SOURCES.md` (name, URL, licence, what we use, size). If the licence forbids our
   use, stop and tell me. Do not assume a licence from memory.
3. **No test-set leakage.** Dev set and held-out test set are split BEFORE any tuning. Split by incident/session
   (never by individual line). Check for near-duplicates across the split (exact + normalised-template match)
   and report the result. Tune only on dev. Touch the test set once, at the end.
4. **Honest evaluation language.** Do not claim "accuracy" for root cause unless measured against a hand-labelled
   golden set. State sample sizes and 95% bootstrap confidence intervals (1000 resamples, fixed seed).
5. **Cache and reproducibility.** Every LLM call is cached on disk (key = hash of model + prompt + params), so
   results are reproducible and the demo can replay without calling an API. Fixed random seeds.
6. **Free-first.** Default to free tools: local embeddings, local or free-tier LLM. No paid API unless I say so.
   Put all provider settings in config; never hard-code or commit API keys (use `.env`, add to `.gitignore`).
7. **Git safety.** Work in my own repo/branch only. Never force-push. Never commit secrets, datasets over 50 MB,
   or model weights. Tell me before any destructive command.
8. **No overclaiming.** README and results must show limitations plainly. Do not use the words "state-of-the-art",
   "production-ready", "100%" or "real-time" unless measured and justified.
9. **Ask before big decisions.** If a choice could go two ways and is costly to undo (dataset choice, LLM provider,
   architecture), stop and ask me with 2 or 3 options and a recommendation.

## 3. Phase 0: reconnaissance (do this first, build nothing yet)

Report back to me with findings before Phase 1:

1. **Log datasets.** Evaluate public labelled log datasets, starting with the Loghub collection
   (HDFS, BGL, others). For each candidate: licence, size, what labels exist (is it only normal/anomalous per
   block or time window, or are there root-cause labels?), download method, and whether it is usable on a laptop.
   Recommend ONE primary dataset and ONE optional secondary. Do not download anything over ~1 GB without asking.
2. **Knowledge corpus.** The system needs a corpus of past incidents / runbooks to retrieve from. Find legally
   usable sources: official documentation for the system behind the primary dataset (for example the project's
   own docs), and public incident post-mortems. Record licence per source. Aim for at least 2,000 passages after
   chunking; if the legal corpus is smaller, tell me the real number.
3. **LLM options.** List the free or local options available right now (a local model through Ollama, free-tier
   hosted APIs). Verify the CURRENT limits and terms from official pages and record the date checked. Tell me what
   runs on my machine (ask me for my hardware if unknown) and what the cost is: should be zero.
4. **Label reality check.** Explain honestly what can be evaluated automatically from the dataset labels
   (e.g. "did we flag the right failing session") versus what needs a hand-labelled golden set
   (e.g. "is the proposed root cause correct"). Propose a golden set of 30 to 40 incidents that I can label
   with your help, and how to label them fast.

Stop after Phase 0 and wait for my decisions.

## 4. Architecture (after Phase 0 approval)

Orchestration: LangGraph state graph (or plain Python state machine if LangGraph proves awkward; tell me why).

Agents (each a node with typed input/output via Pydantic):

1. **Log Parser Agent** (mostly deterministic, no LLM): parse raw lines, mine templates with Drain3 (verify the
   library and version), group lines into clusters, assign every line a stable `line_id`, compute simple anomaly
   signals (rare templates, error/warn bursts). Output: clusters + representative lines with line_ids.
2. **Retriever Agent**: hybrid retrieval over the knowledge corpus: BM25 + dense embeddings (local
   sentence-transformers model) fused with reciprocal rank fusion, optional cross-encoder rerank. Vector store:
   FAISS or Chroma. Query built from the top anomalous clusters. Output: passages with source + passage_id.
3. **Hypothesis Agent** (LLM): propose up to N ranked root-cause hypotheses. Each hypothesis MUST contain:
   claim, supporting `line_ids`, supporting `passage_ids`, suggested fix (from retrieved passage only).
   Structured output (JSON schema). If evidence is weak it must output "insufficient evidence", not guess.
4. **Verifier Agent**: two layers.
   - Layer 1, deterministic: every cited `line_id` exists; quoted text matches the actual line; cited passage_id
     exists; the claimed error template really appears in the cited lines; suggested fix text is traceable to a
     retrieved passage.
   - Layer 2, LLM entailment: does the cited evidence actually support the claim? Output supported / unsupported /
     partial, with reason.
   Hypotheses failing verification are rejected and the rejection is shown to the user.
5. **Reporter**: ranked, verified hypotheses with evidence and fix, plus the rejected ones and why.

Also build a **single-agent baseline** (one LLM prompt with the same inputs, no verifier) so I can report
whether the multi-agent design actually helps. If it does not help, say so in the results.

Backend: FastAPI (`/triage`, `/health`, `/samples`, `/results`). Packaging: Docker. Tests: pytest. CI: GitHub Actions.

## 5. Evaluation (this is what makes the project worth having)

All numbers go to `docs/results.md`, produced by `scripts/run_eval.py`.

A. **Detection** (automatic, from dataset labels): on the held-out test sessions, does the system flag the
   failing sessions? Report precision, recall, F1 with CIs, against simple baselines (e.g. "flag any ERROR line",
   rare-template frequency).
B. **Retrieval**: on the golden set, hit-rate@k and MRR for finding the right passage; compare BM25 only vs
   dense only vs hybrid vs hybrid+rerank (ablation table).
C. **Root-cause quality** (golden set of 30 to 40 hand-labelled incidents): is the correct cause in the top 1 /
   top 3? Report with CIs and state the small sample size plainly.
D. **Verifier seeded-fault test** (the signature experiment): create thousands of deliberately broken hypotheses
   by programmatic mutation, for example: fabricated line_id; real line_id but wrong claim; claim not supported by
   cited lines; swapped passage; fix text not in the passage. Also include correct hypotheses. Report: catch rate
   per fault type, overall catch rate, and FALSE ALARM rate on correct hypotheses. Report counts, not just %.
E. **Multi-agent vs single-agent baseline** on C and D.
F. **Cost and latency**: average seconds per incident and tokens per incident, for the configuration I will demo.
G. **Failure analysis**: a short written section with real examples where the system is wrong and why.

## 6. Demo requirements (I will show this to interviewers, so build it in from day one)

- A web page (Streamlit or a small FastAPI + HTML page) with a **"Load sample incident" dropdown** holding
  3 to 4 curated incidents from the held-out set, labelled by type.
- Clicking run shows each agent's step finishing in turn: log clusters, retrieved passages, ranked hypotheses,
  and the verifier verdict per hypothesis, with supporting log lines highlighted. Rejected hypotheses are visible.
- An **Evaluation tab** that renders the real numbers from `docs/results.md` / the results JSON.
- A **"paste your own logs"** box ONLY if it is robust on messy input; otherwise leave it out.
- **Replay mode**: sample runs are precomputed and cached so the demo works offline and without API limits.
  The UI must say clearly whether a run is "live" or "replayed". Never label a replay as live.
- Deployable to a free host (Hugging Face Spaces or Streamlit Community Cloud; verify the current free-tier limits
  before choosing). Provide a Dockerfile and the exact deploy steps.
- A 2-minute screen recording script and a README GIF are part of the deliverable (I will record; you write the script).

## 7. Repo layout (suggested)

```
incident-triage-copilot/
  README.md  CLAUDE.md  .env.example  .gitignore  Dockerfile  requirements.txt
  config/            # provider, model, retrieval settings
  data/              # raw + processed (gitignored if large), with a download script
  src/
    parsing/  retrieval/  agents/  verifier/  llm/ (provider abstraction + cache)  api/  ui/
  scripts/           # prepare_data.py, build_index.py, split_audit.py, run_eval.py, seed_faults.py
  tests/
  docs/              # DATA_SOURCES.md, results.md, ARCHITECTURE.md, LIMITATIONS.md
  .github/workflows/ci.yml
```

## 8. Phased plan (about 10 working days; stop and report at the end of each phase)

| Phase | Work | Done when |
|---|---|---|
| 0 | Reconnaissance (section 3) | I approve dataset, corpus, LLM choice |
| 1 | Data prep, split by session, split audit, Drain3 parsing, `line_id`s | Parser tests pass; split audit reported |
| 2 | Knowledge corpus, chunking, hybrid retrieval, ablation | Retrieval table in results.md |
| 3 | LLM provider layer + cache, Hypothesis agent with structured output | Runs on 5 sample incidents |
| 4 | Verifier (both layers) + seeded-fault generator + test | Catch rate and false alarms reported |
| 5 | LangGraph wiring, single-agent baseline, full evaluation run on test set | `docs/results.md` complete |
| 6 | FastAPI, UI with replay mode, Docker, CI, deploy | Public demo link works |
| 7 | README, LIMITATIONS, failure analysis, script for demo video | I can demo it cold in 2 minutes |

## 9. Tests (pytest, run in CI)

- Parser: deterministic line_ids, template grouping on fixtures.
- Verifier layer 1: each fault type is caught on fixtures; a correct hypothesis passes.
- Retrieval: fixed small corpus returns the expected passage.
- API: health, triage on a cached sample, schema validation.
- No test may call a live LLM; use the cache or a stub.

## 10. Deliverables

1. Working repo with CI green.
2. `docs/results.md` (every number with its command), `docs/DATA_SOURCES.md`, `docs/LIMITATIONS.md`.
3. Public demo link + Dockerfile.
4. README with architecture diagram, demo GIF placeholder, honest limitations.
5. Resume bullets (section 12) filled ONLY with numbers from results.md.

## 11. CLAUDE.md block (copy into the repo's CLAUDE.md)

```
# Project rules
- Never invent metrics. Every number comes from a script and lands in docs/results.md with its command.
- Verify dataset licences before use; record them in docs/DATA_SOURCES.md.
- Split by incident/session before tuning; touch the test set once at the end; audit duplicates across the split.
- Cache all LLM calls on disk; no test calls a live LLM.
- Free-first: local embeddings, local or free-tier LLM. No secrets in git.
- Never label a replayed demo as live.
- State sample sizes and 95% bootstrap CIs. Report limitations plainly.
- Ask me before irreversible or costly decisions.
```

## 12. Resume bullet templates (fill ONLY from results.md; delete anything not measured)

- Built a multi-agent RAG system (LangGraph, FAISS, FastAPI, Docker) that turns raw logs from [dataset] into ranked,
  evidence-cited root-cause hypotheses, evaluated on [N] held-out sessions after a split audit.
- Designed a two-layer verifier (deterministic citation checks + LLM entailment) and tested it with [N] seeded
  faults: caught [X%] with [Y] false alarms on [M] correct hypotheses.
- Compared BM25, dense and hybrid retrieval ([hit-rate@k]); multi-agent vs single-agent baseline: [result, even if negative].
- Deployed a replayable demo ([link]); [N]-test pytest suite with GitHub Actions CI.

## 13. First message to send me

After reading this, reply with: (a) anything ambiguous in the brief, (b) your Phase 0 plan, (c) what you need
from me (hardware, preferred LLM route, time budget). Then start Phase 0 only.
