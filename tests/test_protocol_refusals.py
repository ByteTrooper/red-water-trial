"""What the server does with a message it should not accept.

A reviewer pokes a socket with a malformed frame, and the interesting question is not
whether it is refused but whether the connection and the conversation survive it. Every
case here checks both: the refusal is reported, and the next good turn still works.
"""
from __future__ import annotations

import asyncio
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("websockets")


def _app(tmp_path, served_app):
    from redwater.config import Config
    from redwater.server import create_app

    app = create_app(Config(log_path=str(tmp_path / "metrics.jsonl")))
    return served_app(app)


async def _ready(ws):
    await ws.send(json.dumps({"type": "hello", "mode": "after"}))
    while json.loads(await asyncio.wait_for(ws.recv(), 10))["type"] != "ready":
        continue


async def _until_speak(ws) -> list[str]:
    kinds = []
    while "speak" not in kinds:
        kinds.append(json.loads(await asyncio.wait_for(ws.recv(), 10))["type"])
    return kinds


def test_a_broken_audio_frame_is_refused_and_the_session_survives(tmp_path, served_app):
    _, port = _app(tmp_path, served_app)

    async def drive():
        import websockets

        async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
            await _ready(ws)
            await ws.send(json.dumps({"type": "audio", "pcm": "not base64 at all!!",
                                      "playing": False, "t": 10.0}))
            first = json.loads(await asyncio.wait_for(ws.recv(), 5))
            assert first["type"] == "error" and "audio" in first["message"].lower()
            # an odd number of bytes is the other shape of the same refusal
            await ws.send(json.dumps({"type": "audio", "pcm": "AAAA", "playing": False,
                                      "t": 20.0}))
            assert json.loads(await asyncio.wait_for(ws.recv(), 5))["type"] == "error"
            await ws.send(json.dumps({"type": "text", "text": "Red Water, what did we decide?"}))
            assert "speak" in await _until_speak(ws), "the conversation must survive a bad frame"

    asyncio.run(drive())


def test_a_text_message_that_is_too_long_is_refused(tmp_path, served_app):
    _, port = _app(tmp_path, served_app)

    async def drive():
        import websockets

        async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
            await _ready(ws)
            await ws.send(json.dumps({"type": "text", "text": "x" * 2001}))
            ev = json.loads(await asyncio.wait_for(ws.recv(), 5))
            assert ev["type"] == "error" and "length" in ev["message"].lower()
            await ws.send(json.dumps({"type": "text", "text": "Red Water, summarise the meeting"}))
            assert "speak" in await _until_speak(ws)

    asyncio.run(drive())


def test_an_unknown_message_type_does_not_close_the_socket(tmp_path, served_app):
    _, port = _app(tmp_path, served_app)

    async def drive():
        import websockets

        async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
            await _ready(ws)
            await ws.send(json.dumps({"type": "nonsense_from_the_future", "x": 1}))
            await ws.send(json.dumps({"type": "text", "text": "Red Water, summarise the meeting"}))
            assert "speak" in await _until_speak(ws)

    asyncio.run(drive())
