import numpy as np

from redwater.aec import Aec


def test_echo_is_removed_and_odd_frame_sizes_are_fine():
    rng = np.random.default_rng(1)
    far = (rng.standard_normal(16000 * 4) * 3000).astype("<i2")
    h = np.zeros(400)
    h[40], h[200] = 0.6, 0.3  # a delay and one reflection
    mic = np.convolve(far, h)[: len(far)].astype("<i2")
    a, out = Aec(), b""
    for i in range(0, len(far), 320):  # 20 ms frames, not a multiple of the block
        out += a.process(mic[i:i + 320].tobytes(), far[i:i + 320].tobytes())
    out = np.frombuffer(out, "<i2")[-16000:].astype(float)
    assert np.mean(out ** 2) < 0.01 * np.mean(mic[-16000:].astype(float) ** 2)


def test_browser_residual_filter_preserves_uncorrelated_speech():
    from redwater.aec import PlaybackGuard

    rng = np.random.default_rng(88)
    guard = PlaybackGuard()
    for _ in range(20):
        near, far = rng.integers(-5000, 5000, (2, 512), dtype="<i2")
        assert guard.process(near.tobytes(), far.tobytes()) == near.tobytes()


def test_browser_residual_filter_tracks_delay_without_muting_interruption():
    from redwater.aec import PlaybackGuard

    rng = np.random.default_rng(93)
    far = rng.integers(-6000, 6000, 512 * 32, dtype="<i2")
    near = rng.integers(-3200, 3200, 512, dtype="<i2")
    guard = PlaybackGuard()
    for frame in range(32):
        i = frame * 512
        start = i - (357 if frame < 16 else 1713)
        echo = np.pad(far, (2048, 0))[2048 + start:2048 + start + 512]
        mixed = echo + near if frame in (8, 19) else echo
        clean = guard.process(mixed.tobytes(), far[i:i+512].tobytes())
        estimate = np.frombuffer(clean, "<i2").astype(float)
        if frame in (8, 19):
            assert np.corrcoef(estimate, near)[0, 1] > 0.98
        else:
            assert np.max(np.abs(estimate)) < 2


def test_fractional_playback_delay_in_both_drift_directions():
    from redwater.aec import PlaybackGuard

    rng = np.random.default_rng(61)
    for size, ppm in ((320, 130), (512, -117), (4096, 38)):
        guard = PlaybackGuard()
        far = rng.integers(-7000, 7000, size * 30, dtype="<i2")
        clock = np.arange(len(far))
        echo = np.interp(clock * (1 + ppm / 1e6) - 205.5, clock, far, left=0)
        mic = np.rint(echo).astype("<i2")
        clean = b"".join(guard.process(mic[i:i+size].tobytes(), far[i:i+size].tobytes())
                         for i in range(0, len(far), size))
        assert len(clean) == len(mic) * 2
        assert np.sqrt(np.mean(np.frombuffer(clean, "<i2").astype(float) ** 2)) < 260


def test_clipped_echo_and_a_quiet_near_voice():
    from redwater.aec import PlaybackGuard
    from redwater.bargein import Detector, frame_rms

    rng = np.random.default_rng(173)
    far = rng.normal(0, 4800, 512 * 50).astype("<i2")
    echo = np.clip(np.pad(far, (131, 0))[:len(far)], -5500, 5500)
    near = rng.integers(-2500, 2500, size=512 * 8, dtype="<i2")
    for cut_in in (False, True):
        guard = PlaybackGuard()
        detector = Detector(warmup_boost=guard.WARMUP_BOOST)
        mic = echo.copy()
        if cut_in:
            mic[512 * 30:512 * 38] += near
        for i in range(0, len(far), 512):
            data = guard.process(mic[i:i + 512].tobytes(), far[i:i + 512].tobytes())
            event = detector.observe(frame_rms(data), True, i / 16)
            if event:
                assert cut_in and 30 * 32 <= event["detected_ms"] < 38 * 32
        assert len(detector.events) == int(cut_in)
