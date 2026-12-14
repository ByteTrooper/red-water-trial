# The 10-minute pitch

The slides are `docs/pitch-deck.pptx` (export: `docs/pitch-deck.pdf`), one slide per section
below, so the deck and this script are the same thing. They are 16:9, sized for a screen share.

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
3. **Self-checking.** `make check` is lint, the whole test suite and twelve evals with thresholds, and it
   writes its result to `logs/checks/` so the number in this sentence cannot rot. A task
   only reaches review if that passes, run by the harness, not claimed by the worker.
4. **The overnight run.** It runs unattended and leaves `MORNING-REVIEW.md`: what it
   did, what failed, and the five minutes of decisions waiting for me.
**On screen:** `teamctl demo` if you have 12 seconds to spare (three tasks: one lands, two
are refused, and the command exits non-zero if that stops being true), then `teamctl board`
and `teamctl morning` (or the file in `logs/run-*/`).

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

## Timing, measured from this script

`python scripts/rehearse_pitch.py` counts the prose in each section and converts it at a
speaking rate. It is an upper bound, not a rehearsal, but it says where the risk is:

| Section | Planned | Words (upper bound) | At 140 wpm | Headroom |
| --- | --- | --- | --- | --- |
| 1. The claim | 45 s | 56 | 24 s | 21 s |
| 2. The environment | 165 s | 210 | 90 s | 75 s |
| 3. Why a week in a day | 90 s | 146 | 63 s | 27 s |
| 4. Red Water (demo) | 180 s | 131 | 56 s | 124 s |
| 5. The numbers | 75 s | 181 | 78 s | **-3 s** |
| 6. What I would do next | 45 s | 72 | 31 s | 14 s |

Read it as: the words fit, so the ten minutes are spent on the demo and on pauses. Two
consequences:

- **Section 5 is the one that overruns.** Reading numbers aloud is slower than reading
  prose, and it has no headroom. Rehearse that section with a timer on its own.
- **If you are over at 6:00**, cut the "four things that cost a week" preamble in section
  3: it restates section 2. **If you are over at 8:00**, cut section 6 to its first line.
  Never cut the sentence in section 5 that says which rows are still unmeasured; that
  sentence is the reason the rest of the numbers are believed.

## Q&A ammunition
- "Which model runs the agents, and what does a task cost?" The harness does not know:
  the worker is one adapter behind an interface, `stub` for the tests, `cli` for any agent
  CLI, `openai` for any OpenAI-compatible endpoint. In this trial it ran on a Max plan I
  already pay for, so the marginal cost of a task was zero. If you pay per token, the same
  queue runs a cheap model: Muse Ember 1.1 is free until 15 December, then $0.07 and $0.35
  per million tokens in and out. I did not measure a per-task cost here because I had no
  key and no budget, and quoting someone else's benchmark as mine is the one thing this
  submission refuses to do.
- "Is this just prompting?" No: the leases, worktrees, thresholds and the review are code
  that fails a build. The model is one adapter behind an interface.
- "What did the agents get wrong?" Nine defects, seven in the harness and two in the
  product, each listed with the check that found it in `evidence.md`; the two written up
  in full are in `docs/INCIDENTS.md`. The one worth telling is the stop clock: it started
  when the detector fired, not when the person spoke, so every stop time came out 20 to
  40 ms too good.
- "Would this work for a team of five?" The board is a single file with a lock. It is
  honest for one person and would need a real queue for five; say so before they ask.
