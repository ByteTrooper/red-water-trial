"""One action, with approve and undo, on a mock tool.

The tool is `create_followup` - it "writes" a follow-up task to a mock task list
kept in memory. Nothing here touches a real company system: the point being shown
is the *permission* shape, not the integration.

States: proposed -> approved -> executed -> undone, and proposed -> rejected.
Undo removes only the task created by the approved action.
"""
from __future__ import annotations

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
    source: str = ""              # the sentence that caused this, for the approval trail
    created_at: float = field(default_factory=time.time)
    history: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"id": self.id, "tool": self.tool, "args": self.args, "state": self.state,
                "summary": describe(self.tool, self.args), "source": self.source,
                "history": self.history}


def describe(tool: str, args: dict) -> str:
    if tool == "create_followup":
        who = args.get("owner") or "unassigned"
        return f"Create follow-up \"{args.get('title', '')}\" for {who}"
    return f"{tool} {args}"


def approval_question(action: Action) -> str:
    """The words on screen for a proposed action, written from the action itself.

    A model can describe what it is about to do however it likes, and a reply that
    claims an action the code did not propose is worse than a clumsy sentence. This
    is built from the action that approve will actually run, so the sentence and the
    action cannot disagree.
    """
    if action.tool == "create_followup":
        who = action.args.get("owner")
        target = f" for {who}" if who else ""
        return f"Create a follow-up{target} to {action.args.get('title', '')}? Say approve or reject."
    return f"{describe(action.tool, action.args)}? Say approve or reject."


class MockTools:
    """A mock task list the assistant is allowed to write to, with undo."""

    def __init__(self):
        self.tasks: list[dict] = []
        self.actions: dict[str, Action] = {}
        self._ids = itertools.count(1)
        self._task_ids = itertools.count(1)

    # ---- proposal ------------------------------------------------------
    def propose(self, tool: str, source: str = "", **args) -> Action:
        if tool != "create_followup":
            raise ValueError(f"unknown tool {tool!r}")
        if not args.get("title"):
            raise ValueError("create_followup needs a title")
        action = Action(id=f"a{next(self._ids)}", tool=tool, args=args, source=source)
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
        self.tasks[:] = [task for task in self.tasks if task.get("from_action") != a.id]
        a.state = UNDONE
        a.history.append({"at": time.time(), "state": UNDONE})
        return a

    # ---- internals -----------------------------------------------------
    def _execute(self, a: Action) -> Action:
        self.tasks.append({"id": f"t{next(self._task_ids)}", "title": a.args["title"],
                           "owner": a.args.get("owner"), "from_action": a.id})
        a.state = EXECUTED
        a.history.append({"at": time.time(), "state": EXECUTED})
        return a

    def _get(self, action_id: str) -> Action:
        if action_id not in self.actions:
            raise KeyError(action_id)
        return self.actions[action_id]
