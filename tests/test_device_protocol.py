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


def test_a_cut_in_becomes_a_stop_row_and_a_reply_becomes_a_response_row(tmp_path, served_app):
    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    server, port = served_app(create_app(Config(log_path=str(log))))
    events = asyncio.run(sim.drive(port))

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


def test_a_dropped_socket_resumes_the_conversation_on_a_new_socket(tmp_path, served_app):
    """The claim is that it comes back after a network drop. A new socket with the same
    client id must find the same conversation, not a fresh one."""
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    server, port = served_app(create_app(Config(log_path=str(log))))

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

    asyncio.run(scenario())


def test_a_spoken_turn_logs_the_stage_split(tmp_path, served_app):
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    app = create_app(Config(stt="injected", log_path=str(log)))
    server, port = served_app(app)

    async def turn():
        async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
            await ws.send(json.dumps({"type": "hello", "mode": "after"}))
            await ws.recv()
            app.state.stt.feed("Red Water, summarise the meeting")
            await ws.send(json.dumps({"type": "speech_end", "t": 0}))
            for _ in range(10):
                if json.loads(await ws.recv())["type"] == "speak":
                    break

    asyncio.run(turn())
    row = next(json.loads(x) for x in log.read_text().splitlines() if "stage_timing" in x)
    assert all(row[k] >= 0 for k in ("stt_ms", "reply_ms", "tts_ms", "total_ms"))
    assert row["total_ms"] >= row["stt_ms"]


def test_a_returning_client_takes_over_a_half_open_session(tmp_path, served_app):
    """The old socket never closed (black-holed network): the new one must still resume."""
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    server, port = served_app(create_app(Config(log_path=str(tmp_path / "m.jsonl"))))

    async def scenario():
        url = f"ws://127.0.0.1:{port}/ws"
        hello = json.dumps({"type": "hello", "mode": "after", "client_id": "half-open"})
        old = await websockets.connect(url)
        await old.send(hello)
        await old.recv()
        await old.send(json.dumps({"type": "text", "text": "Red Water, summarise the meeting"}))
        while json.loads(await old.recv())["type"] != "speak":
            pass
        async with websockets.connect(url) as new:  # `old` is still open
            await new.send(hello)
            assert json.loads(await new.recv())["resumed_session"] is True
            assert json.loads(await new.recv())["type"] == "resumed"
        await old.close()

    asyncio.run(scenario())
