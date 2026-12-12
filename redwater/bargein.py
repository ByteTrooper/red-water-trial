"""Barge-in: hear the user over our own voice, and stop fast.

Two things have to be true for a cut-in to count:
  1. the device is talking,
  2. what arrives on the mic is the user, not our own output coming back.

`before` mode trusts raw level: any energy over the floor counts, which is what a
naive implementation does and why it either never stops (echo looks like speech)
or stops at the wrong time. `after` mode uses the echo-cancelled stream the
browser produces (AEC on) plus a rising-edge test over several frames, so room
noise and our own voice do not trigger it.

The module is frame-driven and pure, so the same code runs in the browser session
and in the offline replay harness.
"""
from __future__ import annotations

import math
import os
import struct
from collections import deque
from dataclasses import dataclass, field


def frame_rms(pcm: bytes) -> float:
    """RMS of int16 little-endian mono PCM, normalised to 0..1."""
    n = len(pcm) // 2
    if n == 0:
        return 0.0
    samples = struct.unpack("<" + "h" * n, pcm[: n * 2])
    return math.sqrt(sum(s * s for s in samples) / n) / 32768.0


@dataclass
class Detector:
    threshold: float = 0.020
    hangover_frames: int = 3
    rise_frames: int = 2
    mode: str = "after"                     # before | after
    floor_window: int = 50                  # frames used to estimate the room
    floor_percentile: float = 0.2
    noise_floor: float = 0.004
    warmup_frames: int = 14                 # echo of our own onset looks like a rise
    warmup_boost: float = 3.0               # so early in playback only a loud voice counts
    _play_frames: int = 0
    _history: deque = field(default_factory=lambda: deque(maxlen=50))
    _was_playing: bool = False
    _rise_start_ms: float | None = None
    _over: int = 0
    _quiet: int = 0
    _speaking: bool = False
    events: list = field(default_factory=list)

    def observe(self, rms: float, playing: bool, t_ms: float) -> dict | None:
        """Feed one frame. Returns an event dict when a cut-in is detected."""
        if playing and not self._was_playing:
            # rising edge: keep the last 200 ms (the room as it was) and forget the rest
            self._history = deque(list(self._history)[-10:], maxlen=50)
            self._over = 0
            self._speaking = False
            self._play_frames = 0
        self._was_playing = playing
        if playing:
            self._play_frames += 1
        # The baseline is the median of the frames *before* the last two, so the
        # thing being measured cannot hide itself by being loud. With no history yet
        # (the very start of a session) only a genuinely loud event can fire.
        self._history.append(rms)
        baseline = sorted(list(self._history)[:-2])
        self.noise_floor = baseline[len(baseline) // 2] if baseline else 0.004
        if len(baseline) < 8:
            effective = max(self.threshold * 3.0, 1.6 * self.noise_floor)
        else:
            effective = self.threshold if self.mode == "before" else max(
                self.threshold, 1.6 * self.noise_floor)

        if self.mode == "after" and playing and self._play_frames <= self.warmup_frames:
            effective = max(effective, self.threshold * self.warmup_boost)
        if rms > effective:
            if self._over == 0:
                # the moment the user actually started, not the moment we noticed:
                # measuring from the firing frame would flatter every stop time by
                # the detection window
                self._rise_start_ms = t_ms
            self._over += 1
            self._quiet = 0
        else:
            self._quiet += 1
            if self._quiet >= self.hangover_frames:
                self._over = 0

        needed = 1 if self.mode == "before" else self.rise_frames
        if playing and not self._speaking and self._over >= needed:
            self._speaking = True
            ev = {"type": "cut_in", "t_ms": self._rise_start_ms if self._rise_start_ms is not None
                  else t_ms, "detected_ms": t_ms, "rms": round(rms, 4),
                  "floor": round(self.noise_floor, 4), "mode": self.mode}
            self.events.append(ev)
            return ev
        if not playing:
            self._speaking = False
            self._rise_start_ms = None
        return None


# Python stays the reference; REDWATER_CORE=rust swaps in the compiled port.
PyDetector, py_frame_rms = Detector, frame_rms
if os.environ.get("REDWATER_CORE", "").lower() == "rust":
    from redwater_core import Detector, frame_rms  # noqa: F811
