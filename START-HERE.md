# Start here

Two days, one person, and the trial starts at 9:30. This is the whole morning on one
screen. Everything else is linked from the bottom.

## 9:30 to 10:00, in this order

1. **Sign the agreement and reply to Chandra.** It was blank and view-only as sent; fill
   your name, the position and both dates (12 and 13 December), then confirm by email.
   Nothing else matters until this is done.
2. **Start the MustMate timer** when work starts. Their rule: 45% activity minimum while
   tracked, and nothing automated may touch that app.
3. **Onboarding call.** The two things to get: the Pi's AnyDesk ID (take theirs, connect
   out; do not send your own), and whether the repo link and the Looms go before or after
   the pitch.
4. **See the loop work, in twelve seconds, without touching anything.**
   ```bash
   teamctl doctor   # what is installed, and the command that fixes what is not
   teamctl demo
   ```
   Three throwaway tasks in a scratch clone: one lands, one is stopped by the gate, one
   by its file scope. If any of them misbehaves the command says so and exits non-zero.
5. **Prove the loop on your laptop before anything else.**
   ```bash
   pip install -e ".[dev,server,stt]"
   make check                      # green means the repo is healthy before you change it
   make redwater                   # then open http://127.0.0.1:8765
   ```
   Press *Start listening*, call it by name, cut in on it once. If the microphone is
   silent, type in the box and keep moving; the voice path is a fix, not a blocker.

## If something looks broken while you are on the call

`main` is where I keep working, so its head can be mid-change. The last commit that
passed `make check` is tagged:

```bash
git checkout known-good      # the green snapshot
make check && make redwater  # still green, still demoable
git checkout main            # back to the live branch afterwards
```

Nothing you need for the demo lives only in an uncommitted file.

## The five commands for the measurements

```bash
./scripts/check_audio_path.sh      # 1. is the microphone reaching the server at all
python scripts/measure_stt.py      # 2. how long the recogniser takes, and is it right
python scripts/rehearse_pitch.py   # 3. where the pitch will overrun
python scripts/simulate_device.py  # 4. the wire-to-log path, no microphone needed
python scripts/measure_report.py   # 5. the rows to paste into evidence.md
```

The measurement session itself is in `docs/ON-DEVICE.md`: cut in twenty times, answer ten
turns, read five sentences aloud, press the reconnect test, in `before` mode and then in
`after`. Ten minutes, and it turns the last three "not measured yet" rows into numbers.

## What is already done

- `team/` - the agent-team environment: queue with file-scope leases, worktree per task,
  four roles, a gate that fails, an unattended run with a morning review, merge and clean.
- `redwater/` - wake gating, barge-in, real reconnects, permissioned mock tool, meeting
  summary, two souls, and a browser client that measures its own numbers.
- `teamctl stats` - the environment's own numbers (runs, tasks, what the gate stopped,
  how long a check takes), read out of `logs/` instead of remembered.
- `evidence.md` - every number with its log, and the rows still empty marked as empty.
- `docs/PITCH.md`, `docs/LOOM-SCRIPTS.md` - what to say, in what order, with the artefact
  on screen for each section. The pitch slides are `docs/pitch-deck.pptx`, one slide per
  section of that script.

## What only you can do

Sign the agreement. Take the AnyDesk ID. Run the measurement session with a microphone.
Record the two Looms. Deliver the pitch.
