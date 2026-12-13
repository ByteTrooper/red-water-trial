"""Alternate identical decodes between isolated workers with different BLAS limits."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path


def worker(limit):
    # The math library reads the thread count when the process first loads NumPy.
    if limit == "default":
        os.environ.pop("OPENBLAS_NUM_THREADS", None)
    else:
        os.environ["OPENBLAS_NUM_THREADS"] = limit
    os.environ["HF_HUB_OFFLINE"] = os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    from redwater.stt import LocalWhisper
    from scripts.measure_eval_set import edit_distance, read_wav, tokens

    stt = LocalWhisper()
    stt.preload()
    for line in sys.stdin:
        file, reference = json.loads(line)
        path = Path(file)
        if path.suffix == ".flac":
            import numpy as np

            from scripts.check_speech import load

            pcm = np.rint(load(path) * 32768).astype("<i2").tobytes()
        else:
            pcm, rate, _ = read_wav(path)
            assert rate == 16000
        start = time.perf_counter()
        text = stt.transcribe(pcm)
        elapsed = (time.perf_counter() - start) * 1000
        words = tokens(reference, True)
        changes = edit_distance(words, tokens(text, True))
        print(json.dumps([elapsed, changes, len(words), hashlib.sha256(text.encode()).hexdigest()]), flush=True)


def fixtures(corpus):
    from scripts.measure_eval_set import SET_DIR

    if not corpus:
        for item in json.loads((SET_DIR / "manifest.json").read_text())["clips"]:
            yield str(SET_DIR / item["file"]), item["reference"]
        return
    paths = sorted(corpus.rglob("*.flac"))
    if len(paths) < 96:
        raise ValueError("A complete test-clean tree is required")
    for i in range(96):
        path = paths[i * len(paths) // 96]
        refs = dict(s.split(" ", 1) for s in next(path.parent.glob("*.trans.txt")).read_text().splitlines())
        yield str(path), refs[path.stem]


def decode(process, item):
    process.stdin.write(json.dumps(item) + "\n")
    process.stdin.flush()
    response = process.stdout.readline()
    if not response:
        raise RuntimeError("Local decoder worker exited before returning a score")
    return json.loads(response)


def compare(corpus=None, repeat=1):
    cases = list(fixtures(corpus))
    workers = []
    results = {name: [] for name in ("default", "1")}
    try:
        for name in results:
            proc = subprocess.Popen([sys.executable, "-m", "scripts.measure_cpu", "--worker", name],
                                    text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            workers.append((name, proc))
            decode(proc, cases[0])
        for run in range(repeat):
            for index, case in enumerate(cases):
                for name, proc in (workers if (index + run) % 2 else reversed(workers)):
                    results[name].append(decode(proc, case))
    finally:
        for _, proc in workers:
            proc.stdin.close()
            proc.stdout.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait()
    for name, rows in results.items():
        times, errors, words, _ = zip(*rows)
        p95 = sorted(times)[math.ceil(.95 * len(times)) - 1]
        print(f"OpenBLAS={name} n={len(rows)} median={statistics.median(times):.1f} ms "
              f"p95={p95:.1f} ms edits={sum(errors)}/{sum(words)}")
    pairs = list(zip(*results.values()))
    print("Identical transcripts:", sum(a[3] == b[3] for a, b in pairs), "/", len(pairs))
    print("Faster with one BLAS thread:", sum(b[0] < a[0] for a, b in pairs), "/", len(pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=("default", "1"), help=argparse.SUPPRESS)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    elif args.repeat > 0:
        compare(args.corpus, args.repeat)
    else:
        parser.error("--repeat must be positive")
