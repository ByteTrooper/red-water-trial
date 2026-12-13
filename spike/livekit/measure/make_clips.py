"""Make the clips the three tasks are spoken with.

One voice, one model, one sample rate for both stacks. Synthesised through the same
Sarvam TTS the loop already uses, then converted to the 16 kHz mono the device streams.

    python -m spike.livekit.measure.make_clips
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from spike.livekit import env
from spike.livekit.measure.tasks import CLIPS, SAID


def main() -> int:
    env.load()
    env.require("SARVAM_API_KEY")
    from redwater.tts import SarvamTts

    CLIPS.mkdir(parents=True, exist_ok=True)
    tts = SarvamTts()
    for name, text in SAID.items():
        out = CLIPS / f"{name}.wav"
        if out.exists():
            print(f"have  {out.name}")
            continue
        blob, _mime = tts.synthesize(text)
        raw = CLIPS / f"{name}.raw.wav"
        raw.write_bytes(blob)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)], check=True)
        raw.unlink()
        print(f"made  {out.name}  {text!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
