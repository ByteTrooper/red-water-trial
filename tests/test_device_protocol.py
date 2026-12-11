"""The wire to the evidence, tested without a microphone.

Everything acoustic is measured on a device, but the plumbing that turns a cut-in into a
`stop_ms` row is ordinary code and is tested here. Without this, the first time that path
ran would be in front of a reviewer.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("websockets")

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "simulate_device.py"
spec = importlib.util.spec_from_file_location("simulate_device", SCRIPT)
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


def test_a_cut_in_becomes_a_stop_row_and_a_reply_becomes_a_response_row(tmp_path):
    log = tmp_path / "metrics.jsonl"
    log.write_text("")
    server = sim.boot(8811, str(log))
    try:
        events = asyncio.run(sim.drive(8811))
    finally:
        server.should_exit = True

    assert events["stop_events"], "a voiced cut-in over the device must stop it"
    assert events["stopped"], "the stop acknowledgement must come back"

    rows = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    by_field = {}
    for row in rows:
        for field in ("response_ms", "stop_ms", "words_reference"):
            if field in row:
                by_field[field] = row
    assert by_field["response_ms"]["response_ms"] == 120.0
    assert by_field["stop_ms"]["stop_ms"] == 45.0
    assert by_field["words_reference"]["words_heard_correct"] == 7
    assert all(r["source"] == "device" for r in by_field.values())
    assert all(r["commit"] for r in by_field.values()), "every row names the code that made it"
