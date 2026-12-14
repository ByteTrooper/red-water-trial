"""Tools the hosted brain can call, with a schema, a timeout and an audit entry.

The model is a language model: it cannot read a clock and it cannot do arithmetic
reliably. Rather than let it guess, or refuse and sound broken, it gets a small set of
tools it can call, each described to the model with a JSON schema, each run here with a
wall-clock cap, and each recorded so the panel and the metrics log show what was called
and what came back.

Nothing in this module touches the transport. The audio path, the endpointer and the
barge-in detector are untouched; this is only what happens between a transcript and a
reply.
"""
from __future__ import annotations

import ast
import datetime as dt
import math
import operator
import re
import time
from collections.abc import Callable
from dataclasses import dataclass

MAX_EXPRESSION = 120


class ToolError(RuntimeError):
    """A tool refused or failed; the model is told why in plain words."""


# ----------------------------------------------------------------- arithmetic
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow}
_UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ToolError("only numbers are allowed")
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
            raise ToolError("that power is too large")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
        return _UN[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Call):  # round(2.5), abs(-3), sqrt(9): a short allowlist
        name = getattr(node.func, "id", "")
        allowed: dict[str, Callable] = {"round": round, "abs": abs, "sqrt": math.sqrt,
                                        "min": min, "max": max}
        if name not in allowed or node.keywords:
            raise ToolError(f"{name or 'that function'} is not allowed")
        return allowed[name](*[_eval_node(a) for a in node.args])
    raise ToolError("only arithmetic is allowed")


def calculate(expression: str) -> str:
    """Evaluate arithmetic safely. No eval, no names, no attribute access."""
    expression = (expression or "").strip().replace("×", "*").replace("÷", "/")
    # a thousands separator, not the comma between two arguments: round(2.345, 2)
    expression = re.sub(r"(?<=\d),(?=\d{3}\b)", "", expression)
    # a recogniser hears "2 x 3" as a letter, not a multiplication sign
    expression = re.sub(r"\s[xX]\s", "*", expression)
    if not expression or len(expression) > MAX_EXPRESSION:
        raise ToolError("give me a short arithmetic expression")
    try:
        value = _eval_node(ast.parse(expression, mode="eval"))
    except SyntaxError:
        raise ToolError("that is not arithmetic I can read") from None
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ToolError("that does not have a finite answer")
        value = round(value, 6)
        if value == int(value):
            value = int(value)
    return str(value)


# ----------------------------------------------------------------- the tools
@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    timeout: float
    run: Callable[..., str]
    args_preview: Callable[..., str] = lambda **a: ", ".join(f"{k}={v}" for k, v in a.items())

    def schema(self) -> dict:
        return {"type": "function",
                "function": {"name": self.name, "description": self.description,
                             "parameters": self.parameters}}


@dataclass
class ToolCall:
    """One audit entry: what was called, with what, how long it took, what came back."""
    name: str
    args: dict
    ok: bool
    ms: float
    result: str

    def as_dict(self) -> dict:
        return {"tool": self.name, "args": self.args, "ok": self.ok,
                "ms": round(self.ms, 1), "result": self.result[:300]}


ALIASES = {"calculate": "calculator", "calc": "calculator", "math": "calculator",
           "clock": "current_datetime", "time": "current_datetime", "date": "current_datetime",
           "now": "current_datetime", "notes": "meeting_notes", "summary": "summarise_meeting"}


