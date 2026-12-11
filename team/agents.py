"""Role definitions and prompt assembly.

A role is a markdown file in team/roles/. A prompt is: role file + shared context
files + the task. The shared context is the same for every agent, which is the
whole point: rules and decisions live in the repo, not in someone's chat history.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROLES = ("planner", "builder", "tester", "reviewer")
CONTEXT_FILES = ("context/RULES.md", "context/PLAN.md", "context/DECISIONS.md",
                 "context/HANDOFF.md", "context/GLOSSARY.md")


@dataclass
class Role:
    name: str
    prompt: str
    can_write: bool

    @classmethod
    def load(cls, repo: str | Path, name: str) -> Role:
        if name not in ROLES:
            raise ValueError(f"unknown role {name!r}; expected one of {ROLES}")
        path = Path(repo) / "team" / "roles" / f"{name}.md"
        return cls(name=name, prompt=path.read_text(), can_write=name in ("builder", "planner"))


def shared_context(repo: str | Path) -> str:
    repo = Path(repo)
    chunks = []
    for rel in CONTEXT_FILES:
        p = repo / rel
        if p.exists():
            chunks.append(f"\n\n===== {rel} =====\n" + p.read_text())
    return "".join(chunks)


def build_prompt(repo: str | Path, role: str, task: dict) -> str:
    r = Role.load(repo, role)
    parts = [
        r.prompt,
        "\n\n===== shared context (authoritative) =====" + shared_context(repo),
        "\n\n===== your task =====",
        f"id: {task['id']}\ntitle: {task['title']}\naction: {task.get('action', 'noop')}",
        f"files you may touch (nothing else): {', '.join(task.get('files', []))}",
        f"payload: {task.get('payload', {})}",
        "\nWhen you are done, leave the tree in a state where `make check` passes.",
        "Do not edit files outside your scope. Do not add secrets. Do not invent numbers.",
    ]
    return "\n".join(parts)
