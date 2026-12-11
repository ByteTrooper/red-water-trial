"""The four roles are the team. If they stop saying what they must, the team drifts."""
from pathlib import Path

import pytest

from team.agents import CONTEXT_FILES, ROLES, Role, build_prompt

REPO = Path(__file__).resolve().parent.parent

MUST_SAY = {
    "planner": ["one outcome per task", "name the files", "machine-checkable"],
    "builder": ["touch only the files in your scope", "no secrets", "make check"],
    "tester": ["fail", "bound", "never weaken"],
    "reviewer": ["scope", "truth", "approve"],
}


@pytest.mark.parametrize("role", ROLES)
def test_each_role_prompt_states_its_constraints(role):
    text = Role.load(REPO, role).prompt.lower()
    for needle in MUST_SAY[role]:
        assert needle in text, f"{role}.md no longer says {needle!r}"


def test_only_builders_and_planners_may_write():
    assert Role.load(REPO, "builder").can_write
    assert Role.load(REPO, "planner").can_write
    assert not Role.load(REPO, "tester").can_write
    assert not Role.load(REPO, "reviewer").can_write


def test_every_shared_context_file_exists():
    for rel in CONTEXT_FILES:
        assert (REPO / rel).exists(), f"{rel} is referenced but missing"


def test_the_prompt_carries_the_context_and_the_scope():
    prompt = build_prompt(REPO, "builder", {
        "id": "t-x", "title": "do a thing", "action": "write", "files": ["redwater/wake.py"],
        "payload": {}})
    assert "===== context/RULES.md =====" in prompt
    assert "redwater/wake.py" in prompt
    assert "no secrets" in prompt.lower()


def test_an_unknown_role_is_refused():
    with pytest.raises(ValueError):
        Role.load(REPO, "intern")
