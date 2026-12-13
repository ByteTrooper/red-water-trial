"""What could sit behind each of the three selectors, and whether it works here.

The page shows every implementation in this tree, not only the one that is switched on.
Nothing is hidden because it does not work: each entry says whether it is available on
this server and, when it is not, why, in the server's own words. A dead provider must
never look like a working one.

Costs are the ones COSTS.md records for the trial: free tiers and credits, nothing bought.
"""
from __future__ import annotations

import importlib.util
import os
import shutil

from redwater.stt import local_available

REVIEW_BLOCK = ("review mode blocks it: audio and text stay on the review server, "
                "so a hosted provider cannot be used here")


def _package(module: str) -> str | None:
    if importlib.util.find_spec(module) is None:
        return f"package not installed: {module}"
    return None


def _key(variable: str) -> str | None:
    if not os.environ.get(variable):
        return f"no key configured: {variable} is unset"
    return None


def _first(*checks) -> str | None:
    for reason in checks:
        if reason:
            return reason
    return None


def _binary(*names: str) -> str | None:
    for name in names:
        if shutil.which(name):
            return None
    return "not supported on this host: no " + " or ".join(names) + " on PATH"


def _entry(identifier: str, label: str, cost: str, reason: str | None, default=False) -> dict:
    return {"id": identifier, "label": label, "cost": cost, "default": default,
            "available": reason is None, "reason": reason or ""}


def recognisers(review: bool) -> list[dict]:
    ok, why = local_available()
    return [
        _entry("local", "faster-whisper tiny.en (int8, CPU)", "$0, runs on this server",
               None if ok else why, default=True),
        _entry("deepgram", "Deepgram (hosted)", "free credit, COSTS.md",
               _first(REVIEW_BLOCK if review else None, _key("DEEPGRAM_API_KEY"))),
        _entry("sarvam", "Sarvam (hosted, Indian English)", "free credits, COSTS.md",
               _first(REVIEW_BLOCK if review else None, _key("SARVAM_API_KEY"))),
        _entry("sherpa", "sherpa-onnx (streaming, ARM-friendly)", "$0, local",
               _package("sherpa_onnx")),
        _entry("vosk", "Vosk (ARM-friendly)", "$0, local", _package("vosk")),
        _entry("whispercpp", "whisper.cpp (ARM-friendly)", "$0, local", _package("whispercpp")),
        _entry("injected", "Injected transcript (replay and tests only)", "$0",
               "test harness only: the transcript is supplied with the audio"),
    ]


def voices(review: bool) -> list[dict]:
    return [
        _entry("browser", "The browser's own voice (Web Speech API)", "$0",
               None, default=True),
        _entry("piper", "Piper (offline neural voice, on this server)", "$0, local",
               _package("piper")),
        _entry("espeak", "eSpeak NG (offline, on this server)", "$0, local",
               _binary("espeak-ng", "espeak")),
        _entry("sarvam", "Sarvam (hosted, Indian English)", "free credits, COSTS.md",
               _first(REVIEW_BLOCK if review else None, _key("SARVAM_API_KEY"))),
        _entry("sarvam_stream", "Sarvam streaming (hosted)", "free credits, COSTS.md",
               _first(REVIEW_BLOCK if review else None, _key("SARVAM_API_KEY"))),
        _entry("elevenlabs", "ElevenLabs (hosted)", "free tier, 10k characters a month",
               _first(REVIEW_BLOCK if review else None, _key("ELEVENLABS_API_KEY"))),
    ]


def brains(review: bool) -> list[dict]:
    return [
        _entry("rules", "Rules on this server (deterministic, no model)", "$0",
               None, default=True),
        _entry("ollama", "Ollama on this server (local model)", "$0, your own machine",
               _first(REVIEW_BLOCK if review else None,
                      "no local Ollama server is reachable from this host")),
        _entry("hosted", "Hosted model over an OpenAI-compatible API", "free tier, COSTS.md",
               _first(REVIEW_BLOCK if review else None,
                      _first(_key("GROQ_API_KEY"), _key("SARVAM_API_KEY")))),
    ]


def describe(review: bool) -> dict:
    return {"review": review, "stt": recognisers(review), "tts": voices(review),
            "brain": brains(review)}


def reason_for(family: str, identifier: str, review: bool) -> str | None:
    """Why this choice cannot be used here, or None when it can be tried."""
    groups = {"stt": recognisers, "tts": voices, "brain": brains}
    if family not in groups:
        return f"unknown family: {family}"
    for entry in groups[family](review):
        if entry["id"] == identifier:
            return None if entry["available"] else entry["reason"]
    return f"unknown {family}: {identifier}"
