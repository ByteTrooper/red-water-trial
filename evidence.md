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
| Reconnects restored on the device | % of 10 tries | - | **100% (10/10)** | device, real Chrome | `logs/metrics.jsonl`, `scenario: reconnect` |
| Cut-in detection latency | ms | 20 (1 frame) | 40 (2 frames) | harness | same |
| False stops from a noisy room | count of 5 | **5/5** | **0/5** | harness | same |
| Voice still detected in that room | count of 5 | 5/5 | 5/5 | harness | same |
| Local speech recognition latency | ms for 11.0 s of speech | - | 589 warm (1216 cold, model load) | harness | `logs/stt-local.json` |
| Time to first playable reply audio (Sarvam `bulbul:v3`, one sentence) | s | 2.67 REST, whole clip in hand | 0.97 streaming, first chunk | API, 3 runs each | `logs/tts-streaming.json` |
| Same, on `bulbul:v4-flash` with a voice it accepts | s | 2.43 REST | 0.82 streaming | API, 3 runs each | `logs/tts-streaming-v4flash.json` |
| Local speech recognition accuracy on a clean recording | % of words | - | 100% | harness | same |
| Wake precision (called vs not called) | % of 12 utterances | - | 100% (0 false wakes, 6/6 recognised) | harness | `logs/evals/evals-*.json` |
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
| Speech recognition, LibriSpeech test-clean, 2,620 clips, `tiny.en` | 6.7% word error, median 0.067x real time | numbers spelled out count as errors |
| Same, 100-clip sample: test-other / kitchen noise 10 dB / traffic noise 5 dB | 15.5% / 6.9% / 9.2% | one sample, one noise level each |
| Streaming 20M model, same sample (clean) | 27.0% word error, so not the default | |
| Wake phrase on spoken audio, 40 clips (clean / kitchen / traffic) | 38 / 37 / 37 of 40 woke | one synthetic voice family; 2 misses are a run-together phrase |
| Wrongly woken by 24 decoy phrases + 200 real room-talk clips, each noise condition | 0 of 672 | decoys are few |
| Echo alone falsely stops the device (echo 6 dB below the user, canceller already tuned) | 0/9 | made-up room, 9 runs |
| Real talk-over stops the device (same case) | 9/9, median 120 ms | detector time only |
| Same, first reply in a new room, echo as loud as the user | 4/9 false stops, 5/9 talk-over stops | canceller needs a few seconds to learn |
| Same, no echo cancelling, echo 6 dB below the user | 6/9 false stops, 3/9 talk-over stops | |
| User's words after cancelling, echo as loud as the user | 9.4% word error (34.4% on the raw mic) | 10 clips |

Known gaps: a near-miss such as "fed water" still wakes it (one edit from the phrase),
and the first reply in a new room is the weak spot for the echo canceller.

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
pip install -e ".[dev,server]"     # 6.5 s here, with pip's wheel cache warm
make check                         # 8.0 s: lint, the test suite, 6 evals
teamctl demo                       # 10.6 s: one task lands, two are refused
```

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
| 9 | the stop clock started when the detector fired, not when the user started speaking, which under-reported every stop by the detection window | the device-protocol script |: its first two runs
failed, and the failures were real defects in the harness that the run surfaced and
that are now fixed and committed.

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

# wake precision, routing, interruptions, reconnects, summary, permissions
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

## What still fails, honestly

1. **No response time or stop time measured on a real speaker yet.** The code path,
   the clock and the log exist; the run has not happened. Until it does, the two most
   important numbers in the brief are missing, and this file says so rather than
   guessing.
2. **The 100% recognition figure is a clean studio recording**, not a meeting. It
   proves the adapter and the model work end to end; it says nothing about a room with
   echo. That is what the heard test on the device is for.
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
