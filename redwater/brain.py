"""The thinking layer: a deterministic rule brain, or an LLM behind the same call.

The rule brain exists so the assistant works with no keys and so every behaviour
has a test that does not depend on a model's mood. The LLM path is what makes the
personas worth listening to; it is selected by REDWATER_LLM and answers through the
same `respond()` signature, so nothing else in the system changes.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass

from redwater import personas
from redwater.summary import Summary, Turn, summarise


@dataclass
class Reply:
    text: str
    soul: str
    tool_call: dict | None = None
    # which brain actually produced this text, and why it is not the one that was asked
    # for. A label that does not match what ran is worse than no label at all.
    engine: str = "rules"
    fallback: str | None = None


class RulesBrain:
    """Small, honest, no-key brain. Good enough to demo the plumbing."""

    def __init__(self, router: personas.Router | None = None):
        self.router = router or personas.Router()
        self.turns: list[Turn] = []

    def observe(self, speaker: str, text: str, t: float = 0.0) -> None:
        self.turns.append(Turn(speaker=speaker, text=text, t=t))

    def respond(self, instruction: str, summary: Summary | None = None) -> Reply:
        route = self.router.route(instruction)
        low = instruction.lower().strip()
        s = summary or summarise(self.turns)

        # A follow-up is secretary work whatever the last turn did to the soul: routing a
        # "task for Ramesh" to the pm because the previous question was about pricing means
        # the task never gets proposed at all.
        call = self._proposed_action(low)
        if call:
            return Reply(f"Say approve and I will create the follow-up: {call['args']['title']}.",
                         personas.SECRETARY, tool_call=call)

        if route.soul == personas.PM:
            return Reply(self._pm(low, s), personas.PM)
        return Reply(self._secretary(low, s), personas.SECRETARY)

    @staticmethod
    def _proposed_action(low: str) -> dict | None:
        if low.rstrip().endswith("?"):
            return None
        m = re.search(r"(?:follow[- ]?up|task|remind me|reminder)\s*(?:for|to|about)?\s*(.+)", low)
        if not m:
            return None
        title = m.group(1).strip(" .")
        if not title:
            return None
        # "remind me what the budget was" asks for a fact; it is not a task
        if title.split()[0] in ("what", "why", "how", "who", "when", "where", "which",
                                "whether", "if", "that"):
            return None
        owner = None
        named = re.search(r"\b(?:for|with)\s+([a-z][a-z'\-]+)\b", low)
        if named and named.group(1) not in ("the", "a", "me", "this", "that"):
            owner = named.group(1).capitalize()
        if owner:
            # "follow up for Ana to send the deck": the name is the owner, not the task,
            # and the same holds when the phrase is "with Sam on the numbers"
            title = re.sub(rf"^(?:with|for)\s+{re.escape(owner)}\b", "", title, flags=re.I)
            if title.lower().startswith(owner.lower()):
                title = title[len(owner):]
            title = title.strip()
        # "follow up for me to send the deck": "me" is the speaker, not the task
        title = re.sub(r"^me\s+to\s+", "", title, flags=re.I).strip()
        if title.lower().startswith("to "):
            title = title[3:].strip()
        if not title:
            return None
        return {"tool": "create_followup", "args": {"title": title, "owner": owner}}

    # ---- secretary -----------------------------------------------------
    def _secretary(self, low: str, s: Summary) -> str:
        if any(k in low for k in ("summary", "summarise", "summarize", "recap")):
            return s.render()
        if "what did we decide" in low or "decision" in low:
            return ("Decided: " + s.decisions[0]) if s.decisions else "Nothing decided yet."
        if "next" in low or "agenda" in low:
            return ("Next: " + s.actions[0]) if s.actions else "No actions logged yet."
        if "who owns" in low:
            owners = [a for a in s.actions if ":" in a]
            return ("Owner so far: " + owners[0]) if owners else "No owner set yet."
        if "time" in low:
            return "I can hold a timer, but this build does not read a clock."
        return "I heard you. Ask for the summary, a decision, or a follow-up."

    # ---- pm ------------------------------------------------------------
    def _pm(self, low: str, s: Summary) -> str:
        risk = s.open_questions[0] if s.open_questions else "no blocking risk was said out loud"
        decided = s.decisions[0] if s.decisions else "nothing firm was decided"
        action = s.actions[0] if s.actions else "no owner was assigned"
        return (
            f"Read of the meeting: {decided}. The risk that matters: {risk}. "
            f"Owner position: {action}. "
            "Option A: ship the narrow slice the meeting actually agreed, this week. "
            "Option B: hold for the wider build and re-decide once numbers exist. "
            "Recommendation: A, because it produces the evidence B is waiting for."
        )


class LlmBrain(RulesBrain):
    """Same interface, real model. Groq's free tier by default."""

    # Model ids retire. These are the ones that answered on 2026-12-12; override either
    # with REDWATER_LLM_MODEL without touching the code.
    ENDPOINTS = {
        "groq": ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b",
                 "GROQ_API_KEY"),
        "sarvam": ("https://api.sarvam.ai/v1/chat/completions", "sarvam-105b", "SARVAM_API_KEY"),
    }

    def __init__(self, provider: str = "groq", router: personas.Router | None = None,
                 timeout: float = 20.0):
        super().__init__(router)
        self.provider = provider
        self.timeout = timeout
        url, model, key = self.ENDPOINTS[provider]
        self.url, self.model, self.key_name = url, os.environ.get("REDWATER_LLM_MODEL", model), key

    def _transcript(self) -> str:
        return "\n".join(f"{t.speaker}: {t.text}" for t in self.turns[-40:]) or "(empty)"

    def respond(self, instruction: str, summary: Summary | None = None) -> Reply:
        route = self.router.route(instruction)
        style = personas.style_for(route.soul)
        key = os.environ.get(self.key_name, "")
        if not key:
            reply = super().respond(instruction, summary)
            reply.fallback = "no_key"
            return reply
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": style["system"]},
                {"role": "user", "content":
                    f"Transcript so far:\n{self._transcript()}\n\nInstruction: {instruction}"},
            ],
            "max_tokens": 400 if route.soul == personas.PM else 120,
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            self.url, data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                     "User-Agent": "redwater/0.1 (+https://github.com/ByteTrooper/red-water-trial)"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read())
            message = data["choices"][0]["message"]
            # a reasoning model can spend the whole budget before it writes an answer
            text = (message.get("content") or message.get("reasoning_content") or "").strip()
            if not text:
                raise ValueError("empty completion")
            return Reply(text, route.soul, engine=self.provider)
        except Exception as exc:  # network, quota, shape: fall back, never crash the session
            reply = super().respond(instruction, summary)
            reply.fallback = type(exc).__name__
            reply.text = f"{reply.text} (model unavailable: {type(exc).__name__})"
            return reply


# groq first: sarvam-105b is a reasoning model and in this configuration it returns
# its reasoning instead of the answer, which reads as the system prompt echoed back.
AUTO_ORDER = ("groq", "sarvam")


def build(kind: str, router: personas.Router | None = None):
    """`auto` uses a hosted model when its key is present, and rules when none is.

    Either way the reply says which one answered, so a page can never show a model's name
    over text the rules wrote.
    """
    if kind == "rules":
        return RulesBrain(router)
    if kind == "auto":
        for provider in AUTO_ORDER:
            key_name = LlmBrain.ENDPOINTS[provider][2]
            if os.environ.get(key_name):
                return LlmBrain(provider, router)
        return RulesBrain(router)
    return LlmBrain(kind, router)
