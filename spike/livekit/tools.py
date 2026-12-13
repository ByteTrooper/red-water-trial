"""The one tool, reused from `redwater.tools`, exposed to the graph as a LangChain tool.

The permission shape (propose -> approve -> undo) stays where it was. What changes is
who calls it: the graph node, not the framework's tool executor.
"""
from __future__ import annotations

import json

from langchain_core.tools import StructuredTool


def make_tools(mock, on_call=None) -> list[StructuredTool]:
    def create_followup(title: str, owner: str | None = None) -> str:
        """Propose a follow-up task for the meeting. It is proposed, not written: the
        person has to approve it before anything is created."""
        action = mock.propose("create_followup", title=title, owner=owner)
        if on_call:
            on_call(action)
        return json.dumps({"proposed": action.as_dict()["summary"], "id": action.id,
                           "state": action.state})

    return [
        StructuredTool.from_function(
            func=create_followup,
            name="create_followup",
            description=(
                "Propose a follow-up task. Use when someone asks for a follow-up, a task, "
                "a reminder or an action item. Nothing is written until it is approved."
            ),
        )
    ]
