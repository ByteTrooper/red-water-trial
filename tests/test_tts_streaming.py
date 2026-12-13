"""The streaming voice: the page gets its first audio before the clip is finished.

Sarvam's REST endpoint answers only when the whole clip exists. Its streaming endpoint
hands back audio while it is still being made, so the server forwards chunks and the page
starts on the first one. Both paths are tested here without a network or an audio device.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from redwater import tts as tts_mod

pytest.importorskip("fastapi")
pytest.importorskip("websockets")

CHUNKS = [b"\xff\xf3chunk-one", b"\xff\xf3chunk-two", b"\xff\xf3chunk-three"]


class _FakeResponse:
    def __init__(self, chunks):
        self._chunks = list(chunks)
        self.headers = {"Content-Type": "audio/mpeg"}

    def read(self, size: int = -1):
        return self._chunks.pop(0) if self._chunks else b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_the_stream_yields_audio_in_the_order_it_arrives(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setattr(tts_mod.urllib.request, "urlopen", lambda *a, **k: _FakeResponse(CHUNKS))

    voice = tts_mod.SarvamStreamTts()
    got = list(voice.synthesize_stream("hello"))

    assert [chunk for chunk, _ in got] == CHUNKS
    assert {mime for _, mime in got} == {"audio/mpeg"}
    assert voice.streaming is True


def test_the_whole_clip_is_still_available_for_callers_that_want_it(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setattr(tts_mod.urllib.request, "urlopen", lambda *a, **k: _FakeResponse(CHUNKS))

    audio = tts_mod.SarvamStreamTts().synthesize("hello")

    assert audio == (b"".join(CHUNKS), "audio/mpeg")


def test_a_streaming_voice_is_selected_by_env_and_is_not_the_default(monkeypatch):
    assert tts_mod.Tts.build("browser").name == "browser"
    assert tts_mod.Tts.build("sarvam").name == "sarvam"
    assert not getattr(tts_mod.Tts.build("sarvam"), "streaming", False), \
        "the REST path stays the default when Sarvam is chosen"
    assert tts_mod.Tts.build("sarvam_stream").name == "sarvam_stream"


def test_the_server_forwards_chunks_and_ends_the_stream(monkeypatch, served_app, tmp_path):
    """speak(stream) -> audio_chunk... -> audio_end, and the page can play the first one."""
    import websockets

    from redwater.config import Config
    from redwater.server import create_app

    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setattr(tts_mod.SarvamStreamTts, "_open",
                        lambda self, text: _FakeResponse(CHUNKS))
    monkeypatch.setenv("REDWATER_TTS", "sarvam_stream")

    cfg = Config(tts="sarvam_stream", log_path=str(tmp_path / "metrics.jsonl"))
    _, port = served_app(create_app(cfg))

    async def run():
        seen = []
        async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as ws:
            await ws.send(json.dumps({"type": "hello", "mode": "after", "client_id": "c-stream"}))
            await ws.recv()
            await ws.send(json.dumps({"type": "text", "text": "Red Water, what did we decide?"}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
                seen.append(msg)
                if msg.get("type") == "audio_end":
                    break
        return seen

    seen = asyncio.run(run())
    kinds = [m["type"] for m in seen]
    speaks = [m for m in seen if m["type"] == "speak"]
    chunks = [m for m in seen if m["type"] == "audio_chunk"]

    assert speaks, kinds
    assert speaks[0].get("stream") is True
    assert speaks[0].get("audio"), "the first chunk must ride on the speak event"
    assert speaks[0].get("mime") == "audio/mpeg"
    assert chunks, "the rest of the audio must follow as chunks"
    assert kinds[-1] == "audio_end", kinds
