"""Time a second socket while a fixed delay stands in for CPU or network work."""
from __future__ import annotations

import argparse
import math
import statistics
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from redwater.config import Config
from redwater.server import create_app
from redwater.tts import BrowserTts


def measure(stage: str, delay: float, runs: int) -> list[float]:
    started = threading.Event()

    def slow(*args):
        started.set()
        time.sleep(delay)
        return "Red Water, what did we decide?" if stage == "stt" else None

    def expect(ws, kind):
        while True:
            e = ws.receive_json()
            if e["type"] == "error":
                raise RuntimeError(e["message"])
            if e["type"] == kind:
                return

    with tempfile.TemporaryDirectory() as tmp:
        cfg = Config(stt="injected", endpoint="browser", log_path=str(Path(tmp) / "trial.jsonl"))
        app = create_app(cfg)
        target = (app.state.stt, "transcribe") if stage == "stt" else (BrowserTts, "synthesize")
        times = []
        with patch.object(*target, slow), TestClient(app) as client, \
                client.websocket_connect("/ws") as a, client.websocket_connect("/ws") as b:
            for ws in (a, b):
                ws.send_json({"type": "hello"})
                expect(ws, "ready")
            for _ in range(runs):
                started.clear()
                a.send_json({"type": "speech_end"} if stage == "stt" else
                            {"type": "text", "text": "Red Water, summarise."})
                if not started.wait(5):
                    raise RuntimeError(f"{stage} never started")
                t0 = time.perf_counter()
                b.send_json({"type": "button"})
                expect(b, "wake")
                times.append((time.perf_counter() - t0) * 1000)
                expect(a, "turn_timing")
                a.send_json({"type": "speech_done"})
                expect(a, "speech_done")
    return times


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", type=int, default=20)
    p.add_argument("--delay-ms", type=int, default=200)
    args = p.parse_args()
    if min(args.runs, args.delay_ms) < 1:
        p.error("Use positive values")
    print(f"In-process button → wake, n={args.runs} per stage, injected delay {args.delay_ms} ms")
    for stage in ("stt", "tts"):
        times = sorted(measure(stage, args.delay_ms / 1000, args.runs))
        p95 = times[math.ceil(0.95 * len(times)) - 1]
        print(f"{stage} busy: median {statistics.median(times):.2f} ms, p95 {p95:.2f} ms")


if __name__ == "__main__":
    main()
