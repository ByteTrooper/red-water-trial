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
