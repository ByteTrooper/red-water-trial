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


def test_local_server_preserves_explicit_blas_limit(monkeypatch, tmp_path):
    import os

    from redwater.config import Config
    from redwater.server import create_app

    cfg = Config(log_path=str(tmp_path / "cpu.jsonl"))
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    create_app(cfg)
    assert os.environ["OPENBLAS_NUM_THREADS"] == "1"
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "3")
    create_app(cfg)
    assert os.environ["OPENBLAS_NUM_THREADS"] == "3"


def test_timestamps_only_skipped_for_short_confirmed_cut_ins():
    from unittest.mock import Mock

    recogniser = LocalWhisper()
    recogniser._model = model = Mock()
    model.transcribe.return_value = ([], None)
    recogniser.transcribe(bytes(16000))
    recogniser.transcribe(bytes(64000), interrupted=True)
    recogniser.transcribe(bytes(64002), interrupted=True)
    opts = [call.kwargs for call in model.transcribe.call_args_list]
    assert [o["without_timestamps"] for o in opts] == [False, True, False]
    assert all(o["vad_filter"] and "hotwords" not in o for o in opts)
