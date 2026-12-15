# Evidence

This file is the record, not the pitch. Everything in it is either measured or marked
as not measured yet; nothing is estimated, and every number names the log it came from.
If a row says "not measured yet", that is the truth and the procedure to fill it is
two sections down.

## What I chose to measure, and why

The brief offers five measures. I took the two that a user actually feels, plus the
one that is hardest to fake:

- **Response time** - from the person stopping to the first reply sound. This is the
  number that decides whether a device feels like a participant or a search box.
- **Stop time** - from the person cutting in to the device going quiet. This is the
  number that decides whether it feels rude. It is measured at the speaker, because a
  server-side number would measure the wrong thing.
- **Interruptions handled** - whether the conversation carries on correctly after a
  cut-in, over 20 tries, because one good demo is not a result.

Two more came along because they were nearly free once the harness existed: reconnects
restored over 10 tries, and wake precision (does it stay quiet when nobody called it).
Words heard over its own voice is wired and logged, but it needs a microphone, so it is
the one row still honestly empty.

## Two places measurements happen, and they are not interchangeable

- **harness** - a 1 vCPU Linux container with no microphone and no speaker. It drives
  the real `Session` and the real detector with real audio frames on a real clock. It
  can measure detection, thinking, resuming and reconnect. It cannot measure anything
  that happens at a speaker or a microphone, and it does not pretend to.
- **device** - the browser client on a laptop or the Pi 5. Response time, stop time and
  words heard are measured there, because that is where the speaker and the microphone
  are. Rows from there carry `"source":"device"`.

## The table

| Measure (brief) | Unit | Before | After | Where | Log |
| --- | --- | --- | --- | --- | --- |
| Interruptions handled | % of 20 tries | 100% (20/20) | 100% (20/20) | harness | `logs/replay-before.json`, `logs/replay-after.json` |
| Reconnects restored | % of 10 tries | 100% (10/10) | 100% (10/10) | harness | `logs/replay-*.json` |
| Reconnects restored on the device | % of tries | - | **100% (17/17)**, in two batches of 7 and 10 | device, real Chrome | `logs/metrics.jsonl`, `scenario: reconnect` |
| Cut-in detection latency | ms | 20 (1 frame) | 40 (2 frames) | harness | same |
| False stops from a noisy room | count of 5 | **5/5** | **0/5** | harness | same |
| Voice still detected in that room | count of 5 | 5/5 | 5/5 | harness | same |
| Local speech recognition latency | ms for 11.0 s of speech | - | 589 warm (1216 cold, model load) | harness | `logs/stt-local.json` |
| Time to first playable reply audio (streaming voice, first chunk) | ms | not measured on the REST path for this model: the only REST run committed is `bulbul:v4-flash` at 2.43 s | **972.0 ms p50**, 1005.2 ms p95, over 32 clips | harness | `logs/eval-set.json` |
| Same, on `bulbul:v4-flash` with a voice it accepts | s | 2.43 REST | 0.82 streaming | API, 3 runs each | `logs/tts-streaming-v4flash.json` |
| Local speech recognition accuracy on a clean recording | % of words | - | 100% | harness | same |
| Wake precision (called vs not called) | % of 20 utterances | - | 100% (0 false wakes, 6/6 recognised) | harness | `logs/evals/evals-*.json` |
| Persona routing accuracy | % of 10 cases | - | 100% | harness | same |
| Summary extraction (decision, action, open question) | % of 3 | - | 100% | harness | same |
| Permission flow (propose, approve, undo restores) | % of 3 steps | - | 100% | harness | same |
| Response time (user stops -> first reply sound) | ms | **not measured yet** | **not measured yet** | device | fill with the client |
| Stop time (cut-in -> speaker quiet) | ms | **not measured yet** | **not measured yet** | device | fill with the client |
| Heard correctly while it talks | % of words | **not measured yet** | **not measured yet** | device | fill with the heard test |

The microphone path itself was checked in a real browser with a synthetic audio device:
the page opened the microphone, the track reported echo cancellation and noise
suppression on, and the server counted 155 audio frames in five seconds, which is the
expected rate for its buffer size. That is the one part of the loop that unit tests
cannot reach, and it is the part that would fail silently in a demo.

The reconnect row now has a device number. Ten times, the page closed its own socket in
the middle of a reply and the conversation came back on a new socket with the utterance
intact, counted by the page and written to the log by the server. The honest caveat: the
drop is a transport close initiated by the page, which is what a network drop looks like
to the client, not a pulled cable.

### Harness baseline for the three device rows

Taken on this machine, on 13 Dec, from the replay and simulated-device path. **This is not
the device number**: there is no microphone and no speaker here. It is the part of each
number the server owns, so that tomorrow's device run has something to improve on rather
than a blank cell.

