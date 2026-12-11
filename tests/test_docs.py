"""The docs may not drift from the code.

A pitch that claims a test count the repo does not have is the kind of small lie that
makes a reviewer distrust every other number. This test reads the count out of pytest
and refuses any document that disagrees.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = ("README.md", "evidence.md", "docs/PITCH.md", "docs/VERIFY.md", "docs/LOOM-SCRIPTS.md")


def collected_tests() -> int:
    """Count the suite without running it, and without depending on pytest's summary
    wording: sum the per-file counts it prints."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                         cwd=str(REPO), capture_output=True, text=True).stdout
    per_file = re.findall(r"^(\S+\.py): (\d+)$", out, re.M)
    if per_file:
        return sum(int(n) for _, n in per_file)
    match = re.search(r"(\d+)\s+tests?\s+collected", out)
    assert match, out[-400:]
    return int(match.group(1))


def test_no_document_claims_a_wrong_test_count():
    actual = collected_tests()
    wrong = []
    for name in DOCS:
        path = REPO / name
        if not path.exists():
            continue
        for claimed in re.findall(r"(\d+)\s+tests?\b", path.read_text()):
            if int(claimed) != actual:
                wrong.append(f"{name} says {claimed}, the suite has {actual}")
    assert not wrong, "; ".join(wrong)


def test_every_document_the_readme_links_to_exists():
    readme = (REPO / "README.md").read_text()
    for target in re.findall(r"\]\(([^)]+)\)", readme):
        if target.startswith(("http://", "https://", "#")):
            continue
        assert (REPO / target).exists(), f"README links to {target}, which is not in the repo"


def test_the_documents_the_brief_asks_for_are_all_here():
    required = {
        "README.md": "a short README",
        "evidence.md": "before and after numbers, how they were measured, what still fails",
        "COSTS.md": "the what you used table",
        "docs/diagram.png": "a one-page diagram",
        "docs/PITCH.md": "the live pitch",
        "docs/LOOM-SCRIPTS.md": "both Loom recordings",
    }
    for name, why in required.items():
        assert (REPO / name).exists(), f"{name} is missing ({why})"
