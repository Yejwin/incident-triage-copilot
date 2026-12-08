"""Load processed Hadoop data: sessions, per-session lines, templates and the dev-normal profile."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from src.parsing.signals import NormalProfile, build_normal_profile

ROOT = Path(__file__).resolve().parents[2]
HADOOP = ROOT / "data" / "processed" / "hadoop"

CAUSES = ["Machine down", "Network disconnection", "Disk full"]


class HadoopData:
    def __init__(self, d: Path = HADOOP):
        self.sessions: list[dict] = pq.read_table(d / "sessions.parquet").to_pylist()
        self.by_id = {s["session_id"]: s for s in self.sessions}
        self.templates: dict[str, dict] = json.loads((d / "templates.json").read_text(encoding="utf-8"))
        self.profile: NormalProfile = build_normal_profile(self.sessions)
        self._lines_path = d / "lines.parquet"
        self._lines: dict[str, list[dict]] | None = None

    def lines(self, session_id: str) -> list[dict]:
        if self._lines is None:
            cols = ["line_id", "session_id", "lineno", "file", "ts", "level", "component", "message", "raw",
                    "is_continuation", "template_id"]
            grouped: dict[str, list[dict]] = defaultdict(list)
            for r in pq.read_table(self._lines_path, columns=cols).to_pylist():
                grouped[r["session_id"]].append(r)
            self._lines = dict(grouped)
        return self._lines[session_id]

    def jobs(self, split: str | None = None, anomalous: bool | None = None) -> list[dict]:
        return [s for s in self.sessions
                if (split is None or s["split"] == split) and (anomalous is None or s["anomalous"] == anomalous)]