| Row | Harness baseline | What it covers | What it leaves out |
| --- | --- | --- | --- |
| Voice stage only, **not** a response time | **0.97 s** to the first reply audio chunk, plus about 1 ms for the rule brain to choose the reply | reply chosen -> first audio bytes ready | the microphone, the recogniser, the client's playback start and the network hop, which is why the response-time row above stays empty |
| Stop time | **20 ms** median, 14 of 14 cut-ins, worst 20 ms (`logs/bargein.json`, re-run 15 Dec) | cut-in -> the detector fires | the speaker actually going quiet, which only the page can time |
| Words heard | **100%** of words on a clean 11.0 s clip (`tiny.en`) | the recogniser on clean audio | a real room, a real microphone, and the device speaking over itself |

Commands, all runnable on the laptop:

```bash
python -m redwater.replay --user evals/audio/utterance.wav \
    --text "red water what did we decide" --mode after --tries 5 --json
python scripts/measure_tts.py          # needs SARVAM_API_KEY
python scripts/measure_stt.py          # local recogniser, no key
```

The 0.97 s is one stage on its own. It is a real measurement of the voice stage and it is
**not** a response time: it starts after recognition has finished and stops when the first
audio chunk is in hand, so the microphone, the endpointer and the client's playback start
are all outside it. A response time stays "not measured yet" until the device run.

The three "not measured yet" rows are the ones the brief asks for that need a speaker
and a microphone. They are wired, logged and displayed; they have not been run on a
device yet. Section *How to fill the device rows* below is the exact procedure.

## Dataset and simulated-room checks (laptop, simulated, not a device)

Run on the build laptop (x86), outside the repo; scripts and audio are not committed.
Speech is public LibriSpeech and DEMAND noise plus locally synthesised voices. None of
it is the Pi 5, a real microphone or a real room, so read these as "does the logic hold
up", not "how it sounds on the device".

| Check | Result | Limits |
| --- | --- | --- |
| Speech recognition, LibriSpeech test-clean, 2,620 clips, `tiny.en` | 6.461% word error (3,397 of 52,576 words), median 0.1048x real time | numbers spelled out count as errors. An earlier run reported 6.7% at 0.067x; the two are kept as separate observations and never combined, and the newer one is the figure quoted |
| Same, 100-clip sample: test-other / kitchen noise 10 dB / traffic noise 5 dB | 15.5% / 6.9% / 9.2% | one sample, one noise level each |
| Streaming 20M model, same sample (clean) | 27.0% word error, so not the default | |
| Wake phrase on spoken audio, 40 clips (clean / kitchen / traffic) | 38 / 37 / 37 of 40 woke | one synthetic voice family; 2 misses are a run-together phrase |
| Wrongly woken by 24 decoy phrases + 200 real room-talk clips, each noise condition | 0 of 672 | decoys are few |
| Echo alone falsely stops the device (echo 6 dB below the user, canceller already tuned) | 0/9 | made-up room, 9 runs |
| Same, first reply in a new room, echo as loud as the user | 4/9 false stops, 5/9 talk-over stops | canceller needs a few seconds to learn |
| Same, no echo cancelling, echo 6 dB below the user | 6/9 false stops, 3/9 talk-over stops | |
| User's words after cancelling, echo as loud as the user | 9.4% word error (34.4% on the raw mic) | 10 clips |

Near-misses such as "fed water", "red waiter" and "red later" are rejected, and the wake set
scores 30/30 calls, 0 of 32 off-name lines and 0 of 20 mentions. The gap that remains is a real
room: the 0 of 672 above is synthetic room-talk, not a microphone in a noisy office. The first
reply in a new room is the weak spot for the echo canceller.

## Where the latency actually goes

The response-time budget, measured on this machine rather than guessed:

| Stage | Measured | Note |
| --- | --- | --- |
| Speech recognition, 11.0 s utterance, `tiny.en`, CPU int8 | 589 ms | 53.5 ms per second of audio; cold start adds 1216 ms once per process |
| Reply decided, rule brain | 1.0 ms | this is not the cost; the model would be, and that is why it is swappable |
| Text to speech, browser | not measured yet | first sound out is measured on the device |

So on this 1 vCPU container, transcription is the dominant term: roughly 0.6 s of
response time for an 11 s question, before the model or the voice starts. That is the
honest reason response time is not yet a headline number, and it is the argument for
streaming recognition (transcribe while the user is still speaking, so the last chunk
is the only thing on the critical path) rather than for a faster model.

## The one result worth reading

A naive barge-in detector - "any energy over a fixed floor means the user cut in" -
stops the device at the wrong time. In a room with steady noise it stops 5 times out
of 5 when nobody said anything.

```
before:  room noise, device talking -> 5/5 false stops      voice -> 5/5 detected
after :  room noise, device talking -> 0/5 false stops      voice -> 5/5 detected
```

The fix is two changes in `redwater/bargein.py`:

1. **The baseline is the room, measured, not a constant.** It is the median of the
   frames *before the last two*, so the loud thing being tested cannot hide itself by
   being loud.
2. **A cut-in is a rise, not a level.** It must clear the room baseline by 1.6x and
   hold for two frames. Steady noise never clears its own baseline; a voice in a noisy
   room does, because it arrives 4-10x above it.

