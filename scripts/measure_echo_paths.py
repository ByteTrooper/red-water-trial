"""Paired synthetic playback and double-talk trials using the bundled speech set."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from redwater.aec import PlaybackGuard
from redwater.bargein import Detector, frame_rms
from scripts.check_echo import pcm
from scripts.measure_eval_set import SET_DIR, read_wav

FRAME = 512
RATE = 16000


def speech(path):
    if path.suffix == ".flac":
        from scripts.check_speech import load

        data = load(path)
        return data / np.sqrt(np.mean(data ** 2))
    samples, rate, _ = read_wav(path)
    assert rate == RATE
    data = np.frombuffer(samples, "<i2").astype(float)
    return data / np.sqrt(np.mean(data ** 2))


def pair(far, near, rng, trial, mode, soft=False):
    """The only difference between twins is the injected near-end utterance."""
    far = np.resize(far, 5 * RATE) * rng.uniform(.043, .080)
    t = np.arange(len(far))
    delay = rng.uniform(70, 1460)
    drift = rng.choice([-1, 1]) * rng.uniform(50, 220) / 1e6
    pos = t * (1 + drift) - delay
    if mode == "change":
        pos[t >= 2 * RATE] -= rng.uniform(-48, 280)
    echo = np.interp(pos, t, far, left=0)
    echo += rng.uniform(.15, .5) * np.interp(pos - rng.uniform(90, 265), t, far, left=0)
    if mode == "change":
        echo += .15 * np.interp(pos - rng.uniform(270, 510), t, far, left=0)
        echo = np.clip(echo, -.21, .21)
    if mode == "isolated":
        echo.fill(0)
    mic = echo + rng.normal(0, rng.uniform(.001, .005), len(t))
    # Trim leading quiet to the first energetic 10 ms block.
    near = near * (.04 if (trial // 4) % 2 else .065) * (.5 if soft else 1.)
    rms = np.sqrt(np.mean(near[:len(near) // 160 * 160].reshape(-1, 160) ** 2, axis=1))
    first = np.flatnonzero(rms >= .02)[0] * 160
    near = near[first:first + RATE]
    start = (160, 800, 1950, 2750)[trial % 4] * 16
    mixed = mic.copy()
    mixed[start:start + len(near)] += near
    return far, mic, mixed, start, start + len(near)


def trigger(far, mic, timings, guard_factory=PlaybackGuard):
    guard = guard_factory()
    detector = Detector(warmup_boost=getattr(guard, "WARMUP_BOOST", 3.0))
    for i in range(0, len(far) - FRAME + 1, FRAME):
        data, ref = pcm(mic[i:i+FRAME]), pcm(far[i:i+FRAME])
        begin = perf_counter_ns()
        filtered = guard.process(data, ref)
        timings.append((perf_counter_ns() - begin) / 1e6)
        if detector.observe(frame_rms(filtered), True, i / 16):
            return i + FRAME
    return None


def percentile(values, q):
    return round(sorted(values)[math.ceil(len(values) * q) - 1], 3) if values else None


def evaluate(seed, mode, guard_factory=PlaybackGuard, *, corpus=None, soft=False):
    paths = sorted(corpus.rglob("*.flac")) if corpus else sorted(SET_DIR.glob("synth-*.wav"))
    if len(paths) < 2:
        raise ValueError("Missing speech set")
    rng = np.random.default_rng(seed)
    rng.shuffle(paths)
    pairs = list(zip(paths[:48], paths[48:96])) if corpus else list(zip(paths, paths[-1:] + paths[:-1]))
    if corpus and len(pairs) != 48:
        raise ValueError("Use a clean test set with at least 96 recordings")
    timings, lags = [], []
    false = early = ambiguous = 0
    for index, (far_path, near_path) in enumerate(pairs):
        twin = pair(speech(far_path), speech(near_path), rng, index, mode, soft)
        far, quiet, mixed, start, end = twin
        alone = trigger(far, quiet, timings, guard_factory)
        stop = trigger(far, mixed, timings, guard_factory)
        false += alone is not None
        if stop is None or stop > end:
            continue
        if stop <= start:
            early += 1
        elif alone is not None and alone <= stop:
            ambiguous += 1
        else:
            lags.append((stop - start) / 16)
    return dict(paths=len(pairs), false=false, early=early, ambiguous=ambiguous,
                detected=len(lags), within_200ms=sum(t <= 200 for t in lags),
                p50_trigger_ms=percentile(lags, .50), p95_trigger_ms=percentile(lags, .95),
                frames=len(timings), p50_filter_ms=percentile(timings, .50),
                p95_filter_ms=percentile(timings, .95))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6173)
    parser.add_argument("--corpus", type=Path, help="LibriSpeech test-clean directory")
    parser.add_argument("--soft", action="store_true", help="Halve the near-end amplitude")
    args = parser.parse_args()
    for mode in ("isolated", "drift", "change"):
        print(mode, args.seed, evaluate(args.seed, mode, corpus=args.corpus, soft=args.soft), flush=True)


if __name__ == "__main__":
    main()
