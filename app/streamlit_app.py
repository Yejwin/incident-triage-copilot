"""Streamlit demo UI.

Run: .venv/Scripts/python.exe -m streamlit run app/streamlit_app.py
Uses src/service.py directly (one process, so it deploys as a single container). Every run is labelled
REPLAYED or LIVE at the top; a stored run is never shown as live.
"""
from __future__ import annotations

import html
import sys
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import service  # noqa: E402

# Gemini first = default: on test it named a wrong cause far less often than qwen3:4b (docs/results.md,
# compare_providers_test_final); qwen3:4b stays available as the fully local option.
MODELS = {"hosted": "gemini-3.5-flash-lite (Gemini API free tier)", "local": "qwen3:4b (local, Ollama)"}
CAT = {"machine_down": "Machine down", "network_disconnection": "Network disconnection", "disk_full": "Disk full",
       "other": "Other"}
FINAL_KEYS = ["rootcause_test_hosted_v2_final", "rootcause_test_local_v2_final", "compare_providers_test_final",
              "verifier_test_final",
              "failure_rootcause_test_final_local_local_v2", "failure_rootcause_test_final_hosted_hosted_v2",
              "retrieval_test_final", "detection_hdfs_v1_test_final", "detection_hadoop_test_final"]

st.set_page_config(page_title="Incident-Triage Copilot", layout="wide")
st.markdown("""<style>
.logline{font-family:monospace;font-size:0.78rem;white-space:pre-wrap;word-break:break-all;padding:2px 6px;
 margin:1px 0;border-left:4px solid transparent}
.cite-ok{border-left-color:#2e7d32;background:rgba(46,125,50,0.08)}
.cite-bad{border-left-color:#c62828;background:rgba(198,40,40,0.08)}
.logline mark{background:#fff3a0;color:inherit;padding:0}
.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:0.75rem;font-weight:600;margin-right:4px}
.b-ok{background:#2e7d32;color:#fff}.b-bad{background:#c62828;color:#fff}.b-warn{background:#ef6c00;color:#fff}
.b-n{background:#555;color:#fff}
</style>""", unsafe_allow_html=True)


# ---- helpers -----------------------------------------------------------------------------------------------------
def badge(text: str, kind: str) -> str:
    return f'<span class="badge b-{kind}">{html.escape(text)}</span>'


def mark_quote(text: str, quotes: list[str]) -> str:
    """Escape a log line and highlight the cited quote spans (case-sensitive, verbatim)."""
    spans = []
    for q in quotes:
        i = text.find(q.strip()) if q.strip() else -1
        if i >= 0:
            spans.append((i, i + len(q.strip())))
    spans.sort()
    out, pos = [], 0
    for a, b in spans:
        if a < pos:
            continue
        out += [html.escape(text[pos:a]), "<mark>", html.escape(text[a:b]), "</mark>"]
        pos = b
    out.append(html.escape(text[pos:]))
    return "".join(out)


def citations(run: dict) -> tuple[dict, dict]:
    """line_id -> quotes, for accepted and for rejected hypotheses."""
    ok, bad = {}, {}
    for bucket, target in (("accepted", ok), ("rejected", bad)):
        for item in run["report"][bucket]:
            for e in item["hypothesis"]["evidence"]:
                target.setdefault(e["line_id"], []).append(e["quote"])
    return ok, bad


def step(run: dict, node: str) -> dict:
    return next((s for s in run["steps"] if s["node"] == node), {})


def step_caption(run: dict, node: str) -> str:
    s = step(run, node)
    if not s.get("llm_calls"):
        return ""
    when = "original call" if run["mode"] == "replayed" else "this run"
    return (f"{s['llm_calls']} LLM call(s), {s['input_tokens']} input / {s['output_tokens']} output tokens, "
            f"{s['llm_latency_s']:.1f} s model time ({when}).")


