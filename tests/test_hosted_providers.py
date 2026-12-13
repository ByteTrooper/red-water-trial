"""The hosted providers, pinned to models that answer.

Every id here was checked with a live call on 2026-12-12. They rot: the Groq model this
code used to name returns 404, Sarvam's old TTS model is retired and its successor rejects
the old speaker name, and the ElevenLabs default voice is a library voice a free key is
refused. These tests hold the working ids in place and prove each one can be overridden
without editing code.
"""
from __future__ import annotations

import json

from redwater import brain, tts


def test_the_llm_endpoints_name_models_that_exist():
    groq_url, groq_model, groq_key = brain.HostedBrain.ENDPOINTS["groq"]
    sarvam_url, sarvam_model, sarvam_key = brain.HostedBrain.ENDPOINTS["sarvam"]

    assert groq_model == "openai/gpt-oss-120b", "llama-3.3-70b-versatile returns 404 now"
    assert sarvam_model == "sarvam-105b", "sarvam-m is retired"
    assert (groq_key, sarvam_key) == ("GROQ_API_KEY", "SARVAM_API_KEY")
    assert groq_url.startswith("https://api.groq.com/") and sarvam_url.startswith("https://api.sarvam.ai/")


def test_the_llm_model_can_be_overridden(monkeypatch):
    monkeypatch.setenv("REDWATER_LLM_MODEL", "some/newer-model")

    assert brain.HostedBrain(provider="groq").model == "some/newer-model"


def test_a_reply_with_no_content_falls_back_instead_of_crashing(monkeypatch):
    """A reasoning model can spend its whole budget thinking and return null content."""
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": None,
                                                        "reasoning_content": ""}}]}).encode()

    monkeypatch.setattr(brain.urllib.request, "urlopen", lambda *a, **k: _Resp())

    reply = brain.HostedBrain(provider="groq").respond("what did we decide?")

    assert reply.text, "the session must still answer, from the rules"
    assert reply.fallback == "error", "an empty completion is a failure, not an answer"


def test_sarvam_tts_uses_the_current_model_and_a_speaker_it_accepts():
    voice = tts.SarvamTts()

    assert voice.model == "bulbul:v3", "bulbul:v2 is retired"
    assert voice.speaker == "priya", "the v3 speaker list does not include the old names"


def test_sarvam_and_elevenlabs_can_be_overridden(monkeypatch):
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER", "aditya")
    monkeypatch.setenv("ELEVENLABS_VOICE", "voice-id-from-a-paid-plan")

    assert tts.SarvamTts().model == "bulbul:v4"
    assert tts.SarvamTts().speaker == "aditya"
    assert tts.ElevenLabsTts().voice == "voice-id-from-a-paid-plan"


def test_the_elevenlabs_default_is_a_premade_voice():
    """A free key is refused the library voices, so the default must not be one."""
    assert tts.ElevenLabsTts().voice == "EXAVITQu4vr4xnSDxMaL"


def test_deepgram_gets_the_audio_as_the_body_not_a_form_field(monkeypatch):
    """Sent as a multipart file, Deepgram answers 400 'corrupt or unsupported data'."""
    import urllib.request

    from redwater import stt

    seen = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"results": {"channels": [{"alternatives": [{"transcript": " hi "}]}]}}'

    def fake_urlopen(req, timeout=None):
        seen["request"] = req
        return _Resp()

    monkeypatch.setenv("DEEPGRAM_API_KEY", "k")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert stt.DeepgramStt().transcribe(b"\x00\x00" * 800) == "hi"
    req = seen["request"]
    assert req.get_header("Content-type") == "audio/wav"
    assert req.data[:4] == b"RIFF", "the body must be a wav, not a form field"
    assert req.get_header("User-agent"), "a CDN in front of the API refuses urllib's default agent"


def test_the_llm_call_names_itself(monkeypatch):
    """Groq sits behind a CDN that answers 403 'error code: 1010' to urllib's default agent."""
    import urllib.request

    seen = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()

    def fake_urlopen(req, timeout=None):
        seen["request"] = req
        return _Resp()

    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    brain.HostedBrain(provider="groq").respond("what did we decide?")

    assert seen["request"].get_header("User-agent"), "the CDN refuses urllib's default agent"

    assert seen["request"].get_header("User-agent")


def test_a_speaker_the_model_does_not_have_is_refused_at_startup(monkeypatch):
    """Otherwise the first reply fails and the page drops to the browser voice, silently."""
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER", "priya")

    try:
        tts.SarvamTts()
    except ValueError as exc:
        message = str(exc)
    else:  # pragma: no cover - the assertion below is the point
        raise AssertionError("bulbul:v4-flash has no speaker called priya, and must say so")

    assert "priya" in message
    assert "SARVAM_TTS_SPEAKER" in message
    assert "_en_conversational" in message, "the error should name voices that do work"


def test_a_speaker_the_model_does_have_is_accepted(monkeypatch):
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER", "amelia_en_conversational")

    assert tts.SarvamTts().speaker == "amelia_en_conversational"


def test_the_default_voice_is_unchanged():
    assert tts.SarvamTts().model == "bulbul:v3"
    assert tts.SarvamTts().speaker == "priya"