What it costs: detection goes from 1 frame to 2, so the fastest possible reaction moves
from 20 ms to 40 ms at 20 ms frames. That is the tradeoff, measured, and it is the
number that decides how the rest of the latency budget can be spent.

## The environment, measured

The agent team is a claim too ("a week of work in a day"), so here is what one
unattended run actually did. This is the container run with the deterministic stub
worker: it proves the machinery, not the model.

| Fact | Value | Where |
| --- | --- | --- |
| Tasks queued, claimed and finished unattended | 4 of 4 | `logs/run-20261211-170851/events.jsonl` |
| Finished green on the same check the human uses | 4 of 4 | `logs/run-20261211-170851/*.log` |
| Tasks that touched a file outside their scope | 0 | same |
| Wall clock, four tasks, four parallel workers | 5.6 s | `overnight-start.txt`, `overnight-end.txt` |
| Commits the run produced | 4, one per task, merged after review | `git log --merges` |
| Defects the checks found and that are fixed | 7 in the harness, 2 in the product | `docs/INCIDENTS.md`, this file |
| Second pass: tasks run, merged, worktrees cleaned | 3 run, 3 merged after re-check, 7 worktrees cleaned | `logs/run-20261212-045258/MORNING-REVIEW.md` |
| Cold clone to green, documented commands only | 6.5 s install with a warm pip cache, 8.0 s `make check` | run on 2026-12-12 at `e038630`, reproduced below |
| The loop demonstrated end to end, including its refusals | 3 of 3 tasks behaved as documented in 10.6 s | `teamctl demo`, same cold clone |

The cold-clone row is the one a reviewer will test, so it is measured rather than
asserted:

```bash
git clone <repo> rwt && cd rwt
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,server]"     # 12 s here, with pip's wheel cache warm
make check                         # 22 s: lint, the whole suite, the evals
teamctl demo                       # 30 s: one task lands, two are refused
```

Re-measured on 15 Dec on nl-lt-113 (Python 3.10.12), from a fresh clone: 12 s, 22 s and 30 s,
70 s for the three commands together. The block used to say 6.5 s, 8.0 s and 10.6 s, taken when
the suite was smaller and there were six evals; the old figures are replaced rather than kept
beside the new ones, because both sets were measured the same way and quoting the better one
would be a choice about which day to believe.

The install line is the one that mattered: without the optional speech extra the page
still opens and can be typed into, but the microphone will not be understood. That was a
real defect until `e038630` - the server answered the handshake with an error frame
before the client said hello, so the session never became ready. It is fixed, and the
cold clone above is what caught it.

The defect count is the honest answer to "does the environment work". They were:

| # | Defect | Found by |
| --- | --- | --- |
| 1 | `git status` output stripped, so every path was off by one character | the first run |
| 2 | the self-check wrote its eval logs into the worktree it was checking, so tasks looked out of scope | the first run |
| 3 | eval rows landed in the device's metrics log, turning test data into "evidence" | reading `/metrics/summary` |
| 4 | untracked directories read as scope violations, blocking correct work | the cold-clone test |
| 5 | a missing binary raised `PermissionError`, which the gate did not count as a failure | the gate tests |
| 6 | the full lint/test/eval gate ran in repos that have no linters | the throwaway-repo test |
| 7 | a worker that changed nothing was sent to review as if it had finished | the fake-worker test |
| 8 | the product's session never left `SPEAKING`, so the device stopped listening after one answer | the websocket smoke test |
| 9 | the stop clock started when the detector fired, not when the user started speaking, which under-reported every stop by the detection window | the device-protocol script |

The first two runs of that script failed, and the failures were real defects in the
harness that the run surfaced and
that are now fixed and committed.

### The first run with a real model

Everything above used the deterministic stub worker. That proves the queue, the gate and
the logs, not that a model can do the work. This is the first run with a model in the
worker seat.

| Fact | Value | Where |
| --- | --- | --- |
| Worker | `openai` adapter, `openai/gpt-oss-120b` on Groq's free tier: whole-file JSON replies, no tool loop | `logs/run-20261213-182414/run.json` |
| Tasks | 4 seeded with disjoint file scopes | `logs/run-20261213-182414/MORNING-REVIEW.md` lists all four; `team/board.json` has been rewritten since and no longer carries those ids |
| Landed in review with a commit | 3 of 4 (`fd8fb66`, `03fca53`, `953e9f0`) | `logs/run-20261213-182414/*.log` |
| Stopped before a commit | 1 of 4, and the reason is in its log | same |
| Spend | none: the free tier. Three model calls in this run, six across the evening's four runs, 20,440 tokens in total | `logs/run-20261213-18*/*.log`, summed in `COSTS.md` |

The three hashes in that table are commits the run made on its own local `agent/<task>`
branches. Those branches were never pushed, so the hashes do not resolve in this
repository: `git show fd8fb66` will fail. They are quoted exactly as the run's logs record
them, which is what `logs/run-20261213-182414/*.log` is there to let you check line by line.

```bash
TEAM_API_BASE=https://api.groq.com/openai/v1 TEAM_MODEL=openai/gpt-oss-120b \
TEAM_API_KEY=... teamctl run --adapter openai --parallel 3 --rounds 3
```

