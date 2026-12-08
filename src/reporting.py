"""Write generated sections into docs/results.md. Each section carries the command that produced it."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results.md"
HEADER = ("# Results\n\nEvery number on this page is written by a script in this repo. Each section names the "
          "command that produced it. Do not edit generated sections by hand.\n")


def write_section(key: str, title: str, body: str, command: str) -> None:
    text = RESULTS.read_text(encoding="utf-8") if RESULTS.exists() else HEADER
    block = (f"<!-- BEGIN {key} -->\n## {title}\n\n"
             f"Command: `{command}`  \nGenerated: {dt.date.today().isoformat()}\n\n{body.strip()}\n<!-- END {key} -->")
    pat = re.compile(rf"<!-- BEGIN {re.escape(key)} -->.*?<!-- END {re.escape(key)} -->", re.S)
    text = pat.sub(lambda _: block, text) if pat.search(text) else text.rstrip() + "\n\n" + block + "\n"
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(text, encoding="utf-8")
