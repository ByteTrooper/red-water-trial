"""Cut-in detection, and the difference between the naive and the fixed path.

`before` is what a first implementation does: any energy over a fixed floor counts.
It fires on room noise while the device talks, which is why it stops at the wrong
time. `after` uses the echo-cancelled stream plus a rising edge, and does not.
"""
from redwater.bargein import Detector, frame_rms
from redwater.replay import speech_burst


def _feed(det: Detector, pcm: bytes, playing: bool, t0: float = 0.0, frame_ms: int = 20):
    events = []
    step = 320 * 2
    t = t0
    for i in range(0, len(pcm), step):
        t += frame_ms
        ev = det.observe(frame_rms(pcm[i:i + step]), playing, t)
        if ev:
            events.append(ev)
    return events


def test_frame_rms_scales_with_level():
    quiet = speech_burst(16000, 100, amplitude=0.01)
    loud = speech_burst(16000, 100, amplitude=0.4)
    assert frame_rms(loud) > frame_rms(quiet) * 5


def test_after_mode_ignores_room_noise_while_talking():
    det = Detector(mode="after", threshold=0.02, rise_frames=2)
    room = speech_burst(16000, 600, amplitude=0.010)   # quiet room, under threshold
    assert _feed(det, room, playing=True) == []


def test_after_mode_fires_on_a_real_cut_in():
    det = Detector(mode="after", threshold=0.02, rise_frames=2)
    quiet_room = speech_burst(16000, 400, amplitude=0.003)
    _feed(det, quiet_room, playing=True)          # a moment of room before the voice
    burst = speech_burst(16000, 300, amplitude=0.25)
    events = _feed(det, burst, playing=True)
    assert events, "a loud cut-in must be detected"
    assert events[0]["type"] == "cut_in"
    assert events[0]["t_ms"] <= 100, "detection should be inside a few frames"


def test_before_mode_fires_on_noise_that_after_ignores():
    room = speech_burst(16000, 1200, amplitude=0.06)   # a genuinely noisy room
    before = Detector(mode="before", threshold=0.02)
    after = Detector(mode="after", threshold=0.02, rise_frames=2)
    assert _feed(before, room, playing=True), "the naive path stops on room noise"
    assert _feed(after, room, playing=True) == [], "the fixed path does not"


def test_no_cut_in_when_device_is_quiet():
    det = Detector(mode="after")
    burst = speech_burst(16000, 300, amplitude=0.3)
    assert _feed(det, burst, playing=False) == []


def test_stop_clock_starts_when_the_user_started_not_when_we_noticed():
    """Measuring from the firing frame would flatter every stop time by the detection
    window, which is exactly the kind of quiet lie a reviewer should not have to find."""
    det = Detector(mode="after", threshold=0.02, rise_frames=2)
    quiet = speech_burst(16000, 200, amplitude=0.003)
    _feed(det, quiet, playing=True, t0=0.0)
    burst = speech_burst(16000, 200, amplitude=0.3)
    events = _feed(det, burst, playing=True, t0=200.0)
    assert events, "a loud cut-in must be detected"
    onset = events[0]["t_ms"]
    detected = events[0]["detected_ms"]
    assert onset < detected, "the onset must be earlier than the detection"
    assert detected - onset >= 20, "with two frames of hysteresis that is at least one frame"


def test_echo_at_playback_start_is_not_a_cut_in():
    det = Detector(mode="after", threshold=0.02, rise_frames=2)
    _feed(det, speech_burst(16000, 400, amplitude=0.003), playing=False)
    echo = speech_burst(16000, 1000, amplitude=0.06)       # our own voice leaking back
    assert _feed(det, echo, playing=True, t0=400.0) == []


def test_voice_over_steady_echo_still_cuts_in():
    det = Detector(mode="after", threshold=0.02, rise_frames=2)
    _feed(det, speech_burst(16000, 400, amplitude=0.003), playing=False)
    _feed(det, speech_burst(16000, 800, amplitude=0.06), playing=True, t0=400.0)
    assert _feed(det, speech_burst(16000, 300, amplitude=0.4), playing=True, t0=1200.0)
