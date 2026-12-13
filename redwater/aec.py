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

    HISTORY = 2048
    WARMUP_BOOST = 1.5

    def __init__(self):
        self.history = np.zeros(self.HISTORY)
        self.offsets = []

    def _basis(self, window, length, offsets):
        # Adjacent samples allow fractional delay as capture and render clocks drift.
        taps = dict.fromkeys(j for i in offsets for j in (i-1, i, i+1) if 0 <= j <= self.HISTORY)
        return np.column_stack([window[j:j + length] for j in taps])

    @staticmethod
    def _fit(mic, basis):
        gains = np.linalg.lstsq(basis, mic, rcond=1e-3)[0]
        return mic - basis @ gains

    @staticmethod
    def _clipped(mic, basis, clean):
        # Fit a saturated playback path only when the microphone has a plateau.
        magnitude = np.abs(mic)
        peak = magnitude.max()
        linear = magnitude < .9 * peak
        if not .25 <= linear.mean() <= .96:
            return clean
        gains = np.linalg.lstsq(basis[linear], mic[linear], rcond=1e-3)[0]
        residual = mic - np.clip(basis @ gains, -peak, peak)
        if residual @ residual < clean @ clean:
            clean = residual
        # Limit saturation artefacts to 6 dB attenuation, tapering off in double-talk.
        ratio = (clean @ clean) / (mic @ mic)
        return clean * min(1., max(.5, (ratio / .16) ** .5))

    def process(self, pcm: bytes, ref: bytes) -> bytes:
        mic = np.frombuffer(pcm, "<i2").astype(float)
        window = np.concatenate((self.history, np.frombuffer(ref, "<i2")))
        self.history = window[-self.HISTORY:].copy()
        if len(mic) < 256 or not mic.any():
            return pcm
        level = mic @ mic
        clean, best = mic, None
        # Reuse recent delays when a periodic vowel makes alignment ambiguous.
        if self.offsets:
            basis = self._basis(window, len(mic), self.offsets)
            residual = self._fit(mic, basis)
            if residual @ residual < 0.6 * level:
                clean, best = residual, basis
        if clean @ clean < min(.02 * level, len(mic) * 256**2):
            return np.rint(clean).astype("<i2").tobytes()
        energy = np.cumsum(np.r_[0., window * window])
        power = energy[len(mic):] - energy[:-len(mic)]
        offsets = []
        candidate = mic
        size = 1 << (len(window) - 1).bit_length()
        spectrum = np.fft.rfft(window, size) if len(mic) >= 512 else None
        for threshold in (.4, .25, .25):
            if spectrum is None:
                dots = np.correlate(window, candidate, mode="valid")
            else:
                # Only complete overlaps are valid. Reuse the playback spectrum.
                cross = spectrum * np.conj(np.fft.rfft(candidate, size))
                dots = np.fft.irfft(cross)[:len(power)]
            score = dots * dots / np.maximum(power, 1.)
            i = int(score.argmax())
            if score[i] < threshold * (candidate @ candidate) or power[i] < len(mic) * 64**2:
                break
            offsets.append(i)
            basis = self._basis(window, len(mic), offsets)
            candidate = self._fit(mic, basis)
            if candidate @ candidate < len(mic) * 96**2:
                break
        if candidate @ candidate < clean @ clean:
            clean, best = candidate, basis
            if clean @ clean < 0.04 * level:
                self.offsets = offsets
        if best is not None and len(mic) * 384**2 < clean @ clean < .25 * level:
            clean = self._clipped(mic, best, clean)
        return np.clip(np.rint(clean), -32768, 32767).astype("<i2").tobytes()
