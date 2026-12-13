"""Medians and spread for the runs on disk, per stack and task."""
from __future__ import annotations

import glob
import json
import statistics as st
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / "logs"


def rows() -> list[dict]:
    out = []
    for path in sorted(glob.glob(str(LOG / "runs-*.jsonl"))):
        for line in Path(path).read_text().splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def summarise(all_rows: list[dict]) -> None:
    keyed: dict[tuple[str, str], list[dict]] = {}
    for row in all_rows:
        if row.get("first_audio_ms") is None:
            continue
        keyed.setdefault((row["stack"], row["task"]), []).append(row)
    print(f"{'stack':8} {'task':4} {'n':>3}  {'first_audio ms':>26}  {'stop ms':>18}  recall")
    for (stack, task), group in sorted(keyed.items()):
        fa = [r["first_audio_ms"] for r in group]
        stops = [r["stop_ms"] for r in group if r.get("stop_ms") is not None]
        recall_hits = [r for r in group if r.get("clip_name") == "t3e_recall"]
        recall = ""
        if recall_hits:
            ok = sum(1 for r in recall_hits if "560038" in (r.get("reply") or ""))
            recall = f"{ok}/{len(recall_hits)}"
        fa_s = f"med {st.median(fa):7.1f}  {min(fa):7.1f}-{max(fa):7.1f}"
        st_s = (f"med {st.median(stops):7.1f}  {min(stops):6.1f}-{max(stops):6.1f}"
                if stops else "-")
        print(f"{stack:8} {task:4} {len(group):3}  {fa_s:>26}  {st_s:>18}  {recall}")
    print()
    for (stack, task), group in sorted(keyed.items()):
        print(f"-- {stack}/{task}")
        for r in group:
            print(f"   run {r.get('run')} turn {r.get('turn')} {r.get('clip_name','')}: "
                  f"first_audio={r.get('first_audio_ms')} stop={r.get('stop_ms')} "
                  f"reply={(r.get('reply') or '')[:110]!r}")


if __name__ == "__main__":
    summarise(rows())
