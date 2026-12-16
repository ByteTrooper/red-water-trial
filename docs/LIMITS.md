# What this does not do

Written down so nobody has to discover it in Q&A.

1. **One conversation at a time.** Two people talking over each other is not handled. The
   detector picks the loudest rise and the brain answers one instruction.
2. **No diarisation.** The transcript does not say who spoke. The meeting summary says
   "user" because it cannot do better.
3. **The board is one file with a lock.** Fine for one person; a team needs a real queue
   with leases that survive a machine dying mid-task.
4. **Echo cancellation is the browser's.** With it off there is none, so the before/after
   pair compares "nothing" with "Chrome's canceller", not two of my own designs.
5. **The stub worker is not a model.** The unattended runs in `logs/` prove the machinery.
   The run with a real worker is the one whose judgement means anything, and it is the one
   you start yourself.
6. **No wake word model.** The gate transcribes first and decides on text. Accurate, and
   the reason the roadmap puts a spotter in front of it.
7. **Not on the Pi yet.** Everything measured here ran on a container or a laptop. The Pi
   is MUST's device and reachable only over AnyDesk.
8. **The free path reads a lexicon, not a language.** With no key configured, Hinglish and
   Tenglish instructions are read from a closed list of meeting shapes - a follow-up, a
   reminder, a task for somebody, the four questions the summary answers, the two the pm
   answers - and anything else falls through unchanged. Open-ended Hindi or Telugu needs
   the hosted model. Devanagari and Telugu script are not read at all: the wake gate works
   on Latin text, and transliterating them properly is a model, not a lexicon.
9. **Approval and undo words stay English.** "Theek hai" and "sare" are said constantly in
   a meeting, and a mis-heard one must never approve or undo an action.
