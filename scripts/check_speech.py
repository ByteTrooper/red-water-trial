"""Repeatable offline wake and word-error checks on pre-existing public/synthetic data."""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import re
import statistics
import time
from pathlib import Path

import numpy as np

from redwater.stt import LocalWhisper
from redwater.wake import WakeGate


def load(path):
    import av

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    with av.open(str(path) if isinstance(path, Path) else path, mode="r") as audio:
        blocks = [r.to_ndarray().reshape(-1) for frame in audio.decode(audio=0)
                  for r in resampler.resample(frame)]
        blocks.extend(r.to_ndarray().reshape(-1) for r in resampler.resample(None))
    return np.concatenate(blocks).astype("float32") / 32768


def recognise(stt, audio):
    pcm = np.clip(np.rint(audio * 32768), -32768, 32767).astype("<i2")
    t0 = time.perf_counter()
    text = stt.transcribe(pcm.tobytes())
    return text, (time.perf_counter() - t0) * 16000 / len(pcm)


def mix(audio, noise, db, rng):
    start = rng.randrange(len(noise) - len(audio) + 1)
    segment = noise[start:start + len(audio)]
    gain = np.sqrt(np.mean(audio ** 2) / max(np.mean(segment ** 2), 1e-12))
    combined = audio + segment * gain * 10 ** (-db / 20)
    return combined / max(1, np.max(np.abs(combined)))


def check_wake(stt, data, corpus, seed, count):
    files = sorted((data / "wake").glob("pos_*.wav"))
    hard = sorted((data / "wake").glob("hard_*.wav"))
    if not files or not hard:
        raise ValueError("Missing labelled wake set")
    room = random.Random(seed).sample(corpus, count)
    gate = WakeGate(("red water", "redwater"))
    tests = {"wake": files, "decoy": hard, "read_speech": room}
    results = {}
    for condition, db in (("clean", 0), ("DKITCHEN", 10), ("STRAFFIC", 5)):
        rng = random.Random(seed)
        noise = load(data / "demand" / condition / "ch01.wav") if db else None
        for group, paths in tests.items():
            woke = 0
            errors = []
            for path in paths:
                speech = load(path)
                audio = mix(speech, noise, db, rng) if db else speech
                text, _ = recognise(stt, audio)
                hit = gate.check(text)[0]
                woke += int(hit)
                if hit != (group == "wake"):
                    errors.append(path.name)
            result = {"snr_db": db or None, "woke": woke, "n": len(paths), "errors": errors}
            results[f"{condition}/{group}"] = result
            print(condition, group, result, flush=True)
    return results


def words(line):
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", line.lower().replace("’", "'"))


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        new = [i]
        for j, right in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + (left != right)))
        row = new
    return row[-1]


def word_error(stt, corpus):
    refs = {}
    errors = total = 0
    ratios = []
    for index, path in enumerate(corpus, 1):
        if path.stem not in refs:
            for line in next(path.parent.glob("*.trans.txt")).read_text().splitlines():
                ident, ref = line.split(" ", 1)
                refs[ident] = words(ref)
        text, ratio = recognise(stt, load(path))
        errors += distance(refs[path.stem], words(text))
        total += len(refs[path.stem])
        ratios.append(ratio)
        if index % 250 == 0:
            print("Decoded", index, "of", len(corpus), flush=True)
    return dict(n=len(corpus), edits=errors, reference_words=total,
                wer_pct=round(errors * 100 / total, 3), median_rtf=round(statistics.median(ratios), 4))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--model", default="tiny.en")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--room-count", type=int, default=200)
    p.add_argument("--wer", action="store_true", help="Run the full clean corpus instead of wake checks")
    args = p.parse_args()
    corpus = sorted((args.data / "librispeech/LibriSpeech/test-clean").rglob("*.flac"))
    if not corpus:
        p.error("Missing test-clean corpus")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    stt = LocalWhisper(args.model)
    stt.preload()
    report = {"machine": platform.machine(), "model": args.model, "seed": args.seed}
    if args.wer:
        report["test_clean"] = word_error(stt, corpus)
        print(report["test_clean"])
    else:
        report["wake"] = check_wake(stt, args.data, corpus, args.seed, args.room_count)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
