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


def test_no_document_hardcodes_a_test_count():
    """A count in prose rots the moment someone adds a test, and a stale number in a
    pitch is worse than no number. The count belongs in the check log, which is written
    every run; the documents point at it instead."""
    offenders = []
    for name in DOCS:
        path = REPO / name
        if not path.exists():
            continue
        for claimed in re.findall(r"(\d+)\s+tests?\b", path.read_text()):
            offenders.append(f"{name} says {claimed}")
    assert not offenders, (
        "these documents hardcode a test count: " + "; ".join(offenders) +
        ". Point at logs/checks/ instead; the suite has " + str(collected_tests()) + " tests today.")


def test_the_readme_says_where_the_numbers_come_from():
    readme = (REPO / "README.md").read_text().lower()
    assert "logs/" in readme and ("evidence" in readme)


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


def test_a_document_that_names_a_file_is_naming_one_that_exists():
    """`docs/NEXT-TWO-WEEKS.md` pointed at `docs/TEAM.md`, which has never existed.

    A reviewer who follows a reference into nothing stops trusting the rest of the page,
    and it costs one glob to check.
    """
    named = re.compile(r"`(docs/[A-Za-z0-9_.-]+\.md)`")
    missing = []
    for path in sorted(REPO.glob("docs/*.md")) + [REPO / "README.md", REPO / "evidence.md"]:
        for name in named.findall(path.read_text()):
            if not (REPO / name).exists():
                missing.append(f"{path.relative_to(REPO)} -> {name}")
    assert not missing, missing
