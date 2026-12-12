"""Drive the websocket exactly the way the browser page does, and read the log back.

This is not an acoustic test: there is no microphone and no speaker. What it proves is
the plumbing between the wire and the evidence, which is the part that would otherwise
only be exercised for the first time in front of a reviewer: a cut-in produces a stop
event, a stop acknowledgement produces a `stop_ms` row, a first-audio report produces a
`response_ms` row, and the heard test produces a words row.

    python scripts/simulate_device.py

It boots the server itself, so nothing has to be running.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import math
import struct
import threading
import time
from pathlib import Path

import websockets


def boot(port: int, log_path: str):
    import uvicorn

    from redwater.config import Config
    from redwater.server import create_app

    cfg = Config.load()
    cfg.log_path = log_path
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    # the port is only a label here: the tests pass one they already hold
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(80):
        if server.started:
            return server
        time.sleep(0.1)
    raise RuntimeError("server did not start")


def burst(ms: int, amplitude: float = 0.3, rate: int = 16000) -> str:
    n = int(rate * ms / 1000)
    pcm = b"".join(struct.pack("<h", int(amplitude * math.sin(2 * math.pi * 180 * i / rate) * 32767))
                   for i in range(n))
    return base64.b64encode(pcm).decode()


async def drive(port: int) -> dict:
    seen: list[dict] = []

    async def drain(ws, limit: float = 0.6) -> list[dict]:
        out = []
        try:
            while True:
                ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=limit))
                out.append(ev)
                seen.append(ev)
        except asyncio.TimeoutError:
            return out

    async def until(ws, kind: str, limit: float = 10.0) -> list[dict]:
        # waits for the event, not a fixed time: a slow CPU only delays it
        out = []
        try:
            while True:
                ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=limit))
                out.append(ev)
                seen.append(ev)
                if ev["type"] == kind:
                    return out
        except asyncio.TimeoutError:
            return out

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
        await ws.send(json.dumps({"type": "hello", "mode": "after"}))
        await drain(ws, 0.5)

        # 1. ask, and report the first sound out 120 ms after the person stopped
        t_end = 10_000.0
        await ws.send(json.dumps({"type": "speech_end", "t": t_end}))
        await ws.send(json.dumps({"type": "text", "text": "Red Water, summarise the meeting"}))
        await until(ws, "speak")
        await ws.send(json.dumps({"type": "first_audio", "t": t_end + 120}))
        await drain(ws, 0.4)

        # 2. cut in while it is talking, then say the speaker went quiet 45 ms later.
        #    Frames are 32 ms, like the page sends: the detector needs two frames of
        #    voiced audio, so one long frame would not be a fair test.
        t_cut = 20_000.0
        stopped = []
        for i in range(8):
            await ws.send(json.dumps({"type": "audio", "pcm": burst(32), "playing": True,
                                      "t": t_cut + i * 32}))
            stopped += [e for e in await drain(ws, 0.5) if e["type"] == "stop"]
            if stopped:
                break
        await ws.send(json.dumps({"type": "stop_ack", "t": t_cut + 45}))
        await drain(ws, 0.4)

        # 3. a heard-test row: 7 of 8 reference words
        await ws.send(json.dumps({"type": "heard", "correct": 7, "reference": 8,
                                  "sentence": "the quarterly numbers are ready"}))
        await drain(ws, 0.4)

    return {"stop_events": [e for e in seen if e["type"] == "stop"],
            "stopped": [e for e in seen if e["type"] == "stopped"],
            "measured": [e for e in seen if e["type"] == "response_measured"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="simulate_device", description=__doc__)
    ap.add_argument("--port", type=int, default=8802)
    ap.add_argument("--log", default="logs/simulated-device/metrics.jsonl")
    args = ap.parse_args(argv)

    log = Path(args.log)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    server = boot(args.port, str(log))
    try:
        events = asyncio.run(drive(args.port))
    finally:
        server.should_exit = True

    rows = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    print(json.dumps({"events": {k: len(v) for k, v in events.items()}, "rows": rows}, indent=2))
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
