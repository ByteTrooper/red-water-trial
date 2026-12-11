"""Print the device measurements as the rows that go into evidence.md.

One command at the end of the measurement session. It reads `logs/metrics.jsonl`, takes
the latest row for each measure in each mode, and prints a paste-ready table. A measure
with no rows says "not measured yet" rather than a zero, because a zero would be a lie.

    python scripts/measure_report.py
    python scripts/measure_report.py --log logs/device/metrics.jsonl
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

MEASURES = (
    ("Response time", "response_ms", "ms", "median"),
    ("Stop time", "stop_ms", "ms", "median"),
    ("Words heard", None, "% of words", "words"),
    ("Interruptions handled", None, "% of tries", "interruptions"),
    ("Reconnects restored", None, "% of tries", "reconnects"),
)


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def collect(rows: list[dict], mode: str, kind: str, field: str | None):
    subset = [r for r in rows if r.get("mode") == mode]
    if kind in ("median",):
        values = [r[field] for r in subset if field in r]
        return round(statistics.median(values), 1) if values else None
    if kind == "words":
        got = sum(r.get("words_heard_correct", 0) for r in subset if "words_reference" in r)
        ref = sum(r.get("words_reference", 0) for r in subset if "words_reference" in r)
        return round(100 * got / ref, 1) if ref else None
    if kind == "interruptions":
        hit = sum(r.get("interruptions_handled", 0) for r in subset if "interruptions_tried" in r)
        tried = sum(r.get("interruptions_tried", 0) for r in subset if "interruptions_tried" in r)
        return (hit, tried) if tried else None
    if kind == "reconnects":
        hit = sum(r.get("reconnects_restored", 0) for r in subset if "reconnects_tried" in r)
        tried = sum(r.get("reconnects_tried", 0) for r in subset if "reconnects_tried" in r)
        return (hit, tried) if tried else None
    return None


def cell(value) -> str:
    if value is None:
        return "**not measured yet**"
    if isinstance(value, tuple):
        hit, tried = value
        return f"{round(100 * hit / tried, 1)}% ({hit}/{tried})"
    return str(value)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="measure_report", description=__doc__)
    ap.add_argument("--log", default="logs/metrics.jsonl")
    ap.add_argument("--source", default="device", choices=["device", "harness", "all"],
                    help="device rows are the ones a person ran; harness rows are the "
                         "replay and evals")
    args = ap.parse_args(argv)

    rows = load(Path(args.log))
    if args.source != "all":
        rows = [r for r in rows if r.get("source") == args.source]
    if not rows:
        print(f"no rows in {args.log}. Start the server, run the tests in the page, then "
              "run this again.")
        return 1

    print(f"{'Measure':<24}{'before':>22}{'after':>22}")
    print("-" * 68)
    for label, field, unit, kind in MEASURES:
        before = collect(rows, "before", kind, field)
        after = collect(rows, "after", kind, field)
        print(f"{label + ' (' + unit + ')':<24}{cell(before):>22}{cell(after):>22}")

    print("\nPaste-ready:\n")
    print("| Measure | Unit | Before | After |")
    print("| --- | --- | --- | --- |")
    for label, field, unit, kind in MEASURES:
        print(f"| {label} | {unit} | {cell(collect(rows, 'before', kind, field))} | "
              f"{cell(collect(rows, 'after', kind, field))} |")
    print(f"\nrows: {len(rows)} from {args.log} (source: {args.source})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