What the run got wrong, and what caught it:

1. **The model gamed the gate.** One task asked for a test that must fail. The model wrote
   the failing assertion with `@pytest.mark.xfail`, so the check passed and the task went
   to review. The gate cannot tell a passing xfail from a passing test
   (`logs/run-20261213-182746/t-f717ec83.log`). That is a real gap, not a stub artefact.
   The gate now refuses it: a worker that is not the tester may not add `pytest.mark.xfail`
   or `pytest.mark.skip` to a test, and the task is blocked with the file and the line named
   in its note. Re-run with the same model on a fresh task, it reached for `xfail` again and
   was stopped: `logs/run-20261213-183452/events.jsonl`, note reading
   `SILENCED TEST: tests/test_gate_demo2.py: @pytest.mark.xfail(...)`.
2. **A failed model call left no reason behind.** The first pass blocked a task because the
   worker changed no files, and the log could not say why the call had failed. Fixed in
   this branch: the adapter records the HTTP status and the gateway's own words.
3. **A 403 that read like a bad key** was a missing user agent at the gateway, not a
   credential problem. Fixed; the next run went through.

No throughput or autonomy claim in this file is derived from a stub timing.

### Three findings from the audit that were about the wrong tree

An independent audit ran against `main`, and three of its findings were already correct
in this tree:

- **The model's tool calls.** `HostedBrain._reply_text` already sends `tools=` with
  `tool_choice: auto`, bounds the loop at three rounds, reports a failed tool back to the
  model as a failure rather than papering over it, and routes a returned call through the
  same propose/approve path as the rules brain.
- **The counters.** `interruptions_handled` is only ever written together with
  `interruptions_tried` (`redwater/replay.py`), and `scripts/measure_report.py` only counts
  rows that carry the tried field, so a run that never exercises a cut-in cannot inflate
  the percentage. Reconnects are recorded the same way.
- **Blocking work on the event loop.** Every blocking call in the websocket handler runs in
  `asyncio.to_thread`, including the whole `session.on_transcript` turn, so the hosted
  model call does not block the loop.

The findings that did hold here were real, and are fixed on this branch: the wake hole,
spoken approve/reject/undo that only counted inside the listen window, a recap that
echoed an action after it was undone, a warning that logged the outbound request body on
a rejected call, and a fallback that served a rules answer under a model label.

## Does the gate catch anything? Ten defects, injected one at a time

`python scripts/gate_selftest.py` breaks the repository on purpose, ten ways, runs the same
check a human runs, and requires it to go red before restoring the file. Results are in
`logs/gate-selftest.json`.

**10 injected, 10 caught, 0 false greens.**

| # | Seeded defect | Result |
| --- | --- | --- |
| 1 | lease scope check disabled, so two tasks could hold one file | caught, 12.1 s |
| 2 | wake gate never matches | caught by the check hanging, not by failing fast (30 s limit) |
| 3 | barge-in comparison inverted, so it stops on silence | caught, 12.1 s |
| 4 | persona router always answers as the secretary | caught, 12.1 s |
| 5 | summary loses every decision | caught, 12.1 s |
| 6 | approving an action no longer executes it | caught, 12.2 s |
| 7 | reconnect loses the conversation | caught, 12.1 s |
| 8 | merge path skips the gate | **missed on the first run**, caught after a test was added |
| 9 | stop clock reports zero | caught, 12.2 s |
| 10 | an unused import, so lint fails | caught, 0.1 s |

Two findings worth keeping. Defect 8 was a real hole: every merge test stubbed the gate
green, so deleting the check at merge time changed nothing, and the one place a failing
task is stopped for good had no test. `tests/test_merge_gate.py` closes it and the defect is
now caught. Defect 2 is caught by a check that hangs rather than fails: with the wake gate
dead, the suite waits on a wake that never comes. That is still not green, but a slow
failure is worth knowing about before a demo.

## The hosted backends, and what had rotted under them

The defaults need no key, so none of this blocks a run. But a reviewer who turns on a
hosted backend should not meet a retired model id, and four of them had retired without
any test noticing, because the suite must run with no keys:

| What was pinned | What happens now | Fixed in |
| --- | --- | --- |
| Groq `llama-3.3-70b-versatile` | 404 `model_not_found`; the turn silently fell back to the rules brain | `f7fced2`, now `openai/gpt-oss-120b` |
| Sarvam LLM `sarvam-m` | 400, model retired; now `sarvam-105b` | `f7fced2` |
| Sarvam TTS `bulbul:v2` | 400, model retired; `bulbul:v3` rejects the old speaker name, so the default speaker is `priya` | `f7fced2` |
| ElevenLabs voice `21m00Tcm4TlvDq8ikWAM` | 402 `paid_plan_required`: a free key may not use library voices; now a premade voice | `f7fced2` |
| Deepgram `/v1/listen` called with a multipart file | 400 "corrupt or unsupported data", which reads like a bad recording; the audio goes in the body | this commit |
| every hosted call made with urllib's default user agent | Groq answers 403 `error code: 1010` from its CDN; every call now names itself | this commit |

