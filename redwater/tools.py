"""One action, with approve and undo, on a mock tool.

The tool is `create_followup` - it "writes" a follow-up task to a mock task list
kept in memory. Nothing here touches a real company system: the point being shown
is the *permission* shape, not the integration.

States: proposed -> approved -> executed -> undone, and proposed -> rejected.
Undo restores the list to exactly what it was before the action, which is checked
by comparing snapshots rather than trusting a delete.
"""
from __future__ import annotations

import copy
import itertools
import time
from dataclasses import dataclass, field

PROPOSED, APPROVED, EXECUTED, UNDONE, REJECTED = (
    "proposed", "approved", "executed", "undone", "rejected")


@dataclass
class Action:
    id: str
    tool: str
    args: dict
    state: str = PROPOSED
    created_at: float = field(default_factory=time.time)
    history: list = field(default_factory=list)
    snapshot: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"id": self.id, "tool": self.tool, "args": self.args, "state": self.state,
                "summary": describe(self.tool, self.args), "history": self.history}


def describe(tool: str, args: dict) -> str:
    if tool == "create_followup":
        who = args.get("owner") or "unassigned"
        return f"Create follow-up \"{args.get('title', '')}\" for {who}"
    return f"{tool} {args}"


class MockTools:
    """A mock task list the assistant is allowed to write to, with undo."""

    def __init__(self):
        self.tasks: list[dict] = []
        self.actions: dict[str, Action] = {}
        self._ids = itertools.count(1)

    # ---- proposal ------------------------------------------------------
    def propose(self, tool: str, **args) -> Action:
        if tool != "create_followup":
            raise ValueError(f"unknown tool {tool!r}")
        if not args.get("title"):
            raise ValueError("create_followup needs a title")
        action = Action(id=f"a{next(self._ids)}", tool=tool, args=args,
                        snapshot=copy.deepcopy(self.tasks))
        action.history.append({"at": time.time(), "state": PROPOSED})
        self.actions[action.id] = action
        return action

    # ---- permission ----------------------------------------------------
    def approve(self, action_id: str) -> Action:
        a = self._get(action_id)
        if a.state != PROPOSED:
            raise ValueError(f"{action_id} is {a.state}, not proposed")
        a.state = APPROVED
        a.history.append({"at": time.time(), "state": APPROVED})
        return self._execute(a)

    def reject(self, action_id: str) -> Action:
        a = self._get(action_id)
        if a.state != PROPOSED:
            raise ValueError(f"{action_id} is {a.state}, not proposed")
        a.state = REJECTED
        a.history.append({"at": time.time(), "state": REJECTED})
        return a

    # ---- undo ----------------------------------------------------------
    def undo(self, action_id: str) -> Action:
        a = self._get(action_id)
        if a.state not in (EXECUTED, APPROVED):
            raise ValueError(f"{action_id} is {a.state}; nothing to undo")
        self.tasks = copy.deepcopy(a.snapshot)
        a.state = UNDONE
        a.history.append({"at": time.time(), "state": UNDONE})
        return a

    # ---- internals -----------------------------------------------------
    def _execute(self, a: Action) -> Action:
        self.tasks.append({"id": f"t{len(self.tasks) + 1}", "title": a.args["title"],
                           "owner": a.args.get("owner"), "from_action": a.id})
        a.state = EXECUTED
        a.history.append({"at": time.time(), "state": EXECUTED})
        return a

    def _get(self, action_id: str) -> Action:
        if action_id not in self.actions:
            raise KeyError(action_id)
        return self.actions[action_id]
