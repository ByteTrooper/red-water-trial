"""Echo cancellation from the device's own playback signal (the reference).

Partitioned-block frequency-domain NLMS: learns the speaker->mic path (up to
P*B samples of delay and tail) and subtracts the predicted echo from the mic.
Linear only: no residual-echo suppressor, no clock-drift tracking.
"""
from __future__ import annotations

import numpy as np


class Aec:
    def __init__(self, block: int = 256, parts: int = 8, mu: float = 0.5):
        self.B, self.P, self.mu = block, parts, mu
        self.W = np.zeros((parts, block + 1), complex)
        self.X = np.zeros((parts, block + 1), complex)
        self.prev = np.zeros(block)
        self.pow = np.full(block + 1, 1e-3)
        self._m, self._r = bytearray(), bytearray()
        self.conv, self.latched = 0.0, False

    def block(self, mic: np.ndarray, ref: np.ndarray) -> np.ndarray:
        """One block of B float samples (-1..1) each. Returns the mic with echo removed."""
        B = self.B
        self.X = np.roll(self.X, 1, axis=0)
        self.X[0] = np.fft.rfft(np.concatenate([self.prev, ref]))
        self.prev = ref.copy()
        y = np.fft.irfft((self.W * self.X).sum(0))[B:]
        e = mic - y
        self.pow = 0.9 * self.pow + 0.1 * np.abs(self.X[0]) ** 2
        # ponytail: double-talk guard: once converged, freeze while error > 0.3x echo estimate; a moved speaker or room is only re-learned in quiet
        ey, ee = float(y @ y) + 1e-9, float(e @ e)
        self.conv = 0.95 * self.conv + 0.05 * (ee < 0.3 * ey)
        self.latched = self.latched or self.conv > 0.9
        mu = 0.0 if self.latched and ee > 0.3 * ey else self.mu
        E = np.fft.rfft(np.concatenate([np.zeros(B), e]))
        norm = self.P * self.pow + 1e-6
        G = np.conj(self.X) * (E / norm)
        g = np.fft.irfft(G, axis=1)
        g[:, B:] = 0  # gradient constraint: keep each partition causal
        self.W += mu * np.fft.rfft(g, axis=1)
        return e

    def process(self, mic: bytes, ref: bytes) -> bytes:
        """int16 mono PCM in and out. Frames of any size: the remainder waits for the next call."""
        self._m += mic
        self._r += ref
        n = min(len(self._m), len(self._r)) // 2 // self.B * self.B
        m = np.frombuffer(bytes(self._m[:n * 2]), "<i2").astype(float) / 32768
        r = np.frombuffer(bytes(self._r[:n * 2]), "<i2").astype(float) / 32768
        del self._m[:n * 2], self._r[:n * 2]
        out = [self.block(m[i:i + self.B], r[i:i + self.B]) for i in range(0, n, self.B)]
        return (np.clip(np.concatenate(out), -1, 1) * 32767).astype("<i2").tobytes() if out else b""


class PlaybackGuard:
    """Remove strongly correlated playback left after browser echo cancellation."""

    def __init__(self):
        self.history = np.zeros(2048)
        self.offsets = []

    def process(self, pcm: bytes, ref: bytes) -> bytes:
        mic = np.frombuffer(pcm, "<i2").astype(float)
        window = np.concatenate((self.history, np.frombuffer(ref, "<i2")))
        self.history = window[-2048:].copy()
        if len(mic) < 256 or not mic.any():
            return pcm
        # Search each frame independently so alignment can change during a reply.
        energy = np.cumsum(np.r_[0., window * window])
        power = energy[len(mic):] - energy[:-len(mic)]
        clean = mic
        # Reuse well-supported delays when a periodic vowel makes alignment ambiguous.
        if self.offsets:
            previous = np.column_stack([window[i:i + len(mic)] for i in self.offsets])
            residual = mic - previous @ np.linalg.lstsq(previous, mic, rcond=1e-3)[0]
            if residual @ residual < 0.6 * (mic @ mic):
                clean = residual
        paths, offsets = [], []
        candidate = mic
        # A strong reflection can remain after removing the direct path.
        for _ in range(2):
            dots = np.correlate(window, candidate, mode="valid")
            score = dots * dots / np.maximum(power, 1.)
            i = int(score.argmax())
            if score[i] < 0.40 * (candidate @ candidate) or power[i] < len(mic) * 64**2:
                break
            offsets.append(i)
            paths.append(window[i:i + len(mic)])
            # Jointly fit both gains because delayed speech is often correlated.
            basis = np.column_stack(paths)
            gains = np.linalg.lstsq(basis, mic, rcond=1e-3)[0]
            candidate = mic - basis @ gains
        if candidate @ candidate < clean @ clean:
            clean = candidate
            if len(offsets) == 2 and clean @ clean < 0.02 * (mic @ mic):
                self.offsets = offsets
        return np.clip(np.rint(clean), -32768, 32767).astype("<i2").tobytes()
