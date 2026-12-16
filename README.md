# Red Water - one person working like a team

## Demo

[Watch the demo](docs/media/3-red-water-demo.mp4) - 74 seconds, captions burned in. Every frame of product footage is the live page at https://redwater-hosted.onrender.com on build 96cb680, captured in one continuous take. The closing numbers slide is rendered, and each figure on it names the log file it came from.

Two things on that slide have moved since the recording, and the slide is left as it was
recorded. The fifth concurrent session now gets a clean busy close instead of hanging in
silence (`redwater/pilot.py`, `tests/test_pilot.py`). And the 0.97 s voice figure, which the
slide credits to `logs/tts-streaming.json`, now lives in `logs/eval-set.json` as 972.0 ms p50
over 32 clips, because a later run overwrote that file with the `bulbul:v4-flash` pair
(2.43 s REST, 0.82 s streaming, `logs/tts-streaming-v4flash.json`).


## The hosted demo, and what it cannot do

The demo is at https://redwater-hosted.onrender.com. It runs on a free tier: one small
instance that sleeps when nobody is using it, so the first reply after a sleep is slow, and
it can be unavailable or behave differently from a local run. The local build is the
reference; the hosted one is a convenience, so check anything you care about locally.

The public demo has no password, on purpose: a reviewer should not have to ask for one, and
the link has already been shared. It is rate limited instead, and the ceilings come from what
is actually left on the accounts behind it (read on 15 Dec): Deepgram holds $199.49 of credit
(about 25,900 minutes of audio), Groq's free tier is a rate limit rather than a balance, and
Sarvam - the only line that can run out - holds 545 rupees, at 0.3 paise a character, which is
about 1,200 answers of the length this demo gives.

So: 60 turns and 5 minutes of audio an hour from one address, and 200 paid answers a day for
the whole demo. The hourly number is per address, and a panel sits behind one address, which
is why it is 60 and not 10: five people for ten minutes is thirty turns, and ten would have
refused the eleventh. The daily cap is what stops a link that travelled - at about 45 paise a
turn, 200 a day is roughly six days of worst-case burn on the 545 rupees, and no honest panel
reaches it. The ceilings are `REDWATER_RATE_LIMIT_TURNS`, `REDWATER_RATE_LIMIT_AUDIO` and
`REDWATER_DAILY_TURNS` in `docs/DEPLOY-RUNBOOK.md`.

When the paid answers run out the demo does not stop: the turn is answered from the built-in
rules and the browser's own voice, which cost nothing, and the page says so in a sentence that
names what still works. Only the audio ceiling refuses, because recognition is the one cost
with no free path, and that sentence says typing still works.

Known limits today: response time and stop time on a real speaker are still unmeasured (the
rows in `evidence.md` are empty on purpose), and the free instance holds four sessions at a
time, after which a fifth is told the demo is busy and can retry.

The landing page makes the case; the device page itself is at `/pilot`, which is the same
page `make redwater` serves locally, with the metric rows, the typed-input box and the
approval buttons. `/device/` is the older name for the same page and still works.

### Try the interactive speaker demo

From the repository root, install the voice dependencies in a virtual environment and launch the bundled showcase.

```sh
python3 -m pip install -e ".[dev,server,stt]"
python3 -m redwater.pilot --site showcase --port 8795
```

The `dev` extra is not optional if you intend to run the repo's own gate: `make check`
runs ruff, pytest and the evals, and without `dev` it stops with "No module named ruff".
`.[server,stt]` alone is enough to watch the demo and nothing more.

