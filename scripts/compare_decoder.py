"""Compare paired warm CPU decodes on the bundled clips without logging transcripts."""
import argparse
import json
import math
import statistics
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from redwater.wake import WakeGate
from scripts.measure_eval_set import SET_DIR, edit_distance, read_wav, tokens


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    tests = parser.add_mutually_exclusive_group()
    tests.add_argument("--wake-dir", type=Path)
    tests.add_argument("--threads", type=int, nargs="+", help="Compare CPU thread counts at beam 1")
    args = parser.parse_args()
    counts = args.threads or [0]
    if min(counts) < 0 or max(counts) > 64 or len(counts) > 8 or len(set(counts)) != len(counts):
        parser.error("Provide up to eight unique thread counts from 0 (automatic) to 64")
    models = {n: WhisperModel("tiny.en", device="cpu", compute_type="int8", cpu_threads=n,
                              local_files_only=True) for n in counts}
    clips = json.loads((SET_DIR / "manifest.json").read_text())["clips"]
    settings = counts if args.threads else [3, 1]
    rows = {setting: [] for setting in settings}

    def decode(audio, setting):
        beam, model = (1, models[setting]) if args.threads else (setting, models[0])
        start = time.perf_counter()
        segments, _ = model.transcribe(audio, language="en", vad_filter=True, beam_size=beam)
        heard = " ".join(s.text.strip() for s in segments)
        return heard, 1000 * (time.perf_counter() - start)

    if args.wake_dir:
        from scripts.check_speech import load

        gate = WakeGate(("red water", "redwater"))
        for group in ("pos", "hard"):
            files = sorted(args.wake_dir.glob(group + "_*.wav"))
            if not files:
                parser.error("Missing wake recordings")
            for beam in rows:
                woke = 0
                for path in files:
                    text, _ = decode(load(path), beam)
                    woke += gate.check(text)[0]
                print(f"{group} beam={beam}: woke {woke}/{len(files)}", flush=True)
        return
    for i, clip in enumerate(clips):
        pcm, rate, _ = read_wav(SET_DIR / clip["file"])
        assert rate == 16000
        audio = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
        if not i:
            for beam in rows:
                decode(audio, beam)
        offset = i % len(settings)
        for setting in settings[offset:] + settings[:offset]:
            heard, ms = decode(audio, setting)
            ref = tokens(clip["reference"], True)
            rows[setting].append((ms, edit_distance(ref, tokens(heard, True)), len(ref)))
    label = "threads" if args.threads else "beam"
    for setting, results in rows.items():
        times, errors, words = zip(*results)
        print(f"{label}={setting} n={len(times)} median={statistics.median(times):.1f}ms "
              f"p95={sorted(times)[math.ceil(.95 * len(times)) - 1]:.1f}ms "
              f"digit-normalised WER={sum(errors)}/{sum(words)} ({100*sum(errors)/sum(words):.2f}%)")


if __name__ == "__main__":
    main()
