"""Two numbers the page shows are written by the socket, not by the browser.

The Reconnects row and the heard-test result both arrive as messages the page sends, and the
server turns each into a row in the metrics log. Those rows are what makes the numbers
evidence rather than a screenshot, so the wire to them is tested here: the ack comes back, the
row lands, and a page that sends nonsense cannot take the session down.
"""
from __future__ import annotations

import asyncio
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("websockets")


def _rows(log):
    return [json.loads(line) for line in log.read_text().splitlines() if line.strip()]


def _open(app, port, websockets):
    url = f"ws://127.0.0.1:{port}/ws"

    async def connect():
        ws = await websockets.connect(url)
        await ws.send(json.dumps({"type": "hello", "mode": "after", "client_id": "wire-test"}))
        assert json.loads(await ws.recv())["type"] == "ready"
        return ws

    return connect


def test_a_restored_reconnect_is_recorded_as_one_restored_of_one(tmp_path, served_app):
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    app = create_app(Config(log_path=str(log)))
    server, port = served_app(app)

    async def scenario():
        ws = await _open(app, port, websockets)()
        await ws.send(json.dumps({"type": "reconnect", "restored": True}))
        assert json.loads(await ws.recv())["type"] == "reconnect_recorded"
        await ws.close()

    asyncio.run(scenario())
    row = next(r for r in _rows(log) if r.get("scenario") == "reconnect")
    assert row["reconnects_restored"] == 1
    assert row["reconnects_tried"] == 1, "a restored reconnect must also be counted as a try"
    assert row["source"] == "device"


def test_a_reconnect_that_did_not_restore_is_recorded_as_not_restored(tmp_path, served_app):
    """The row has to be able to say no, or it is a counter of attempts rather than of restores."""
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    app = create_app(Config(log_path=str(log)))
    server, port = served_app(app)

    async def scenario():
        ws = await _open(app, port, websockets)()
        await ws.send(json.dumps({"type": "reconnect", "restored": False}))
        assert json.loads(await ws.recv())["type"] == "reconnect_recorded"
        await ws.close()

    asyncio.run(scenario())
    row = next(r for r in _rows(log) if r.get("scenario") == "reconnect")
    assert row["reconnects_restored"] == 0
    assert row["reconnects_tried"] == 1


def test_the_heard_test_result_is_recorded_with_both_numbers(tmp_path, served_app):
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    app = create_app(Config(log_path=str(log)))
    server, port = served_app(app)

    async def scenario():
        ws = await _open(app, port, websockets)()
        await ws.send(json.dumps({"type": "heard", "correct": 7, "reference": 9}))
        assert json.loads(await ws.recv())["type"] == "heard_recorded"
        await ws.close()

    asyncio.run(scenario())
    row = next(r for r in _rows(log) if r.get("scenario") == "heard")
    assert (row["words_heard_correct"], row["words_reference"]) == (7, 9)


def test_an_over_long_text_message_is_refused_and_the_session_survives(tmp_path, served_app):
    """A page that sends 2001 characters gets an error, not a closed socket."""
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    app = create_app(Config(log_path=str(log)))
    server, port = served_app(app)

    async def scenario():
        ws = await _open(app, port, websockets)()
        await ws.send(json.dumps({"type": "text", "text": "x" * 2001}))
        first = json.loads(await ws.recv())
        assert first["type"] == "error" and "Invalid text length" in first["message"]
        # still usable: the same socket answers a normal turn
        await ws.send(json.dumps({"type": "text", "text": "Red Water, what did we decide?"}))
        kinds = []
        for _ in range(8):
            kinds.append(json.loads(await ws.recv())["type"])
            if "speak" in kinds:
                break
        assert "speak" in kinds, f"the session died after refusing one message: {kinds}"
        await ws.close()

    asyncio.run(scenario())