class Registry:
    """The tools this build can actually run, plus a log of what it ran."""

    def __init__(self, timezone: str | None = None, notes: Callable[[], str] | None = None,
                 summary: Callable[[], str] | None = None,
                 propose: Callable[..., dict] | None = None):
        self.timezone = timezone
        self.notes = notes
        self.summary = summary
        self.propose = propose
        self.calls: list[ToolCall] = []
        self.tools: dict[str, Tool] = {}
        self._add(Tool(
            "current_datetime",
            "The real current date and time from the server clock, with the timezone. "
            "Call this whenever the date or the time is asked for.",
            {"type": "object", "properties": {}, "required": []}, 2.0, self._now))
        self._add(Tool(
            "calculator",
            "Evaluate an arithmetic expression exactly. Use this for any sum, percentage "
            "or comparison of numbers instead of working it out yourself.",
            {"type": "object",
             "properties": {"expression": {"type": "string",
                                           "description": "arithmetic only, e.g. '17/100*4800'"}},
             "required": ["expression"]}, 2.0, self._calculate,
            lambda expression="": str(expression)))
        self._add(Tool(
            "meeting_notes",
            "The decisions, actions and open questions captured from this meeting so far.",
            {"type": "object", "properties": {}, "required": []}, 3.0, self._notes))
        self._add(Tool(
            "summarise_meeting",
            "Summarise the meeting so far as a short spoken list of decisions and follow-ups.",
            {"type": "object", "properties": {}, "required": []}, 3.0, self._summary))
        if propose is not None:
            self._add(Tool(
                "propose_followup",
                "Propose a follow-up task for a named owner. It is only a proposal: the user "
                "approves or rejects it before anything is created.",
                {"type": "object",
                 "properties": {"owner": {"type": "string"},
                                "title": {"type": "string"}},
                 "required": ["title"]}, 2.0, self._propose,
                lambda owner="", title="": f"{title} for {owner or 'unassigned'}"))

    # ---- registry ------------------------------------------------------
    def _add(self, tool: Tool) -> None:
        self.tools[tool.name] = tool

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools.values()]

    def names(self) -> list[str]:
        return list(self.tools)

    def call(self, name: str, args: dict) -> ToolCall:
        name = ALIASES.get((name or "").strip().lower(), name)
        tool = self.tools.get(name)
        started = time.perf_counter()
        if tool is None:
            entry = ToolCall(name, args, False, 0.0, f"no such tool: {name}")
            self.calls.append(entry)
            return entry
        try:
            result = tool.run(**args)
            entry = ToolCall(name, args, True, (time.perf_counter() - started) * 1000, str(result))
        except ToolError as exc:
            entry = ToolCall(name, args, False, (time.perf_counter() - started) * 1000, str(exc))
        except TypeError as exc:
            entry = ToolCall(name, args, False, (time.perf_counter() - started) * 1000,
                             f"bad arguments: {exc}")
        except Exception as exc:  # a tool must never take the session down
            entry = ToolCall(name, args, False, (time.perf_counter() - started) * 1000,
                             f"{type(exc).__name__}: {exc}")
        if entry.ms > tool.timeout * 1000:  # recorded honestly rather than silently
            entry.ok = False
            entry.result = f"timed out after {tool.timeout:g}s: {entry.result}"
        self.calls.append(entry)
        return entry

    # ---- implementations ----------------------------------------------
    def _now(self) -> str:
        zone = None
        if self.timezone:
            try:
                from zoneinfo import ZoneInfo
                zone = ZoneInfo(self.timezone)
            except Exception:
                zone = None
        now = dt.datetime.now(zone).astimezone()
        spoken = now.strftime("%A, %-d %B %Y, %-I:%M %p") if hasattr(dt.date, "strftime") else str(now)
        return f"{spoken} {now.tzname() or ''} ({now.isoformat(timespec='seconds')})".strip()

    def _calculate(self, expression: str = "") -> str:
        return calculate(expression)

    def _notes(self) -> str:
        text = (self.notes or (lambda: ""))().strip()
        return text or "Nothing captured yet: no decisions, actions or open questions."

    def _summary(self) -> str:
        text = (self.summary or (lambda: ""))().strip()
        return text or "Nothing worth summarising yet."

    def _propose(self, title: str = "", owner: str = "") -> str:
        made = (self.propose or (lambda **_: {}))(title=title, owner=owner)
        return made.get("summary") or f"Proposed follow-up: {title}"


def build_registry(summary=None, notes=None, propose=None, timezone=None) -> Registry:
    return Registry(timezone=timezone, notes=notes, summary=summary, propose=propose)