Open [the local demo](http://127.0.0.1:8795/). Select **Watch demo** for a scripted walkthrough, or choose **Try the voice demo** and follow the three meeting steps without a microphone. The server preloads the English recognizer. Its first run may download model files. Install eSpeak NG and its English data for local speech output, or use `--voice browser` with an installed browser voice. See [pilot results](docs/PILOT-RESULTS.md) and [remaining tasks](docs/INSTINCT-HANDOFF.md).


> **Starting the trial? Read [`START-HERE.md`](START-HERE.md) first.** One screen: the
> first thirty minutes, the five measurement commands, and what is already built.

A paid-trial submission in two parts, exactly as the brief splits it:

- **Part 1 (60%) - the environment.** `team/` is a small, real agent-team harness:
  a queue whose tasks carry file-scope leases, one git worktree per task, four roles
  (planner, builder, tester, reviewer), a self-check that gates every task, an
  unattended overnight run, and a morning review it writes for you.
- **Part 2 (40%) - the product.** `redwater/` is Red Water: a meeting speaker that
  speaks only when called, stops when you cut in, survives a dropped network, asks
  before it acts, and routes two souls (a fast secretary and a PM) inside one
  assistant. Numbers for it are in [`evidence.md`](evidence.md). Every one that came from
  this repo has a log behind it, named in the same row; the dataset rows in that file were run
  outside the repo with public corpora, and the file says so where they appear.

![one page diagram](docs/diagram.png)

![the page at 1920x1080, mid-demo: the log shows it ignoring room talk, waking on its name, and a proposal waiting for approval](docs/screenshot.png)

## If you have five minutes

1. `teamctl demo`: three tasks in a scratch clone, twelve seconds. One lands, one is
   stopped by the gate, one by its file scope, and the command fails loudly if any of
   the three does not behave as described.
2. `teamctl board`, then `teamctl morning`: the queue and the review an unattended run
   left behind.
3. `team/runs/INDEX.md`: one committed record per task the harness executed - the
   worker's own transcript, what the gate measured, and the reviewer's verdict - with
   the index built from the records rather than written by hand.
4. `logs/run-*/MORNING-REVIEW.md`: what the run did, what it could not do, and the
   decisions waiting for a person.
5. `teamctl stats`: runs, tasks, what the gate stopped, and how long a check takes, all
   read out of `logs/` rather than remembered.
6. `evidence.md`: every number, where it was measured, and the rows that are still empty.
7. `docs/INCIDENTS.md`: the defects the environment found in itself, including one in how
   the numbers were being measured.

## Run it

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,server,stt]"   # stt is what the local recogniser needs
make check                             # lint, the whole test suite, and the evals
make redwater                          # http://127.0.0.1:8765
```

Everything is chosen by env var, and every default needs no key:

| Variable | Default | Other values |
| --- | --- | --- |
| `REDWATER_STT` | `local` | `deepgram`, `sarvam`, `injected` |
| `REDWATER_STT_MODEL` | `tiny.en` | any faster-whisper model |
| `REDWATER_LLM` | `rules` | `groq`, `sarvam` |
| `REDWATER_LLM_MODEL` | the provider's default below | any model id the provider serves |
| `REDWATER_TTS` | `browser` | `sarvam`, `sarvam_stream`, `elevenlabs` |
| `REDWATER_PORT` | `8765` | any free port |

Keys, only if you use a hosted backend: `GROQ_API_KEY`, `SARVAM_API_KEY`,
`DEEPGRAM_API_KEY`, `ELEVENLABS_API_KEY`, in the environment or in a `.env` file
(gitignored; see [`docs/KEYS.md`](docs/KEYS.md)). The model ids this code ships with, all checked with a live call on
2026-12-12: Groq `openai/gpt-oss-120b`, Sarvam LLM `sarvam-105b`, Sarvam TTS `bulbul:v3`
with speaker `priya`, ElevenLabs `eleven_turbo_v2_5` with the premade voice `Sarah`.

`REDWATER_TTS=sarvam_stream` uses Sarvam's streaming endpoint: the page starts playing the
first chunk while the rest of the clip is still being made. Over 32 clips that is 972 ms to
the first chunk (`logs/eval-set.json`); the only whole-clip REST run in `logs/` is 2.43 s, on
the newer model. If the network or the key fails, the page speaks the reply itself.

Model ids retire, so there is one command that asks each configured provider whether it
still answers. It is not part of `make check`, because a clone with no keys has to stay
green:

```bash
make providers        # one small call per configured provider: pass, fail or skipped
```

Open the page, press **Start listening**, then say *"Red Water, what did we decide?"*
Voice input needs the `stt` extra (local `faster-whisper`, no key) or a Deepgram/Sarvam
key in `.env`. Without either, type in the box: every behaviour except the microphone
works the same, which is why the offline evals can test all of it.

The agent team:

To watch a run happen on a fresh clone, archive the finished tasks first:

```bash
teamctl reset                      # archive what a previous run finished
teamctl plan                       # seed the queue from team/backlog.json
teamctl board                      # what is queued, claimed, in review
teamctl run --parallel 4           # work the queue now (stub adapter, no keys)
teamctl run --adapter cli --agent claude   # same queue, Claude Code as the worker
teamctl run --adapter openai --model meta/muse-ember-1.1:free   # or any OpenAI-compatible endpoint
teamctl overnight --adapter cli --agent claude --max-minutes 240
teamctl morning                    # print the morning review
teamctl records                    # receipts: one record per executed task, plus the index
teamctl records --backfill         # write records for the runs already sitting in logs/
teamctl merge <task-id>            # reviewer's step: merge one task, re-checking first
teamctl doctor                     # preflight: what this machine has, and what to install
teamctl demo                       # three tasks in a scratch clone: one lands, two are refused
teamctl stats                      # the environment's own numbers, read from logs/
teamctl clean                      # remove worktrees of finished tasks
```

The tools and plans used are listed in [`COSTS.md`](COSTS.md); this repository is
authored by Harshith C.

## Why these tools

| Choice | Why | What it costs |
| --- | --- | --- |
| Python, stdlib-first | The device, the harness and the evals are one language, so the evals can import the exact code the device runs | Nothing; no framework in the critical path |
| git worktrees | Parallel agents need separate filesystems or they corrupt each other's `git status` | Disk per task, one merge step |
| JSON board + `flock` | Concurrency control you can read and diff, no service to run | A single file; fine for one person, not for ten |
| fastapi + uvicorn | The one place a framework earns its keep: a websocket with reconnects | One dependency |
| Browser `speechSynthesis` + local `faster-whisper` | No keys in the repo, the Pi can run the same code, a reviewer can reproduce the numbers | A less beautiful voice than a paid TTS |
| pytest + ruff + evals | "Did this make it worse?" has to be one command or nobody runs it | ~25 s for the full check |
| Any worker behind an adapter | The harness is not married to one vendor: the same queue runs Claude Code, Codex, aider, or a per-token model over an OpenAI-compatible endpoint | The prompt is the interface, so it must stay disciplined |

## What runs where

| Thing | Where it runs | What that means for the numbers |
| --- | --- | --- |
| Offline evals, replay harness, agent team | anywhere, including a 1 vCPU container | the harness numbers in `evidence.md` are from a container with no microphone |
| Red Water voice loop | your laptop or the Raspberry Pi 5, in a browser | response time, stop time and words-heard are measured **there**, by the page, and logged to `logs/metrics.jsonl` |

The Raspberry Pi 5 is MUST's device, reached over AnyDesk. Nothing in this repo
assumes it is reachable.

## Layout

```
context/     rules, plan, decisions, handoff, glossary - the shared brain
team/        board (file-scope leases), worktrees, roles, adapters, runner, review
redwater/    wake gate, barge-in, souls, permissioned mock tool, summary, metrics
redwater/web the browser client: mic in, speaker out, and the clock that measures both
evals/       threshold-gated offline checks that `make check` runs
logs/        every run: evals, replays, agent runs, overnight runs, device metrics
evidence.md  before/after numbers, how they were measured, what still fails
COVERAGE.md  what each area of the suite pins down, and the break it was shown to catch
COSTS.md     the "what you used" table
```

## The rules this repo holds itself to

No secrets in the repo (`make check` has no network). Nothing from an employer or
non-public material. No invented numbers: `evidence.md` quotes `logs/`, and where a
number was not measured yet it says so instead of estimating. Details in
[`context/RULES.md`](context/RULES.md).