# ---- sections of a run -------------------------------------------------------------------------------------------
def show_clusters(run: dict) -> None:
    ok, bad = citations(run)
    inc = run["incident"]
    st.caption(f"{inc['n_lines']:,} log lines in this job, grouped into templates (Drain). Shown: the "
               f"{len(inc['clusters'])} most unusual templates versus normal dev jobs, up to 3 lines each. "
               "Green = cited by an accepted hypothesis, red = cited only by a rejected one; the quoted span is "
               "highlighted.")
    for c in inc["clusters"]:
        st.markdown(f"**#{c['rank']}** `{c['template_id']}` x{c['count']} (score {c['score']:.2f}): "
                    f"{html.escape(c['template'][:200])}", unsafe_allow_html=True)
        rows = []
        for ln in c["lines"]:
            lid = ln["line_id"]
            cls = "cite-ok" if lid in ok else "cite-bad" if lid in bad else ""
            body = mark_quote(ln["text"], ok.get(lid, []) + bad.get(lid, []))
            rows.append(f'<div class="logline {cls}" title="{html.escape(lid)}">{body}</div>')
        st.markdown("".join(rows), unsafe_allow_html=True)


def show_passages(run: dict) -> None:
    cited = {p for b in ("accepted", "rejected") for it in run["report"][b]
             for p in it["hypothesis"]["passage_ids"] + [it["hypothesis"]["fix_passage_id"]] if p}
    st.caption("Top 5 passages from the Apache Hadoop docs (hybrid BM25 + dense retrieval, cross-encoder rerank).")
    for p in run["incident"]["passages"]:
        tag = " (cited)" if p["passage_id"] in cited else ""
        with st.expander(f"{p['title']}{tag}"):
            st.caption(f"`{p['passage_id']}`, section: {p['section']}")
            st.text(p["text"])


def show_hypothesis(item: dict, accepted: bool, rank: int | None) -> None:
    h, v = item["hypothesis"], item["verifier"]
    head = badge("ACCEPTED", "ok") if accepted else badge("REJECTED", "bad")
    if v and v.get("fix_removed"):
        head += badge("fix removed", "warn")
    if v and v.get("layer2") and v["layer2"]["verdict"] == "partial":
        head += badge("partially supported", "warn")
    head += badge(CAT[h["cause_category"]], "n") + badge(f"confidence: {h['confidence']}", "n")
    title = f"Final rank {rank}" if rank else f"Agent rank {h['rank']}"
    st.markdown(f"**{title}** {head}", unsafe_allow_html=True)
    st.markdown(h["claim"])
    for e in h["evidence"]:
        st.markdown(f'<div class="logline {"cite-ok" if accepted else "cite-bad"}">'
                    f'<mark>{html.escape(e["quote"])}</mark></div>', unsafe_allow_html=True)
    if h["fix"]:
        st.markdown(f"**Suggested fix** (from `{h['fix_passage_id']}`): {h['fix']}")
    if v:
        with st.expander("Verifier details"):
            st.markdown("**Layer 1 (deterministic checks):** " +
                        ("all passed" if not v["layer1_failed"] else "failed: " + ", ".join(v["layer1_failed"])))
            if v["layer2"]:
                st.markdown(f"**Layer 2 (LLM entailment):** {v['layer2']['verdict']}; fix applies: "
                            f"{v['layer2']['fix_applies']}")
                st.text(v["layer2"]["reason"][:2000])
            elif v["layer1_failed"] and not v.get("fix_removed"):
                st.markdown("**Layer 2:** not run (layer 1 failed).")
            for r in v["reasons"]:
                st.markdown(f"- reason: {r}")
            for w in v["warnings"]:
                st.markdown(f"- warning: {w}")


