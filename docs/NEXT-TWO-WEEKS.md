# Two more weeks

The trial was two days, so this is what the next two weeks would buy, in the order I would
spend them. Nothing below is claimed as done. Every row in the first table names where the
thing lives and what its limit is; a row without a file is an intention, not a feature.

Day figures are my estimate of one person's focused effort and are not measured. Money is an
input wherever no file in the repo prices it, and it says so rather than guessing.

## What is real today

| Thing | Where | What it does, and what it does not |
| --- | --- | --- |
| The session state machine | `redwater/session.py`, driven by the page and by recorded audio | Wake, cut-in, interruption while thinking, reconnect, approval, undo. Tested at the state level, not in a real room |
| The wake gate | `redwater/wake.py`, scored by `evals/wake_set.py` | 30 of 30 ways of being called, 0 of 32 off-name lines, 0 of 20 mentions. Typed text; a real room is the gap |
| Echo cancelling and cut-in detection | `redwater/aec.py` (partitioned-block NLMS, linear only), `redwater/bargein.py` | Measured on synthetic rooms: 0 of 9 false stops with echo 6 dB below the user, 4 of 9 when the echo is as loud as the user |
| Recognition | `redwater/stt.py`: `faster-whisper tiny.en`, plus a sherpa streaming adapter | `tiny.en` on clean audio: 6.461% word error. The streaming model scores 27.0% and is not the default |
| Voices and brains | `redwater/tts.py`, `redwater/brain.py` | Local, browser, Sarvam and ElevenLabs voices; rules, local and hosted brains; switchable per connection |
| The agent team | `team/`, and the `teamctl` section of `README.md` | Board with scoped leases, worktrees, a self-check gate that refuses a silenced test, an overnight runner, a morning review |
| The numbers | `evidence.md`, `docs/EVALS.md`, `docs/VERIFY.md` | Each with the log that produced it and the method beside it. Loopback, browser and device rows are kept apart and never averaged |

## What is a stub, or missing

| Thing | Today | What it would take |
| --- | --- | --- |
| A real device | No device row exists. The loopback pair in `evidence.md` is a client sending recorded WAV files | A Pi 5, an I2S mic and amp, `docs/ON-DEVICE.md` |
| A real room | 0 of 672 false wakes on synthetic room-talk, which is not a microphone in an office | A licensed room-talk corpus, pinned by hash the way `docs/MODELS.md` pins the recogniser |
| Acoustic wake | The gate needs a transcript before it can decide | A small always-on model in front of the recogniser, and a false-accept-per-hour number on real room audio to judge it by |
| Streaming recognition as the default | The adapter exists (`sherpa`, 27.0% word error on a clean sample) but accuracy is far behind `tiny.en`, so it is not on | Either a bigger streaming model or endpointing that lets the accurate model start earlier; then the response number re-measured by the same method |
| A rupee figure per meeting | Token counts come from the provider's own usage block and `scripts/cost_report.py` prices them, but no hosted run has been logged, so there is no figure to quote | One meeting through the hosted engine, priced from its log with the rate card beside it |
| Deletion | A "what leaves the device" paragraph on the page | A page naming each provider, what is sent, how long it is kept, and a `clear` that removes a meeting's audio and transcript from the server |
| Meeting memory | A recap of the current session only | Store the transcript with a session id and answer "what did we decide on Tuesday" with the sentence that decided it |

## Week one: the numbers a reviewer can check

1. **A real false-wake denominator** (2 to 3 days, corpus licence is an input). Every other
   wake claim is text. This is the row that turns "0 of 672" into something a buyer believes,
   and it has to come before an acoustic model, because a model with no denominator cannot be
   judged.
2. **Cost per meeting** (0.5 day, provider rate card is an input). Cheapest item on the list and
   the one a company deciding whether to ship asks first. Log one hosted meeting, price it,
   put the figure in `evidence.md` with the rates beside it.
3. **The Pi** (1 to 2 days after access, hardware is an input). Four "not measured yet" cells
   become numbers, and it is the row a panel asks for first. If the Pi is not reachable, run the
   same method on a laptop with a real microphone and label it as a laptop.
4. **Streaming recognition** (3 to 5 days, no money). Recognition is the largest software term
   in the response time, about 0.4 to 0.7 s for a 3.4 s sentence. Re-measure the browser
   response row before and after, same method, and update `evidence.md`.

## Week two: one product gap, then the floor

5. **Acoustic wake** (4 to 6 days, model licence is an input), only if item 1 is done. It is the
   only fix for room speech reaching the recogniser before the wake phrase.
6. **Privacy and real deletion** (1 to 2 days). A page, and a `clear` that removes a meeting from
   the server rather than from the browser's copy.
7. **Meeting memory** (3 to 4 days, storage and retention are inputs), and only after 6. It
   reverses the "no transcript in the log" position, so it needs deletion to exist first.

Built in full that is about 15 to 24 days of one person's work, which is more than two weeks.
That is why the list below exists.

## What I would cut, and why

- **Meeting memory.** It needs deletion first and it reverses a privacy position the page states
  today. Cut until a user asks for it.
- **Per-reviewer identity.** The shared login is documented as a door, not authentication, which
  is an acceptable thing to say for a demo. Worth 2 to 3 days only when real reviewers are
  coming.
- **A WebRTC AEC3 swap.** The NLMS rows are on synthetic rooms. Build it when the Pi shows echo
  is the failure, not because the docstring says "linear only".
- **Another persona, another mock tool, a mobile app, a bigger recogniser.** Nothing in the repo
  argues for them; two personas and one action already show the shape.
- **Rewriting the server in Rust.** The frame core is there and it is faster; nothing in
  `evidence.md` says detection is slow (40 ms median detection, 67 ms stop).
- **Quoting a number from another machine without saying so.** The loopback, browser and device
  rows exist because that distinction was worth writing down.
