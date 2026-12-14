"""What a meeting costs, from the provider's own token counts.

Two halves, kept apart on purpose:

* The tokens are measured. Every hosted reply records the `usage` block the provider
  sent, in the metrics log, as `tokens_in` and `tokens_out`. Nothing here estimates a
  token count, and a provider that does not report usage produces no row at all.
* The prices are an input. They change, and a price baked into a script is wrong by the
  time anyone reads it, so the rate per million tokens is passed in and printed back
  with the answer.

    python scripts/cost_report.py --log logs/metrics.jsonl --in-rate 59 --out-rate 79

The rate is in the currency you quote it in; pass rupees per million tokens and the
answer is in rupees. `--turns-per-meeting` turns a per-turn figure into a per-meeting
one, and it is a stated assumption rather than a measurement: say what you used.
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def summarise(rows: list[dict]) -> dict:
    """Only rows that carry a provider-reported count are counted."""
    rows = [r for r in rows if isinstance(r, dict)]     # a log can hold anything
    counted = [r for r in rows if r.get("tokens_in") is not None or r.get("tokens_out") is not None]
    tin = sum((r.get("tokens_in") or 0) for r in counted)
    tout = sum((r.get("tokens_out") or 0) for r in counted)
    per_turn = [((r.get("tokens_in") or 0) + (r.get("tokens_out") or 0)) for r in counted]
    return {"turns": len(counted), "tokens_in": tin, "tokens_out": tout,
            "median_tokens_per_turn": round(statistics.median(per_turn), 1) if per_turn else None,
            "rows_seen": len(rows)}


def cost(tokens_in: int, tokens_out: int, in_rate: float, out_rate: float) -> float:
    """Cost for those tokens, with the rate given per million tokens."""
    return round((tokens_in / 1_000_000) * in_rate + (tokens_out / 1_000_000) * out_rate, 4)


def report(summary: dict, in_rate: float, out_rate: float, turns_per_meeting: int) -> dict:
    total = cost(summary["tokens_in"], summary["tokens_out"], in_rate, out_rate)
    per_turn = round(total / summary["turns"], 4) if summary["turns"] else None
    return {"cost_for_these_turns": total,
            "cost_per_turn": per_turn,
            "turns_per_meeting": turns_per_meeting,
            "cost_per_meeting": (round(per_turn * turns_per_meeting, 4)
                                 if per_turn is not None else None),
            "in_rate_per_million": in_rate, "out_rate_per_million": out_rate}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cost_report", description=__doc__)
    ap.add_argument("--log", default="logs/metrics.jsonl")
    ap.add_argument("--in-rate", type=float, required=True,
                    help="price per million input tokens, from the provider's own price page")
    ap.add_argument("--out-rate", type=float, required=True,
                    help="price per million output tokens, from the provider's own price page")
    ap.add_argument("--turns-per-meeting", type=int, default=40)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    rows = load(Path(args.log))
    summary = summarise(rows)
    out = {"log": args.log, **summary,
           **report(summary, args.in_rate, args.out_rate, args.turns_per_meeting)}
    if args.json:
        print(json.dumps(out, indent=2))
        return 0
    if not summary["turns"]:
        print(f"no token rows in {args.log}: no hosted reply has reported usage yet, "
              "so there is nothing to price (nothing is estimated here)")
        return 1
    print(f"{summary['turns']} hosted turns recorded {summary['tokens_in']} in, "
          f"{summary['tokens_out']} out (median {summary['median_tokens_per_turn']} per turn)")
    print(f"at {args.in_rate}/M in and {args.out_rate}/M out: {out['cost_for_these_turns']} "
          f"for those turns, {out['cost_per_turn']} per turn")
    print(f"with {args.turns_per_meeting} turns in a meeting (a stated assumption, not a "
          f"measurement): {out['cost_per_meeting']} per meeting")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
