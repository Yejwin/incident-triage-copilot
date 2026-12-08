"""Chunk Apache Hadoop site markdown into retrieval passages.

Three kinds of source file:
  doc        user documentation: split by heading, then packed paragraphs up to MAX_CHARS
  changelog  CHANGELOG.<v>.md: only the BUG FIXES section; rows packed ROWS_PER_PASSAGE at a time.
             Kept columns: JIRA id, summary, priority, component. Reporter/contributor names are dropped.
  relnotes   RELEASENOTES.<v>.md: one entry per passage (entries with no release note are skipped)

passage_id is stable for a pinned commit: "<kind>:<short path>#<n>".
"""
from __future__ import annotations

import re
from pathlib import Path

MAX_CHARS = 1500
MIN_CHARS = 200
ROWS_PER_PASSAGE = 8
MIN_KEEP_CHARS = 30  # drop fragments shorter than this (e.g. a lone "Notes:")

LICENCE_COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADING = re.compile(r"^(#{1,6})\s*(.+?)\s*#*\s*$")
LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
JIRA_ROW = re.compile(r"^\|\s*\[([A-Z]+-\d+)\]\([^)]*\)\s*\|(.*)$")
RELNOTE = re.compile(r"^\* \[([A-Z]+-\d+)\]\([^)]*\) \| \*(\w+)\* \| \*\*(.+?)\*\*\s*$")


def short_path(repo_path: str) -> str:
    """hadoop-yarn-project/hadoop-yarn/hadoop-yarn-site/src/site/markdown/NodeManager.md -> hadoop-yarn-site/NodeManager.md"""
    if repo_path.endswith("-default.xml"):
        return repo_path.rsplit("/", 1)[-1]
    head, _, tail = repo_path.partition("/src/site/")
    tail = tail.split("/", 1)[1] if "/" in tail else tail  # drop "markdown/"
    return f"{head.rsplit('/', 1)[-1]}/{tail}"


def chunk_config(text: str) -> list[dict]:
    """One passage per <property> that has a description. Text: name, default value, description."""
    import xml.etree.ElementTree as ET  # trusted input (pinned Apache commit); ElementTree does not resolve external entities
    root = ET.fromstring(text)
    out, seen = [], {}
    for prop in root.iter("property"):
        name = (prop.findtext("name") or "").strip()
        desc = re.sub(r"\s+", " ", prop.findtext("description") or "").strip()
        if not name or not desc:
            continue
        value = re.sub(r"\s+", " ", prop.findtext("value") or "").strip()
        seen[name] = seen.get(name, 0) + 1  # a few upstream files define a property twice
        key = name if seen[name] == 1 else f"{name}~{seen[name]}"
        out.append({"section": name, "text": f"{name} (default: {value or 'empty'})\n{desc}", "key": key})
    return out


def kind_of(repo_path: str) -> str:
    name = repo_path.rsplit("/", 1)[-1]
    if repo_path.endswith("-default.xml"):
        return "config"
    if "/release/" in repo_path:
        return "changelog" if name.startswith("CHANGELOG") else "relnotes"
    return "doc"


SETEXT = re.compile(r"^([^\n|#>\s][^\n]*)\n(=+|-+)[ \t]*$", re.M)


def _clean(text: str) -> str:
    text = LICENCE_COMMENT.sub("", text)
    text = re.sub(r"^\s*#(set|if|else|end|foreach)\b.*$", "", text, flags=re.M)  # velocity directives in .md.vm
    # setext headings ("Title\n=====" / "Title\n-----") -> ATX ("# Title" / "## Title")
    text = SETEXT.sub(lambda m: ("# " if m[2][0] == "=" else "## ") + m[1].strip(), text)
    return text


def _pack(paragraphs: list[str]) -> list[str]:
    """Greedy-pack paragraphs into chunks <= MAX_CHARS; oversize paragraphs are hard-split on lines."""
    out, cur = [], ""
    for p in paragraphs:
        pieces = [p] if len(p) <= MAX_CHARS else _split_long(p)
        for piece in pieces:
            if cur and len(cur) + 2 + len(piece) > MAX_CHARS:
                out.append(cur)
                cur = piece
            else:
                cur = f"{cur}\n\n{piece}" if cur else piece
    if cur:
        out.append(cur)
    return out


def _split_long(p: str) -> list[str]:
    out, cur = [], ""
    for line in p.split("\n"):
        while len(line) > MAX_CHARS:
            out.append(line[:MAX_CHARS]); line = line[MAX_CHARS:]
        if cur and len(cur) + 1 + len(line) > MAX_CHARS:
            out.append(cur); cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        out.append(cur)
    return out