def show_report(run: dict) -> None:
    rep = run["report"]
    if not rep["accepted"]:
        st.warning("No hypothesis survived verification: the system abstains." if rep["rejected"]
                   else "The agent reported insufficient evidence: the system abstains.")
    for item in rep["accepted"]:
        show_hypothesis(item, True, item["final_rank"])
        st.divider()
    if rep["rejected"]:
        st.markdown("**Rejected by the verifier** (not shown to an on-call engineer, listed here for transparency)")
        for item in rep["rejected"]:
            show_hypothesis(item, False, None)
            st.divider()
    if run.get("label"):
        cats = [CAT[a["hypothesis"]["cause_category"]] for a in rep["accepted"]]
        verdict = "matches" if cats and cats[0] == run["label"] else "does NOT match"
        st.info(f"Reference (Loghub label, injected fault): **{run['label']}**. The top-ranked accepted cause "
                f"{verdict} it." + (" " if cats else " (no accepted cause)"))


def show_run(run: dict, animate: bool) -> None:
    if run["mode"] == "replayed":
        st.warning(f"**REPLAYED RUN.** Recorded during the final test-set evaluation and rebuilt from the on-disk "
                   f"LLM cache (built {run.get('built', '?')}). No model is called now. Step times shown are the "
                   "model times of the original calls.")
    else:
        st.success(f"**LIVE RUN.** The pipeline ran just now. {run.get('live_note', '')}")
    st.caption(f"Job `{run['session_id']}` ({run.get('split', '?')} split). Hypothesis agent: "
               f"`{run['agent_model']}`; verifier judge: `{run['judge_model']}`; prompt {run['prompt_version']}.")
    stages = [("parse", "1. Log Parser: unusual log clusters", show_clusters),
              ("retrieve", "2. Retriever: documentation passages", show_passages),
              ("hypothesize", "3. Hypothesis agent: ranked hypotheses", None),
              ("verify", "4. Verifier: evidence checks + entailment", None),
              ("report", "5. Report", show_report)]
    for node, label, fn in stages:
        with st.status(label, state="running" if animate else "complete", expanded=node in ("parse", "report")) as s:
            if animate:
                time.sleep(0.5)
            if node == "hypothesize":
                hs = run["hypotheses"]
                st.caption(step_caption(run, node))
                if hs["insufficient_evidence"] or not hs["hypotheses"]:
                    st.markdown("The agent reported insufficient evidence.")
                for h in hs["hypotheses"]:
                    st.markdown(f"- #{h['rank']} **{CAT[h['cause_category']]}** ({h['confidence']}): {h['claim']}")
            elif node == "verify":
                st.caption(step_caption(run, node))
                vs = [(i, True) for i in run["report"]["accepted"]] + [(i, False) for i in run["report"]["rejected"]]
                for item, ok in sorted(vs, key=lambda x: x[0]["hypothesis"]["rank"]):
                    v = item["verifier"] or {}
                    why = "; ".join(v.get("reasons", [])) or "; ".join(v.get("warnings", [])) or "supported"
                    st.markdown(f"#{item['hypothesis']['rank']} " + (badge("ACCEPTED", "ok") if ok else
                                                                     badge("REJECTED", "bad")) +
                                f" {html.escape(why[:300])}", unsafe_allow_html=True)
            else:
                fn(run)
            s.update(state="complete")
    if run.get("single_agent"):
        with st.expander("Compare: single-agent baseline (same prompt and inputs, no verifier)"):
            for item in run["single_agent"]["report"]["accepted"]:
                h = item["hypothesis"]
                st.markdown(f"- #{h['rank']} **{CAT[h['cause_category']]}** ({h['confidence']}): {h['claim']}")
            st.caption("The baseline shares the hypothesis call with the multi-agent run, so the only difference "
                       "is the verifier. On the test set the verifier did not change the top-1 match with the Loghub label (Evaluation tab).")
    for n in run.get("notices", []):
        st.caption(n)


