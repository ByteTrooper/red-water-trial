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
