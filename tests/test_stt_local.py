"""The local recogniser, if it is installed.

Skipped when `faster-whisper` is absent, so `make check` works on a bare clone. When
it is installed this is the only test that proves the device can hear at all.
"""
from pathlib import Path

import pytest

faster_whisper = pytest.importorskip("faster_whisper", reason="pip install -e '.[stt]'")

from redwater.stt import LocalWhisper  # noqa: E402

AUDIO = Path(__file__).resolve().parent.parent / "evals" / "audio" / "speech_public_domain.wav"


@pytest.mark.skipif(not AUDIO.exists(), reason="sample audio not present")
def test_local_whisper_hears_a_known_recording():
    import wave

    with wave.open(str(AUDIO), "rb") as w:
        pcm = w.readframes(w.getnframes())
        rate = w.getframerate()
    text = LocalWhisper("tiny.en").transcribe(pcm, rate).lower()
    assert "country" in text and "ask not" in text, text
