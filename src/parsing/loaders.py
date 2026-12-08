"""Read raw log files into plain line records with stable line_ids.

line_id rules (stable: they depend only on the file path and the 1-based line number):
  Hadoop: "hadoop/<application_id>/<container_file_stem>#L<n>"
  HDFS:   "hdfs/HDFS.log#L<n>"

Records are plain dicts (not Pydantic) so that 11M HDFS lines stay fast.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterator

HADOOP_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) (?P<level>[A-Z]+) \[(?P<thread>[^\]]*)\] (?P<component>[^:\s]+): ?(?P<message>.*)$"
)
HDFS_RE = re.compile(
    r"^(?P<date>\d{6}) (?P<time>\d{6}) (?P<pid>\d+) (?P<level>[A-Z]+) (?P<component>[^:\s]+): ?(?P<message>.*)$"
)
BLOCK_RE = re.compile(r"blk_-?\d+")


# ---------------- Hadoop ----------------

def read_hadoop_labels(path: str | Path) -> dict[str, dict]:
    """Parse abnormal_label.txt into {application_id: {"app": WordCount|PageRank, "label": ...}}."""
    labels: dict[str, dict] = {}
    app = cur = None
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if s.startswith("###"):
            app = s.lstrip("#").strip()
        elif s.endswith(":") and not s.startswith("+"):
            cur = s[:-1].strip()
        elif s.startswith("+ "):
            labels[s[2:].strip()] = {"app": app, "label": cur}
    return labels


def iter_hadoop_lines(root: str | Path, application_id: str) -> Iterator[dict]:
    """Yield every physical line of one Hadoop job, in sorted file order.

    Lines without a timestamp (stack traces, wrapped text) are continuation lines: they get their own
    line_id and inherit timestamp/level/component from the header line above them.
    """
    app_dir = Path(root) / application_id
    for f in sorted(app_dir.glob("*.log")):
        prev = {"ts": None, "level": None, "component": None, "thread": None}
        with f.open(encoding="utf-8", errors="replace") as fh:
            for n, raw in enumerate(fh, start=1):
                line = raw.rstrip("\r\n")
                m = HADOOP_RE.match(line)
                if m:
                    prev = {k: m[k] for k in ("ts", "level", "component", "thread")}
                    message, cont = m["message"], False
                else:
                    message, cont = line.strip(), True
                yield {
                    "line_id": f"hadoop/{application_id}/{f.stem}#L{n}",
                    "session_id": application_id,
                    "file": f"{application_id}/{f.name}",
                    "lineno": n,
                    "ts": prev["ts"],
                    "level": prev["level"],
                    "component": prev["component"],
                    "message": message,
                    "raw": line,
                    "is_continuation": cont,
                }


# ---------------- HDFS ----------------

def read_hdfs_labels(path: str | Path) -> dict[str, str]:
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["BlockId"]: r["Label"] for r in csv.DictReader(fh)}


def iter_hdfs_lines(path: str | Path) -> Iterator[dict]:
    """Yield every HDFS line. session_ids = all block ids the line mentions (a line can touch several)."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, raw in enumerate(fh, start=1):
            line = raw.rstrip("\r\n")
            m = HDFS_RE.match(line)
            if m:
                ts, level, component, message = f"{m['date']} {m['time']}", m["level"], m["component"], m["message"]
            else:
                ts = level = component = None
                message = line
            yield {
                "line_id": f"hdfs/HDFS.log#L{n}",
                "session_ids": sorted(set(BLOCK_RE.findall(line))),
                "lineno": n,
                "ts": ts,
                "level": level,
                "component": component,
                "message": message,
                "raw": line,
            }
