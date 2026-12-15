# Start here

## The hosted demo, and what it cannot do

The demo is at https://redwater-hosted.onrender.com. It runs on a free tier: one small
instance that sleeps when nobody is using it, so the first reply after a sleep is slow, and
it can be unavailable or behave differently from a local run. The local build is the
reference; the hosted one is a convenience, so check anything you care about locally.

Known limits today: response time and stop time on a real speaker are still unmeasured (the
rows in `evidence.md` are empty on purpose), and the free instance holds four sessions at a
time, after which a fifth is told the demo is busy and can retry.

Two days, one person, and the trial starts at 9:30. This is the whole morning on one
screen. Everything else is linked from the bottom.

## Step 0, before anything else: install

Nothing below runs in a bare clone. This one block installs the dependencies and puts
`teamctl` and `redwater` on your PATH, which is what makes the next section work:

```bash
git clone <repo> rwt && cd rwt
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,server,stt]"    # dev+server is enough for a typed demo; stt adds the mic
```

If you skip it, every command below fails with an ImportError or "command not found",
and the failures look like bugs in the code rather than a missing step.

## 9:30 to 10:00, in this order

1. **Prove the tooling and the device on your own machine, in three commands.**
   ```bash
   make providers   # which keys are set, and whether each model id still answers
   make redwater    # then open http://127.0.0.1:8765
   teamctl demo     # three throwaway tasks: one lands, one stopped by the gate, one by its file scope
   ```
   Keys are optional. With none set the product runs on the local path and `make providers`
   says which ones are missing instead of failing. `teamctl` is the command the install
   above put on your PATH; if it is missing, the install step was skipped.
2. **Start the client's time tracker** when work starts. Their rule: 45% activity minimum while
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
   make check                      # green means the repo is healthy before you change it
   ```
   On the page, press *Start listening*, call it by name, cut in on it once. If the microphone is
   silent, type in the box and keep moving; the voice path is a fix, not a blocker.

## If something looks broken while you are on the call

The branch you cloned is the submitted one, and its head passed `make check`. The snapshots
that passed are tagged, and the tags carry their date:

```bash
git tag -l 'as-submitted-*'        # one tag per day a snapshot was taken
git checkout as-submitted-2026-12-15   # the green snapshot this page describes
make check && make redwater        # still green, still demoable
git switch -                       # back to the branch you came from
```

The undated `known-good` tag is older than the branch you are on and is kept only so an older
link still resolves; do not use it to recover this submission.

The same snapshot is published as a release, with what changed in it:
<https://github.com/ByteTrooper/red-water-trial/releases/tag/as-submitted-2026-12-15>

### What was corrected after that snapshot

The submitted snapshot is `7da037d`. Two rows in `evidence.md` were wrong in it, both found by
reading the document against the logs it cites, and both corrected afterwards on the branch:

- **Stop time** said 40 ms median over 5 of 5 cut-ins. `logs/bargein.json` has held 14 cut-ins
  and a 20 ms median since it was committed, and the landing page was already showing that. It
  now says 20 ms median, 14 of 14 cut-ins, and names the log; re-running `make bargein`
  reproduces the committed file byte for byte.
- **Time to first playable reply audio** quoted 2.67 s REST and 0.97 s streaming for
  `bulbul:v3`, citing a log that contains neither number and that is byte-identical to the
  v4-flash one. The streaming figure now cites the 32-clip run it came from (972.0 ms p50,
  `logs/eval-set.json`), and the REST cell says plainly that no REST run for that model is
  committed.

The corrections are on `demo-live` and are tagged `evidence-corrections-2026-12-15`; the
submitted snapshot tag was not moved, because a snapshot is a point and not a moving pointer.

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
