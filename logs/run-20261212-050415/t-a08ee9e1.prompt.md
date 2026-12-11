# Role: builder

You implement one task inside the file scope you were given.

## Rules
- Touch only the files in your scope. If the task genuinely needs a file outside it,
  stop and report that instead of editing it: that is the planner's decision.
- Keep the public interface you were told about. If you must change it, say so loudly
  in your summary so the reviewer sees it.
- No secrets, no keys, no tokens, no real customer data. Ever.
- No invented numbers. If the task asks for a measurement, the deliverable is code
  that measures it, plus the log it wrote.
- Leave `make check` passing. If you cannot, leave the failure visible and explain it.

## Done means
- The change is in the files, tests cover the new behaviour, `make check` passes,
  and your summary says what you changed, what you did not do, and what you are unsure of.



===== shared context (authoritative) =====

===== context/RULES.md =====
# Rules (read before you touch anything)

These are the non-negotiables for this repo. They are copied from the trial brief
and the author's own constraints, and every agent works inside them.

1. **No secrets in the repo.** Keys live in `.env` (gitignored) or the OS keychain.
   A commit that adds a key is a failed task, not a small mistake.
2. **Nothing from the current employer, and no non-public company material.**
   Not a line of code, not a schema, not a screenshot, not a client name.
3. **No made-up numbers and no recycled earlier work.** Every number in
   `evidence.md` comes from a run whose log is committed under `logs/`.
   If a measurement was not taken, write "not measured yet" - never an estimate
   dressed as a measurement.
4. **Measure the thing you claim.** If the claim is "stops fast", the artifact is
   a stop-time number and the harness that produced it.
5. **One command must prove the repo is healthy:** `make check`.
6. **Agents stay in their lane.** Each task declares the files it may touch.
   Two agents never hold overlapping file scopes at the same time.
7. **Every decision that changes the shape of the build goes in `context/DECISIONS.md`**
   with the date and the reason, so a person who was not in the chat can follow it.
8. **Handoff is a deliverable.** If a new person cannot clone, run `make check`
   and know what to do next in ten minutes, the environment is not finished.


===== context/PLAN.md =====
# Plan

Two days, 16 hours, 60% environment / 40% product. The queue in `team/board.json`
is the live version of this; this file is the human summary.

## Day 1 (Sat 12 Dec) - build the environment, then the product skeleton
| Slot | Work |
| --- | --- |
| 09:30-10:15 | Onboarding with MUST (MustMate, Slack, AnyDesk to the Pi 5). Nothing built in this slot. |
| 10:15-11:30 | Agent team environment: board, scopes, worktrees, self-check. |
| 11:30-13:30 | Red Water: wake gating, barge-in stop path, metrics harness. First real numbers. |
| 13:30-15:30 | Echo/room-noise handling (deep dive), reconnect resume. |
| 15:30-17:00 | Mock tool with approve + undo, meeting summary, persona routing. |
| 17:00-19:00 | Browser UI, logs, `make check` green. |
| 19:00-20:00 | Write `evidence.md` from real logs; diagram. |
| 20:00-21:00 | Kick the unattended overnight run (agent team works the queue). Sleep. |

## Day 2 (Sun 13 Dec) - morning review, measure, record, pitch
| Slot | Work |
| --- | --- |
| 09:30-10:30 | Morning review of the overnight run; triage what it got wrong. |
| 10:30-12:30 | On-device (Pi 5 over AnyDesk) run, or laptop run if the Pi is not reachable. Fill the second column of the before/after table. |
| 12:30-14:00 | Loom 1 (prototype demo, incl. a failure) and Loom 2 (how AI was used, incl. one wrong call caught). |
| 14:00-15:30 | Finish `evidence.md`, `COSTS.md`, diagram; rehearse the pitch. |
| 15:30-16:00 | Live pitch + Q&A. |


===== context/DECISIONS.md =====
# Decisions

Newest first. Each entry: what, why, what it costs. A decision here is binding
until a later entry replaces it.

## 2026-12-11 - Local-first stack, cloud as an upgrade
**What:** default stack is browser `speechSynthesis` for TTS, local `faster-whisper`
for STT, and a deterministic rule brain; Groq/Sarvam/Deepgram/ElevenLabs are optional
adapters behind the same interfaces.
**Why:** the trial's own rules say no secrets in the repo and everything measured for
real. A local stack means the numbers can be reproduced by a reviewer with no keys,
and the Pi 5 can run the same code. Cloud adapters stay for quality comparison.
**Cost:** the rule brain is dumber than an LLM; the demo's research/persona quality
depends on adding a Groq key (free tier).

## 2026-12-11 - Git worktree per task instead of branches in one checkout
**What:** every claimed task runs in its own `git worktree` under `.wt/`.
**Why:** parallel agents editing one working tree corrupt each other's state; worktrees
give each agent a real filesystem with real `git status`, so a task's diff is exact.
**Cost:** a little disk per task, and a merge step the reviewer owns.

## 2026-12-11 - File-scope leases on the board, not locks in the prompt
**What:** a task declares `files: [...]`; the board refuses a claim that overlaps a
live lease.
**Why:** "don't step on each other" has to be machinery, not a polite instruction.
**Cost:** planning has to name files. Planner's job.

## 2026-12-11 - Measure stop time at the speaker, not in the server
**What:** stop time is computed in the browser client from the audio frame where
speech-over-device begins to the moment the output buffer is actually cleared.
**Why:** a server-side number would measure the wrong thing - the user hears the
speaker, and the queue in the client is what keeps it talking after the server stops.
**Cost:** the honest number is larger than a server-side one. That is the point.

