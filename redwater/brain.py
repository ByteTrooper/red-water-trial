"""The thinking layer: a deterministic rule brain, or an LLM behind the same call.

The rule brain exists so the assistant works with no keys and so every behaviour
has a test that does not depend on a model's mood. The LLM paths (a local Ollama
model, or a hosted API) answer through the same `respond()` signature. They never
propose tool calls themselves: the rules brain decides when an action is proposed, so
approval stays in the one place that is tested. Any failure falls back to the rules
reply and says so in `Reply.fallback`; keys are read from the environment at call
time and appear in no reply, event or log.
"""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from redwater import language, personas
from redwater.summary import Summary, Turn, summarise

log = logging.getLogger(__name__)


@dataclass
class Reply:
    text: str
    soul: str
    tool_call: dict | None = None
    engine: str = "rules"            # what the operator selected
    used: str = "rules"              # what actually wrote the text
    fallback: str | None = None      # why used != engine
    provider: str | None = None      # which hosted provider answered, when more than one is tried
    tools: list = field(default_factory=list)   # audit entries for tools the model called
    usage: dict | None = None        # {"in": tokens, "out": tokens} when the provider reports it

    def info(self) -> dict:
        return {"engine": self.engine, "used": self.used, "fallback_reason": self.fallback,
                "provider": self.provider, "tools": self.tools, "usage": self.usage}


