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

from redwater import assistant_tools, personas
from redwater.bargein import Detector, frame_rms
from redwater.config import Config
from redwater.metrics import Metrics, Row
from redwater.summary import Summary, Turn, summarise
from redwater.tools import EXECUTED, PROPOSED, MockTools
from redwater.wake import WakeGate, normalize

IDLE, LISTENING, THINKING, SPEAKING, INTERRUPTED, RECONNECTING = (
    "idle", "listening", "thinking", "speaking", "interrupted", "reconnecting")

APPROVE_WORDS = ("approve", "approved")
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
            notes=lambda: summarise(self.brain.turns).render(),
            summary=lambda: summarise(self.brain.turns).render(),
            propose=self._tool_propose,
            timezone=os.environ.get("REDWATER_TIMEZONE") or None)
        if hasattr(self.brain, "registry"):
            self.brain.registry = self.registry
        self._tool_action: dict | None = None
        self.aec = None
        self.state = IDLE
        self.pending = Pending()
        self.turns: list[Turn] = []
        self.persona = personas.SECRETARY

        # measurement bookkeeping
        self._t_speech_end: float | None = None
        self._stream_cancelled = False
        self._t_cut_in: float | None = None
        self._t_first_audio: float | None = None
        self._idle_utterances = 0
        self._false_wakes = 0
        self._last_stop_ms: float | None = None
        self._resume_point: str | None = None

    # ------------------------------------------------------------------ in
    def on_button(self, t_ms: float = 0.0) -> list[dict]:
        if self.state in (SPEAKING, THINKING):
            self.cancel_stream()
            return [self._ev("stop", reason="button", t_ms=t_ms)]
        self.state = LISTENING
        return [self._ev("wake", reason="button", t_ms=t_ms)]

    def on_transcript(self, text: str, t_ms: float = 0.0, final: bool = True,
                      speaker: str = "user") -> list[dict]:
        events, instruction = self._gate(text, t_ms, final, speaker)
        if instruction is None:
            return events
        return events + self._think(instruction, t_ms)

    def on_transcript_stream(self, text: str, t_ms: float = 0.0, final: bool = True,
                             speaker: str = "user"):
        """The same turn, with the reply spoken as it is written.

        Returns a list when the turn is not a reply (ignored, wake only, a verdict, an
        undo), exactly as `on_transcript` would. When it is a reply, it returns an
        iterator of event batches: `thinking`, then one `speak` per sentence, then
        `speak_done`. The last batch carries `final` on the last spoken sentence, so the
        page knows when the reply's audio is over. `cancel_stream()` stops it between
        chunks, which is what a cut-in does.
        """
        events, instruction = self._gate(text, t_ms, final, speaker)
        if instruction is None:
            return events
        return self._think_stream(instruction, t_ms, head=events)

    def _gate(self, text: str, t_ms: float, final: bool, speaker: str):
        """Everything the device decides before it thinks: (events, instruction to answer)."""
        text = (text or "").strip()
        if not text:
            return [], None
        call = self.wake.partition(text)
        said = normalize(call[1] if call and not call[0] else text)
        if said in ("undo", "undo that") and (call or self.state != IDLE):
            last = next((a for a in reversed(self.tools.actions.values()) if a.state == EXECUTED), None)
            if last:
                return self.on_undo(last.id, t_ms), None

        verdict = self._spoken_verdict(said) if call or self.state != IDLE else None
        if verdict:
            action_id, approve = verdict
            return (self.on_approve if approve else self.on_reject)(action_id, t_ms), None

        if self.state == SPEAKING:
            return [self._ev("ignored", reason="device is speaking", text=text, t_ms=t_ms)], None

        # The device's own instructions and verdicts must not become meeting evidence.
        context, instruction = call if call else ("", text)
        if self.state == IDLE and not call:
            context = text
        if final and context:
            self.brain.observe(speaker, context, t_ms)
        if self.state == IDLE:
            if not call:
                self._idle_utterances += 1
                return [self._ev("ignored", reason="not called", text=text, t_ms=t_ms)], None
            self.state = LISTENING
            out = [self._ev("wake", reason="name", t_ms=t_ms)]
            return (out, instruction) if instruction else (out, None)

        if not instruction:
            self.state = LISTENING
            return [self._ev("wake", reason="name", t_ms=t_ms)], None

        if self.state == INTERRUPTED:
            self.state = LISTENING
            if any(c in instruction.lower() for c in CONTINUE_CUES) and self.pending.remaining:
                return self._resume_reply(t_ms), None
            self.pending.remaining = []
        if final and not call and re.match(r"(?i)^(we decided|we agreed|[a-z]+ (?:will|owns) )", text):
            if not re.match(r"(?i)^(who|what|how|when|why|where|which)\b", text):
                self.brain.observe(speaker, text, t_ms)
        return [], instruction

    # ------------------------------------------------------- streaming a reply
    SENTENCE_END = re.compile(r"[.!?][\"')\u2019\u201d\]]*\s")
    FIRST_SENTENCE_CHARS = 180

    @classmethod
    def next_sentence(cls, buffer: str, first: bool = False):
        """The first complete sentence in `buffer`, or None while it is still arriving.

        The break needs the space after the terminator, so a decimal ("2.4 million") is
        never cut in half. A first sentence that runs long is cut at its last comma, so
        one breathless sentence cannot hold the whole reply back.
        """
        m = cls.SENTENCE_END.search(buffer)
        if m:
            return buffer[:m.end()]
        if first and len(buffer) > cls.FIRST_SENTENCE_CHARS:
            cut = max(buffer.rfind(", "), buffer.rfind(": "), buffer.rfind("; "))
            if cut > 40:
                return buffer[:cut + 1]
        return None

    @property
    def stream_cancelled(self) -> bool:
        """True once a cut-in has stopped the reply that is still being written."""
        return self._stream_cancelled

    def cancel_stream(self) -> None:
        """A cut-in: stop producing. The generator notices between chunks and closes."""
        self._stream_cancelled = True

    def _think_stream(self, instruction: str, t_ms: float, head=None):
        if not hasattr(self.brain, "stream"):
            yield (head or []) + self._think(instruction, t_ms)
            return
        self.state = THINKING
        self.pending.instruction = instruction
        self.pending.remaining = []
        self.pending.reply_text = ""
        self._stream_cancelled = False
        self._tool_action = None
        yield (head or []) + [self._ev("thinking", text=instruction, t_ms=t_ms)]
        summary = summarise(self.brain.turns)
        buffer, said, info, seq = "", [], {}, 0
        for chunk in self.brain.stream(instruction, summary):
            if self._stream_cancelled:
                break
            if chunk.info:
                info = chunk.info
            if chunk.soul != self.persona:
                self.persona = chunk.soul
                yield [self._ev("persona", soul=chunk.soul, t_ms=t_ms, announced=True)]
            buffer += chunk.text
            while True:
                sentence = self.next_sentence(buffer, first=not said)
                if sentence is None:
                    break
                buffer = buffer[len(sentence):].lstrip()
                if not sentence.strip():
                    continue
                said.append(sentence.strip())
                self.pending.reply_text = " ".join(said)
                self.state = SPEAKING
                yield [self._ev("speak", text=sentence.strip(), t_ms=t_ms, brain=info,
                                seq=seq, more=seq > 0, final=False)]
                seq += 1
            if chunk.final:
                break
        tail = buffer.strip()
        if tail and not self._stream_cancelled:
            said.append(tail)
            self.pending.reply_text = " ".join(said)
            self.state = SPEAKING
            yield [self._ev("speak", text=tail, t_ms=t_ms, brain=info, seq=seq,
                            more=seq > 0, final=True)]
            seq += 1
        if self._stream_cancelled:
            # whatever was written but not yet spoken is what "go on" carries on with
            if tail:
                self.pending.remaining = [tail] + list(self.pending.remaining)
            # the rest of this reply was never generated, so a model that keeps its own
            # memory must still know what it had already said when it is asked to go on
            if said and hasattr(self.brain, "remember_reply"):
                self.brain.remember_reply(" ".join(said))
            return
        self.pending.reply_text = " ".join(said)
        self.pending.remaining = []
        self.state = SPEAKING
        batch = [self._ev("speak_done", text=self.pending.reply_text, t_ms=t_ms, brain=info, seq=seq)]
        if self._tool_action:
            batch.append(self._ev("tool_proposal", action=self._tool_action, t_ms=t_ms))
            self._tool_action = None
        yield batch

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
        self.cancel_stream()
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
    def _spoken_verdict(self, said: str):
        """Only the exact word the device asked for, and only while a proposal waits:
        a stray "yes" in the room must never write anything."""
        if said not in APPROVE_WORDS + REJECT_WORDS:
            return None
        waiting = [a for a in self.tools.actions.values() if a.state == PROPOSED]
        return (waiting[-1].id, said in APPROVE_WORDS) if waiting else None

    def _tool_propose(self, title: str = "", owner: str = "") -> dict:
        """A follow-up proposed by the model, through the same approve/reject path."""
        for old in self.tools.actions.values():
            if old.state == PROPOSED:
                self.tools.reject(old.id)
        action = self.tools.propose("create_followup", title=title, owner=owner or None)
        self._tool_action = action.as_dict()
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
        self.state = THINKING
        self.pending.instruction = instruction
        out = [self._ev("thinking", text=instruction, t_ms=t_ms)]
        summary: Summary = summarise(self.brain.turns)
        reply = self.brain.respond(instruction, summary)
        switched = reply.soul != self.persona
        self.persona = reply.soul
        if switched:
            out.append(self._ev("persona", soul=reply.soul, t_ms=t_ms, announced=True))
        self._tool_action = None
        if getattr(reply, "tools", None):
            out += self._audit_tools(reply.tools)
            if self._tool_action:
                self.pending.reply_text = reply.text
                self.state = SPEAKING
                out += [self._ev("speak", text=reply.text, t_ms=t_ms, brain=reply.info()),
                        self._ev("tool_proposal", action=self._tool_action, t_ms=t_ms)]
                self._tool_action = None
                return out
        if reply.tool_call:
            # Approval always refers to the sole proposal visible to the user.
            for old in self.tools.actions.values():
                if old.state == PROPOSED:
                    self.tools.reject(old.id)
            self.pending.remaining = []
            action = self.tools.propose(reply.tool_call["tool"], **reply.tool_call["args"])
            self.pending.reply_text = reply.text
            self.state = SPEAKING
            out += [self._ev("speak", text=reply.text, t_ms=t_ms, brain=reply.info()),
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
