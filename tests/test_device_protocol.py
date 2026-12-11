"""The wire to the evidence, tested without a microphone.

Everything acoustic is measured on a device, but the plumbing that turns a cut-in into a
`stop_ms` row is ordinary code and is tested here. Without this, the first time that path
ran would be in front of a reviewer.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("websockets")

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "simulate_device.py"
spec = importlib.util.spec_from_file_location("simulate_device", SCRIPT)
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


def test_a_cut_in_becomes_a_stop_row_and_a_reply_becomes_a_response_row(tmp_path, port):
    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    server = sim.boot(port, str(log))
    try:
        events = asyncio.run(sim.drive(port))
    finally:
        server.should_exit = True

    assert events["stop_events"], "a voiced cut-in over the device must stop it"
    assert events["stopped"], "the stop acknowledgement must come back"

    rows = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    by_field = {}
    for row in rows:
        for field in ("response_ms", "stop_ms", "words_reference"):
            if field in row:
                by_field[field] = row
    assert by_field["response_ms"]["response_ms"] == 120.0
    assert by_field["stop_ms"]["stop_ms"] == 45.0
    assert by_field["words_reference"]["words_heard_correct"] == 7
    assert all(r["source"] == "device" for r in by_field.values())
    assert all(r["commit"] for r in by_field.values()), "every row names the code that made it"


def test_a_dropped_socket_resumes_the_conversation_on_a_new_socket(tmp_path, port):
    """The claim is that it comes back after a network drop. A new socket with the same
    client id must find the same conversation, not a fresh one."""
    import threading
    import time

    import uvicorn
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    cfg = Config(log_path=str(log))
    app = create_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(80):
        if server.started:
            break
        time.sleep(0.1)

    async def scenario():
        cid = "client-test-1"
        url = f"ws://127.0.0.1:{port}/ws"
        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({"type": "hello", "mode": "after", "client_id": cid}))
            ready = json.loads(await ws.recv())
            assert ready["type"] == "ready" and ready["resumed_session"] is False
            # wake it and start a reply, then vanish mid-sentence
            await ws.send(json.dumps({"type": "text", "text": "Red Water, summarise the meeting"}))
            for _ in range(6):
                ev = json.loads(await ws.recv())
                if ev["type"] == "speak":
                    break
        await asyncio.sleep(0.3)

        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({"type": "hello", "mode": "after", "client_id": cid}))
            ready = json.loads(await ws.recv())
            assert ready["resumed_session"] is True, "the same client id must find its session"
            resumed = json.loads(await ws.recv())
            assert resumed["type"] == "resumed" and resumed["restored"] is True

    try:
        asyncio.run(scenario())
    finally:
        server.should_exit = True
