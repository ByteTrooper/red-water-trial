"""Barge-in over the recorded set: cut in twelve times, and say what happened each time.

The detector is pure and frame-driven, so it can be driven from recorded audio instead of a
live microphone. Each run plays our own voice, then the user starts talking over it; the
stop time is counted from the moment the user's speech actually starts, not from the frame
where the detector noticed, because counting from the noticing frame would flatter every
number by the detection window.

Two things are reported separately, because a cut-in test that only reports the median hides
the failures that matter:

- the twelve cut-ins, each with its own stop time, plus any that never fired or fired early
- the false stops: our own voice and a quiet room fed back as microphone input, which must not
  stop playback at all. The naive level-only detector is run on the same input for comparison.

    python scripts/measure_bargein.py
"""
from __future__ import annotations

import json
import statistics
import struct
import sys
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from redwater.bargein import Detector, frame_rms  # noqa: E402

SET_DIR = REPO / "evals" / "audio" / "eval-set"
OUT = REPO / "logs" / "bargein.json"
FRAME_MS = 20
PRE_ROLL_MS = 500          # how long we are already talking before the user cuts in

CUT_INS = [
    "real-normal-clean.wav", "real-normal-noisy.wav", "real-slow-clean.wav",
    "real-slow-noisy.wav", "real-fast-clean.wav", "real-fast-noisy.wav",
    "real-veryfast-clean.wav", "real-veryfast-noisy.wav",
    "synth-01-plain.wav", "synth-02-wake-phrase.wav", "synth-08-instruction.wav",
    "synth-11-pause.wav",
]


def frames(path: Path) -> list[bytes]:
    w = wave.open(str(path), "rb")
    rate = w.getframerate()
    pcm = w.readframes(w.getnframes())
    w.close()
    if rate != 16000:
        raise SystemExit(f"{path} is {rate} Hz; the set is 16 kHz")
    step = 16000 * FRAME_MS // 1000 * 2          # bytes per frame, int16 mono
    return [pcm[i:i + step] for i in range(0, len(pcm) - step + 1, step)]


def onset_index(levels: list[float], start: int = 0) -> int:
    """First frame of speech, counted after `start`: two frames above the floor in a row."""
    for index in range(start, len(levels) - 1):
        if levels[index] > 0.02 and levels[index + 1] > 0.02:
            return index
    return -1


def run_cut_in(name: str, mode: str = "after", gain: float = 1.0) -> dict:
    levels = [frame_rms(f) * gain for f in frames(SET_DIR / name)]
    pre = PRE_ROLL_MS // FRAME_MS
    # the microphone is silent while we talk, then the clip starts: one unambiguous onset
    stream = [0.0] * pre + levels
    onset = onset_index(stream, pre)
    if onset < 0:
        return {"clip": name, "fired": False, "note": "no speech found in the clip"}

    detector = Detector(mode=mode)
    fired = None
    for index, level in enumerate(stream):
        event = detector.observe(level, True, index * FRAME_MS)
        if event and fired is None:
            fired = event
    onset_ms = onset * FRAME_MS
    if fired is None:
        return {"clip": name, "fired": False, "onset_ms": onset_ms,
                "note": "playback never stopped"}
    # from the user's first speech frame to the frame the detector acted on. The detector's
    # own t_ms is its estimate of that same onset, so counting from it would always be zero.
    return {
        "clip": name,
        "fired": True,
        "onset_ms": onset_ms,
        "detected_ms": fired["detected_ms"],
        "stop_ms": fired["detected_ms"] - onset_ms,
        "early": fired["detected_ms"] < onset_ms,
    }


def pcm16(path: Path) -> list[int]:
    w = wave.open(str(path), "rb")
    if w.getframerate() != 16000 or w.getnchannels() != 1:
        raise SystemExit(f"{path} is not 16 kHz mono")
    raw = w.readframes(w.getnframes())
    w.close()
    return list(struct.unpack("<" + "h" * (len(raw) // 2), raw[: len(raw) // 2 * 2]))


def mix(voice: list[int], room: list[int], gain: float) -> list[bytes]:
    """Our own voice coming back through the microphone, on top of the room."""
    step = 16000 * FRAME_MS // 1000
    out = []
    for start in range(0, len(voice), step):
        chunk = []
        for offset, sample in enumerate(voice[start:start + step]):
            bed = room[(start + offset) % len(room)] if room else 0
            chunk.append(max(-32768, min(32767, bed + int(sample * gain))))
        out.append(struct.pack("<" + "h" * len(chunk), *chunk))
    return out


def run_echo(mode: str, gain: float, label: str) -> dict:
    """Our own voice as microphone input while we talk: steady echo must not stop playback."""
    voice = pcm16(REPO / "evals/audio/utterance.wav")
    room = pcm16(REPO / "evals/audio/room_noise.wav")
    frames_in = mix(voice, room, gain)
    detector = Detector(mode=mode)
    stops = 0
    for index, frame in enumerate(frames_in):
        if detector.observe(frame_rms(frame), True, index * FRAME_MS):
            stops += 1
    return {"case": label, "mode": mode, "false_stops": stops, "frames": len(frames_in)}


def main() -> int:
    cut_ins = [run_cut_in(name) for name in CUT_INS]
    # a quiet speaker, half the level of the rest: the case that decides whether the
    # threshold is usable in a real room
    cut_ins += [run_cut_in("real-normal-noisy.wav", gain=0.4),
                run_cut_in("synth-01-plain.wav", gain=0.4)]
    stops = [c["stop_ms"] for c in cut_ins if c.get("fired") and not c.get("early")]
    failures = [c for c in cut_ins if not c.get("fired") or c.get("early")]
    echo = [run_echo(mode, gain, label) for label, gain in
            (("our voice over room tone, raw echo (no cancellation)", 1.0),
             ("our voice over room tone, 15% residual echo (what AEC leaves)", 0.15))
            for mode in ("after", "before")]

    payload = {
        "frame_ms": FRAME_MS,
        "pre_roll_ms": PRE_ROLL_MS,
        "cut_ins": cut_ins,
        "cut_in_count": len(cut_ins),
        "cut_ins_stopped": len(stops),
        "cut_ins_failed": len(failures),
        "stop_ms_median": round(statistics.median(stops), 1) if stops else None,
        "stop_ms_p95": round(sorted(stops)[max(0, int(round(0.95 * (len(stops) - 1))))], 1)
        if stops else None,
        "stop_ms_worst": round(max(stops), 1) if stops else None,
        "failures": failures,
        "quiet_user": [c for c in cut_ins if c.get("gain")],
        "echo": echo,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1) + "\n")

    print(f"{'clip':<32}{'onset':>8}{'stop':>8}")
    for c in cut_ins:
        if c.get("fired") and not c.get("early"):
            print(f"{c['clip']:<32}{c['onset_ms']:>7} ms{c['stop_ms']:>6} ms")
        else:
            print(f"{c['clip']:<32}{c.get('onset_ms', 0):>7} ms   FAIL  {c.get('note', 'fired early')}")
    print(f"\n{len(stops)}/{len(cut_ins)} cut-ins stopped playback, {len(failures)} failed")
    if stops:
        print(f"  median {payload['stop_ms_median']} ms   p95 {payload['stop_ms_p95']} ms"
              f"   worst {payload['stop_ms_worst']} ms")
    for e in echo:
        print(f"  {e['case']:<58} {e['mode']:<6} false stops {e['false_stops']}"
              f" over {e['frames']} frames")
    print(f"  written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
