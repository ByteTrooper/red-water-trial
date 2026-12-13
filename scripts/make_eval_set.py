"""Build the held-out speech set: varied audio with a known reference transcript.

Two sources, because this machine has one real human recording and no local speech
synthesiser:

- **real**: the public-domain JFK clip already in the repo, varied acoustically with sox
  (four speaking rates, two noise levels). Same words every time, so the reference is exact.
- **synthetic**: generated here through Sarvam's free tier, which is the only speech
  synthesiser available. Content is the part that breaks recognisers: numbers, names,
  pincodes, Indian English speakers, mid-sentence pauses.

The set is written to `evals/audio/eval-set/` with a manifest holding the reference text and
the category of every clip, so the numbers can be reproduced and any bad category is visible
instead of averaged away.

    python scripts/make_eval_set.py            # needs SARVAM_API_KEY for the synthetic half
    python scripts/make_eval_set.py --real-only
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "evals" / "audio" / "eval-set"
SRC_REAL = REPO / "evals" / "audio" / "speech_public_domain.wav"
NOISE = REPO / "evals" / "audio" / "room_noise.wav"

JFK = ("and so my fellow americans ask not what your country can do for you "
       "ask what you can do for your country")

# (text, speaker, category) - what actually breaks a recogniser
SYNTHETIC = [
    ("The follow up goes to Ana, and the deck is due Friday.", "priya", "plain"),
    ("Red Water, what did we decide about the launch date?", "priya", "wake phrase"),
    ("The invoice number is four eight one two, and the amount is twelve thousand rupees.",
     "priya", "numbers"),
    ("Ana Fernandes will own the pricing page, and Ramesh will review it on Thursday.",
     "priya", "names"),
    ("Ship it to Indiranagar, Bangalore, pincode five six zero zero three eight.",
     "priya", "pincode"),
    ("The meeting moved to the twenty second of December at half past nine.",
     "priya", "dates"),
    ("Our Q three revenue was two point four million dollars, up eighteen percent.",
     "priya", "numbers"),
    ("Red Water, follow up for Ana to send the deck before Friday.", "priya", "instruction"),
    ("The vendor is Sarvam AI, and the contact is Priya at extension four zero two.",
     "priya", "names"),
    ("Schedule the review for eleven thirty, then the retro at four.", "priya", "times"),
    ("Hmm, let me think ... the budget is sixty lakh for the year.", "priya", "pause"),
    ("Okay so ... what I mean is ... we should wait for the numbers.", "priya", "pause"),
    ("The follow up goes to Ana, and the deck is due Friday.", "amelia_en_conversational",
     "plain, other voice"),
    ("Red Water, what did we decide about the launch date?", "amelia_en_conversational",
     "wake phrase, other voice"),
    ("The invoice number is four eight one two, and the amount is twelve thousand rupees.",
     "amelia_en_conversational", "numbers, other voice"),
    ("Ship it to Indiranagar, Bangalore, pincode five six zero zero three eight.",
     "amelia_en_conversational", "pincode, other voice"),
    ("The meeting moved to the twenty second of December at half past nine.",
     "amelia_en_conversational", "dates, other voice"),
    ("Ana Fernandes will own the pricing page, and Ramesh will review it on Thursday.",
     "amelia_en_conversational", "names, other voice"),
    ("Red Water, follow up for Ana to send the deck before Friday.",
     "amelia_en_conversational", "instruction, other voice"),
    ("The vendor is Sarvam AI, and the contact is Priya at extension four zero two.",
     "amelia_en_conversational", "names, other voice"),
    ("Our Q three revenue was two point four million dollars, up eighteen percent.",
     "amelia_en_conversational", "numbers, other voice"),
    ("Hmm, let me think ... the budget is sixty lakh for the year.",
     "amelia_en_conversational", "pause, other voice"),
    ("Schedule the review for eleven thirty, then the retro at four.",
     "amelia_en_conversational", "times, other voice"),
    ("Okay so ... what I mean is ... we should wait for the numbers.",
     "amelia_en_conversational", "pause, other voice"),
]


def sox(*args: str) -> None:
    subprocess.run(["sox", *args], check=True, capture_output=True)


def make_real(manifest: list[dict]) -> None:
    """One human recording, varied acoustically. Same words, so the reference is exact."""
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        noise = tmpdir / "noise.wav"
        # a bed of noise at a fixed level, so the two conditions differ by level only
        sox("-n", "-r", "16000", "-c", "1", str(noise), "synth", "11", "pinknoise", "vol", "0.05")
        quiet = tmpdir / "noise-quiet.wav"
        sox(str(noise), str(quiet), "vol", "0.35")

        for tempo, label in ((0.85, "slow"), (1.0, "normal"), (1.15, "fast"), (1.3, "veryfast")):
            for noise_file, noise_label in ((None, "clean"), (quiet, "noisy")):
                name = f"real-{label}-{noise_label}.wav"
                target = OUT / name
                if noise_file is None:
                    sox(str(SRC_REAL), str(target), "tempo", str(tempo))
                else:
                    with tempfile.TemporaryDirectory() as t2:
                        spoken = Path(t2) / "spoken.wav"
                        sox(str(SRC_REAL), str(spoken), "tempo", str(tempo))
                        sox("-m", str(spoken), str(noise_file), str(target))
                manifest.append({
                    "file": name,
                    "reference": JFK,
                    "category": f"real speech, {label}, {noise_label}",
                    "source": "public-domain jfk.wav in this repo, varied with sox",
                })


def make_synthetic(manifest: list[dict]) -> None:
    sys.path.insert(0, str(REPO))
    from redwater.tts import SarvamTts

    for index, (text, speaker, category) in enumerate(SYNTHETIC, start=1):
        # the second voice only exists on the newer model, so ask for it explicitly
        if speaker.endswith("_en_conversational"):
            os.environ["SARVAM_TTS_MODEL"] = "bulbul:v4-flash"
        else:
            os.environ["SARVAM_TTS_MODEL"] = "bulbul:v3"
        voice = SarvamTts(speaker=speaker)
        audio = voice.synthesize(text)
        if not audio:
            raise RuntimeError(f"no audio for {text!r}")
        blob, _mime = audio
        name = f"synth-{index:02d}-{category.split(',')[0].replace(' ', '-')}.wav"
        (OUT / name).write_bytes(blob)
        manifest.append({
            "file": name,
            "reference": text,
            "category": f"synthetic, {category}",
            "source": f"Sarvam {voice.model}, speaker {speaker}",
        })


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real-only", action="store_true", help="skip the synthetic half")
    args = ap.parse_args()

    if shutil.which("sox") is None:
        print("sox is not installed; the real-speech variants need it")
        return 2

    OUT.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    make_real(manifest)
    if not args.real_only:
        if not os.environ.get("SARVAM_API_KEY"):
            print("SARVAM_API_KEY is not set; writing the real half only")
        else:
            make_synthetic(manifest)

    (OUT / "manifest.json").write_text(json.dumps({
        "generated": "scripts/make_eval_set.py",
        "clips": manifest,
    }, indent=1) + "\n")

    categories: dict[str, int] = {}
    for clip in manifest:
        key = clip["category"].split(",")[0]
        categories[key] = categories.get(key, 0) + 1
    print(f"{len(manifest)} clips in {OUT.relative_to(REPO)}: "
          + ", ".join(f"{k} {v}" for k, v in sorted(categories.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
