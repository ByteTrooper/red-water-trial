"""The providers panel: every implementation is listed, and unavailable ones say why."""
from __future__ import annotations

from redwater import providers


def test_every_implementation_in_the_tree_is_listed():
    d = providers.describe(review=True)
    assert {"local", "deepgram", "sarvam", "sherpa", "vosk", "whispercpp", "injected"} <= {
        p["id"] for p in d["stt"]}
    assert {"browser", "piper", "espeak", "sarvam", "sarvam_stream", "elevenlabs"} <= {
        p["id"] for p in d["tts"]}
    assert {"rules", "ollama", "hosted"} <= {p["id"] for p in d["brain"]}


def test_every_unavailable_entry_carries_a_reason_and_a_cost():
    for review in (True, False):
        d = providers.describe(review)
        for entry in d["stt"] + d["tts"] + d["brain"]:
            assert entry["cost"], entry
            if not entry["available"]:
                assert entry["reason"], entry


def test_review_mode_says_so_rather_than_hiding_a_provider():
    d = providers.describe(review=True)
    hosted = next(p for p in d["brain"] if p["id"] == "hosted")
    assert hosted["available"] is False
    assert hosted["reason"].startswith("review mode blocks it")
    assert providers.reason_for("brain", "hosted", True).startswith("review mode blocks it")
    assert providers.reason_for("brain", "rules", True) is None
    assert providers.reason_for("tts", "browser", True) is None


def test_a_missing_package_is_named():
    reason = providers.reason_for("tts", "piper", review=False)
    assert reason and ("package not installed" in reason or "piper" in reason)


def test_unknown_choices_are_refused_with_their_name():
    assert providers.reason_for("stt", "nope", False) == "unknown stt: nope"
    assert providers.reason_for("nope", "local", False) == "unknown family: nope"
