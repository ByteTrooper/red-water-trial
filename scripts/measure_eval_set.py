"""Run the held-out set: how often the recogniser is right, and how long each stage takes.

The set is built by `scripts/make_eval_set.py` and its reference text lives in
`evals/audio/eval-set/manifest.json`, so every number here is reproducible and any clip that
does badly is named instead of being averaged into a total.

    python scripts/measure_eval_set.py                 # recognition + latency
    python scripts/measure_eval_set.py --tts           # also time the first audio of a reply
    python scripts/measure_eval_set.py --limit 5       # smoke test on the first few clips

Word error rate is counted two ways, because the two disagree only on how numbers are
written down and it would be dishonest to pick whichever flatters the result:

- `strict` keeps digits as digits, so "4812" against a spoken "four eight one two" is an error.
- `digits` expands digit runs to words: up to three digits as number words ("12" -> "twelve"),
  four or more digit by digit ("4812" -> "four eight one two"), which is how a pincode or an
  invoice number is actually read out.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import time
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from redwater.brain import RulesBrain  # noqa: E402
from redwater.config import _load_dotenv  # noqa: E402
from redwater.stt import LocalWhisper, local_available  # noqa: E402

SET_DIR = REPO / "evals" / "audio" / "eval-set"
OUT = REPO / "logs" / "eval-set.json"

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def number_words(n: int) -> list[str]:
    if n < 20:
        return [ONES[n]]
    if n < 100:
        return [TENS[n // 10]] + ([ONES[n % 10]] if n % 10 else [])
    if n < 1000:
        rest = n % 100
        return [ONES[n // 100], "hundred"] + (number_words(rest) if rest else [])
    for size, name in ((10 ** 7, "crore"), (10 ** 5, "lakh"), (1000, "thousand")):
        if n >= size:
            head, rest = divmod(n, size)
            return number_words(head) + [name] + (number_words(rest) if rest else [])
    return [str(n)]


def tokens(text: str, digits_as_words: bool) -> list[str]:
    # "2.4" is spoken "two point four", so a decimal point between digits is a word
    text = re.sub(r"(?<=\d)\.(?=\d)", " point ", text)
    cleaned = (text.lower().replace("%", " percent ").replace("&", " and ")
               .replace(",", "").replace("-", " "))
    out: list[str] = []
    for raw in cleaned.split():
        word = "".join(c for c in raw if c.isalnum())
        if not word:
            continue
        if digits_as_words and word.isdigit():
            value = int(word)
            # a round number is said as a number ("12000" -> "twelve thousand"); anything
            # else with four or more digits is read out digit by digit, like a pincode
            if len(word) >= 4 and not (value % 1000 == 0 and value < 10 ** 7):
                out.extend(ONES[int(d)] for d in word)
            else:
                out.extend(number_words(value))
            continue
        out.append(word)
    return out


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    d = [[0] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(len(ref) + 1):
        d[i][0] = i
    for j in range(len(hyp) + 1):
        d[0][j] = j
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1,
                          d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]))
    return d[len(ref)][len(hyp)]


def wer(ref_text: str, hyp_text: str, digits_as_words: bool) -> float:
    ref = tokens(ref_text, digits_as_words)
    hyp = tokens(hyp_text, digits_as_words)
    if not ref:
        return 0.0
    return 100.0 * edit_distance(ref, hyp) / len(ref)


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = p * (len(ordered) - 1)
    low, high = math.floor(pos), math.ceil(pos)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def read_wav(path: Path) -> tuple[bytes, int, float]:
    w = wave.open(str(path), "rb")
    pcm = w.readframes(w.getnframes())
    rate, frames = w.getframerate(), w.getnframes()
    w.close()
    return pcm, rate, frames / rate


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="measure_eval_set", description=__doc__)
    ap.add_argument("--model", default="tiny.en")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tts", action="store_true", help="also time the first audio of the reply")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    manifest = json.loads((SET_DIR / "manifest.json").read_text())["clips"]
    if args.limit:
        manifest = manifest[: args.limit]

    ok, why = local_available()
    if not ok:
        print(f"cannot run the local recogniser here: {why}")
        return 2

    _load_dotenv()
    speaker = None
    if args.tts:
        from redwater.tts import SarvamStreamTts
        if not os.environ.get("SARVAM_API_KEY"):
            print("SARVAM_API_KEY is not set; skipping the speech stage")
            args.tts = False
        else:
            speaker = SarvamStreamTts()

    stt = LocalWhisper(args.model)
    brain = RulesBrain()
    rows = []
    for index, clip in enumerate(manifest, start=1):
        path = SET_DIR / clip["file"]
        pcm, rate, seconds = read_wav(path)

        t0 = time.perf_counter()
        heard = stt.transcribe(pcm, rate)
        stt_ms = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        reply = brain.respond(heard or "")
        decide_ms = (time.perf_counter() - t0) * 1000

        tts_ms = None
        if args.tts and reply.text:
            t0 = time.perf_counter()
            first = next(iter(speaker.synthesize_stream(reply.text)), None)
            tts_ms = (time.perf_counter() - t0) * 1000 if first else None

        row = {
            "file": clip["file"],
            "category": clip["category"],
            "audio_s": round(seconds, 2),
            "reference": clip["reference"],
            "heard": heard,
            "wer_strict": round(wer(clip["reference"], heard, False), 1),
            "wer_digits": round(wer(clip["reference"], heard, True), 1),
            "stt_ms": round(stt_ms, 1),
            "decide_ms": round(decide_ms, 2),
            "tts_first_audio_ms": None if tts_ms is None else round(tts_ms, 1),
        }
        rows.append(row)
        print(f"[{index:>2}/{len(manifest)}] {clip['file']:<44} "
              f"wer {row['wer_digits']:>5.1f}%  stt {row['stt_ms']:>7.1f} ms")

    def overall(key: str) -> float:
        total = sum(len(tokens(r["reference"], key == "wer_digits")) for r in rows)
        errors = sum(edit_distance(tokens(r["reference"], key == "wer_digits"),
                                   tokens(r["heard"], key == "wer_digits")) for r in rows)
        return round(100.0 * errors / total, 1) if total else 0.0

    by_category: dict[str, list[dict]] = {}
    for row in rows:
        # "synthetic, numbers, other voice" groups under "numbers": the second field is
        # what the clip is testing, the first is where the speech came from
        parts = [part.strip() for part in row["category"].split(",")]
        key = parts[1] if len(parts) > 1 else parts[0]
        by_category.setdefault(key, []).append(row)

    by_source: dict[str, list[dict]] = {}
    for row in rows:
        by_source.setdefault(row["category"].split(",")[0].strip(), []).append(row)

    def cat_wer(group: list[dict]) -> float:
        total = sum(len(tokens(r["reference"], True)) for r in group)
        errors = sum(edit_distance(tokens(r["reference"], True), tokens(r["heard"], True))
                     for r in group)
        return round(100.0 * errors / total, 1) if total else 0.0

    worst = sorted(rows, key=lambda r: (-r["wer_digits"], r["file"]))[:5]
    stt_times = [r["stt_ms"] for r in rows]
    decide_times = [r["decide_ms"] for r in rows]
    tts_times = [r["tts_first_audio_ms"] for r in rows if r["tts_first_audio_ms"]]

    payload = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "model": args.model,
        "clips": len(rows),
        "wer_overall_strict_pct": overall("wer_strict"),
        "wer_overall_digits_pct": overall("wer_digits"),
        "wer_by_category": {k: cat_wer(v) for k, v in sorted(by_category.items())},
        "clips_by_category": {k: len(v) for k, v in sorted(by_category.items())},
        "wer_by_source": {k: cat_wer(v) for k, v in sorted(by_source.items())},
        "clips_by_source": {k: len(v) for k, v in sorted(by_source.items())},
        "worst_five": [{"file": r["file"], "wer_pct": r["wer_digits"],
                        "reference": r["reference"], "heard": r["heard"]} for r in worst],
        "latency_ms": {
            "stt": {"p50": round(percentile(stt_times, 0.5), 1),
                    "p95": round(percentile(stt_times, 0.95), 1),
                    "max": round(max(stt_times), 1)},
            "decide": {"p50": round(percentile(decide_times, 0.5), 2),
                       "p95": round(percentile(decide_times, 0.95), 2)},
            "tts_first_audio": ({"p50": round(percentile(tts_times, 0.5), 1),
                                 "p95": round(percentile(tts_times, 0.95), 1),
                                 "samples": len(tts_times)} if tts_times else "not measured"),
        },
        "rows": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1) + "\n")

    print(f"\n{len(rows)} clips   WER {payload['wer_overall_digits_pct']}% "
          f"(strict {payload['wer_overall_strict_pct']}%)")
    for source, value in payload["wer_by_source"].items():
        print(f"  from {source:<18}{payload['clips_by_source'][source]:>3} clips   WER {value:>5.1f}%")
    for category, value in payload["wer_by_category"].items():
        print(f"  {category:<22}{payload['clips_by_category'][category]:>3} clips"
              f"   WER {value:>5.1f}%")
    print("  worst five: " + ", ".join(f"{r['file']} {r['wer_digits']}%" for r in worst))
    lat = payload["latency_ms"]
    print(f"  stt p50 {lat['stt']['p50']} ms  p95 {lat['stt']['p95']} ms")
    print(f"  decide p50 {lat['decide']['p50']} ms  p95 {lat['decide']['p95']} ms")
    if tts_times:
        print(f"  tts first audio p50 {lat['tts_first_audio']['p50']} ms  "
              f"p95 {lat['tts_first_audio']['p95']} ms  n={len(tts_times)}")
    print(f"  written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
