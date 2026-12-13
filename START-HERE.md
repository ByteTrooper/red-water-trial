# Start here

Two days, one person, and the trial starts at 9:30. This is the whole morning on one
screen. Everything else is linked from the bottom.

## 9:30 to 10:00, in this order

1. **Prove the tooling and the device on your own machine, in three commands.**
   ```bash
   make providers   # which keys are set, and whether each model id still answers
   make redwater    # then open http://127.0.0.1:8765
   teamctl demo     # three throwaway tasks: one lands, one stopped by the gate, one by its file scope
   ```
   Keys are optional. With none set the product runs on the local path and `make providers`
   says which ones are missing instead of failing. `teamctl demo` needs the page from
   `make redwater` running in another terminal; start that first.
2. **Start the MustMate timer** when work starts. Their rule: 45% activity minimum while
   tracked, and nothing automated may touch that app.
3. **Onboarding call.** The two things to get: the Pi's AnyDesk ID (take theirs, connect
   out; do not send your own), and whether the repo link and the Looms go before or after
   the pitch.
4. **Check what is installed before you trust a green run.**
   ```bash
   teamctl doctor   # what is installed, and the command that fixes what is not
   ```
5. **Run the gate once, then use the page.**
   ```bash
   pip install -e ".[dev,server,stt]"
   make check                      # green means the repo is healthy before you change it
   ```
   On the page, press *Start listening*, call it by name, cut in on it once. If the microphone is
   silent, type in the box and keep moving; the voice path is a fix, not a blocker.

## Two different pages, on purpose

| | the local page | the deployed page |
| --- | --- | --- |
| Built from | this repo, `make redwater` | a separate deployment tree, not this repo |
| Runs on | your machine, 127.0.0.1:8765 | a hosted URL behind a login |
| Uses | your microphone, the local recogniser, nothing leaves the box | the hosted build's recogniser and voice |
| Numbers | the ones in `evidence.md`, measured on this machine | the build's own, which this repo cannot reproduce |
| For | your pitch and the Looms, because you can show the real microphone | a reviewer who only has a browser |

Show the local page in the pitch and in both Looms: it is the thing you can defend line by line.
Point a reviewer at the deployed page when they want to try it themselves, and say plainly that
it is a different build with its own numbers. If a figure on the deployed page is not in
`evidence.md`, treat it as that build's claim and not as yours.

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

Take the AnyDesk ID. Run the measurement session with a microphone. Record the two
Looms. Deliver the pitch.
