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
    groq_url, groq_model, groq_key = brain.LlmBrain.ENDPOINTS["groq"]
    sarvam_url, sarvam_model, sarvam_key = brain.LlmBrain.ENDPOINTS["sarvam"]

    assert groq_model == "openai/gpt-oss-120b", "llama-3.3-70b-versatile returns 404 now"
    assert sarvam_model == "sarvam-105b", "sarvam-m is retired"
    assert (groq_key, sarvam_key) == ("GROQ_API_KEY", "SARVAM_API_KEY")
    assert groq_url.startswith("https://api.groq.com/") and sarvam_url.startswith("https://api.sarvam.ai/")


def test_the_llm_model_can_be_overridden(monkeypatch):
    monkeypatch.setenv("REDWATER_LLM_MODEL", "some/newer-model")

    assert brain.LlmBrain("groq").model == "some/newer-model"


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

    reply = brain.LlmBrain("groq").respond("what did we decide?")

    assert reply.text, "the session must still answer, from the rules"
    assert "model unavailable" in reply.text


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