# ---- pages -------------------------------------------------------------------------------------------------------
def triage_tab() -> None:
    samples = service.list_samples()
    if not samples:
        st.error("No replays found in demo_cache/. Run scripts/build_replays.py.")
        return
    c1, c2, c3 = st.columns([3, 2, 1])
    names = {f"{s['label']}: {s['description']}": s for s in samples}
    pick = names[c1.selectbox("Load sample incident (held-out test set)", list(names))]
    provider = c2.radio("Model", list(MODELS), format_func=MODELS.get, horizontal=False)
    live = service.live_status()
    can_live = live["allowed"] and live["data"] and live["providers"].get(provider)
    mode = c3.radio("Mode", ["replay", "live"] if can_live else ["replay"],
                    help=None if can_live else "Live runs are off in this deployment (replay only).")
    st.caption(service.samples_note())
    if st.button("Run triage", type="primary"):
        try:
            if mode == "replay":
                st.session_state.run = service.load_replay(pick["session_id"], provider)
            else:
                with st.spinner("Running the pipeline live (a local model can take a few minutes)..."):
                    st.session_state.run = service.run_live(pick["session_id"], provider)
            st.session_state.animate = True
        except (service.NotFound, service.LiveUnavailable) as e:
            st.error(str(e))
    run = st.session_state.get("run")
    if run:
        show_run(run, st.session_state.pop("animate", False))


def eval_tab() -> None:
    secs = {s["key"]: s for s in service.results_sections()}
    if not secs:
        st.error("docs/results.md not found.")
        return
    st.markdown("All numbers come from `docs/results.md`, written by the evaluation scripts (each section shows its "
                "command). The test split was evaluated once, at the end. Sample sizes are small: read the 95% "
                "confidence intervals, not just the point estimates.")
    order = [k for k in FINAL_KEYS if k in secs] + [k for k in secs if k not in FINAL_KEYS]
    key = st.selectbox("Section", order, format_func=lambda k: ("[final test] " if k in FINAL_KEYS else "[dev] ")
                       + secs[k]["title"])
    s = secs[key]
    st.subheader(s["title"])
    st.caption(f"Command: `{s['command']}`; generated {s['generated']}")
    st.markdown(s["markdown"])


def about_tab() -> None:
    st.markdown("""
**What it does.** For a failed Hadoop MapReduce job, five steps run in a LangGraph pipeline: the Log Parser groups
log lines into templates and ranks the unusual ones, the Retriever finds Hadoop documentation passages, the
Hypothesis agent proposes up to 3 ranked root causes that must cite log lines (and a passage for any fix), and a
two-layer Verifier rejects hypotheses whose citations do not check out (layer 1, deterministic) or whose claim the
cited evidence does not support (layer 2, an LLM judge).

**Limitations, stated plainly.**
- Small data: 28 failed jobs in the test set, 16 in dev; confidence intervals are wide.
- The reference cause is the Loghub label (the injected fault), from a fixed list of 3 causes given to the model.
- On the test set the verifier did not improve the top-1 match with the Loghub label over the single-agent baseline, and with the local
  model it removed some correct lower-ranked hypotheses (see Evaluation).
- Gemini (the default here) named a wrong cause far less often than qwen3:4b on test, mostly by abstaining more;
  its higher top-1 match rate is not shown to be real on 28 jobs (paired CI reaches 0).
- The most common error is reading a machine-down job as a network fault (11 of 18 machine-down test jobs with
  the local model, 4 of 18 with Gemini). A likely reason: when a node goes down, the surviving nodes log connection
  errors to it, which look like a network fault.
- Retrieval relevance labels were made by an LLM, not a human. A corpus addition (Hadoop default-config files) was
  made after seeing dev retrieval results.
- The seeded-fault test of the verifier uses programmatic faults; it does not cover every way an LLM can be wrong.
- No "paste your own logs" box: parsing arbitrary log formats is not robust enough yet.
""")
    for n in (service.LOGHUB_NOTICE, service.APACHE_NOTICE):
        st.caption(n)


st.title("Incident-Triage Copilot")
st.caption("Ranked, evidence-cited root-cause hypotheses for failed Hadoop jobs, with a verifier that rejects "
           "unsupported claims.")
t1, t2, t3 = st.tabs(["Triage", "Evaluation", "About and limitations"])
with t1:
    triage_tab()
with t2:
    eval_tab()
with t3:
    about_tab()
