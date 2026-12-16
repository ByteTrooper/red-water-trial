"""The ten-defect self test has to stay honest, or it proves nothing.

`scripts/gate_selftest.py` breaks the repo ten ways and requires the gate to go red.
It finds each defect by an exact anchor string in a source file. When a refactor
changes that line the defect reports "not applied" - the run is still green, the
mechanism is dead, and nobody notices until a reviewer asks whether it ever worked.
These tests run in the gate, so a rotted anchor fails the build instead.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _selftest():
    path = REPO / "scripts" / "gate_selftest.py"
    spec = importlib.util.spec_from_file_location("gate_selftest", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_defect_anchor_still_matches_the_line_it_breaks():
    defects = _selftest().DEFECTS
    assert len(defects) == 10, f"the self test claims ten defects and defines {len(defects)}"
    broken = []
    for name, rel, old, _new, _why in defects:
        path = REPO / rel
        if not path.exists():
            broken.append(f"{name}: {rel} is gone")
            continue
        count = path.read_text().count(old)
        if count != 1:
            broken.append(f"{name}: {rel} matches {count} times, wanted exactly 1")
    assert not broken, "anchors that no longer match: " + "; ".join(broken)


def test_every_defect_names_what_breaks_and_marks_its_own_line():
    """An unmarked injection is a change somebody has to find by eye, and a defect with
    no stated consequence is a change nobody can judge."""
    defects = _selftest().DEFECTS
    assert len({name for name, *_ in defects}) == len(defects), "two defects share a name"
    for name, rel, old, new, why in defects:
        assert why.strip(), f"{name} does not say why it matters"
        assert "injected" in new, f"{name} does not mark the line it writes"
        assert new != old and (REPO / rel).exists(), name


def test_an_anchor_that_no_longer_matches_is_an_error_not_a_skipped_defect():
    selftest = _selftest()
    missing = ("a defect whose line moved", "redwater/config.py",
               "this anchor is not in the file", "import os  # injected", "nothing")
    before = (REPO / "redwater" / "config.py").read_text()
    with pytest.raises(RuntimeError, match="expected exactly one match"):
        selftest.apply(missing)
    assert (REPO / "redwater" / "config.py").read_text() == before
