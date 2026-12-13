"""Replay the same synthetic echo paths with and without a playback reference."""
import wave
from pathlib import Path

import numpy as np

from redwater.aec import PlaybackGuard
from redwater.bargein import Detector, frame_rms

SAMPLES = Path(__file__).resolve().parents[1] / "showcase" / "samples"


def voice(index):
    with wave.open(str(next(SAMPLES.glob(f"{index}-*.wav")))) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 16000)
        signal = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(float)
    return signal * (0.06 / np.sqrt(np.mean(signal ** 2)))


def pcm(x):
    return (32767 * np.clip(x, -1, 1)).astype("<i2").tobytes()


def replay(far, near, delay, reflection, enabled, drift_ppm=0):
    guard = PlaybackGuard()
    detector = Detector(warmup_boost=getattr(guard, "WARMUP_BOOST", 3.0)) if enabled else Detector()
    mic = np.pad(far, (delay, 0))[:len(far)]
    mic += reflection * np.pad(mic, (180, 0))[:len(far)]
    if drift_ppm:
        x = np.arange(len(mic))
        mic = np.interp(x * (1 + drift_ppm / 1e6), x, mic)
    mic += np.random.default_rng(17).normal(0, 0.002, len(mic))
    if near is not None:
        mic[16000:16000 + len(near)] += near
    for i in range(0, len(far) - 511, 512):
        data = pcm(mic[i:i + 512])
        if enabled:
            data = guard.process(data, pcm(far[i:i + 512]))
        if detector.observe(frame_rms(data), True, i / 16):
            return (i + 512) / 16
    return None


def main():
    print("Initial paths")
    evaluate(voice(1), (2, 3, 4), (160, 640, 1440), (0., 0.22))
    print("Stronger reflections")
    evaluate(voice(3)[:40000], (2,), (93, 388, 913, 1337, 1810), (0.12, 0.33, 0.5))
    print("Separate clock mismatch replay, +100 ppm")
    evaluate(voice(4)[:48000], (3, 5), (253, 777, 1503), (0.18, 0.4), 100)


def evaluate(near, indices, delays, reflections, drift_ppm=0):
    for enabled in (False, True):
        false = hits = total = 0
        for index in indices:
            far = voice(index)
            for delay in delays:
                for reflection in reflections:
                    total += 1
                    false += replay(far, None, delay, reflection, enabled, drift_ppm) is not None
                    stop = replay(far, near, delay, reflection, enabled, drift_ppm)
                    hits += stop is not None and 1000 < stop <= 1000 + len(near) / 16
        print(f"reference={enabled}: false stops {false}/{total}, stops during cut-in clip {hits}/{total}")


if __name__ == "__main__":
    main()
