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
    every run; the documents point at it instead.

    The eval set is the same small lie: the README and evidence.md both said twelve
    evals while the tree ran nineteen, because the number lived in a code comment that
    nobody re-reads when an eval is added. The eval count has one home, docs/EVALS.md,
    where the test below keeps it honest."""
    offenders = []
    for name in DOCS:
        path = REPO / name
        if not path.exists():
            continue
        text = path.read_text()
        for claimed in re.findall(r"(\d+)\s+tests?\b", text):
            offenders.append(f"{name} says {claimed} tests")
        for claimed in re.findall(r"(\d+)\s+evals?\b", text):
            offenders.append(f"{name} says {claimed} evals")
    assert not offenders, (
        "these documents hardcode a count: " + "; ".join(offenders) +
        ". Point at logs/checks/ for the suite and docs/EVALS.md for the eval set; "
        "the suite has " + str(collected_tests()) + " tests today.")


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
    and it costs one glob to check. The first version of this looked only at backticked
    `docs/*.md` names, and only in `docs/`, `README.md` and `evidence.md`, so the same
    mistake in a markdown link, or in any other directory, went unnoticed. This one reads
    every markdown file in the repo root and in `docs/` and checks both kinds of
    reference: a markdown link target, and a backticked path under a directory that is
    actually in this tree.

    `logs/pilot.jsonl` is the one allowed absence: the running instance writes it and a
    restart loses it, which both documents that name it say out loud.
    """
    allowed_missing = {"logs/pilot.jsonl"}
    roots = tuple(
        d.name + "/" for d in REPO.iterdir()
        if d.is_dir() and not d.name.startswith((".", "__"))
    )
    broken = []
    for page in sorted(REPO.glob("*.md")) + sorted(REPO.glob("docs/*.md")):
        text = page.read_text()
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            path = target.split("#")[0]
            if path and not (REPO / path).exists() and not (page.parent / path).exists():
                broken.append(f"{page.relative_to(REPO)} links to {target}")
        for name in sorted(set(re.findall(r"`([A-Za-z0-9_./<>-]+)`", text))):
            if not name.startswith(roots) or "<" in name or name.endswith("/"):
                continue
            if name in allowed_missing or (REPO / name).exists():
                continue
            broken.append(f"{page.relative_to(REPO)} names {name}")
    assert not broken, broken


def test_the_eval_table_lists_every_eval_and_the_right_number_of_them():
    """docs/EVALS.md is the page a reviewer reads to judge the gates, so it has to be the
    real list. It said twelve while the tree had nineteen, which is the same class of small
    lie as a test count in prose."""
    from evals.run import EVALS

    text = (REPO / "docs" / "EVALS.md").read_text()
    listed = set(re.findall(r"^\| `([a-z_]+)` \|", text, re.M))
    actual = {fn().name for fn in EVALS}
    missing = sorted(actual - listed)
    extra = sorted(listed - actual)
    assert not missing, f"docs/EVALS.md does not list: {', '.join(missing)}"
    assert not extra, f"docs/EVALS.md lists evals that do not exist: {', '.join(extra)}"
    words = {12: "Twelve", 13: "Thirteen", 14: "Fourteen", 15: "Fifteen", 16: "Sixteen",
             17: "Seventeen", 18: "Eighteen", 19: "Nineteen", 20: "Twenty", 21: "Twenty-one"}
    stated = re.search(r"^(Twelve|Thirteen|Fourteen|Fifteen|Sixteen|Seventeen|Eighteen|"
                       r"Nineteen|Twenty|Twenty-one) checks", text, re.M)
    assert stated, "docs/EVALS.md no longer opens with the number of checks"
    assert stated.group(1) == words.get(len(actual), stated.group(1)), (
        f"docs/EVALS.md says {stated.group(1)} checks; evals/run.py has {len(actual)}")


def test_the_readme_ceilings_are_the_ceilings_the_code_enforces():
    """The README states three numbers a reviewer can check against the running demo.

    They are the demo's promise about what it costs to hammer it, and they were written by
    hand next to the arithmetic that set them. Changing a default without touching the
    sentence would leave the page describing a limit nobody is under.
    """
    from redwater import basicauth

    text = (REPO / "README.md").read_text()
    empty = {}
    turns = basicauth.turn_limit(empty)
    minutes = basicauth.audio_budget(empty) / 60
    daily = basicauth.daily_turns(empty)

    stated = re.search(r"(\d+)\s+turns and (\d+)\s+minutes of audio an hour", text)
    assert stated, "the README no longer states the hourly ceilings in a form this can read"
    assert int(stated.group(1)) == turns, f"README says {stated.group(1)} turns, code enforces {turns}"
    assert int(stated.group(2)) == minutes, (
        f"README says {stated.group(2)} minutes of audio, code enforces {minutes:g}")

    per_day = re.search(r"(\d+)\s+paid answers a day", text)
    assert per_day, "the README no longer states the daily cap"
    assert int(per_day.group(1)) == daily, (
        f"README says {per_day.group(1)} paid answers a day, code enforces {daily}")
