"""Run a temporary source snapshot inside an already running ARM64 test container."""
from __future__ import annotations

import argparse
import io
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = """
import os, runpy, sys, tarfile, tempfile
with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
    with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as bundle:
        bundle.extractall(tmp, filter="data")
    os.chdir(tmp)
    sys.path.insert(0, tmp)
    sys.argv = ["pilot_smoke", "--samples", "samples", "--arm64", *sys.argv[1:]]
    runpy.run_path("scripts/pilot_smoke.py", run_name="__main__")
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="redwater-pi")
    parser.add_argument("--python", default="/v/bin/python")
    parser.add_argument("--samples", type=Path, default=ROOT.parent / "showcase" / "samples")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    bundle = io.BytesIO()
    with tarfile.open(mode="w", fileobj=bundle) as archive:
        files = [ROOT / "scripts/pilot_smoke.py", ROOT / "redwater/web/index.html",
                 *sorted((ROOT / "redwater").glob("*.py"))]
        for file in files:
            archive.add(file, arcname=str(file.relative_to(ROOT)), recursive=False)
        for file in sorted(args.samples.glob("[1-5]-*.wav")):
            archive.add(file, arcname=f"samples/{file.name}", recursive=False)
    cmd = ["docker", "exec", "-i", "--workdir", "/tmp", args.container,
           "env", "-i", "HOME=/root", "PATH=/v/bin:/usr/local/bin:/usr/bin:/bin",
           "HF_HUB_OFFLINE=1", "HF_HUB_DISABLE_IMPLICIT_TOKEN=1",
           "OMP_NUM_THREADS=2", "OPENBLAS_NUM_THREADS=1", args.python, "-B", "-c", RUN]
    if args.all:
        cmd.append("--all")
    subprocess.run(cmd, input=bundle.getvalue(), check=True, timeout=1200)


if __name__ == "__main__":
    main()