class RulesBrain:
    """Small, honest, no-key brain. Good enough to demo the plumbing."""

    def __init__(self, router: personas.Router | None = None):
        self.router = router or personas.Router()
        self.turns: list[Turn] = []
        self.heard: list[str] = []          # what the person said to it, for recall

    def observe(self, speaker: str, text: str, t: float = 0.0) -> None:
        self.turns.append(Turn(speaker=speaker, text=text, t=t))
        del self.turns[:-200]

    def respond(self, instruction: str, summary: Summary | None = None) -> Reply:
        # A code-mixed instruction is read as the English it carries. The words the
        # person actually said are what recall keeps, so "what did I just say" quotes
        # them and not the rewrite.
        # The rules only read the head of an instruction, and a pasted transcript can
        # be thousands of characters long: matching over all of it cost 5.5 s on a
        # 6,000-character turn. The model path already truncates; this one now does too.
        english = language.to_english(instruction[:1000])
        route = self.router.route(english)
        low = english.lower().strip()
        # what the person says is kept for recall, separately from the meeting turns:
        # a question is not meeting speech, and the summary must not learn it as one
        said = instruction.strip()
        if said and (not self.heard or self.heard[-1].strip().lower() != said.lower()):
            self.heard.append(said)
            del self.heard[:-200]
        s = summary or summarise(self.turns)

        # A follow-up is secretary work whatever the last turn did to the soul: routing a
        # "task for Ramesh" to the pm because the previous question was about pricing means
        # the task never gets proposed at all.
        call = self._proposed_action(low)
        if call:
            owner = call["args"]["owner"]
            who = f" for {owner}" if owner else ""
            return Reply(f"Create a follow-up{who} to {call['args']['title']}? Say approve or reject.",
                         personas.SECRETARY, tool_call=call)

        if route.soul == personas.PM:
            return Reply(self._pm(low, s), personas.PM)
        return Reply(self._secretary(low, s, said), personas.SECRETARY)

    @staticmethod
    def _proposed_action(low: str) -> dict | None:
        # a wake-gated turn can still carry the wake words into the instruction
        m = re.match(r"^(?:(?:ok|okay|hey|hi)?\s*(?:red\s*water|redwater)[,: ]+)?"
                     r"(?:(?:please|can you|could you|would you)\s+)*"
                     r"(?:(?:create|add|schedule|set|make)\s+(?:a\s+)?)?"
                     r"(?:follow[- ]?up|task|remind me|reminder)\b[,: ]+"
                     r"(?:(?:for|to|about)\s+)?(.+)", low)
        if not m:
            return None
        title = m.group(1).strip(" .?!")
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
    def _secretary(self, low: str, s: Summary, said_now: str = "") -> str:
        if any(k in low for k in ("summary", "summarise", "summarize", "recap")):
            return s.render()
        if "what did we decide" in low or "decision" in low:
            return ("Decided: " + s.decisions[-1]) if s.decisions else "Nothing decided yet."
        if "next" in low or "agenda" in low:
            return ("Next: " + s.actions[0]) if s.actions else "No actions logged yet."
        if "who owns" in low:
            owners = [a for a in s.actions if re.search(r"\b(?:owns|assigned to|will)\b", a, re.I)]
            wanted = set(re.findall(r"[a-z]+", low)) - {
                "who", "owns", "the", "a", "an", "it", "and", "when", "is", "what", "by", "please",
            }
            if wanted:
                owners = [a for a in owners if wanted & set(re.findall(r"[a-z]+", a.lower()))]
            return ("Owner so far: " + owners[-1]) if owners else "I didn't hear an owner for that."
        if "time" in low:
            return "I can hold a timer, but this build does not read a clock."
        recall = self._recall(low, said_now)
        if recall:
            return recall
        return "I heard you. Ask for the summary, a decision, or a follow-up."

    # ---- recall --------------------------------------------------------
    RECALL = re.compile(r"\b(?:what did i (?:just )?(?:say|give|tell|mention)|"
                        r"do you remember|what was (?:the|my) \w+|repeat that|say that back)\b", re.I)

    def _recall(self, low: str, said_now: str = "") -> str | None:
        """Answer a "what did I say" question from the transcript, with no model.

        A detail stated a few turns ago is exactly what a session is supposed to hold, and
        the no-key brain can quote it without guessing: it reads the turns it kept. The
        question itself is never the answer: a code-mixed "maine abhi kya kaha" does not
        match the English recall pattern, so it has to be excluded by identity.
        """
        if not self.RECALL.search(low):
            return None
        said = [t for t in self.heard if t.strip() and not self.RECALL.search(t)
                and t.strip().lower() != (said_now or "").strip().lower()]
        if not said:
            said = [f"{t.speaker}: {t.text}" for t in self.turns
                    if t.text.strip() and not self.RECALL.search(t.text)]
        if not said:
            return "Nothing yet: you have not told me anything in this session."
        wanted = [w for w in re.findall(r"[a-z]{4,}", low)
                  if w not in ("what", "that", "this", "give", "gave", "tell", "said", "say",
                               "back", "repeat", "remember", "just", "your", "with")]
        # prefer a turn that carries the word they asked about, or a number they dictated
        for turn in reversed(said):
            body = turn.lower()
            if any(w in body for w in wanted) or re.search(r"\d{3,}", body):
                return f'You said: "{turn.strip()}"'
        return f'You said: "{said[-1].strip()}"'

    # ---- pm ------------------------------------------------------------
    def _pm(self, low: str, s: Summary) -> str:
        risk = s.open_questions[0] if s.open_questions else "no blocking risk was said out loud"
        decided = s.decisions[0] if s.decisions else "nothing firm was decided"
        action = s.actions[0] if s.actions else "no owner was assigned"
        next_step = ("Resolve the open question before proceeding." if s.open_questions else
                     "Confirm the owner and due date." if not s.actions else
                     "Check the proposed next step with its owner.")
        return (f"Meeting read: {decided}. Open issue: {risk}. "
                f"Action: {action}. Recommendation: {next_step}")


ENGINES = ("rules", "ollama", "hosted")
MAX_TURNS, MAX_CHARS = 12, 2000
MODEL_NAME = re.compile(r"^[A-Za-z0-9._:/-]{1,80}$")
GROUND = (" How to answer. For a question about this meeting (a decision, an owner, what was said), "
          "use the transcript below, quote a short phrase when you state a decision or an owner, and "
          "mark anything you infer with '(inferred)'. What the person said to you in this session counts: "
          "if they told you a detail and ask for it back, quote it. Only if neither the meeting nor what "
          "they said covers it, say the meeting did not cover it; never tell someone their question is "
          "not in the transcript. For anything "
          "else (a general question, what you can do, the date), answer plainly from what you know. "
          "Only say you cannot answer when you truly have no way to know, and then say what you would "
          "need rather than blaming the notes. When asked the date or the time, use the current_datetime "
          "tool if you have it; only when it is missing say, in one sentence, that you do not read a "
          "clock. You have no calendar unless one is wired in. "
          "Never invent an owner, a date or a number. When a tool can answer the question - the clock, "
          "arithmetic, the meeting notes - call the tool instead of guessing or refusing. If a "
          "capability you need is not among your tools, name the missing one in one sentence. "
          "Keep it brief and spoken-friendly, and answer a direct question in the first sentence.")