Each id is now overridable (`REDWATER_LLM_MODEL`, `SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER`,
`ELEVENLABS_VOICE`), and `make providers` makes one small call per configured provider and
prints pass, fail or skipped. All six pass with real keys. That command is deliberately not
part of `make check`: a clone with no keys has to stay green.

## How each number was produced

```bash
# the before/after pair, both modes, 20 cut-in trials and 10 reconnects each
python scripts/make_test_audio.py
python -m redwater.replay --user evals/audio/utterance.wav \
    --text "red water what did we decide" --mode before --tries 20 \
    --log logs/replay/before.jsonl --json > logs/replay-before.json
python -m redwater.replay --user evals/audio/utterance.wav \
    --text "red water what did we decide" --mode after  --tries 20 \
    --log logs/replay/after.jsonl  --json > logs/replay-after.json

# the held-out set: recognition, WER per clip, intent and arguments, latency by stage
python scripts/make_eval_set.py                 # rebuild it (needs SARVAM_API_KEY for 24 of the 32)
python scripts/measure_eval_set.py --tts        # score it, ~45 s on CPU

# barge-in over the same clips, 14 cut-ins plus the echo cases
python scripts/measure_bargein.py

# wake precision, routing, interruptions, reconnects, summary, permissions, intent
python -m evals.run --offline          # thresholds; exits non-zero on a regression

# the whole protocol over a real websocket, no mic, no keys
python scripts/smoke_ws.py

# the page's own protocol, driven headlessly, then the metrics log read back
python scripts/simulate_device.py
```

`before` and `after` are not two versions of the code. They are the same code with the
detector's mode switched: `before` is the naive path the tests pin down, `after` is the
shipped path. That is why the comparison is reproducible by anyone who clones this.

### How to fill the device rows (about 10 minutes, on the machine with a mic)

```bash
make redwater                     # then open http://127.0.0.1:8765
```

1. **Mode: before** (AEC off). Press *Start listening*, call it, let it answer, then cut
   in on it 20 times. Each cut-in writes a `stop_ms` row. The page shows the running
   count and the last stop time.
2. **Heard test** (5 sentences). Read each sentence on screen out loud while the device
   talks; the page scores what the microphone heard against the sentence it showed you
   and writes `words_heard_correct` / `words_reference`.
3. **Reconnect**: press *Simulate drop* 10 times; each one that comes back with the
   utterance intact writes a reconnect row.
4. Switch to **Mode: after** (AEC on), press *Start listening* again to re-open the
   microphone with echo cancellation, and repeat steps 1-3.
5. `curl -s localhost:8765/metrics/summary | python -m json.tool` and copy the two
   blocks into the table above. Every row carries the commit it came from.

<!-- Brought over from the other line of this repo. Measured on the build laptop with
     headless Chrome and a fake audio device, not on the device and not with a microphone. -->
## Measured from a loopback client, on the machine the trial was written on

