"""Optional SQLite (WAL) copy of the metrics rows. JSONL stays the source of truth.

Writes go through a queue to one thread, so a turn in flight only pays for a put().
"""
from __future__ import annotations

import queue
import sqlite3
import threading

COLS = ("scenario", "mode", "source", "ts", "commit", "response_ms", "stop_ms",
        "interruptions_handled", "interruptions_tried", "reconnects_restored",
        "reconnects_tried", "words_heard_correct", "words_reference", "false_wakes",
        "idle_utterances", "note")
_Q = ",".join(f'"{c}"' for c in COLS)
_V = ",".join(f":{c}" for c in COLS)


def _connect(path) -> sqlite3.Connection:
    db = sqlite3.connect(path, check_same_thread=False)
    db.execute("pragma journal_mode=wal")
    db.execute("pragma synchronous=normal")
    db.execute(f"create table if not exists m({_Q})")
    db.execute("create index if not exists m_sm on m(scenario, mode)")
    return db


class Sink:
    def __init__(self, path):
        self._db = _connect(path)
        self._q: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def put(self, row: dict) -> None:
        self._q.put(row)

    def flush(self) -> None:
        self._q.join()

    def _run(self) -> None:
        while True:
            row = self._q.get()
            try:
                with self._db:
                    self._db.execute(f"insert into m({_Q}) values({_V})",
                                     {c: row.get(c) for c in COLS})
            except sqlite3.Error:
                pass  # the JSONL line already has it
            self._q.task_done()


def evidence(path, metric: str = "response_ms") -> dict[str, dict]:
    """median / p95 (nearest rank) / n of one metric per 'scenario|mode'."""
    if metric not in COLS:
        raise ValueError(metric)
    db = _connect(path)
    sql = f"""with r as (select scenario s, mode m, "{metric}" v,
                row_number() over (partition by scenario, mode order by "{metric}") rn,
                count(*) over (partition by scenario, mode) c
              from m where "{metric}" is not null)
              select s, m, c, avg(case when rn in ((c+1)/2, (c+2)/2) then v end),
                     max(case when rn = (c*95+99)/100 then v end)
              from r group by s, m"""
    out = {f"{s}|{m}": {"n": n, "median": round(med, 1), "p95": round(p95, 1)}
           for s, m, n, med, p95 in db.execute(sql)}
    db.close()
    return out
