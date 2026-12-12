"""Boot a diskless Pi 3B and run pi_check.py with the current session code."""
from __future__ import annotations

import argparse
import gzip
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
KERNEL = "6.8.0-1004-raspi"
PACKAGES = (
    "busybox-static", "python3.12-minimal", "libpython3.12-minimal", "libpython3.12-stdlib",
    "libc6", "libexpat1", "zlib1g", "libssl3t64", "libbz2-1.0", "libcrypt1",
    "libffi8", "liblzma5", "libsqlite3-0", f"linux-image-{KERNEL}", f"linux-modules-{KERNEL}",
)
INIT = """#!/bin/sh
export PATH=/usr/bin:/bin
busybox mount -t proc proc /proc
busybox mount -t sysfs sys /sys
busybox mount -t devtmpfs dev /dev
exec </dev/null >/dev/kmsg 2>&1
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
/usr/bin/python3.12 -u /app/pi_check.py --emulated --board 3
echo "Core check exited $?"
busybox reboot -f
"""


def prepare(packages, work):
    root, kernel = work / "root", work / "kernel"
    for name in PACKAGES:
        matches = list(packages.glob(f"{name}_*_arm64.deb"))
        if len(matches) != 1:
            raise SystemExit(f"Expected one verified ARM64 package for {name} in {packages}")
        dest = kernel if name.startswith("linux-") else root
        subprocess.run(["dpkg-deb", "--extract", matches[0], dest], check=True)
    for name in ("dev", "sys", "proc", "tmp", "app/redwater"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "lib").symlink_to("usr/lib")
    (root / "bin/sh").symlink_to("../usr/bin/busybox")
    for path in (REPO / "redwater").glob("*.py"):
        shutil.copyfile(path, root / "app/redwater" / path.name)
    shutil.copyfile(REPO / "scripts/pi_check.py", root / "app/pi_check.py")
    (root / "init").write_text(INIT)
    (root / "init").chmod(0o755)
    image, ramdisk = work / "Image", work / "ramdisk.gz"
    with gzip.open(kernel / f"boot/vmlinuz-{KERNEL}") as src, image.open("wb") as dest:
        shutil.copyfileobj(src, dest)
    names = subprocess.check_output(["find", ".", "-print0"], cwd=root)
    archive = subprocess.check_output(
        ["cpio", "-o", "--quiet", "--null", "--owner=0:0", "-H", "newc"], cwd=root, input=names)
    ramdisk.write_bytes(gzip.compress(archive, compresslevel=1))
    return image, ramdisk, next(kernel.rglob("bcm2710-rpi-3-b.dtb"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", type=Path, help="Trusted Ubuntu Noble ARM64 .deb directory")
    parser.add_argument("--qemu", default="qemu-system-aarch64")
    parser.add_argument("--list-packages", action="store_true")
    args = parser.parse_args()
    if args.list_packages:
        print(" ".join(PACKAGES))
        return
    if not args.packages:
        parser.error("--packages is required for boot")
    with tempfile.TemporaryDirectory() as directory:
        image, ramdisk, dtb = prepare(args.packages, Path(directory))
        command = [
            args.qemu, "-M", "raspi3b", "-kernel", image, "-dtb", dtb, "-initrd", ramdisk,
            "-nographic", "-monitor", "none", "-serial", "stdio", "-nic", "none", "-no-reboot",
            "-append", "earlycon=pl011,mmio32,0x3f201000 console=ttyAMA1,115200 "
                       "rdinit=/init panic=1 loglevel=7",
        ]
        run = subprocess.run(command, timeout=240, capture_output=True, text=True, errors="replace")
        log = run.stdout + run.stderr
        if run.returncode or "PASS Red Water session" not in log or "Core check exited 0" not in log:
            raise SystemExit("Guest check failed\n" + log[-3000:])
        for line in log.splitlines():
            if any(k in line for k in ("Machine model", "architecture", "PASS Red Water", "Core check",
                                       "Cannot get clock", "Warning: unable", "Failed to get GPIO 0")):
                print(line)


if __name__ == "__main__":
    main()
