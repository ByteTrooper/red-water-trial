"""What the voice backends send, without a key and without the network.

The demo's own voice is one HTTP call per reply, so the body is a contract: a wrong field or a
truncated speaker name breaks the demo voice at runtime and nothing offline would notice. These
pin the request each backend builds, and the two failures that must be loud rather than silent -
no key, and a backend name that does not exist.
"""
from __future__ import annotations

import base64
import json
import urllib.request

import pytest

from redwater import tts


class _Resp:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.payload


def test_an_unknown_voice_backend_says_which_ones_exist():
    with pytest.raises(ValueError) as err:
        tts.Tts.build("kazoo")
    assert "kazoo" in str(err.value)
    assert "sarvam_stream" in str(err.value)


def test_the_browser_is_a_voice_that_returns_nothing_to_play():
    """None means the page speaks it itself, which is the free path when the paid one runs out."""
    assert tts.Tts.build("browser").synthesize("hello") is None


def test_sarvam_without_a_key_refuses_instead_of_sending_an_empty_one(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with pytest.raises(RuntimeError) as err:
        tts.SarvamTts().synthesize("hello")
    assert "SARVAM_API_KEY" in str(err.value)


def test_the_sarvam_body_is_what_the_endpoint_expects(monkeypatch):
    seen = {}
    audio = base64.b64encode(b"RIFFfake").decode()

    def fake_urlopen(req, timeout=None):
        seen["request"] = req
        return _Resp(json.dumps({"audios": [audio]}).encode())

    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    data, mime = tts.SarvamTts().synthesize("x" * 900)
    body = json.loads(seen["request"].data)
    assert len(body["text"]) == 480, "the endpoint caps the text and a longer body is refused"
    assert body["target_language_code"] == "en-IN"
    assert body["model"] and body["speaker"], "the voice and the model are what make it sound right"
    assert seen["request"].get_header("Api-subscription-key") == "k"
    assert seen["request"].get_header("User-agent"), "the CDN in front of the API refuses urllib's default"
    assert (data, mime) == (b"RIFFfake", "audio/wav")


def test_the_streaming_voice_asks_the_streaming_endpoint_with_the_same_body(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["request"] = req
        return _Resp(b"chunk")

    monkeypatch.setenv("SARVAM_API_KEY", "k")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    voice = tts.SarvamStreamTts()
    with voice._open("hello there") as resp:
        assert resp.read() == b"chunk"
    assert seen["request"].full_url.endswith("/text-to-speech/stream")
    body = json.loads(seen["request"].data)
    assert body["text"] == "hello there"
    assert voice.streaming is True


def test_elevenlabs_without_a_key_refuses(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with pytest.raises(RuntimeError) as err:
        tts.ElevenLabsTts().synthesize("hello")
    assert "ELEVENLABS_API_KEY" in str(err.value)
