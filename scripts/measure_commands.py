"""Measure detection and recognition separately on public one-word recordings."""
from __future__ import annotations

import argparse
import math
import random
from pathlib import Path

from redwater.bargein import Detector, frame_rms
from redwater.endpoint import CHUNK, Endpointer
from redwater.session import QUIET_CUE
from redwater.stt import LocalWhisper
from redwater.wake import normalize
from scripts.measure_eval_set import read_wav

FRAME = CHUNK * 2
DISTRACTORS = ("on", "off", "up", "down", "yes", "no", "left", "right", "go", "_silence_")


def cut_in(pcm):
    detector = Detector()
    for i in range(16):
        detector.observe(.002, True, i * 32)
    for i in range(0, len(pcm), FRAME):
        if detector.observe(frame_rms(pcm[i:i+FRAME]), True, 512 + i / 32):
            return True
    return False


def measure(group, paths, ep, decoder):
    triggered = started = commands = both = empty = 0
    for path in paths:
        pcm, rate, _ = read_wav(path)
        assert rate == 16000
        stopped = cut_in(pcm)
        triggered += stopped
        ep.reset()
        started += "start" in ep.feed(pcm + bytes(16 * FRAME))
        # Decode every file, including misses, to isolate the cost of the level gate.
        text = normalize(decoder.transcribe(pcm))
        quiet = bool(QUIET_CUE.fullmatch(text))
        commands += quiet
        both += stopped and quiet
        empty += not text
    print(f"{group} n={len(paths)} cut_in={triggered} vad_start={started} "
          f"quiet_command={commands} both={both} empty={empty}", flush=True)


def compare(group, paths, ep, decoder, hint=False):
    import numpy as np

    prior = current = before = after = triggered = commands = 0
    for index, path in enumerate(paths):
        pcm, rate, _ = read_wav(path)
        assert rate == 16000
        stopped = cut_in(pcm)
        triggered += stopped
        # Fixed margins make the two decoder inputs identical across conditions.
        framed = bytes(5504 * 2) + pcm + bytes(10 * FRAME)
        ep.reset()
        before += "start" in ep.feed(framed)
        ep.reset()
        active = "start" in ep.feed(framed, interrupted=stopped)
        after += active
        for updated in ((True, False) if index % 2 else (False, True)):
            if updated and stopped and active and hint:
                signal = np.frombuffer(framed, "<i2").astype("float32") / 32768
                segments, _ = decoder._load().transcribe(signal, language="en", vad_filter=True,
                    beam_size=1, without_timestamps=True, hotwords="Stop.")
                text = normalize(" ".join(part.text for part in segments))
            else:
                text = normalize(decoder.transcribe(framed, interrupted=updated and active and stopped))
            if updated:
                current += stopped and bool(QUIET_CUE.fullmatch(text))
                commands += text in ("approve", "approved", "undo", "reject", "cancel")
            else:
                prior += stopped and bool(QUIET_CUE.fullmatch(text))
    print(f"{group} n={len(paths)} cut_in={triggered} vad_start={before}->{after} "
          f"cut_in_and_quiet={prior}->{current} other_action_words={commands}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--seed", type=int, default=8041)
    parser.add_argument("--compare", action="store_true", help="Compare matched framed decodes")
    parser.add_argument("--hint", action="store_true", help="Try the experimental Stop hint")
    parser.add_argument("--validation", action="store_true", help="Exclude the 40+40 tuning files")
    parser.add_argument("--offset", type=int, default=0, help="First pair in the selected set")
    parser.add_argument("--count", type=int, help="Number of pairs in a resumable batch")
    args = parser.parse_args()
    if not 0 <= args.offset < args.limit or (args.count is not None and args.count < 1):
        parser.error("Choose a valid offset and positive batch size")
    rng = random.Random(args.seed)

    held_out = set()
    if args.validation:
        for group in ("stop", *DISTRACTORS):
            paths = sorted((args.data / group).glob("*.wav"))
            held_out.update(rng.sample(paths, 40 if group == "stop" else 4))

    def take(group, n):
        files = sorted(set((args.data / group).glob("*.wav")) - held_out)
        if len(files) < n:
            parser.error(f"Need at least {n} files for {group}")
        return rng.sample(files, n)

    stops = take("stop", args.limit)
    others = [take(group, math.ceil(args.limit / len(DISTRACTORS))) for group in DISTRACTORS]
    negatives = [p for block in zip(*others) for p in block][:args.limit]
    ep, decoder = Endpointer(), LocalWhisper()
    batch = slice(args.offset, args.offset + (args.count or args.limit))
    for group, files in (("stop", stops), ("other", negatives)):
        if args.compare or args.hint:
            compare(group, files[batch], ep, decoder, args.hint)
        else:
            measure(group, files[batch], ep, decoder)


if __name__ == "__main__":
    main()
