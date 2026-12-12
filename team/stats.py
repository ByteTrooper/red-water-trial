"""The environment's own numbers, read out of logs/ rather than remembered.

A reviewer asks two questions about a harness: does it actually run things, and does the
gate actually stop things. Both are answered here from the run and check logs on disk, so
the answer cannot drift from what happened. Anything the logs do not record is reported
as not recorded, not estimated.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path


def _runs(repo: Path) -> list[dict]:
    out = []
    for run in sorted((repo / "logs").glob("run-*"), key=lambda p: p.name):
        meta = {}
        if (run / "run.json").exists():
            meta = json.loads((run / "run.json").read_text())
        events = []
        if (run / "events.jsonl").exists():
            events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines() if line]
        finishes = [e for e in events if e.get("event") == "finish"]
        out.append({"name": run.name, "meta": meta, "finishes": finishes,
                    "claims": [e for e in events if e.get("event") == "claim"]})
    return out


def _checks(repo: Path) -> list[dict]:
    out = []
    for path in sorted((repo / "logs" / "checks").glob("check-*.json")):
        try:
            out.append(json.loads(path.read_text()))
        except json.JSONDecodeError:
            continue
    return out


def collect(repo: str | Path) -> dict:
    repo = Path(repo)
    runs = _runs(repo)
    checks = _checks(repo)
    finishes = [f for r in runs for f in r["finishes"]]
    passed = [f for f in finishes if f.get("status") == "review"]
    stopped = [f for f in finishes if f.get("status") != "review"]
    durations = [f["duration_s"] for f in finishes if isinstance(f.get("duration_s"), (int, float))]
    workers = sorted({r["meta"].get("worker", "unknown") for r in runs})

    out_of_scope = [f for f in stopped if f.get("out_of_scope")]
    check_failed = [f for f in stopped if not f.get("out_of_scope")]
    attempts = sum(t.get("attempts", 0) for t in _board_tasks(repo))
    return {
        "runs": len(runs),
        "workers": workers,
        "tasks_finished": len(finishes),
        "tasks_ready_for_review": len(passed),
        "tasks_stopped_by_the_gate": len(stopped),
        "stopped_for_out_of_scope": len(out_of_scope),
        "stopped_by_the_check": len(check_failed),
        "gate_pass_rate_pct": round(100 * len(passed) / len(finishes), 1) if finishes else None,
        "task_seconds_median": round(statistics.median(durations), 2) if durations else None,
        "task_seconds_p90": (round(sorted(durations)[int(0.9 * (len(durations) - 1))], 2)
                             if durations else None),
        "checks_recorded": len(checks),
        "checks_green": sum(1 for c in checks if c.get("ok")),
        "check_seconds_median": (round(statistics.median(
            [sum(r.get("ms", 0) for r in c.get("results", [])) / 1000 for c in checks]), 1)
            if checks else None),
        "queue": _queue_counts(repo),
        "task_attempts": attempts,
        "per_run": [{"run": r["name"], "worker": r["meta"].get("worker", "unknown"),
                     "tasks": len(r["finishes"]),
                     "review": sum(1 for f in r["finishes"] if f.get("status") == "review"),
                     "stopped": sum(1 for f in r["finishes"] if f.get("status") != "review")}
                    for r in runs],
    }


def _board_tasks(repo: Path) -> list[dict]:
    path = repo / "team" / "board.json"
    if not path.exists():
        return []
    return json.loads(path.read_text() or '{"tasks": []}').get("tasks", [])


def _queue_counts(repo: Path) -> dict:
    counts: dict[str, int] = {}
    for task in _board_tasks(repo):
        counts[task.get("status", "?")] = counts.get(task.get("status", "?"), 0) + 1
    return counts


def render(stats: dict) -> str:
    def line(label: str, value) -> str:
        return f"  {label:<28} {value}"

    pct = stats["gate_pass_rate_pct"]
    queue = ", ".join(f"{k} {v}" for k, v in sorted(stats["queue"].items())) or "empty"
    lines = [
        "Environment numbers, read from logs/ (not from memory)",
        "",
        line("runs recorded", stats["runs"]),
        line("workers seen", "; ".join(stats["workers"]) or "none"),
        line("tasks finished", stats["tasks_finished"]),
        line("  ready for review", stats["tasks_ready_for_review"]),
        line("  stopped by the gate", stats["tasks_stopped_by_the_gate"]),
        line("    out of scope", stats["stopped_for_out_of_scope"]),
        line("    check failed", stats["stopped_by_the_check"]),
        line("gate pass rate", f"{pct}%" if pct is not None else "no finished tasks yet"),
        line("task wall time", (f"median {stats['task_seconds_median']}s, "
                                f"p90 {stats['task_seconds_p90']}s")
             if stats["task_seconds_median"] is not None else "not recorded"),
        line("checks recorded", f"{stats['checks_recorded']} ({stats['checks_green']} green)"),
        line("check wall time", f"median {stats['check_seconds_median']}s"
             if stats["check_seconds_median"] is not None else "not recorded"),
        line("queue now", queue),
        "",
        "  per run:",
        f"    {'run':<22} {'tasks':>5} {'review':>7} {'stopped':>8}  worker",
    ]
    for row in stats["per_run"]:
        lines.append(f"    {row['run']:<22} {row['tasks']:>5} {row['review']:>7} "
                     f"{row['stopped']:>8}  {row['worker']}")
    lines += [
        "",
        "  Read the worker column first: a run with the deterministic stub proves the",
        "  machinery, and says nothing about a model's judgement.",
    ]
    return "\n".join(lines)