DIRECT = re.compile(r"^\s*(who|what|when|where|which|how many|how much|is|are|did|does|do)\b", re.I)

class _ToolUseFailed(Exception):
    """The provider rejected a tool call the model wrote in plain text."""

    def __init__(self, name: str, args: dict):
        super().__init__(name)
        self.name = name
        self.args = args


class _Failure(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _tool_use_failure(raw: bytes):
    """Groq rejects a tool call the model wrote as text: read the call out of the error."""
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return None
    err = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(err, dict) or err.get("code") != "tool_use_failed":
        return None
    made = err.get("failed_generation") or ""
    try:
        call = json.loads(made) if isinstance(made, str) else made
    except Exception:
        return None
    if not isinstance(call, dict):
        return None
    name = str(call.get("name") or call.get("tool") or "")
    args = call.get("arguments") or call.get("parameters") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        args = {}
    return _ToolUseFailed(name, args)


def _reason(exc: Exception, local: bool) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return {401: "auth", 403: "auth", 429: "quota", 404: "model_missing" if local else "error"}.get(
            exc.code, "error")
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, urllib.error.URLError):
        return "timeout" if isinstance(exc.reason, TimeoutError) else "unreachable"
    return "error"


class ChatBrain(RulesBrain):
    """Rules decide proposals; a model words everything else. Subclasses supply `_call`."""

    engine = "rules"

    def __init__(self, router: personas.Router | None = None, timeout: float = 10.0):
        super().__init__(router)
        self.timeout = timeout
        self.registry = None          # redwater.assistant_tools.Registry, if this build has tools
        self.memory: list[str] = []   # what the user asked across turns, bounded

    MEMORY_TURNS = 8
    MEMORY_CHARS = 160

    def remember(self, instruction: str) -> None:
        """Keep a bounded rolling record of what was asked, oldest dropped first."""
        text = re.sub(r"\s+", " ", instruction or "").strip()[:self.MEMORY_CHARS]
        if text:
            self.memory.append(f"they asked: {text}")
            del self.memory[:-self.MEMORY_TURNS]

    def remember_reply(self, text: str) -> None:
        text = re.sub(r"\s+", " ", text or "").strip()[:self.MEMORY_CHARS]
        if text:
            self.memory.append(f"you answered: {text}")
            del self.memory[:-self.MEMORY_TURNS]

    CLOCK = re.compile(r"\b(date|day|time|clock|today|tonight|tomorrow|yesterday)\b", re.I)

    def prefetch(self, instruction: str) -> str:
        """Facts the model should not have to guess, fetched before it is asked.

        The clock is the one that matters: a reasoning model sometimes answers an empty
        turn instead of calling the tool, so the time is put in front of it as a fact and
        the tool stays available for everything else.
        """
        reg = self.registry
        if reg is None or "current_datetime" not in reg.names():
            return ""
        if not self.CLOCK.search(instruction or ""):
            return ""
        entry = reg.call("current_datetime", {})
        return f"The server clock now reads {entry.result}." if entry.ok else ""

    def _context(self) -> str:
        if not self.memory:
            return "(nothing yet: this is the first thing they have asked)"
        return "\n".join(f"- {line}" for line in self.memory)

    def _transcript(self) -> str:
        text = "\n".join(f"{t.speaker}: {t.text}" for t in self.turns[-MAX_TURNS:]) or "(empty)"
        return text[-MAX_CHARS:]

    def _call(self, system: str, user: str, max_tokens: int) -> str:
        raise NotImplementedError

    def respond(self, instruction: str, summary: Summary | None = None) -> Reply:
        s = summary or summarise(self.turns)
        base = super().respond(instruction, s)
        base.engine = self.engine
        if base.tool_call:  # a proposal always comes from rules, so approval is unchanged
            return base
        route = self.router.route(instruction)
        pm = route.soul == personas.PM and not DIRECT.match(instruction)  # a plain question gets a plain answer
        style = personas.style_for(personas.PM if pm else personas.SECRETARY)
        facts = self.prefetch(instruction)
        log.debug("brain turn: engine=%s registry=%s tools=%s facts=%s",
                  self.engine, self.registry is not None,
                  len(self.registry.names()) if self.registry else 0, bool(facts))
        said = "\n".join(f"- {line}" for line in self.heard[-8:]) or "(nothing yet)"
        user = (f"What they have said to you in this session, most recent last:\n{said}\n\n"
                + (f"What they asked before that:\n{self._context()}\n\n" if self.memory else "")
                + (f"Known facts: {facts}\n\n" if facts else "")
                + f"Transcript of the meeting (most recent last):\n{self._transcript()}\n\n"
                + f"Rule-extracted notes: {s.render()[:800]}\n\nInstruction: {instruction[:1000]}")
        self.remember(instruction)
        tools = list(getattr(self.registry, "calls", [])) if self.registry else []
        try:
            text = self._reply_text(style["system"] + GROUND, user, 400 if pm else 120)
            if not text:
                raise _Failure("error")
            fresh = [c.as_dict() for c in (getattr(self.registry, "calls", []) or [])[len(tools):]]
            if re.search(r"\b(?:summary|summari[sz]e|recap)\b", instruction, re.I) and s.actions:
                # Keep an attributed follow-up even when a short model reply drops it.
                action = s.actions[0].partition(": ")[2]
                if action and action.casefold() not in text.casefold():
                    text = f"{text} Follow-up: {action}."
            self.remember_reply(text)
            return Reply(text, route.soul, engine=self.engine, used=self.engine, tools=fresh)
        except _Failure as exc:
            base.fallback = exc.reason
            base.used = "rules"
            base.text = (f"{base.text} (the {self.engine} model did not answer: {exc.reason}; "
                         "this is the local rules answer)")
            log.warning("brain fallback (%s): %s", self.engine, exc.reason)
        except Exception as exc:  # network, quota, shape: never crash the session
            base.fallback = _reason(exc, local=self.engine == "ollama")
            detail = ""
            if isinstance(exc, urllib.error.HTTPError):
                try:
                    detail = " " + exc.read()[:400].decode("utf-8", "replace")
                except Exception:
                    detail = ""
            log.warning("brain fallback (%s): %s: %s%s", self.engine, type(exc).__name__, exc, detail)
            base.used = "rules"
            base.text = (f"{base.text} (the {self.engine} model did not answer: {base.fallback}; "
                         "this is the local rules answer)")
        return base

    def _reply_text(self, system: str, user: str, max_tokens: int) -> str:
        """Default: one plain call. HostedBrain overrides this to run tool calls."""
        return self._call(system, user, max_tokens)

    def _post(self, url: str, body: dict, headers: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "redwater/1.0", **headers})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read(1_000_000))


