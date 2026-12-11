# The 10-minute pitch

Structure, the one sentence to land per section, and the artefact on screen for it.
Times are for 10 minutes with about 2 minutes of Q&A left over.

## 1. The claim (0:00-0:45)
**Say:** "One person, two days, and the target was a week of a legacy team's work in
about a day. I did not build a demo of an agent; I built the environment I would want if
I had to do this every week, and then used it."
**On screen:** the diagram.

## 2. The environment (0:45-3:30)
**Say:** "Four things make it a team and not a chat window." Then, in order:
1. **Shared context in the repo.** `context/` holds the rules, the plan, the decisions
   and the handoff. Every agent reads the same files at the start of every task, so a
   decision is made once, in writing, and a person who was not in the room can follow it.
2. **Parallel without collisions.** A task declares the files it may touch, and the
   board refuses a second claim on an overlapping scope. Each task gets its own git
   worktree, so its diff is exact and nobody corrupts anyone else's working tree.
3. **Self-checking.** `make check` is lint, the whole test suite and six evals with thresholds, and it
   writes its result to `logs/checks/` so the number in this sentence cannot rot. A task
   only reaches review if that passes, run by the harness, not claimed by the worker.
4. **The overnight run.** It runs unattended and leaves `MORNING-REVIEW.md`: what it
   did, what failed, and the five minutes of decisions waiting for me.
**On screen:** `teamctl board`, then `teamctl morning` (or the file in `logs/run-*/`).

## 3. Why that is a week in a day (3:30-5:00)
**Say:** "A legacy team loses its week in handoffs and waiting, not in typing. The four
things that cost a week are: context living in someone's head, two people editing the
same file, review waiting for a human, and the morning where nobody knows what happened
overnight. Each of those is now a file, a lease, a command and a report."
**Be specific:** the first run did four tasks in 5.6 seconds of wall clock, all green,
and its first two attempts failed on real defects in the harness. The second run added
three more tasks, then merged them one at a time with the gate re-run before each merge.
"That is the part I would show a sceptic: the environment found nine defects in itself,
including one in how I was measuring."
**On screen:** `docs/INCIDENTS.md`.

## 4. Red Water (5:00-8:00)
**Say:** "The product is a meeting speaker that speaks only when called. The interesting
engineering is everything it has to do to stay quiet, stop, and come back."
Demo, in this order, and say what you are doing as you do it:
1. It ignores the meeting, then answers when called by name.
2. Cut in on it. Point at the stop time in the panel. Then "go on" and let it finish.
3. Simulated drop, and it comes back with the sentence it was on.
4. Ask for a follow-up: it proposes, you approve, then you undo, and the mock list is
   exactly as it was.
5. Ask a business question and let the PM soul take over, announced.
**On screen:** the metrics panel and `evidence.md`.

## 5. The numbers, honestly (8:00-9:15)
**Say:** the before/after pair first, because it is the one with a real defect behind it.
"A naive detector stops 5 times out of 5 in a noisy room when nobody spoke. Mine stops
0 out of 5 and still hears the voice 5 out of 5. It cost 20 ms of reaction time, and I
know that because I measured both."
Then: interruptions 20/20, reconnects 10/10, wake precision 100% with zero false wakes.
Then the honest part, said first: "Response time and stop time are measured on the
device by the page. Here they are." If a row still reads *not measured yet* when you
present, say that sentence out loud and point at the reason: those two need a speaker
and a microphone, the harness has neither, and inventing them is the one thing the brief
says fails the trial. Then the forward-looking line: transcription, not the model, is
where the latency is, at 589 ms for 11 seconds of audio on one slow core.
**Never read a number that is not in `evidence.md`.**

## 6. What I would do next (9:15-10:00)
1. Streaming recognition, because 0.6 s of the response is transcription.
2. My own echo suppression, because today the AEC is the browser's.
3. A keyword spotter in front of the ASR, because transcribing every utterance in a room
   is a privacy decision, not just a compute cost.
Close on: "Ask me the hard one, which is what happens when two people talk at once."

## Q&A ammunition
- "Is this just prompting?" No: the leases, worktrees, thresholds and the review are code
  that fails a build. The model is one adapter behind an interface.
- "What did the agents get wrong?" Nine defects, seven in the harness and two in the
  product, each listed with the check that found it in `evidence.md`; the two written up
  in full are in `docs/INCIDENTS.md`. The one worth telling is the stop clock: it started
  when the detector fired, not when the person spoke, so every stop time came out 20 to
  40 ms too good.
- "Would this work for a team of five?" The board is a single file with a lock. It is
  honest for one person and would need a real queue for five; say so before they ask.
