"""Check the board, ALSA enumeration and the transport-independent session offline."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import tempfile
from pathlib import Path

from redwater.config import Config
from redwater.session import Session


def info(root=Path("/")):
    def read(name):
        try:
            return (root / name).read_text().strip("\0\n")
        except OSError:
            return ""

    model = read("sys/firmware/devicetree/base/model") or read("proc/device-tree/model")
    audio = read("proc/asound/pcm").lower()
    return {
        "board": model or "unidentified", "architecture": platform.machine(),
        "kernel": platform.release(), "python": platform.python_version(),
        "capture_listed": "capture " in audio, "playback_listed": "playback " in audio,
        "packages": {name: bool(importlib.util.find_spec(name)) for name in
                     ("fastapi", "websockets", "faster_whisper", "onnxruntime", "piper")},
    }


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def exercise():
    with tempfile.TemporaryDirectory() as tmp:
        s = Session(Config(stt="injected", log_path=str(Path(tmp) / "check.jsonl")))
        event = s.on_transcript("We decided on Friday. Ben owns the draft by Thursday.")
        require(event[0]["type"] == "ignored", "Unexpected wake")
        require(s.on_transcript("Fed water")[0]["type"] == "ignored", "Near miss woke")
        ev = s.on_transcript("Red Water, summarise the meeting")
        reply = next(e["text"] for e in ev if e["type"] == "speak")
        require("Friday" in reply and "Ben" in reply and "Thursday" in reply, "Missing context")
        cuts = []
        for i in range(4):
            cuts.extend(s.on_frame(b"\x00\x30" * 512, True, 32 * i))
        require([e["type"] for e in cuts] == ["stop"], "Cut-in failed")
        require(s.on_stop_ack(128)[0]["type"] == "stopped", "Stop acknowledgement failed")
        s.on_drop()
        require(s.on_resume()[0]["restored"], "Resume failed")
        s.on_speech_done()
        ev = s.on_transcript("Red Water, follow up for Ana to send the deck")
        proposal = next(e["action"] for e in ev if e["type"] == "tool_proposal")
        require(not s.tools.tasks and proposal["args"]["owner"] == "Ana", "Bad proposal")
        s.on_approve(proposal["id"])
        require(len(s.tools.tasks) == 1, "Approval failed")
        s.on_undo(proposal["id"])
        require(not s.tools.tasks, "Undo failed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--board", choices=["3", "5"])
    p.add_argument("--require-audio", action="store_true")
    p.add_argument("--require-speech", action="store_true")
    p.add_argument("--emulated", action="store_true", help="Mark output as emulated")
    args = p.parse_args()
    os.environ.setdefault("REDWATER_REVISION", "preflight")
    report = info()
    report["test"] = "emulated" if args.emulated else "local compatibility"
    print(json.dumps(report, sort_keys=True), flush=True)
    if args.board:
        require(f"Raspberry Pi {args.board}" in report["board"], "Unexpected board model")
        require(report["architecture"] in ("arm64", "aarch64"), "Use a 64-bit OS")
    if args.require_audio:
        require(report["capture_listed"] and report["playback_listed"], "Check ALSA devices")
    if args.require_speech:
        from redwater.endpoint import Endpointer
        from redwater.stt import LocalWhisper

        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
        LocalWhisper().preload()
        require(not Endpointer().feed(bytes(1024)), "Silence triggered speech")
    exercise()
    print("PASS Red Water session: quiet, wake, recap, cut-in, resume, approval, undo", flush=True)


if __name__ == "__main__":
    main()
