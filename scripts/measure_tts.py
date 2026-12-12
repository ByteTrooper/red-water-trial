"""Time to first playable audio: the REST voice against the streaming one.

The REST endpoint answers with one JSON document holding the whole clip as base64, so
nothing can be played until that document is complete. The streaming endpoint returns raw
audio and starts sending while the clip is still being made. Both are measured here, with
the same sentence and the same voice, and the result is written to logs/tts-streaming.json.

Needs SARVAM_API_KEY. Without it the script says so and exits 2; it is not part of the gate.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from redwater.config import _load_dotenv  # noqa: E402
from redwater.tts import SarvamStreamTts, SarvamTts  # noqa: E402

TEXT = "Red Water here. The follow up goes to Ana, and the deck is due Friday."
RUNS = 3


def time_rest() -> float:
    """Seconds until the whole clip is in hand: the REST path cannot play sooner."""
    t0 = time.perf_counter()
    audio = SarvamTts().synthesize(TEXT)
    dt = time.perf_counter() - t0
    if not audio:
        raise RuntimeError("no audio")
    return dt


def time_stream() -> float:
    """Seconds until the first chunk of audio arrives."""
    stream = SarvamStreamTts().synthesize_stream(TEXT)
    t0 = time.perf_counter()
    first = next(iter(stream), None)
    dt = time.perf_counter() - t0
    if not first:
        raise RuntimeError("no audio")
    return dt


def main() -> int:
    _load_dotenv()
    if not os.environ.get("SARVAM_API_KEY"):
        print("SARVAM_API_KEY is not set; nothing measured.")
        return 2

    rest = [time_rest() for _ in range(RUNS)]
    stream = [time_stream() for _ in range(RUNS)]
    out = {
        "text": TEXT,
        "runs": RUNS,
        "rest_full_clip_s": [round(x, 3) for x in rest],
        "stream_first_chunk_s": [round(x, 3) for x in stream],
        "rest_median_s": round(statistics.median(rest), 3),
        "stream_median_s": round(statistics.median(stream), 3),
        "faster_by": round(statistics.median(rest) / statistics.median(stream), 2),
    }
    path = Path("logs/tts-streaming.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n")

    print(f"  REST, whole clip in hand     {out['rest_median_s']:.2f} s   {out['rest_full_clip_s']}")
    print(f"  streaming, first chunk       {out['stream_median_s']:.2f} s   {out['stream_first_chunk_s']}")
    print(f"  first audio arrives {out['faster_by']:.1f}x sooner on the streaming path")
    print(f"  written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
