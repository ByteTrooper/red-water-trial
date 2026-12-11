"""Generate the synthetic test audio the replay harness uses.

This is a voiced tone burst, not speech: it exists so the detector and the session
can be exercised on real frames with real levels, with no microphone. Any number
about *hearing words* comes from the browser client on a real device instead.
"""
from __future__ import annotations

import wave
from pathlib import Path

from redwater.replay import make_room, speech_burst


def write(path: str, pcm: bytes, rate: int = 16000) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


if __name__ == "__main__":
    rate = 16000
    lead_in = b"\x00\x00" * int(rate * 0.4)
    voice = speech_burst(rate, 900, amplitude=0.22)
    tail = b"\x00\x00" * int(rate * 0.6)
    write("evals/audio/utterance.wav", lead_in + voice + tail, rate)
    write("evals/audio/room_noise.wav", make_room(rate, 2000, 0.06), rate)
    print("wrote evals/audio/utterance.wav and evals/audio/room_noise.wav")
