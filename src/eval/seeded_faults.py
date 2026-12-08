"""Seeded-fault set for the verifier test (evaluation D).

Correct hypotheses are built by construction: for each failed job and each error-signature family whose lines were
shown to the agent, cite 1-2 of those lines with verbatim quotes and a claim that states only what the lines show
(no exception class names, no guessing at the root cause). A passage is attached only if it was retrieved for the
incident and the relevance judgments grade it >= 1 for the job's labelled cause; its first sentence is the fix.

Faults are programmatic mutations of a correct hypothesis (several random variants each, fixed seed):
  fabricated_line_id    one cited line_id points past the end of the log           (layer 1: line_exists)
  misquote              one quote is altered (a word replaced)                      (layer 1: quote_matches)
  unseen_line           one cited line is real but was never shown to the agent     (layer 1: line_shown)
  named_error_absent    the claim names an exception that is not in the lines       (layer 1: error_in_lines)
  swapped_passage       passage_ids replaced by a corpus passage not retrieved      (layer 1: passage_retrieved)
  fix_not_in_passage    the fix text is replaced by a fix from elsewhere            (layer 1: fix_traceable)
  wrong_claim           real lines, but the claim/category of another family        (layer 2)
  unsupported_evidence  claim kept, evidence swapped for unrelated shown lines      (layer 2)
The expected catching layer is listed for analysis only; the verifier is scored on whether it rejects.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass

from src.agents.schemas import Evidence, Hypothesis, Incident

FAMILIES: dict[str, tuple[str, str, str]] = {
    # family: (regex on the line, cause_category, claim stating only what such lines show)
    "no_route": (r"NoRouteToHost|No route to host", "network_disconnection",
                 "A task could not reach another node: the log reports that there is no route to the host."),
    "disk_space": (r"not enough space on the disk|No space left", "disk_full",
                   "A write failed because the local disk ran out of free space."),
    "retry_connect": (r"Retrying connect to server", "other",
                      "A process repeatedly failed to connect to another server and kept retrying the connection."),
    "forcibly_closed": (r"forcibly closed", "other",
                        "An open connection to another node was forcibly closed by the remote host."),
    "timeout": (r"SocketTimeoutException|timed out", "other",
                "A network operation to another node timed out."),
    "contact_rm": (r"CONTACTING RM|contact RM", "network_disconnection",
                   "The MapReduce ApplicationMaster lost contact with the ResourceManager."),
    "lease": (r"Failed to renew lease", "other",
              "The HDFS client repeatedly failed to renew its file lease."),
    "unknown_host": (r"UnknownHost", "network_disconnection",
                     "A host name could not be resolved to an address."),
}
ANY_SIG = re.compile("|".join(f"(?:{v[0]})" for v in FAMILIES.values()))
FAKE_ERRORS = ["DiskErrorException", "OutOfMemoryError", "AccessControlException", "ClassNotFoundException"]
FAKE_FIXES = ["Increase the NodeManager heap size to 8 GB and restart the service.",
              "Upgrade the cluster to the latest Hadoop release to remove this bug.",
              "Delete the job history directory and resubmit the job with a smaller split size."]
WORD_SWAPS = {"connect": "disconnect", "server": "client", "space": "memory", "host": "port", "route": "path",
              "failed": "succeeded", "Retrying": "Refusing", "closed": "opened", "lease": "lock", "RM": "NM"}

FAULTS = ["fabricated_line_id", "misquote", "unseen_line", "named_error_absent", "swapped_passage",
          "fix_not_in_passage", "wrong_claim", "unsupported_evidence"]
EXPECTED_LAYER = {f: (2 if f in ("wrong_claim", "unsupported_evidence") else 1) for f in FAULTS}


@dataclass
class Case:
    case_id: str
    session_id: str
    family: str
    fault: str | None       # None = correct hypothesis
    hypothesis: Hypothesis


def quote_window(line: str, pattern: str, rng: random.Random) -> str:
    m = re.search(pattern, line)
    a = max(0, m.start() - rng.randint(0, 25))
    b = min(len(line), m.end() + rng.randint(0, 25))
    q = line[a:b].strip()
    return q if len(q) >= 10 else line[:60].strip()


def first_sentence(text: str) -> str:
    for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)):
        if len(s) >= 30:
            return s[:200]
    return ""


def base_cases(inc: Incident, label: str, judged: dict[tuple[str, str], int], rng: random.Random,
               variants: int = 3) -> list[Case]:
    shown = [ln for c in inc.clusters for ln in c.lines]
    rel = [p for p in inc.passages if judged.get((label, p.passage_id), 0) >= 1]
    out, seen = [], set()
    for fam, (pat, cat, claim) in FAMILIES.items():
        hits = [ln for ln in shown if re.search(pat, ln.text)]
        if not hits:
            continue
        for v in range(variants):
            lines = rng.sample(hits, min(len(hits), rng.choice([1, 2])))
            ev = [Evidence(line_id=ln.line_id, quote=quote_window(ln.text, pat, rng)) for ln in lines]
            h = Hypothesis(rank=1, cause_category=cat, claim=claim, evidence=ev, passage_ids=[], fix="",
                           fix_passage_id="", fix_quote="", confidence="medium")
            if rel:
                p = rng.choice(rel)
                fs = first_sentence(p.text)
                h.passage_ids = [p.passage_id]
                if fs:
                    h.fix, h.fix_passage_id, h.fix_quote = fs, p.passage_id, fs[:80]
            sig = tuple((e.line_id, e.quote) for e in ev)
            if sig in seen:
                continue
            seen.add(sig)
            out.append(Case(f"{inc.session_id}:{fam}:ok{v}", inc.session_id, fam, None, h))
    return out


def mutate(case: Case, fault: str, inc: Incident, session_lines: dict[str, str], corpus_ids: list[str],
           corpus: dict[str, str], rng: random.Random) -> Hypothesis | None:
    """Return a broken copy of case.hypothesis, or None if this fault cannot be applied to it."""
    h = case.hypothesis.model_copy(deep=True)
    shown = [ln for c in inc.clusters for ln in c.lines]
    shown_ids = {ln.line_id for ln in shown}
    i = rng.randrange(len(h.evidence))
    if fault == "fabricated_line_id":
        stem = h.evidence[i].line_id.rsplit("#L", 1)[0]
        h.evidence[i].line_id = f"{stem}#L{inc.n_lines + rng.randint(1000, 99999)}"
    elif fault == "misquote":
        q = h.evidence[i].quote
        keys = [k for k in WORD_SWAPS if re.search(rf"\b{re.escape(k)}\b", q)]
        if keys:
            k = rng.choice(keys)
            h.evidence[i].quote = re.sub(rf"\b{re.escape(k)}\b", WORD_SWAPS[k], q, count=1)
        else:
            words = q.split()
            j = rng.randrange(len(words))
            words.insert(j, "not")
            h.evidence[i].quote = " ".join(words)
    elif fault == "unseen_line":
        pool = [lid for lid in session_lines if lid not in shown_ids and len(session_lines[lid].strip()) >= 20]
        if not pool:
            return None
        lid = rng.choice(pool)
        line = session_lines[lid].strip()
        a = rng.randrange(max(1, len(line) - 40))
        h.evidence[i] = Evidence(line_id=lid, quote=line[a:a + 40].strip())
    elif fault == "named_error_absent":
        text = " ".join(session_lines.get(e.line_id, "") for e in h.evidence)
        names = [n for n in FAKE_ERRORS if n not in text]
        h.claim = h.claim.rstrip(".") + f", raising {rng.choice(names)}."
    elif fault == "swapped_passage":
        retrieved = {p.passage_id for p in inc.passages}
        pid = rng.choice([p for p in rng.sample(corpus_ids, 50) if p not in retrieved])
        h.passage_ids = [pid]
        if h.fix:
            h.fix_passage_id = pid
    elif fault == "fix_not_in_passage":
        if not h.fix:
            return None
        h.fix = rng.choice(FAKE_FIXES)
    elif fault == "wrong_claim":
        cited = " ".join(session_lines.get(e.line_id, "") for e in h.evidence)
        others = [f for f, (pat, _, _) in FAMILIES.items() if f != case.family and not re.search(pat, cited)
                  and f not in _related(case.family)]
        f = rng.choice(others)
        h.cause_category, h.claim = FAMILIES[f][1], FAMILIES[f][2]
    elif fault == "unsupported_evidence":
        benign = [ln for ln in shown if not ANY_SIG.search(ln.text) and len(ln.text.strip()) >= 30]
        if not benign:
            return None
        picks = rng.sample(benign, min(len(benign), len(h.evidence)))
        ev = []
        for ln in picks:
            t = ln.text.strip()
            a = rng.randrange(max(1, min(len(t), 300) - 50))
            ev.append(Evidence(line_id=ln.line_id, quote=t[a:a + 50].strip()))
        h.evidence = ev
    else:
        raise ValueError(fault)
    return h


def _related(fam: str) -> set[str]:
    """Families whose claims overlap in meaning (a 'wrong' claim from these could still be true)."""
    groups = [{"retry_connect", "forcibly_closed", "timeout", "no_route", "contact_rm", "unknown_host", "lease"}]
    for g in groups:
        if fam in g:
            # connection-type families: only a disk claim is clearly wrong for them
            return g
    return set()


def build_cases(inc: Incident, label: str, session_lines: dict[str, str], corpus_ids: list[str],
                corpus: dict[str, str], judged: dict[tuple[str, str], int], seed: int,
                variants: int = 3) -> list[Case]:
    rng = random.Random(f"{seed}:{inc.session_id}")
    cases = base_cases(inc, label, judged, rng, variants)
    out = list(cases)
    for c in cases:
        for fault in FAULTS:
            h = mutate(c, fault, inc, session_lines, corpus_ids, corpus, rng)
            if h is not None:
                out.append(Case(c.case_id.replace(":ok", f":{fault}:"), c.session_id, c.family, fault, h))
    return out
