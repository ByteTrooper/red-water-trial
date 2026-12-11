"""Time the pitch from the script, before you time it with your mouth.

This is an estimate, not a rehearsal: it counts the words you are meant to say in each
section and converts them at a speaking rate. It is useful for finding the section that
runs long and the sentences that are doing no work, which is what you would otherwise
discover live.

    python scripts/rehearse_pitch.py            # 140 words per minute
    python scripts/rehearse_pitch.py --wpm 160
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

PITCH = Path(__file__).resolve().parent.parent / "docs" / "PITCH.md"


def seconds(stamp: str) -> int:
    minutes, secs = stamp.split(":")
    return int(minutes) * 60 + int(secs)


def spoken_words(block: str) -> int:
    """An upper bound on what gets said: all the prose in the section, without code
    blocks, table rows, paths or the markdown that is only there for the reader. Stage
    directions count too, because in practice people read them out. If the upper bound
    already fits the slot, the section is safe; if it does not, something has to go."""
    text = re.sub(r"```.*?```", " ", block, flags=re.S)      # code blocks
    text = re.sub(r"^\|.*$", " ", text, flags=re.M)          # table rows
    text = re.sub(r"`[^`]*`", " ", text)                      # inline code and paths
    text = re.sub(r"^#+.*$", " ", text, flags=re.M)           # headings
    text = re.sub(r"\*\*|\*", "", text)                     # emphasis markers
    text = re.sub(r"\[[^\]]*\]\([^)]*\)", " ", text)        # links
    return len(text.split())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rehearse_pitch", description=__doc__)
    ap.add_argument("--wpm", type=int, default=140, help="speaking rate, words per minute")
    ap.add_argument("--path", default=str(PITCH))
    args = ap.parse_args(argv)

    text = Path(args.path).read_text()
    sections = re.split(r"\n## ", text)[1:]
    print(f"estimate at {args.wpm} words per minute. This is not a rehearsal; it finds the "
          "long sections.\n")
    print(f"{'section':<44}{'planned':>9}{'words':>7}{'est.':>7}{'delta':>7}  verdict")
    print("-" * 92)

    total_planned = total_est = 0
    for section in sections:
        title = section.splitlines()[0].strip()
        match = re.search(r"\((\d+:\d\d)-(\d+:\d\d)\)", title)
        if not match:
            continue
        planned = seconds(match.group(2)) - seconds(match.group(1))
        words = spoken_words(section)
        est = round(words / args.wpm * 60)
        delta = est - planned
        verdict = "fits" if delta <= 5 else ("tight" if delta <= 20 else "RUNS LONG")
        name = re.sub(r"\s*\(\d+:\d\d-\d+:\d\d\)", "", title)[:42]
        print(f"{name:<44}{planned:>8}s{words:>7}{est:>6}s{delta:>+6}s  {verdict}")
        total_planned += planned
        total_est += est

    print("-" * 92)
    print(f"{'total':<44}{total_planned:>8}s{'-':>7}{total_est:>6}s"
          f"{total_est - total_planned:>+6}s")
    print("\nThen do it once out loud with a timer. The estimate cannot tell you where you "
          "will pause, and the pause is usually what breaks the ten minutes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
