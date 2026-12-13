"""Python vs compiled Detector on the same frames. Skipped when the extension is absent."""
import random
import struct

import pytest

rc = pytest.importorskip("redwater_core")
from redwater.bargein import PyDetector, py_frame_rms  # noqa: E402


def _frames(rng, n):
    for _ in range(n):
        amp = rng.choice([0, 30, 150, 400, 2000, 9000, 20000, 32767])
        k = rng.choice([0, 1, 160, 320])
        yield struct.pack("<" + "h" * k, *[rng.randint(-amp, amp) for _ in range(k)])


def test_frame_rms_identical():
    rng = random.Random(1)
    for pcm in _frames(rng, 3000):
        assert rc.frame_rms(pcm) == py_frame_rms(pcm)
    assert rc.frame_rms(b"\x01") == py_frame_rms(b"\x01") == 0.0


@pytest.mark.parametrize("mode", ["before", "after"])
@pytest.mark.parametrize("seed", range(5))
def test_detector_identical(mode, seed):
    rng = random.Random(seed)
    kw = dict(mode=mode, threshold=rng.choice([0.01, 0.02, 0.05]),
              rise_frames=rng.choice([1, 2, 3]), hangover_frames=rng.choice([1, 3, 5]))
    py, rs = PyDetector(**kw), rc.Detector(**kw)
    playing, t, fired = True, 0.0, 0
    for pcm in _frames(rng, 1500):
        if rng.random() < 0.03:
            playing = not playing
        t += 20
        r = py_frame_rms(pcm)
        a, b = py.observe(r, playing, t), rs.observe(r, playing, t)
        assert a == b
        assert py.noise_floor == rs.noise_floor
        fired += a is not None
    assert py.events == rs.events
    assert fired > 0 or mode == "after"  # the sweep must exercise the firing path


def test_onset_guard_resets_on_each_reply():
    for cls in (PyDetector, rc.Detector):
        detector = cls(warmup_frames=3, warmup_boost=2.0, rise_frames=1)
        for _ in range(2):
            for i in range(12):
                detector.observe(0.001, False, i * 20)
            for i in range(3):
                assert detector.observe(0.03, True, 240 + i * 20) is None
            assert detector.observe(0.03, True, 300)["t_ms"] == 300
