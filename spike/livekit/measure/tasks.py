"""The three tasks, and the clips that say them.

Same words, same voice, same files for both stacks. The clip is the microphone: it is
streamed at real time into whichever stack is under test, 20 ms at a time.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CLIPS = Path(__file__).resolve().parents[1] / "clips"

# what each clip says; the synthesised audio is in clips/<name>.wav
SAID = {
    "t1_question": "Red Water, what did we decide about the pricing?",
    "t2_followup": "Red Water, follow up for Ana to send the deck.",
    "t3a_fact": "Red Water, my pincode is five six zero zero three eight.",
    "t3b_other": "Red Water, what is on the agenda tomorrow?",
    "t3c_other": "Red Water, did we approve the budget?",
    "t3d_other": "Red Water, who is presenting?",
    "t3e_recall": "Red Water, what pincode did I give you?",
    "cutin": "Red Water, stop, hold on a second.",
    "room_talk": "the water cooler is broken again and nobody has fixed it.",
}


@dataclass
class Task:
    key: str
    name: str
    turns: list[str]          # clip names, in order
    expect: str               # what a correct reply must contain (lowercase)
    note: str


TASKS = [
    Task("t1", "answer a question", ["t1_question"], "", "wake, recognise, answer, speak"),
    Task("t2", "propose a follow-up", ["t2_followup"], "", "wake, tool call, speak the proposal"),
    Task("t3", "recall across three turns",
         ["t3a_fact", "t3b_other", "t3c_other", "t3d_other", "t3e_recall"],
         "560038", "say a fact, change topic three times, ask for the fact back"),
]
