"""Stop reply has to stop the sound and stop the making of it.

Measured on the live page before this existed: pressing Stop three seconds into a reply
left the audio playing for another sixteen seconds. The page said "Reply stopped" while
the server kept generating chunks and the page kept scheduling them, so the stop was
cosmetic. Two halves, so the checks come in pairs: the server stops sending, and the page
drops anything that still arrives.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("websockets")

COPIES = ("showcase/js/voice.js", "extras/showcase/js/voice.js")
CHUNKS = 24


class SlowStreamingVoice:
    """A voice that takes about a second to arrive, so a stop lands in the middle of it."""

    name = "fake_stream"
    streaming = True

    def __init__(self, delay: float = 0.05):
        self.delay = delay
        self.yielded = 0
        self.finished = 0

    def synthesize_stream(self, text, chunk_size: int = 8192):
        for i in range(CHUNKS):
            time.sleep(self.delay)
            self.yielded += 1
            yield b"\xff\xf3" + bytes([i]) * 8, "audio/mpeg"
        self.finished += 1

    def synthesize(self, text):
        blob = b"".join(chunk for chunk, _ in self.synthesize_stream(text))
        return (blob, "audio/mpeg") if blob else None


def _app(tmp_path, served_app, voice):
    from redwater.config import Config
    from redwater.server import create_app

    app = create_app(Config(log_path=str(tmp_path / "metrics.jsonl")))
    app.state.tts = voice          # the socket picks this up when it connects
    return served_app(app)


async def _drive(port: int, *, stop_after: float = 0.15):
    import websockets

    async with websockets.connect(f"ws://127.0.0.1:{port}/ws", open_timeout=10) as ws:
        await ws.send(json.dumps({"type": "hello", "mode": "after", "persona": "secretary",
                                  "client_id": "stop-test"}))
        while True:
            if json.loads(await asyncio.wait_for(ws.recv(), 10))["type"] == "ready":
                break
        await ws.send(json.dumps({"type": "text", "text": "Red Water, what is a photodiode?"}))
        turn, before = None, 0
        while turn is None:
            ev = json.loads(await asyncio.wait_for(ws.recv(), 10))
            if ev["type"] == "speak" and ev.get("stream"):
                turn = ev.get("turn")
            elif ev["type"] == "audio_chunk":
                before += 1
        deadline = time.monotonic() + stop_after
        while time.monotonic() < deadline:        # a few chunks have been sent by now
            ev = json.loads(await asyncio.wait_for(ws.recv(), 10))
            if ev["type"] == "audio_chunk":
                before += 1
        await ws.send(json.dumps({"type": "stop", "t": 1.0}))
        stopped_at = time.monotonic()
        after = []
        while True:
            ev = json.loads(await asyncio.wait_for(ws.recv(), 10))
            after.append(ev)
            if ev["type"] == "audio_end":
                break
        return turn, before, after, time.monotonic() - stopped_at


def test_a_stop_stops_the_reply_on_the_wire(tmp_path, served_app):
    voice = SlowStreamingVoice()
    _, port = _app(tmp_path, served_app, voice)

    turn, before, after, elapsed = asyncio.run(_drive(port))

    assert voice.finished == 0, "the voice was still generating the whole answer after a stop"
    assert voice.yielded < CHUNKS, "generation has to be cancelled, not run to completion"
    end = after[-1]
    assert end["type"] == "audio_end" and end.get("turn") == turn, (
        "the turn is closed on the wire even when it was cut short")
    late = [e for e in after if e["type"] == "audio_chunk" and e.get("turn") == turn]
    # A chunk already in the socket buffer when the stop was sent still arrives; the page
    # drops it, which is the other half of this fix. What must not happen is the server
    # carrying on: at most the one chunk being produced when the stop landed.
    assert len(late) <= before + 1, f"{len(late)} chunks arrived after a stop that landed at {before}"
    assert elapsed < 0.6, f"the reply took {elapsed:.2f}s to close after the stop"


def test_a_streamed_reply_still_reports_its_timing(tmp_path, served_app):
    """The panel's "Server processing" number needs a turn_timing, which a streamed reply
    never sent: the voice stage was unknown, so the whole panel stayed blank."""
    voice = SlowStreamingVoice(delay=0.0)
    _, port = _app(tmp_path, served_app, voice)

    async def drive():
        import websockets

        async with websockets.connect(f"ws://127.0.0.1:{port}/ws", open_timeout=10) as ws:
            await ws.send(json.dumps({"type": "hello", "mode": "after", "persona": "secretary",
                                      "client_id": "timing-test"}))
            seen = []
            ready = False
            while not ready:
                ev = json.loads(await asyncio.wait_for(ws.recv(), 10))
                seen.append(ev)
                ready = ev["type"] == "ready"
            await ws.send(json.dumps({"type": "text",
                                      "text": "Red Water, what is a photodiode?"}))
            while True:
                ev = json.loads(await asyncio.wait_for(ws.recv(), 10))
                seen.append(ev)
                if ev["type"] == "turn_timing":
                    return seen
                if ev["type"] == "audio_end":
                    return seen

    seen = asyncio.run(drive())

    timing = [e for e in seen if e["type"] == "turn_timing"]
    assert timing, "a streamed reply must still send turn_timing"
    assert timing[0]["tts_ms"] is not None, "the voice stage is the time to the first chunk"
    assert timing[0]["total_ms"] > 0


def test_the_page_drops_a_chunk_that_belongs_to_a_stopped_reply():
    for rel in COPIES:
        text = Path(rel).read_text()
        assert "function enqueueChunk(b64,turn)" in text, rel
        assert "turn!==reply||replyEpoch!==epoch" in text, rel
        assert "function streamEnded(turn)" in text, rel


def test_the_page_tells_the_server_to_stop_generating():
    for rel in COPIES:
        text = Path(rel).read_text()
        stop = text.index("function stopReply()")
        body = text[stop:stop + 400]
        assert "stopAudio()" in body, rel
        assert "send('stop')" in body, rel
