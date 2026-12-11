"""Measure the local speech recogniser: how long it takes, and whether it is right.

This is the one part of the pipeline that runs on the device and cannot be faked, so
it gets its own measurement. It needs the `stt` extra and a short WAV:

    python scripts/measure_stt.py evals/audio/speech_public_domain.wav

Cold start includes loading the model, which happens once per process. Warm is what a
conversation actually pays, per utterance.
"""
from __future__ import annotations

import argparse
import json
import time
import wave
from pathlib import Path

from redwater.stt import LocalWhisper, local_available

REFERENCE = ("and so my fellow americans ask not what your country can do for you "
             "ask what you can do for your country")


def words(s: str) -> list[str]:
    return [w for w in "".join(c.lower() if c.isalnum() else " " for c in s).split() if w]


def word_accuracy(ref: str, hyp: str) -> float:
    a, b = words(ref), words(hyp)
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1,
                          d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
    return max(0.0, 100.0 * (len(a) - d[len(a)][len(b)]) / len(a))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="measure_stt", description=__doc__)
    ap.add_argument("wav", nargs="?", default="evals/audio/speech_public_domain.wav")
    ap.add_argument("--model", default="tiny.en")
    ap.add_argument("--reference", default=REFERENCE)
    ap.add_argument("--out", default="logs/stt-local.json")
    args = ap.parse_args(argv)

    ok, why = local_available()
    if not ok:
        print(f"cannot measure the local recogniser here: {why}")
        return 2
    if not Path(args.wav).exists():
        print(f"no such file: {args.wav}")
        return 2

    w = wave.open(args.wav, "rb")
    pcm = w.readframes(w.getnframes())
    rate = w.getframerate()
    seconds = w.getnframes() / rate

    stt = LocalWhisper(args.model)
    t0 = time.perf_counter()
    text = stt.transcribe(pcm, rate)
    cold_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    text2 = stt.transcribe(pcm, rate)
    warm_ms = (time.perf_counter() - t0) * 1000

    payload = {
        "model": args.model,
        "audio_s": round(seconds, 2),
        "cold_ms": round(cold_ms, 1),
        "warm_ms": round(warm_ms, 1),
        "ms_per_audio_second": round(warm_ms / seconds, 1),
        "transcript": text,
        "stable_across_runs": text == text2,
        "word_accuracy_pct": round(word_accuracy(args.reference, text), 1),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
