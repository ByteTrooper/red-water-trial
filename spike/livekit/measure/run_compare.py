"""Run the three tasks against one stack and write what happened, per turn.

    python -m spike.livekit.measure.run_compare --stack current --runs 3
    python -m spike.livekit.measure.run_compare --stack livekit --runs 3

Every row is one turn: time to first audio (speech end -> first reply audio at the
client), stop time on a cut-in (cut-in onset -> the agent's last audio frame), and the
reply text, which is what the recall task is scored on.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path

from spike.livekit import env
from spike.livekit.measure.tasks import CLIPS, TASKS

LOG = Path(__file__).resolve().parents[1] / "logs"


async def run_current(task, runs: int, cutin: bool) -> list[dict]:
    from spike.livekit.measure.ws_device import run_turn

    port = int(os.environ.get("REDWATER_PORT", "8765"))
    rows = []
    for r in range(runs):
        for i, clip in enumerate(task.turns):
            row = await run_turn(
                port, str(CLIPS / f"{clip}.wav"),
                cutin=str(CLIPS / "cutin.wav") if cutin else None,
                mode=os.environ.get("SPIKE_MODE", "after"))
            row.update({"task": task.key, "run": r, "turn": i, "clip_name": clip,
                        "reply": _reply_from_events(row)})
            rows.append(row)
            print(f"  {task.key} run {r} turn {i}: first_audio={row['first_audio_ms']}ms "
                  f"stop={row['stop_ms']}ms")
            await asyncio.sleep(1.0)
    return rows


def _reply_from_events(row: dict) -> str:
    texts = [e.get("text") for e in row.get("events", []) if e.get("event") == "transcript"]
    return " | ".join(t for t in texts if t)


async def run_livekit(task, runs: int, cutin: bool) -> list[dict]:
    from spike.livekit.measure.lk_device import run_turn

    url = os.environ.get("LIVEKIT_URL", "ws://127.0.0.1:7880")
    key = os.environ.get("LIVEKIT_API_KEY", "devkey")
    secret = os.environ.get("LIVEKIT_API_SECRET", "secret")
    rows = []
    for r in range(runs):
        room = f"spike-{task.key}-{int(time.time())}-{r}"
        for i, clip in enumerate(task.turns):
            row = await run_turn(url, key, secret, room, str(CLIPS / f"{clip}.wav"),
                                 cutin=str(CLIPS / "cutin.wav") if cutin else None)
            row.update({"task": task.key, "run": r, "turn": i, "clip_name": clip,
                        "session": room, "reply": _reply_from_trace(room)})
            rows.append(row)
            print(f"  {task.key} run {r} turn {i}: first_audio={row['first_audio_ms']}ms "
                  f"stop={row['stop_ms']}ms frames={row.get('audio_frames')}")
            await asyncio.sleep(1.0)
        await asyncio.sleep(2.0)
    return rows


def _reply_from_trace(session: str) -> str:
    """The agent logs the reply text it spoke; the client only hears it."""
    path = LOG / "spans.jsonl"
    if not path.exists():
        return ""
    replies = []
    for line in path.read_text().splitlines()[-400:]:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("session") == session and row.get("event") == "reply.text":
            replies.append(row.get("text", ""))
    return " | ".join(replies)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stack", choices=["current", "livekit"], required=True)
    ap.add_argument("--task", default="all")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--cutin", action="store_true", help="cut in while the agent speaks")
    args = ap.parse_args()
    env.load()
    LOG.mkdir(exist_ok=True)

    tasks = [t for t in TASKS if args.task in ("all", t.key)]
    out = LOG / f"runs-{args.stack}-{int(time.time())}.jsonl"
    rows: list[dict] = []
    for task in tasks:
        print(f"{args.stack}: {task.key} {task.name} ({len(task.turns)} turns x {args.runs})")
        if args.stack == "current":
            rows += await run_current(task, args.runs, args.cutin)
        else:
            rows += await run_livekit(task, args.runs, args.cutin)
    with out.open("w") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    print(f"wrote {out} ({len(rows)} turns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
