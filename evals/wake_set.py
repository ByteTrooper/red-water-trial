"""A larger wake set, split by what a line actually is.

Text, not audio. The decision "was I called" is made on the transcript, so this measures
the gate itself; recognition is measured separately by `scripts/measure_stt.py`, and the
two are never averaged.

Three classes, because they fail for different reasons:

- `WAKE`: the device is being addressed, in the spellings and shapes people use.
- `OFF_NAME`: room talk that never says the name. Waking here is the failure the
  product promises not to make ("speaks only when called").
- `MENTION`: the name inside somebody else's sentence ("I told Ana red water is late").
  The hardest class, and the one that made the gate wake on a name mentioned in
  passing, which is why it is scored on its own rather than folded into the idle set.

Every line gets its own session: one session for a whole set measures the first wake and
then nothing, because the device is already awake.
"""
from __future__ import annotations

from dataclasses import dataclass

from evals.run import eval_cfg
from redwater.replay import Replay

WAKE = [
    "Red Water, what did we decide?",
    "hey red water, summarise the meeting",
    "redwater what is next",
    "read water, who owns the follow up",
    "Red Water, follow up for Ana to send the deck",
    "ok red water, switch to pm",
    "red water",
    "hey, red water?",
    "hi red water, what did we agree",
    "red water, remind me what Ana owns",
    "Red Water what is the risk here",
    "red-water, summarise the last ten minutes",
    "red water, stop",
    "Red Water, as a pm what is the risk",
    "so red water, where did we land on pricing",
    "red water can you hear me",
    "Red Water, what did Sam say about the numbers",
    "morning red water, what is on today",
    "red water, undo that",
    "Red Water, note that the budget moved to Q1",
    "oi red water, who is doing the deck",
    "red water, what was the decision on the vendor",
    "Red Water, anything I missed?",
    "red water, is the launch still Friday",
    "hey red water, summarise",
    "Red Water, what did we decide about the launch date?",
    "red water, switch back to secretary",
    "right, red water, what is next",
    "red water, what did Ana commit to",
    "Red Water, follow up for Sam to send the numbers",
]

OFF_NAME = [
    "the water cooler is broken",
    "we should ship the narrow slice on Friday",
    "can you send me the deck",
    "the launch date moved to the fourteenth",
    "who is picking up the vendor call",
    "I will take the numbers tonight",
    "that is a red flag for the timeline",
    "the water pressure in the office is low",
    "let us keep the scope small",
    "did anyone reply to Ana",
    "the budget moved to the first quarter",
    "we need two options with a recommendation",
    "the second vendor has not answered",
    "I think the pricing is too high",
    "remind me on Thursday",
    "put it in the decisions doc",
    "the meeting ran long",
    "Sam is out on Friday",
    "can we move the review to Monday",
    "the numbers look wrong again",
    "I do not think that will hold",
    "what is the status of the migration",
    "the deck needs a chart",
    "we are waiting on legal",
    "that is the third time this week",
    "let me check with the team",
    "the client wants it earlier",
    "send it over when it is ready",
    "the invoice is still unpaid",
    "does anyone have the recording",
    "I will write it up tonight",
    "the room is booked for two",
]

MENTION = [
    "I told Ana that red water is late",
    "the client asked whether red water can take notes",
    "we should show red water to the team on Friday",
    "Sam said red water keeps a clean record",
    "does red water work on the Pi",
    "I read that red water only speaks when called",
    "they compared red water to the other one",
    "the note in the deck says red water is next",
    "we still need to test red water on the device",
    "the buyer asked if red water stores audio",
    "put red water on the agenda for Monday",
    "Ana thinks red water is too slow",
    "the trial brief mentions red water twice",
    "if red water asks, tell them Friday",
    "I showed red water to the client yesterday",
    "the team wants red water in the demo",
    "someone asked me what red water costs",
    "the recording of red water is on the drive",
    "we should ask red water about that later",
    "the deck says red water, and the room agreed",
]


@dataclass
class Tally:
    clips: int
    woke: int

    @property
    def rate(self) -> float:
        return round(100.0 * self.woke / self.clips, 1) if self.clips else 0.0


def woke_on(line: str) -> bool:
    """One fresh session per line, so each line is its own chance to be woken."""
    rp = Replay(eval_cfg(), scenario="eval-wake-set")
    events = rp.session.on_transcript(line, t_ms=rp.now)
    return any(e.get("type") == "wake" for e in events)


def score(lines: list[str]) -> Tally:
    return Tally(clips=len(lines), woke=sum(1 for line in lines if woke_on(line)))