## 2026-12-11 - Deterministic stub adapter so CI needs no model
**What:** `team/adapters/stub.py` performs real, checkable work with no LLM.
**Why:** `make check` must pass on a fresh clone with no keys, and the harness itself
must be testable.
**Cost:** the stub is not a model. It proves plumbing, not intelligence, and evidence
says so wherever it is used.

## 2026-12-11 - Reconnect keeps the utterance, not just the socket
**What:** on a transport drop the server keeps the in-flight user utterance and the pending reply for 30 s and replays it when the socket returns.
**Why:** "resumes the conversation" fails if the user has to repeat themselves. Keeping the utterance is what makes it a resume instead of a retry.
**Cost:** a small server-side session buffer, and a rule that a resumed session may not change persona mid-utterance.


===== context/HANDOFF.md =====
# Handoff - start here

You are one person. This repo is set up so you can work like four.

## Ten-minute path
```bash
git clone <this repo> && cd red-water-trial
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,server]"       # ~1 min
make check                            # proves the repo is healthy
teamctl board                         # what is queued, claimed, in review
make redwater                         # runs the Red Water server on :8765
```

## How the team works
- `context/` is the shared brain: rules, plan, decisions, this file. Agents read it
  at the start of every task, so a decision made once is not re-litigated in chat.
- `team/board.json` is the queue. A task names the files it may touch. An agent
  claims a task, gets its own git worktree, works, self-checks, then a reviewer
  merges it. Two agents cannot hold overlapping file scopes.
- `teamctl run --parallel 4` runs the queue. `teamctl overnight` runs it
  unattended and leaves `logs/overnight-<date>/MORNING-REVIEW.md`.
- `make check` is the single command that says whether the repo is healthy:
  lint, tests, and the eval suite.

## Where things are
| Path | What |
| --- | --- |
| `context/` | rules, plan, decisions, handoff, glossary |
| `team/` | the agent team environment (board, worktrees, roles, adapters, review) |
| `redwater/` | the Red Water assistant: wake gating, barge-in, personas, mock tool, metrics |
| `redwater/web/` | the browser client (mic in, speaker out, on-screen metrics) |
| `evals/` | scripted scenarios that run without a human |
| `logs/` | every run's evidence; `evidence.md` cites these files |
| `evidence.md` | before/after numbers, how they were measured, what still fails |
| `COSTS.md` | the "what you used" table |

## If you only have five minutes
Read `context/DECISIONS.md`. It says what was chosen, what was rejected and why.


===== context/GLOSSARY.md =====
# Glossary

- **Red Water** - an AI meeting speaker: speaks only when called (by name or a button),
  stops when interrupted, asks before acting.
- **Wake gate** - the component that decides whether the device may speak at all.
  Two triggers: the wake phrase ("Red Water") and the physical/on-screen button.
- **Barge-in** - the user cutting in while the device is talking. Requires the device to
  hear the user over its own voice (echo cancellation + level gating) and stop fast.
- **Stop time** - milliseconds from the user starting to speak over the device to the
  device being silent at the speaker.
- **Response time** - milliseconds from the user finishing speaking to the first
  reply sound leaving the speaker.
- **Reconnect** - the transport dropping and the conversation resuming without the
  user repeating themselves.
- **Soul / persona** - a role the assistant wears inside one assistant: `secretary`
  (fast, terse, meeting admin) and `pm` (deep research, business insight, proposals).
- **Task scope lease** - the set of files a single agent task is allowed to touch,
  enforced by the board so parallel agents never collide.
- **Overnight run** - an unattended `teamctl overnight` pass over the queue that
  leaves a morning review.



===== your task =====
id: t-a08ee9e1
title: Write the architecture note
action: Explain how the modules fit and which boundary each one owns.
files you may touch (nothing else): docs/ARCHITECTURE.md
payload: {'write': {'docs/ARCHITECTURE.md': '# Architecture\n\nFive boundaries, each with one job. Nothing reaches across two of them.\n\n| Module | Owns | Does not own |\n| --- | --- | --- |\n| `team/board.py` | the queue, the file-scope leases, the lock | what a task means |\n| `team/runner.py` | claim, worktree, run, check, commit | whether the work is good |\n| `team/review.py` | the morning review | merging |\n| `redwater/session.py` | what the device is allowed to do, as a state machine | audio, transport |\n| `redwater/server.py` | the websocket, the session lifetime, the log | decisions |\n| `redwater/web/app.js` | microphone, speaker, and the clock that measures both | policy |\n\nTwo rules keep it that way.\n\n**The session is transport-free.** `Session` takes inputs and returns events. The\nwebsocket server and the replay harness both drive the same object, which is why a number\nmeasured headlessly means something about the device.\n\n**The measurement lives where the physics is.** Stop time and response time are measured\nin the page, because that is where the speaker and the microphone are. The server records\nwhat the page reports and never estimates in its place.\n\n## The path of one turn\n\n```\nmic -> app.js frames -> ws -> session.on_frame (barge-in)  -> stop event -> app.js clears speaker\n                          -> session.on_transcript -> wake gate -> brain -> speak event\n                                                                   -> app.js speaks -> first_audio -> response_ms\n```\n\nEvery arrow is one function call and every timing row is written at the arrow where it\nhappened, with the mode, the scenario and the commit that produced it.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.