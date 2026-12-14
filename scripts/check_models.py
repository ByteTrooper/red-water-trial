"""Print the recogniser's content hashes and say whether they are the pinned ones.

The pinned table is docs/MODELS.md. A hash that does not match means a different model than
the one every number in evidence.md came from, which is worth knowing before quoting a WER.

    python scripts/check_models.py [--model tiny.en]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

PINNED = {
    "model.bin": "1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a",
    "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
    "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
    "config.json": "14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5",
}
REVISION = "0d3d19a32d3338f10357c0889762bd8d64bbdeba"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="check_models", description=__doc__)
    ap.add_argument("--model", default="tiny.en")
    ap.add_argument("--cache", default=os.environ.get("HF_HOME", "~/.cache/huggingface"))
    args = ap.parse_args(argv)

    hub = Path(args.cache).expanduser() / "hub" / "models--Systran--faster-whisper-tiny.en"
    if not hub.exists():
        print(f"no cached model at {hub}; run the recogniser once to download it")
        return 2
    ref = hub / "refs" / "main"
    revision = ref.read_text().strip() if ref.exists() else "(unknown)"
    print(f"revision  {revision}")
    if revision != REVISION:
        print(f"  pinned  {REVISION}")

    bad = 0
    for name, want in PINNED.items():
        path = hub / "snapshots" / revision / name
        if not path.exists():
            print(f"{name:<16} missing")
            bad += 1
            continue
        got = digest(path)
        ok = got == want
        bad += 0 if ok else 1
        print(f"{name:<16} {'ok' if ok else 'MISMATCH'}  {got}")

    print("pinned model verified" if not bad else f"{bad} file(s) differ from docs/MODELS.md")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
