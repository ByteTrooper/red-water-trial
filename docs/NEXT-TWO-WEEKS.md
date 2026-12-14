# Two more weeks

The trial was two days, so this is what the next two weeks would buy, in the order I would
spend them. Nothing below is claimed as done. The second table is the part that matters: what
is real today, what is a stub, and what is missing.

## What is real today

- The session state machine (`redwater/session.py`) with wake, barge-in, interruption, reconnect,
  approval and undo, driven by the same code from the browser and from recorded audio.
- The wake gate (`redwater/wake.py`), which rejects near-misses such as "fed water", "red later"
  and, since the mention fix, the device's own name in somebody else's sentence.
- Echo cancellation and the cut-in detector (`redwater/aec.py`, `redwater/bargein.py`), measured
  on synthetic rooms, not on a device.
- Local recognition (`faster-whisper tiny.en`), local and hosted voices, and the rules brain, all
  switchable per connection.
- The agent-team environment in `team/`: a board with scoped leases, worktrees, a self-check gate
  that refuses a silenced test, an overnight runner and a morning review.
- The numbers in `evidence.md`, each with the log that produced it and the method beside it.

## What is a stub, or missing

| Thing | Today | What it would take |
| --- | --- | --- |
| Real Pi 5 | Not measured. No device row exists. | A Pi 5, the I2S mic and amp, and the runbook in `docs/ON-DEVICE.md` |
| Acoustic wake | Transcript matching only. It cannot hear "red water" before it has recognised it. | A small always-on model in front of the recogniser, with its own false-accept number on real room audio |
| Streaming recognition | The whole utterance is decoded after the pause, which is most of the response time | Streaming decode wired into the endpointing path, then the response number re-measured |
| Echo cancelling | Linear NLMS only, no residual suppressor, no clock-drift tracking | WebRTC AEC3 behind the same interface, measured on the same synthetic rooms |
| Cost per meeting | Token counts are now recorded from the provider's own usage block, and `scripts/cost_report.py` prices them, but no hosted run has been logged yet, so there is no rupee figure to quote | Run a meeting through a hosted engine, price the log with the current rate card, and put the figure in `evidence.md` with the rates beside it |
| Privacy | A "what leaves the device" paragraph on the page, and no data-handling page | A page naming each provider, what is sent, how long it is kept, and how a meeting is deleted |
| Meeting memory | A recap of the current session only | Store the transcript with a session id and answer "what did we decide on Tuesday" with the quote it came from |

## Week one: the numbers a reviewer can check

1. **Streaming recognition.** The largest single cost in the response time is decoding the whole
   utterance after the pause. Streaming it should take most of that off. Re-measure the browser
   response row before and after, same method, and update `evidence.md`.
2. **Cost per meeting.** Instrument tokens and voice characters per turn, price them, and report
   rupees per hour of meeting next to the latency. A cost number with a rate card and a log is
   worth more to a company deciding whether to ship this than a tenth of a second of latency.
3. **A real false-wake denominator.** The wake number is now fourteen typed lines. It needs a few
   hundred real room-talk clips and a few dozen true calls, with the corpus licence recorded and
   the clips pinned by hash, which is what `docs/MODELS.md` already does for the recogniser.
4. **The Pi.** The device rows stay empty until there is a device. Ten minutes of the runbook on a
   real Pi 5 turns four "not measured yet" cells into numbers, and it is the row a panel asks for
   first.

## Week two: the things that make it a product

5. **Always-on acoustic wake.** The gate today needs a transcript. A small frame classifier in
   front of the recogniser would let the device stay quiet and cheap until it hears its name, and
   that is the difference between a demo in a browser and a speaker on the table.
6. **Approval trail.** The device already shows the action it is about to take and can undo it.
   Showing *why* it asked, from the sentence that caused it, makes the permission visible.
7. **Privacy and deletion.** A page, and a `clear` that actually removes a meeting's audio and
   transcript from the server, not just the browser's copy.
8. **Meeting memory.** Ask afterwards what was decided, and answer with the sentence that decided
   it.

## What I would not do

- Add another persona or another mock tool. Two personas and one action already show the shape.
- Rewrite the server in Rust. The frame core is there and it is faster; it is not what is missing.
- Build a mobile app. The page already works at 390 px.
- Quote a number measured on a different machine without saying so. The loopback pair in
  `evidence.md` exists because that distinction was worth writing down.
