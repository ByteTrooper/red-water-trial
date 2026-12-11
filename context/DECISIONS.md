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