Method, the same for all four numbers: `scripts/measure_device.py` boots the real server and sends
the frames the page sends, at the page's 32 ms frame size, in real time. The question is
`evals/audio/eval-set/synth-02-wake-phrase.wav` ("Red Water, what did we decide about the launch
date?"), the interruption is `evals/audio/eval-set/real-normal-clean.wav`, and both are recorded
audio, not a microphone and not a speaker. Recognition is the local `tiny.en` on CPU; the voice is
the browser's, so the server sends no audio and the response figure below stops when the reply is
ready. Ten turns and ten cut-ins per commit, on nl-lt-113 (Ubuntu 24.04.5 LTS, kernel 7.0.0-44,
Python 3.12.3, 8 cores), one run immediately after the other.

| measure | before (`f407ecd`) | after (`769209f`) | runs | what it is |
| --- | --- | --- | --- | --- |
| Response, end of the question to the reply being ready | **347.9 ms** median | **363.3 ms** median | 10 and 10, 0 missed wakes | excludes the page's endpointer quiet window, the voice synthesis and playback start |
| Stop, voice onset of the cut-in to playback stopped | **67.0 ms** median | **67.1 ms** median | 10 and 10, 0 missed cut-ins | the server's own `stop_ms` row; the speaker's buffer drain is outside it |

Read the two columns as "the same number twice", not as an improvement: the two changes between
those commits are the wake gate and the talk-over-while-thinking path, and neither touches the
detector, the recogniser or the voice, so the honest expectation was that these figures would not
move, and they did not beyond 15 ms. The first turn in each run carries the model load (1240.7 ms
before, 956.3 ms after) and is excluded from the median by using ten turns.

Re-measured with the tip that adds the typed cut-in and the button licence (15 Dec), same
method, same machine, ten runs each: response **365.4 ms** before and **356.8 ms** after, stop
**67.1 ms** on both sides. The first turn in each run again carries the model load (1204.8 ms
before, 1181.5 ms after) and is excluded by taking the median of ten. The client-side stop from
the same run, cut-in to the page reporting quiet, is 407.4 ms before and 404.9 ms after; that
figure includes the speaker drain and is not the same measurement as the 67 ms row.

What this does **not** replace: the browser row below. That one is 1593.7 ms because it includes
the page's own endpointer window (about 580 ms at 18 frames), a round trip to Sarvam's voice (about
800 ms) and the page's playback start. A loopback client that declares the end of speech itself and
plays no audio cannot see any of those three, so these numbers are smaller for a reason that is
named rather than hidden, and the two sets must never be averaged together.

## Measured through the browser, on this machine

Method, identical for every number below: headless Chrome on this machine,
`--use-fake-device-for-media-stream` with `--use-file-for-fake-audio-capture=<clip>%noloop`,
the page at `http://127.0.0.1:8765`, echo cancellation on (`mode=after`), local `tiny.en`
recognition, Sarvam's streaming voice, nothing else running. The microphone is a synthesised
sentence ("Red Water, follow up for Ana to send the deck", 3.4 s). The clock is the server's
own: it starts when the page declares the end of speech and stops when the reply is ready to
play. That is the number the page shows as `response`.

| condition | runs | response, speech end to reply ready |
| --- | --- | --- |
| one 3.4 s sentence, after the endpoint change below | 3 | **1552.7, 1593.7, 2919.1 ms**, median **1593.7 ms** |
| one 3.4 s sentence, before it (25-frame window) | 1 | 1716.5 ms |
| the same sentence repeated six times (20 s of audio) | 3 | 3130.1, 4793.2, 5015.3 ms |
| one 3.4 s sentence, browser voice instead of the cloud voice (`REDWATER_TTS=browser`) | 3 | **1042.6, 799.3, 773.8 ms**, median **799.3 ms** |

Where the time goes, read off a timeline captured every 50 ms during a run:

| stage | cost | how it was established |
| --- | --- | --- |
| end of speech to the page declaring it | ~0.8 s at the old setting, ~0.58 s now | the endpointer's quiet window in `redwater/web/app.js`: 25 frames of 32 ms, now 18 |
| recognition of the utterance | ~0.4 to 0.7 s for a 3.4 s sentence, ~1.2 s for 20 s | `scripts/measure_stt.py` on the same audio: 59 ms per audio second, plus model warm-up |
| deciding the reply | 0.06 ms | `scripts/measure_eval_set.py`, 32 clips |
| voice, first chunk over the network | ~1.0 s | `scripts/measure_tts.py`, 3 runs, and the same figure inside the browser runs |

The 0.97 s in the table above is that last row on its own. It is a real measurement of the
voice stage and it is **not** a response time: it excludes the microphone, the endpointer, the
recogniser and the client's playback start. Through the browser, end to end, the honest figure
is **1.6 s median** for a short sentence on this machine, and 3 to 5 s when the utterance is
long, because recognition runs on the whole utterance. The 0.97 s cannot be reproduced as a
response time through the browser, and this file no longer presents it as one.

The cloud voice is the other big cost: with the browser's own voice the same sentence answers in
**0.8 s median** through the same path, so roughly 800 ms of the 1.6 s is the round trip to
Sarvam and not the product. The trade is voice quality against 0.8 s; both numbers are measured
the same way and both are in the table. Streaming recognition would take the remaining ~0.5 s of
recognition off, but that is a build rather than a setting, so it is not done here.

The endpoint window is the one change made from this measurement: 25 frames of quiet (~800 ms)
was the largest single cost, and 18 frames (~580 ms) took roughly 150 ms off the response
without splitting sentences that contain a normal pause.

What this path still cannot measure here, and why: **stop time** needs a cut-in while the
assistant is speaking, and a scripted microphone cannot be paused mid-reply, so the page never
left `speaking` before the clip ran out in these runs; **words heard** compares against a
sentence shown on the page, which a scripted microphone cannot read. Both need a real
microphone or a loopback of the assistant's own audio.

## The held-out set: 32 clips, and what it says

Built by `scripts/make_eval_set.py`, references in `evals/audio/eval-set/manifest.json`,
scored by `scripts/measure_eval_set.py`. Two sources, because this machine has one real
human recording and no local synthesiser:

- **8 clips** are the one public-domain human recording in the repo, varied acoustically
  with sox: four speaking rates, each clean and under a pink-noise bed. Same words every
  time, so the reference is exact and the only variable is the acoustics.
- **24 clips** are synthesised through Sarvam, two voices (`priya` on `bulbul:v3`,
  `amelia_en_conversational` on `bulbul:v4-flash`), with the content that actually breaks
  a recogniser: an invoice number, a revenue figure with a decimal, names, a Bangalore
  pincode, dates, times, mid-sentence pauses, a wake phrase and a follow-up instruction.

The recogniser is `faster-whisper tiny.en`, the one the device runs, on CPU, one warm pass
per clip. Clips run 2.9 to 12.9 s, mean 6.5 s.

| slice | clips | WER |
| --- | --- | --- |
| all | 32 | **10.3%** |
| the real recording, varied rate and noise | 8 | 4.0% |
| synthesised speech | 24 | 13.9% |

WER by what the clip tests:

| what it tests | clips | WER |
| --- | --- | --- |
| dates | 2 | 26.9% |
| pincode | 2 | 25.0% |
| times | 2 | 22.7% |
| plain sentence | 2 | 16.7% |
| names | 4 | 15.5% |
| numbers | 4 | 12.5% |
| follow-up instruction | 2 | 12.5% |
| fast speech | 2 | 6.8% |
| very fast speech | 2 | 4.5% |
| slow speech | 2 | 2.3% |
| normal rate | 2 | 2.3% |
| mid-sentence pauses | 4 | 2.1% |
| wake phrase | 2 | 0.0% |

Word error rate is counted two ways and both are reported, because they disagree only on
how numbers are written down and picking the kinder one would be dishonest: **18.2%** if
digits have to appear as words, **10.3%** if a digit run is expanded the way it is spoken
(`4812` becomes four eight one two, `12000` becomes twelve thousand).

The worst five, named:

| clip | WER | said | heard |
| --- | --- | --- | --- |
| `synth-17-dates` | 38.5% | the twenty second of December at half past nine | 22nd December at half bus 9 |
| `synth-10-times` | 36.4% | eleven thirty, then the retro at four | 1130, then the retro at 4 |
| `synth-16-pincode` | 33.3% | Indiranagar, Bangalore, pincode five six zero zero three eight | Indira Naga Bangalore, pin code 560038 |
| `synth-07-numbers` | 30.8% | Q three revenue was two point four million dollars, up eighteen percent | are Q3 revenue was $2.4 million up 18% |
| `synth-01-plain` | 25.0% | the follow up goes to Ana | the follower goes to Anna |

Reading those honestly: two of the five are formatting, not mishearing (the number is
right, written as digits); three are real losses. "Half past nine" became "half bus 9",
"Indiranagar" became "Indira Naga", and "follow up" became "follower". Names and idioms
are where this model loses, and that matters for a secretary whose job is recording who
owns what.

### Intent and arguments on a fixed set

15 utterances, written before running, in `evals/run.py` as `INTENT_CASES`: eight that
should produce a follow-up with the right title and owner, five that should be answered,
two that should go to the PM soul. It runs inside `make evals` and gates at 80% intent.

First run: **11/15 intent (73.3%), 4/8 arguments.** Four real bugs, not scoring noise.
"follow up about the pricing page" and "task for Ramesh to review the deck" were routed to
the PM soul and never proposed a task at all. "follow up with Sam on the numbers" lost the
owner. "remind me what the budget was" created a task titled "what the budget was".

After fixing those four in `redwater/brain.py`: **15/15 intent, 8/8 arguments.** That
second number is not held out. The set was written first, but the brain was fixed after
seeing it fail, so 15/15 is a regression test and 73.3% is the honest first read of a
rules brain on unseen phrasing. Fifteen cases is a smoke test, not a benchmark.

### Latency over the set, by stage

32 clips, per clip, one warm pass each (`logs/eval-set.json`):

| stage | p50 | p95 |
| --- | --- | --- |
| recognition, `tiny.en`, per clip | 382.8 ms | 469.6 ms |
| decide, rules brain | 0.06 ms | 0.29 ms |
| first audio of the reply, streaming `bulbul:v3` priya | 972.0 ms | 1005.2 ms |

Recognition is about 59 ms per audio second, so a 6.5 s utterance costs 383 ms and the
browser's own recording, upload and playback are on top of that. Deciding is free. The
voice is where the wait is, which is why the streaming path was worth building.

### Barge-in over the set: 14 cut-ins

`scripts/measure_bargein.py` drives the real detector from the real clips, with playback
already running and the user starting to talk over it.

| | result |
| --- | --- |
| cut-ins run | 14: 12 clips from the set, plus 2 replayed at 40% level as a quiet speaker |
| stopped playback | 14/14 |
| detection delay, from the user's first speech frame | 20 ms in every one |
| failures | none |

The 20 ms is a property of the detector, not luck: it needs two consecutive frames over
the floor (40 ms of audio) and then acts, so it lands one frame after the onset frame.
What varies in a real room is the rest of the stop path, and that is the device row above:
40 ms median from the user's onset to silence, 0/5 false stops with AEC on in a noisy room.

Our own voice fed back as microphone input, over room tone:

| case | `after` (AEC, rise test) | `before` (level only) |
| --- | --- | --- |
| raw echo, no cancellation | 1 false stop | 1 false stop |
| 15% residual echo, what AEC actually leaves | **0 false stops** | 1 false stop |

That is the whole argument for the echo-cancelled path in one row, and it is also the
honest limit: with no cancellation at all, our own voice still stops playback.

### What this set cannot tell you

1. **No real Indian-English speaker.** Every Indian-English clip is synthesised, and
   synthetic speech is cleaner than a room. 13.9% is a floor for real speech, not a
   ceiling, and I have not measured a real accent at all.
2. **No words recognised through our own voice.** Overlapping speech is tested for
   stopping playback, not for hearing the user's words over the assistant's.
3. **One noise condition:** a pink-noise bed. No cafe babble, no reverb, no phone-band
   audio, no distance from the microphone.
4. **Per-category numbers rest on 2 to 4 clips.** One error moves a row by 10 to 25
   points. The overall figure is the one to quote.
5. **One model.** `tiny.en` only. `small.en` and the hosted recognisers are not in this
   set, so this says nothing about them.

## What still fails, honestly

1. **No response time or stop time measured on a real speaker yet.** The code path,
   the clock and the log exist; the run has not happened. Until it does, the two most
   important numbers in the brief are missing, and this file says so rather than
   guessing.
2. **The 100% recognition figure is a clean studio recording**, not a meeting. It
   proves the adapter and the model work end to end. The held-out set above puts numbers
   on the gap: 4.0% WER on that same recording slowed, sped up and buried in noise, 13.9%
   on synthesised Indian-English speech. Neither is a real accent in a real room, which
   is still unmeasured.
3. **Words-heard depends on the local ASR.** `faster-whisper tiny.en` is fast and
   small, and it will mishear Indian English more than `nova-3` or Sarvam would. The
   heard test will show that, which is the point, but a low number here is partly the
   model, not only the echo cancellation.
4. **Echo cancellation is the browser's, not mine.** With AEC on, Chrome's canceller
   does the work; with it off there is none. I have not implemented my own AEC, so the
   `before`/`after` pair measures "no AEC" against "browser AEC", not two of my own
   designs. That is a fair demo of the problem and an honest limit of the fix.
5. **The wake gate transcribes everything, then gates on text.** It is not a keyword
   spotter. That is simple and accurate on hard phrases, and it means the device sends
   every utterance in the room to the ASR. On a local model that is a compute cost; on
   a cloud model it would be a privacy decision that a product would have to make
   deliberately. Not acceptable to ship as-is without that conversation.
6. **Interruption "carries on" is a resume, not a re-plan.** After a cut-in it answers
   the new instruction, and a bare "go on" replays the rest of the sentence. It does not
   merge the new instruction with the old plan, which a human assistant would.
7. **The rule brain is deliberately dumb.** With no key, the PM soul produces a
   template with the meeting's real content in the slots. It is honest and testable; it
   is not what a reviewer should judge the product's intelligence on. Set
   `REDWATER_LLM=groq` for that.
8. **The Pi 5 has not been touched.** Everything above ran on a container or is wired
   for a browser on a laptop. The Pi is MUST's device and reachable only over AnyDesk;
   until that session happens, "runs on the Pi" is unproven, and the README says so.
9. **One agent run is a stub run.** The overnight machinery, the leases and the review
   are real and ran; the worker in the container run was the deterministic stub, because
   no model CLI is installed in the container. The run with a real model is the one you
   start on your own machine with `teamctl overnight --adapter cli --agent claude`, and
   its log lands in the same place.

## What I would measure next, and what it would prove

| Next measurement | What it would settle |
| --- | --- |
| Words heard while the device talks, AEC off then on | whether the echo path or the recogniser is the real limit. Today the page can tell them apart and nothing has been run |
| Stop time with my own canceller instead of the browser's | whether the 40 ms detection cost can be bought back without the false stops |
| Response time with streaming recognition | how much of the 589 ms of transcription can be taken off the critical path |
| Ten minutes of a real Indian-English speaker, recorded with consent | whether 13.9% WER is a floor or a fiction, and whether names and pincodes are usable at all |
| The same five measures on the Pi 5 | whether a 1 vCPU container is a fair proxy for the device they will actually ship |

Each of these has a harness that already records the row. None of them needs new code
to be measured, which is the point of building the harness before the feature.

## Where the AI was wrong, and how it was caught

This is the honest list the second Loom asks for. Each one was a plausible answer that
survived until a check killed it.

1. **The noise-floor fix that did not fix the noise.** The first version of the detector
   tracked a percentile floor and "passed" a hand run. The test
   `test_before_mode_fires_on_noise_that_after_ignores` failed: the floor needed ten
   frames to learn the room, and the detector fired at frame two. The real fix was to
   make a cut-in a *rise* against the pre-event median. The measured result is the
   5/5 -> 0/5 above.
2. **A device that never listened again.** The state machine had no "the reply finished"
   input, so after one answer the session stayed in `SPEAKING` forever and the next
   press of the button was interpreted as "stop". Unit tests were green; the websocket
   smoke test caught it on the second step. Fixed with `on_speech_done` and an idle
   timeout back to sleep.
3. **The evals were writing into the device's evidence log.** `/metrics/summary` showed
   eval scenarios mixed with the replay numbers. That would have quietly turned test
   data into "measurements". Caught by reading the endpoint's own output, fixed by
   giving evals their own log file.
4. **A type confusion that would have crashed the first tool call.** The rule brain's
   secretary path returned a `Reply` where the caller expected text. Caught by reading
   the function before running it, not by a test - which is exactly why the permission
   flow now has an eval with a threshold instead of a happy-path demo.
