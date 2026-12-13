"""Reading the clips the same way for both stacks: 16 kHz mono, 20 ms frames."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

FRAME_MS = 20
RATE = 16000


def load_pcm(path: str | Path) -> bytes:
    data, rate = sf.read(str(path), dtype="int16", always_2d=False)
    if data.ndim > 1:
        data = data.mean(axis=1).astype(np.int16)
    if rate != RATE:
        raise SystemExit(f"{path}: {rate} Hz, expected {RATE} Hz (clips are converted on creation)")
    return data.tobytes()


def frames(pcm: bytes, frame_ms: int = FRAME_MS, rate: int = RATE) -> list[bytes]:
    step = int(rate * frame_ms / 1000) * 2  # bytes per frame, 16-bit mono
    return [pcm[i:i + step] for i in range(0, len(pcm) - step + 1, step)]


def speech_end_ms(pcm: bytes, rate: int = RATE, frame_ms: int = FRAME_MS,
                  floor: float = 0.006) -> float:
    """Where the last speech actually is in the clip, in ms from its start.

    The measured clock starts here for both stacks, so a clip's trailing silence is not
    counted as time the stack spent thinking.
    """
    step = int(rate * frame_ms / 1000)
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    last = 0
    for i in range(0, len(a) - step + 1, step):
        chunk = a[i:i + step]
        rms = float(np.sqrt(np.mean(chunk * chunk)))
        if rms > floor:
            last = i + step
    return last / rate * 1000
