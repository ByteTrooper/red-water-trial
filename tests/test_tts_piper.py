"""Local Piper voice: skipped when piper or the voice file is absent."""
import io
import os
import wave
from pathlib import Path

import pytest

pytest.importorskip("piper", reason="pip install -e '.[tts]'")
from redwater.tts import Tts  # noqa: E402

MODEL = Path(os.environ.get("REDWATER_PIPER_MODEL", "models/en_US-lessac-low.onnx"))


@pytest.mark.skipif(not MODEL.exists(), reason="piper voice not downloaded")
def test_piper_returns_playable_wav():
    audio, mime = Tts.build("piper").synthesize("Stopping now.")
    assert mime == "audio/wav"
    with wave.open(io.BytesIO(audio)) as w:
        assert w.getnframes() / w.getframerate() > 0.3
