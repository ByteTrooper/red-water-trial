"""Streaming recogniser; skipped when sherpa-onnx or its model is absent."""
import os
import wave
from pathlib import Path

import pytest

pytest.importorskip("sherpa_onnx", reason="pip install sherpa-onnx")

from redwater.stt import SherpaStt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AUDIO = ROOT / "evals" / "audio" / "speech_public_domain.wav"
MODEL = Path(os.environ.get("REDWATER_SHERPA_DIR",
                            ROOT / "models" / "sherpa-onnx-streaming-zipformer-en-20M-2023-02-17"))


@pytest.mark.skipif(not (AUDIO.exists() and MODEL.exists()), reason="audio or model not present")
def test_sherpa_hears_a_known_recording():
    with wave.open(str(AUDIO), "rb") as w:
        pcm, rate = w.readframes(w.getnframes()), w.getframerate()
    text = SherpaStt(str(MODEL)).transcribe(pcm, rate).lower()
    assert "country" in text and "ask not" in text, text