def chunk_doc(text: str) -> list[dict]:
    """Return [{"section": "A > B", "text": ...}] for a documentation page."""
    text = _clean(text)
    sections: list[tuple[list[str], list[str]]] = []  # (heading path, lines)
    path: list[str] = []
    lines: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else HEADING.match(line)
        if m:
            sections.append((list(path), lines))
            level = len(m[1])
            path = path[: level - 1] + [LINK.sub(r"\1", m[2])]
            lines = []
        else:
            lines.append(line)
    sections.append((list(path), lines))

    chunks: list[dict] = []
    carry = ""
    for hp, body in sections:
        paras = [p.strip() for p in re.split(r"\n\s*\n", "\n".join(body)) if p.strip()]
        paras = [p for p in paras if p != "* * *" and not p.startswith("<!--")]
        if not paras:
            continue
        packed = _pack(paras)
        if carry:  # merge a tiny previous section into this one
            packed[0] = f"{carry}\n\n{packed[0]}"
            carry = ""
        section = " > ".join(hp)
        for i, c in enumerate(packed):
            if len(c) < MIN_CHARS and i == len(packed) - 1 and len(packed) == 1:
                carry = f"{section}: {c}" if section else c
                break
            chunks.append({"section": section, "text": c})
    if carry:
        if chunks:
            chunks[-1]["text"] += f"\n\n{carry}"
        else:
            chunks.append({"section": "", "text": carry})
    return chunks


def chunk_changelog(text: str) -> tuple[str, list[dict]]:
    """Return (release title, chunks) from the BUG FIXES section only."""
    text = _clean(text)
    release, section, rows = "", "", []
    for line in text.splitlines():
        if line.startswith("## "):
            release = line[3:].strip()
        elif line.startswith("### "):
            section = line[4:].strip().rstrip(":")
        elif section.upper() == "BUG FIXES":
            m = JIRA_ROW.match(line)
            if m:
                cols = [c.strip() for c in m[2].split("|")]
                summary, priority, component = (cols + ["", "", ""])[:3]
                comp = "" if component in (".", "") else f" [{component}]"
                rows.append(f"{m[1]} ({priority}){comp}: {summary}")
    chunks = [{"section": "Bug fixes", "text": "\n".join(rows[i:i + ROWS_PER_PASSAGE])}
              for i in range(0, len(rows), ROWS_PER_PASSAGE)]
    return release, chunks


def chunk_relnotes(text: str) -> list[dict]:
    text = _clean(text)
    chunks = []
    for entry in text.split("\n---\n"):
        lines = entry.strip().splitlines()
        if not lines:
            continue
        m = RELNOTE.match(lines[0].strip())
        if not m:
            continue
        body = "\n".join(lines[1:]).strip()
        if not body or "No release note provided" in body:
            continue
        body = body[: MAX_CHARS * 2]  # a few release notes are very long; keep the start
        for i, piece in enumerate(_pack([p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()])):
            chunks.append({"section": f"{m[1]} ({m[2]}): {m[3]}", "text": piece})
    return chunks


def chunk_file(repo_path: str, text: str) -> list[dict]:
    """Chunk one file into passages with ids and metadata."""
    kind, sp = kind_of(repo_path), short_path(repo_path)
    if kind == "doc":
        title = next((HEADING.match(l)[2] for l in _clean(text).splitlines() if HEADING.match(l)),
                     sp.rsplit("/", 1)[-1])
        raw = chunk_doc(text)
    elif kind == "config":
        raw = chunk_config(text)
        title = f"Hadoop default configuration ({sp})"
    elif kind == "changelog":
        release, raw = chunk_changelog(text)
        title = f"Apache Hadoop changelog, {release}"
    else:
        raw = chunk_relnotes(text)
        title = f"Apache Hadoop release notes, {sp.split('/')[-2]}"
    raw = [c for c in raw if len(c["text"].strip()) >= MIN_KEEP_CHARS]
    return [{
        "passage_id": f"{kind}:{sp}#{c.get('key', i)}",  # config passages are keyed by property name
        "kind": kind,
        "source_path": repo_path,
        "title": LINK.sub(r"\1", title),
        "section": c["section"],
        "text": c["text"],
    } for i, c in enumerate(raw)]


def index_text(p: dict) -> str:
    """Text used for BM25 and embeddings: title and section give context to short passages."""
    head = " > ".join(x for x in (p["title"], p["section"]) if x)
    return f"{head}\n{p['text']}"


def load_files(root: Path) -> list[tuple[str, str]]:
    import json
    manifest = json.loads((root / "manifest.json").read_text())
    return [(f["path"], (root / f["path"]).read_text(encoding="utf-8", errors="replace"))
            for f in sorted(manifest["files"], key=lambda f: f["path"])]
