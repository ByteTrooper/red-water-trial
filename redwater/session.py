"""The device: one state machine that decides what Red Water is allowed to do.

Everything the product promises is enforced here, and nowhere else:

  * it speaks only after being called (wake phrase or button)
  * it stops when cut in, fast, and then carries on
  * it survives a transport drop without making the user repeat themselves
  * it asks before it acts, and can undo the act
  * one assistant, several souls, with the switch announced

The class is deliberately transport-free: it takes inputs and returns events. The
websocket server and the offline replay harness both drive it, so what is measured
is the same code that runs on a device.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

from redwater import assistant_tools, personas, tools
from redwater.bargein import Detector, frame_rms
from redwater.config import Config
from redwater.metrics import Metrics, Row
from redwater.summary import Summary, Turn, summarise
from redwater.tools import EXECUTED, PROPOSED, MockTools
from redwater.wake import WakeGate, normalize

IDLE, LISTENING, THINKING, SPEAKING, INTERRUPTED, RECONNECTING = (
    "idle", "listening", "thinking", "speaking", "interrupted", "reconnecting")

APPROVE_WORDS = ("approve", "approved")
EXTRA_REJECT_WORDS = ("no", "cancel", "leave it")
REJECT_WORDS = ("reject", "cancel")

CONTINUE_CUES = ("go on", "continue", "carry on", "keep going", "go ahead", "as you were")


@dataclass
class Pending:
    """What must survive a cut-in or a dropped socket."""
    instruction: str = ""
    remaining: list[str] = field(default_factory=list)
    reply_text: str = ""
    persona: str = personas.SECRETARY


class Session:
    def __init__(self, cfg: Config | None = None, brain=None, metrics: Metrics | None = None,
                 clock=time.monotonic, mode: str = "after", source: str = "harness",
                 scenario: str = "session"):
        self.cfg = cfg or Config()
        self.brain = brain if brain is not None else __import__(
            "redwater.brain", fromlist=["build"]).build(self.cfg.llm)
        self.metrics = metrics or Metrics(self.cfg.log_path, self.cfg.db_path)
        self.clock = clock
        self.mode = mode
        self.source = source
        self.scenario = scenario

        phrases = tuple(p for p in (self.cfg.wake_phrase, "redwater") if p)
        self.wake = WakeGate(phrases)
        self.detector = Detector(threshold=self.cfg.vad_threshold,
                                 hangover_frames=self.cfg.vad_hangover_frames, mode=mode)
        self.tools = MockTools()
        self.registry = assistant_tools.build_registry(
            notes=self._recap,
            summary=self._recap,
            propose=self._tool_propose,
            timezone=os.environ.get("REDWATER_TIMEZONE") or None)
        if hasattr(self.brain, "registry"):
            self.brain.registry = self.registry
        self._tool_action: dict | None = None
        self._tool_question: str | None = None
        # Which think owns the answer. A turn that was talked over while it was still
        # composing must not speak when the model comes back.
        self._think_gen = 0
        self.aec = None
        self.state = IDLE
        self.pending = Pending()
        self.turns: list[Turn] = []
        self.persona = personas.SECRETARY

        # measurement bookkeeping
        self._t_speech_end: float | None = None
        self._t_cut_in: float | None = None
        self._t_first_audio: float | None = None
        self._idle_utterances = 0
        self._false_wakes = 0
        # A button press is an explicit call, so it licenses the next sentence on its own.
        # One shot: spent by the turn it opens, and the ambient rule that a later sentence
        # must say the name is untouched.
        self._called = False
        self._last_stop_ms: float | None = None
        self._resume_point: str | None = None

    # ------------------------------------------------------------------ in
    def on_button(self, t_ms: float = 0.0) -> list[dict]:
        if self.state in (SPEAKING, THINKING):
            return [self._ev("stop", reason="button", t_ms=t_ms)]
        self.state = LISTENING
        self._called = True
        return [self._ev("wake", reason="button", t_ms=t_ms)]

    def on_transcript(self, text: str, t_ms: float = 0.0, final: bool = True,
                      speaker: str = "user") -> list[dict]:
        text = (text or "").strip()
        if not text:
            return []
        call = self.wake.partition(text)
        said = normalize(call[1] if call and not call[0] else text)
        # a verdict or an undo counts even after the client's listen window closed:
        # the proposal is still on screen, and the pending action is the only guard needed
        if said in ("undo", "undo that", "take it back"):
            last = next((a for a in reversed(self.tools.actions.values()) if a.state == EXECUTED), None)
            if last:
                return self.on_undo(last.id, t_ms)

        verdict = self._spoken_verdict(said)
        if verdict:
            action_id, approve = verdict
            return (self.on_approve if approve else self.on_reject)(action_id, t_ms)

        if self.state == SPEAKING:
            # A typed sentence has no sound to cut, but the person is still talking over
            # the device. Stopping and answering is the same rule as the thinking branch;
            # ignoring it made the runbook's "cut in on it once" do nothing when the
            # reviewer has no microphone.
            self._think_gen += 1
            self.state = INTERRUPTED
            self._called = False
            out = [self._ev("stop", reason="cut_in_speaking", text=text, t_ms=t_ms)]
            if final and call and call[0]:
                self.brain.observe(speaker, call[0], t_ms)
            instruction = call[1] if call and not call[0] else ("" if call else text)
            self.pending.remaining = []
            self.state = LISTENING
            if not instruction:
                return out + [self._ev("wake", reason="name", t_ms=t_ms)]
            return out + self._think(instruction, t_ms)

        if self.state == THINKING:
            # Talked over while the answer was still being composed. There is no sound to
            # cut, so the answer itself is what stops: the in-flight turn loses its claim
            # on the session and the new sentence gets answered. Ignoring the sentence and
            # then speaking the old answer over the user is the bug this replaces.
            self._think_gen += 1
            self.state = INTERRUPTED
            out = [self._ev("stop", reason="cut_in_thinking", text=text, t_ms=t_ms)]
            if final and call and call[0]:
                self.brain.observe(speaker, call[0], t_ms)
            instruction = call[1] if call and not call[0] else ("" if call else text)
            self.pending.remaining = []
            self.state = LISTENING
            if not instruction:
                return out + [self._ev("wake", reason="name", t_ms=t_ms)]
            return out + self._think(instruction, t_ms)

        # The device's own instructions and verdicts must not become meeting evidence.
        context, instruction = call if call else ("", text)
        if self.state == IDLE and not call:
            context = text
        if final and context:
            self.brain.observe(speaker, context, t_ms)
        if self.state == IDLE:
            if not call:
                if self._called:
                    self._called = False
                    self.state = LISTENING
                    return ([self._ev("wake", reason="button", t_ms=t_ms)]
                            + self._think(instruction, t_ms))
                self._idle_utterances += 1
                return [self._ev("ignored", reason="not called", text=text, t_ms=t_ms)]
            self.state = LISTENING
            out = [self._ev("wake", reason="name", t_ms=t_ms)]
            if instruction:
                out += self._think(instruction, t_ms)
            return out

        if not instruction:
            self.state = LISTENING
            return [self._ev("wake", reason="name", t_ms=t_ms)]

        continuing = self.state == INTERRUPTED or any(c in text.lower() for c in CONTINUE_CUES)
        if not call and not continuing:
            # one wake does not license every later sentence in the room: a new turn has to
            # say the name again. A cut-in is the exception, because that continuation is
            # the same exchange, and so is a button press, which is a call the person made
            # on purpose - spent here, on this one sentence.
            if self._called:
                self._called = False
                return self._think(instruction, t_ms)
            self.state = IDLE
            self._idle_utterances += 1
            return [self._ev("ignored", reason="not called", text=text, t_ms=t_ms)]

        if self.state == INTERRUPTED:
            self.state = LISTENING
            if any(c in instruction.lower() for c in CONTINUE_CUES) and self.pending.remaining:
                return self._resume_reply(t_ms)
            self.pending.remaining = []
        if final and not call and re.match(r"(?i)^(we decided|we agreed|[a-z]+ (?:will|owns) )", text):
            if not re.match(r"(?i)^(who|what|how|when|why|where|which)\b", text):
                self.brain.observe(speaker, text, t_ms)
        return self._think(instruction, t_ms)

    def on_speech_end(self, t_ms: float) -> list[dict]:
        self._t_speech_end = t_ms
        return [self._ev("listening_done", t_ms=t_ms)]

    def on_frame(self, pcm: bytes, playing: bool, t_ms: float, ref: bytes = b"") -> list[dict]:
        if ref:  # the device's own playback for this frame: subtract our echo first
            if self.aec is None:
                from redwater.aec import Aec
                self.aec = Aec()
            pcm = self.aec.process(pcm, ref)
        rms = frame_rms(pcm) if pcm else 0.0
        ev = self.detector.observe(rms, playing, t_ms)
        if ev is None:
            return []
        # the stop clock starts when the user started, not when the detector fired
        self._t_cut_in = ev.get("t_ms", t_ms)
        self.state = INTERRUPTED
        self._resume_point = "sentence-boundary"
        return [self._ev("stop", reason="barge_in", t_ms=t_ms,
                         detail={"rms": ev["rms"], "floor": ev["floor"], "mode": self.mode})]

    def on_no_speech(self, t_ms: float) -> list[dict]:
        """Cut in on, but nobody said anything (a false stop): pick the reply back up."""
        if self.state != INTERRUPTED or not self.pending.remaining:
            return []
        self.state = LISTENING
        return self._resume_reply(t_ms)

    def on_stop_ack(self, t_ms: float) -> list[dict]:
        """The client says the speaker is actually quiet. This is the stop time."""
        self.detector.observe(0.0, False, t_ms)
        if self._t_cut_in is None:
            return []
        stop_ms = max(0.0, t_ms - self._t_cut_in)
        self._last_stop_ms = stop_ms
        self.metrics.write(Row(scenario=self.scenario, mode=self.mode, source=self.source,
                               stop_ms=round(stop_ms, 1),
                               note=f"cut-in at {self._t_cut_in:.0f}ms, quiet at {t_ms:.0f}ms"))
        self._t_cut_in = None
        return [self._ev("stopped", stop_ms=round(stop_ms, 1), t_ms=t_ms)]

    def on_first_audio(self, t_ms: float) -> list[dict]:
        if self._t_speech_end is None:
            return []
        response_ms = max(0.0, t_ms - self._t_speech_end)
        self.metrics.write(Row(scenario=self.scenario, mode=self.mode, source=self.source,
                               response_ms=round(response_ms, 1),
                               note=f"speech end {self._t_speech_end:.0f}ms -> first audio {t_ms:.0f}ms"))
        self._t_speech_end = None
        return [self._ev("response_measured", response_ms=round(response_ms, 1), t_ms=t_ms)]

    def on_speech_done(self, t_ms: float = 0.0) -> list[dict]:
        """The speaker went quiet on its own. The device stays awake, listening."""
        # A quiet browser may send no mic frames between two consecutive replies.
        self.detector.observe(0.0, False, t_ms)
        if self.state == SPEAKING:
            self.state = LISTENING
            self.pending.remaining = []
            return [self._ev("speech_done", t_ms=t_ms)]
        return []

    def on_idle_timeout(self, t_ms: float = 0.0) -> list[dict]:
        """A conversation that went quiet goes back to sleep: quiet unless called."""
        if self.state == LISTENING:
            self.state = IDLE
            return [self._ev("sleep", t_ms=t_ms)]
        return []

    def on_drop(self, t_ms: float = 0.0) -> list[dict]:
        if self.state in (SPEAKING, THINKING, LISTENING, INTERRUPTED):
            self.pending.instruction = self.pending.instruction or ""
            self.state = RECONNECTING
            return [self._ev("reconnecting", t_ms=t_ms, kept=bool(
                self.pending.reply_text or self.pending.instruction))]
        return []

    def on_resume(self, t_ms: float = 0.0) -> list[dict]:
        if self.state != RECONNECTING:
            return []
        restored = bool(self.pending.reply_text or self.pending.instruction)
        self.state = SPEAKING if self.pending.remaining else LISTENING
        out = [self._ev("resumed", t_ms=t_ms, restored=restored,
                        reply=self.pending.reply_text, remaining=self.pending.remaining)]
        if self.pending.remaining:
            out.append(self._ev("speak", text=" ".join(self.pending.remaining), t_ms=t_ms))
        return out

    def on_persona(self, name: str, t_ms: float = 0.0) -> list[dict]:
        if name not in personas.SOULS:
            return [self._ev("error", message=f"unknown soul {name!r}")]
        self.persona = name
        self.brain.router.current = name
        return [self._ev("persona", soul=name, t_ms=t_ms)]

    def visible_actions(self) -> dict:
        return {a.state: a.as_dict() for a in self.tools.actions.values()
                if a.state in (PROPOSED, EXECUTED)}

    def on_approve(self, action_id: str, t_ms: float = 0.0) -> list[dict]:
        try:
            action = self.tools.approve(action_id)
        except (KeyError, ValueError) as exc:
            return [self._ev("error", message=str(exc))]
        return [self._ev("tool_result", action=action.as_dict(), actions=self.visible_actions(), t_ms=t_ms),
                self._ev("speak", text=f"Done. {action.args.get('title', '')} is on the list. "
                                       "Say undo if that was wrong.", t_ms=t_ms)]

    def on_reject(self, action_id: str, t_ms: float = 0.0) -> list[dict]:
        try:
            action = self.tools.reject(action_id)
        except (KeyError, ValueError) as exc:
            return [self._ev("error", message=str(exc))]
        return [self._ev("tool_result", action=action.as_dict(), actions=self.visible_actions(), t_ms=t_ms),
                self._ev("speak", text="Cancelled. Nothing was written.", t_ms=t_ms)]

    def on_undo(self, action_id: str, t_ms: float = 0.0) -> list[dict]:
        try:
            action = self.tools.undo(action_id)
        except (KeyError, ValueError) as exc:
            return [self._ev("error", message=str(exc))]
        return [self._ev("tool_result", action=action.as_dict(), actions=self.visible_actions(), t_ms=t_ms),
                self._ev("speak", text="Undone. I removed that task.", t_ms=t_ms)]

    # --------------------------------------------------------------- internals
    def _recap(self) -> str:
        """The recap reflects current state: an action that was undone is not an action.

        The transcript still contains the sentence that proposed it, so the actions are
        rebuilt from the tool list rather than parsed out of what was said.
        """
        return self._current_summary().render()

    def _current_summary(self):
        """Everything the transcript said, minus any action that was undone or rejected,
        plus the tasks that are actually on the list right now."""
        s = summarise(self.brain.turns)
        gone = {a.args.get("title", "").lower()
                for a in self.tools.actions.values() if a.state in ("undone", "rejected")}
        s.actions = [a for a in s.actions if not any(t and t in a.lower() for t in gone)]
        for task in self.tools.tasks:
            title = task["title"].lower()
            if not any(title in a.lower() for a in s.actions):
                s.actions.append(f"{task['title']} (owner: {task.get('owner') or 'unassigned'})")
        return s

    def _spoken_verdict(self, said: str):
        """A verdict only counts while a proposal is waiting, so a stray "yes" in the room
        cannot write anything. The words are matched after punctuation is stripped, because
        a transcript arrives as "Approve." as often as "approve"."""
        said = said.strip().strip(".!?,;:").lower()
        approves = APPROVE_WORDS
        rejects = REJECT_WORDS + EXTRA_REJECT_WORDS
        if said not in approves + rejects:
            return None
        waiting = [a for a in self.tools.actions.values() if a.state == PROPOSED]
        return (waiting[-1].id, said in approves) if waiting else None

    def _tool_propose(self, title: str = "", owner: str = "") -> dict:
        """A follow-up proposed by the model, through the same approve/reject path."""
        for old in self.tools.actions.values():
            if old.state == PROPOSED:
                self.tools.reject(old.id)
        action = self.tools.propose("create_followup", title=title, owner=owner or None)
        self._tool_action = action.as_dict()
        # the words the person hears come from the action, not from the model: the model's
        # own sentence stays in the event as data, so the question and what approve runs
        # cannot disagree
        self._tool_question = tools.approval_question(action)
        return {"summary": f"Proposed follow-up: {action.as_dict()['summary']}"}

    def _audit_tools(self, tools: list) -> list[dict]:
        """Turn tool audit entries into page events and metric rows."""
        out = []
        for entry in tools or []:
            out.append(self._ev("tool_call", tool=entry.get("tool"), args=entry.get("args"),
                                ok=entry.get("ok"), ms=entry.get("ms"),
                                result=(entry.get("result") or "")[:300]))
            try:
                self.metrics.write(Row(scenario="tool_call", mode=self.mode, source=self.source,
                                       note=json.dumps(entry)[:900]))
            except Exception:  # a metric must never take the session down
                pass
        return out

    def _think(self, instruction: str, t_ms: float) -> list[dict]:
        self._think_gen += 1
        gen = self._think_gen
        self.state = THINKING
        self.pending.instruction = instruction
        out = [self._ev("thinking", text=instruction, t_ms=t_ms)]
        summary: Summary = self._current_summary()
        # Clear the proposal slot BEFORE the model runs: a model that calls the propose tool
        # fills it from inside respond(), and clearing afterwards threw the proposal away -
        # the turn then spoke "I've proposed a follow-up" with no Approve button, which is
        # the one thing this product says it never does.
        self._tool_action = None
        self._tool_question = None
        reply = self.brain.respond(instruction, summary)
        if getattr(reply, "usage", None):
            try:
                self.metrics.write(Row(scenario="tokens", mode=self.mode, source=self.source,
                                       tokens_in=reply.usage.get("in"),
                                       tokens_out=reply.usage.get("out"),
                                       note=f"engine={reply.used} provider={reply.provider or ''}"))
            except Exception:  # a metric must never take a turn down
                pass
        if gen != self._think_gen:
            # A later sentence superseded this one while the model was still working. The
            # answer is stale; say so in the log and leave the session to the newer turn.
            return [self._ev("dropped", text=instruction, t_ms=t_ms)]
        switched = reply.soul != self.persona
        self.persona = reply.soul
        if switched:
            out.append(self._ev("persona", soul=reply.soul, t_ms=t_ms, announced=True))
        if getattr(reply, "tools", None):
            out += self._audit_tools(reply.tools)
            if self._tool_action:
                question = self._tool_question or reply.text
                self.pending.reply_text = question
                self.state = SPEAKING
                out += [self._ev("speak", text=question, t_ms=t_ms, brain=reply.info(),
                                 model_text=reply.text),
                        self._ev("tool_proposal", action=self._tool_action, t_ms=t_ms)]
                self._tool_action = None
                self._tool_question = None
                return out
        if reply.tool_call:
            # Approval always refers to the sole proposal visible to the user.
            for old in self.tools.actions.values():
                if old.state == PROPOSED:
                    self.tools.reject(old.id)
            self.pending.remaining = []
            action = self.tools.propose(reply.tool_call["tool"], source=instruction,
                                        **reply.tool_call["args"])
            # The question is written from the action, not by the model: whatever the model
            # said about the action stays in the event as data, never as the words the person
            # hears, so the sentence and the action approve will run cannot disagree.
            question = tools.approval_question(action)
            self.pending.reply_text = question
            self.state = SPEAKING
            out += [self._ev("speak", text=question, t_ms=t_ms, brain=reply.info(),
                             model_text=reply.text),
                    self._ev("tool_proposal", action=action.as_dict(), t_ms=t_ms)]
            return out
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", reply.text) if s.strip()]
        self.pending.reply_text = reply.text
        self.pending.remaining = sentences[1:]
        self.state = SPEAKING
        out.append(self._ev("speak", text=reply.text, t_ms=t_ms, brain=reply.info()))
        return out

    def _resume_reply(self, t_ms: float) -> list[dict]:
        remaining = self.pending.remaining
        self.pending.remaining = []
        self.state = SPEAKING
        return [self._ev("resumed", t_ms=t_ms, restored=True, remaining=remaining),
                self._ev("speak", text=" ".join(remaining), t_ms=t_ms)]

    def _ev(self, kind: str, **kw) -> dict:
        base = {"type": kind, "state": self.state}
        base.update(kw)
        return base

    # ---------------------------------------------------------------- reporting
    def finalise(self, interruptions: tuple[int, int] | None = None,
                 reconnects: tuple[int, int] | None = None) -> None:
        row = Row(scenario=self.scenario, mode=self.mode, source=self.source,
                  idle_utterances=self._idle_utterances, false_wakes=self._false_wakes)
        if interruptions:
            row.interruptions_handled, row.interruptions_tried = interruptions
        if reconnects:
            row.reconnects_restored, row.reconnects_tried = reconnects
        self.metrics.write(row)
