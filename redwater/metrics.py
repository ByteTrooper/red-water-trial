"""Every number this project claims comes from here.

A metric row is written once, at the moment the thing happened, with the mode
(before/after), the scenario, and the code commit. `summary()` is what
evidence.md quotes, so the file and the doc cannot drift apart.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import subprocess
import time
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

FIELDS = ("response_ms", "stop_ms", "interruptions_handled", "interruptions_tried",
          "reconnects_restored", "reconnects_tried", "words_heard_correct",
          "words_reference", "false_wakes", "idle_utterances")


@lru_cache(maxsize=1)
def _commit() -> str:
    # Packaged deployments can stamp rows without shelling out during each turn.
    if revision := os.getenv("REDWATER_REVISION"):
        return revision
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


@dataclass
class Row:
    scenario: str
    mode: str                      # before | after
    source: str = "harness"        # harness | device | laptop
    ts: float = field(default_factory=time.time)
    commit: str = field(default_factory=_commit)
    response_ms: float | None = None
    stop_ms: float | None = None
    interruptions_handled: int | None = None
    interruptions_tried: int | None = None
    reconnects_restored: int | None = None
    reconnects_tried: int | None = None
    words_heard_correct: int | None = None
    words_reference: int | None = None
    false_wakes: int | None = None
    idle_utterances: int | None = None
    stt_ms: float | None = None    # per-stage split of one server turn
    reply_ms: float | None = None
    tts_ms: float | None = None
    total_ms: float | None = None
    tokens_in: int | None = None    # the provider's own count, never an estimate
    tokens_out: int | None = None
    note: str = ""

    def as_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


class Metrics:
    def __init__(self, path: str | Path = "logs/metrics.jsonl", db: str | Path | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.sink = None
        if db:
            try:
                from .metricsdb import Sink
                self.sink = Sink(db)
            except Exception:
                pass  # JSONL alone is enough

    def write(self, row: Row) -> Row:
        with self.path.open("a") as fh:
            fh.write(json.dumps(row.as_dict()) + "\n")
        if self.sink:
            self.sink.put(row.as_dict())
        return row

    def rows(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def summary(self) -> dict:
        rows = self.rows()
        out: dict[str, dict] = {}
        for r in rows:
            key = f"{r['scenario']}|{r['mode']}"
            bucket = out.setdefault(key, {"scenario": r["scenario"], "mode": r["mode"],
                                          "rows": 0, "response_ms": [], "stop_ms": [],
                                          "interruptions": [0, 0], "reconnects": [0, 0],
                                          "words": [0, 0], "false_wakes": [0, 0]})
            bucket["rows"] += 1
            if "response_ms" in r:
                bucket["response_ms"].append(r["response_ms"])
            if "stop_ms" in r:
                bucket["stop_ms"].append(r["stop_ms"])
            if "interruptions_tried" in r:
                bucket["interruptions"][0] += r.get("interruptions_handled", 0)
                bucket["interruptions"][1] += r["interruptions_tried"]
            if "reconnects_tried" in r:
                bucket["reconnects"][0] += r.get("reconnects_restored", 0)
                bucket["reconnects"][1] += r["reconnects_tried"]
            if "words_reference" in r:
                bucket["words"][0] += r.get("words_heard_correct", 0)
                bucket["words"][1] += r["words_reference"]
            if "idle_utterances" in r:
                bucket["false_wakes"][0] += r.get("false_wakes", 0)
                bucket["false_wakes"][1] += r["idle_utterances"]

        def stats(xs: list[float]) -> dict | None:
            if not xs:
                return None
            return {"n": len(xs), "median": round(statistics.median(xs), 1),
                    "p90": round(sorted(xs)[math.ceil(len(xs) * 0.9) - 1], 1),
                    "min": round(min(xs), 1), "max": round(max(xs), 1)}

        for bucket in out.values():
            bucket["response"] = stats(bucket.pop("response_ms"))
            bucket["stop"] = stats(bucket.pop("stop_ms"))
            i_hit, i_try = bucket["interruptions"]
            r_hit, r_try = bucket["reconnects"]
            w_hit, w_ref = bucket["words"]
            f_hit, f_try = bucket["false_wakes"]
            bucket["interruptions_pct"] = round(100 * i_hit / i_try, 1) if i_try else None
            bucket["interruptions_n"] = f"{i_hit}/{i_try}"
            bucket["reconnects_pct"] = round(100 * r_hit / r_try, 1) if r_try else None
            bucket["reconnects_n"] = f"{r_hit}/{r_try}"
            bucket["words_pct"] = round(100 * w_hit / w_ref, 1) if w_ref else None
            bucket["words_n"] = f"{w_hit}/{w_ref}"
            bucket["false_wake_rate_pct"] = round(100 * f_hit / f_try, 1) if f_try else None
            bucket["false_wakes_n"] = f"{f_hit}/{f_try}"
        return out