class OllamaBrain(ChatBrain):
    """A model on this machine or LAN. The base URL comes from the environment only."""

    engine = "ollama"

    def __init__(self, router=None, base_url: str | None = None, model: str | None = None,
                 timeout: float = 15.0):
        super().__init__(router, timeout)
        self.base_url = (base_url or os.environ.get("REDWATER_OLLAMA_URL")
                         or "http://127.0.0.1:11434").rstrip("/")
        m = model or os.environ.get("REDWATER_OLLAMA_MODEL") or "qwen2.5:1.5b"
        self.model = m if MODEL_NAME.match(m) else "qwen2.5:1.5b"

    def _call(self, system: str, user: str, max_tokens: int) -> str:
        data = self._post(f"{self.base_url}/api/chat", {
            "model": self.model, "stream": False, "options": {"temperature": 0.2, "num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, {})
        self.last_usage = {"in": data.get("prompt_eval_count"), "out": data.get("eval_count")}
        return data["message"]["content"].strip()

    def check(self) -> dict:
        """Ask the server what it has pulled; nothing is claimed until it answers."""
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                names = [m.get("name", "") for m in json.loads(resp.read(1_000_000)).get("models", [])]
        except Exception as exc:
            return {"available": False, "model_present": False,
                    "note": f"Ollama is not reachable ({_reason(exc, True)})."}
        have = self.model in names or f"{self.model}:latest" in names
        return {"available": True, "model_present": have,
                "note": "Connected." if have else f"Connected, but model {self.model} is not pulled."}


class HostedBrain(ChatBrain):
    """A hosted API. Opt-in: nothing leaves the device unless this engine is selected."""

    engine = "hosted"
    ENDPOINTS = {
        "groq": ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b",
                 "GROQ_API_KEY"),
        "sarvam": ("https://api.sarvam.ai/v1/chat/completions", "sarvam-105b", "SARVAM_API_KEY"),
    }

    def __init__(self, router=None, provider: str | None = None, timeout: float = 8.0):
        super().__init__(router, timeout)
        self.provider = provider or os.environ.get("REDWATER_HOSTED_PROVIDER", "groq")
        if self.provider not in self.ENDPOINTS:
            self.provider = "groq"
        self.url, self.model, self.key_name = self.ENDPOINTS[self.provider]
        # two names for the same override: the pilot branch added one, the docs use the other
        self.model = (os.environ.get("REDWATER_HOSTED_MODEL")
                      or os.environ.get("REDWATER_LLM_MODEL") or self.model)
        self.answered_by: str | None = None   # which provider actually wrote the last reply

    def configured(self) -> bool:
        return bool(os.environ.get(self.key_name))

    def _select(self, provider: str) -> None:
        """Point this brain at one provider's endpoint, key and model."""
        self.provider = provider
        self.url, self.model, self.key_name = self.ENDPOINTS[provider]
        self.model = (os.environ.get("REDWATER_HOSTED_MODEL")
                      or os.environ.get("REDWATER_LLM_MODEL") or self.model)

    def _order(self) -> list[str]:
        """The selected provider first, then any other provider whose key is configured.

        Two models beat a nicer error: when the first is rate limited the reply still
        comes from a real model, and the reply names which one wrote it.
        """
        first = self.provider
        rest = [p for p in ("groq", "sarvam")
                if p != first and os.environ.get(self.ENDPOINTS[p][2])]
        return [first] + rest

    def _reply_text(self, system: str, user: str, max_tokens: int) -> str:
        """Try each configured provider once; only raise when every one of them failed."""
        first, last = self.provider, None
        for provider in self._order():
            if provider != self.provider:
                self._select(provider)
            try:
                text = self._reply_one(system, user, max_tokens)
            except Exception as exc:   # a 429, a timeout, a bad shape: try the next model
                last = exc
                log.warning("hosted provider failed: provider=%s error=%s: %s",
                            provider, type(exc).__name__, exc)
                continue
            self.answered_by = provider
            return text
        self._select(first)          # status() keeps reporting the configured provider
        raise last if last is not None else _Failure("error")

    def respond(self, instruction: str, summary: Summary | None = None) -> Reply:
        self.answered_by = None
        self.last_usage = None
        reply = super().respond(instruction, summary)
        if self.answered_by and not reply.fallback:
            reply.provider = self.answered_by
        if self.last_usage:
            reply.usage = dict(self.last_usage)
        return reply

    def _call(self, system: str, user: str, max_tokens: int) -> str:
        key = os.environ.get(self.key_name, "")
        if not key:
            raise _Failure("no_key")
        body = {"model": self.model, "max_tokens": max_tokens + 600, "temperature": 0.2,  # reasoning headroom
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.provider == "groq":
            body["reasoning_effort"] = "low"
        else:
            body["reasoning_effort"] = None  # sarvam-105b otherwise thinks through the whole budget
        data = self._post(self.url, body, {"Authorization": f"Bearer {key}"})
        self._add_usage(data.get("usage") or {})
        return (data["choices"][0]["message"].get("content") or "").strip()

    def _add_usage(self, usage: dict) -> None:
        """Keep the provider's own token counts, when it sends them.

        A cost per meeting that is not built on the provider's numbers is a guess, so
        nothing is estimated here: if the response has no usage block, nothing is recorded.
        """
        tokens_in = usage.get("prompt_tokens")
        tokens_out = usage.get("completion_tokens")
        if tokens_in is None and tokens_out is None:
            return
        current = getattr(self, "last_usage", None) or {"in": 0, "out": 0}
        current["in"] = (current.get("in") or 0) + (tokens_in or 0)
        current["out"] = (current.get("out") or 0) + (tokens_out or 0)
        self.last_usage = current

    MAX_TOOL_ROUNDS = 3

    def _reply_one(self, system: str, user: str, max_tokens: int) -> str:
        """Ask the model, run any tools it calls, and ask again with the results.

        Every call is bounded: at most MAX_TOOL_ROUNDS model turns, and each tool has
        its own timeout in the registry. A failed tool is reported to the model as a
        failure it must not paper over, so the reply can name what is missing.
        """
        reg = self.registry
        if reg is None or not reg.names():
            return self._call(system, user, max_tokens)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        last = ""
        for _ in range(self.MAX_TOOL_ROUNDS):
            try:
                message = self._chat(messages, reg.schemas(), max_tokens)
            except _ToolUseFailed as made:
                entry = reg.call(made.name, made.args)
                messages.append({"role": "user", "content":
                                 f"(the tool {made.name} returned "
                                 f"{'ok: ' if entry.ok else 'failed: '}{entry.result[:400]}. "
                                 "Answer the question with that, or say what is missing.)"})
                last = entry.result
                continue
            calls = message.get("tool_calls") or []
            if not calls:
                text = (message.get("content") or "").strip()
                if text:
                    return text
                log.warning("hosted turn was empty: finish=%s reasoning=%s",
                            message.get("finish_reason") or "?",
                            (message.get("reasoning") or "")[:120])
                # an empty turn happens with reasoning models: ask once more, plainly
                messages.append({"role": "user", "content":
                                 "Answer the last instruction in one spoken sentence."})
                continue
            messages.append({"role": "assistant", "content": message.get("content") or "",
                             "tool_calls": calls})
            for call in calls:
                fn = (call.get("function") or {})
                name = fn.get("name") or ""
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                entry = reg.call(name, args)
                messages.append({"role": "tool", "tool_call_id": call.get("id") or name,
                                 "name": name,
                                 "content": ("ok: " if entry.ok else "failed: ") + entry.result[:600]})
                last = entry.result
        return last if last else ""

    def _chat(self, messages: list, tools: list, max_tokens: int) -> dict:
        """One model turn that may return tool calls instead of text."""
        key = os.environ.get(self.key_name, "")
        if not key:
            raise _Failure("no_key")
        body = {"model": self.model, "max_tokens": max_tokens + 600, "temperature": 0.2,
                "messages": messages, "tools": tools, "tool_choice": "auto"}
        if self.provider == "groq":
            body["reasoning_effort"] = "low"
        else:
            body["reasoning_effort"] = None
        try:
            data = self._post(self.url, body, {"Authorization": f"Bearer {key}"})
        except urllib.error.HTTPError as exc:
            raw = b""
            try:
                raw = exc.read()
            except Exception:
                raw = b""
            made = _tool_use_failure(raw)
            if made is not None:
                raise made from None
            # Never log the payload: the request body carries the transcript and the
            # instruction. Status, error type and sizes are enough to debug a rejection.
            log.warning("hosted request rejected: status=%s error=%s body_bytes=%d "
                        "response_bytes=%d messages=%d",
                        getattr(exc, "code", "?"), type(exc).__name__, len(json.dumps(body)),
                        len(raw), len(body.get("messages") or []))
            raise
        self._add_usage(data.get("usage") or {})     # the tool-calling path costs tokens too
        return data["choices"][0]["message"] or {}

    def status(self) -> dict:
        ok = self.configured()
        return {"configured": ok, "provider": self.provider, "model": self.model, "off_device": True,
                "note": (f"Key configured on the server. Transcript text is sent to {self.provider} "
                         "when you speak." if ok else "No key is configured on the server.")}


def build(kind: str, router: personas.Router | None = None, model: str | None = None):
    """`kind` is an engine name; the older provider names select the hosted engine."""
    if kind == "rules":
        return RulesBrain(router)
    if kind == "ollama":
        return OllamaBrain(router, model=model)
    if kind == "hosted":
        return HostedBrain(router)
    return HostedBrain(router, provider=kind)

