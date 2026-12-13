# LiveKit + LangGraph + pgvector, measured against the loop it would replace

Everything below was measured on one machine: a 1 vCPU Linux container with 2 GB of RAM,
on 13 December 2026, with both stacks running at the same time, the same clips, the same
recogniser, the same voice and the same model. Every number came out of
`spike/livekit/logs/runs-*.jsonl`, which `python -m spike.livekit.measure.analyze` prints
again. Where a cell is empty it says **not measured**, and the reason is named.

Same for both stacks:

| piece | what it was |
| --- | --- |
| recogniser | `faster-whisper tiny.en`, CPU int8, the one the device ships |
| voice | Sarvam `bulbul:v3`, speaker `priya`, **streaming** endpoint |
| model | Groq `openai/gpt-oss-120b` |
| audio in | 20 ms frames of a Sarvam-synthesised clip, streamed at real time |
| transport | loop: its own websocket; framework: a local `livekit-server` v1.14.0, WebRTC |

## The table

`n` is the number of runs. Spread is min-max, because on one vCPU the spread is the
honest part.

| Measure | Hand-rolled loop | LiveKit + LangGraph | n (loop / framework) |
| --- | --- | --- | --- |
| **t1** "what did we decide about the pricing?" — speech end to first reply audio | **median 2795 ms** (2633-3148) | median 3508 ms (3152-3577) | 6 / 4 |
| **t2** "follow up for Ana to send the deck" — same measure | 2005 ms | **not measured** | 1 / 0 |
| **t3** recall task, 5 turns — speech end to first reply audio | median 2172 ms (1974-2223) | **not measured** | 5 / 0 |
| **t3 recall** — did it answer with the pincode said four turns earlier | **0 of 1** ("I do not have that information") | **not measured** | 1 / 0 |
| **stop time** — cut-in onset to the agent's last audio | 5236 ms at the transport, **not comparable** (see below) | 359 ms | 1 / 1 |
| **time to first token** — inside each stack's model call | no token streaming exists: first token is the whole reply | 260 ms | - / 1 |
| **memory backend** | none (the loop passes its own transcript) | **not measured**, no backend | 0 / 0 |
| **tracing** | none | **not measured**, no Langfuse project | 0 / 0 |

Two rows are excluded from the medians above and are named here so nobody finds them
later and wonders: a 7043 ms loop run measured with the **REST** voice instead of the
streaming one (not the same stack), and a -4357 ms framework run from a harness bug that
counted the agent's silent keepalive frames as audio.

### What is real and what is noise

- **t1: the loop is about 700 ms faster, and that is probably real.** The gap (2795 vs
  3508) is larger than either stack's own spread (515 ms and 425 ms), and both medians
  sit outside the other's range. On this box the framework pays for a WebRTC hop, an
  extra process, and its own endpointing.
- **t3: the loop answers ~2 s after speech end on every turn**, tighter than t1 because
  the questions are short. Five runs, spread 250 ms. Real.
- **t2 and t3 for the framework are not measured, and I am not guessing them.** The three
  t2 attempts produced no reply: the agent transcribed silence (whisper hallucinating
  "get more done, for all four of them" from room tone), so the clip was never heard. That
  is a readiness race in my harness after a worker restart, not a proven failure of the
  tool path inside the graph, and it stays unmeasured either way.
- **Stop time is the one row where the two numbers are not the same measurement.** The
  framework stops publishing audio when it decides it was interrupted, so the client sees
  silence at 359 ms. The loop tells the page to stop playback but keeps streaming the rest
  of the reply, so at the transport the audio only stops 5.2 s later, when the last chunk
  lands. The user-perceived stop for the loop is the page's own, and this repo's harness
  already measures that separately at 20-40 ms of detection and 40 ms median to silence.
  Publishing 359 vs 5236 as if they were one measure would be wrong.
- **Recall: the loop failed it.** Asked "what pincode did I give you" after four turns it
  answered "I do not have that information". That is one run, and it is the loop's real
  behaviour with its own transcript-passing brain, not a harness artefact. Whether a
  vector memory fixes it is exactly the question the unmeasured pgvector cell would answer.

## What it costs to adopt

**Lines.** The framework replaces about 1,050 lines of loop code that exist only to be a
transport and a turn machine: `redwater/session.py` (268), `redwater/server.py` (278) and
the browser client's audio, endpointing and playback code in `redwater/web/app.js` (506).
It does not replace the parts that make it Red Water: `redwater/stt.py` (170),
`redwater/tts.py` (154), `redwater/tools.py` (102) and `redwater/wake.py` are imported
unchanged, and the voice and the recogniser arrive through 167 lines of plugin glue
(`spike/livekit/reuse.py`). New code that the loop did not have at all: the LangGraph brain
(134), the memory layer (221) and the tracer (103).

**What gets better.** Barge-in and turn taking stop being hand-written: the framework
flushes its own audio output, reports per-stage metrics for free (first token, first audio,
end-of-utterance delay), and supports more than one speaker in a room without new code.
The wake gate becomes eight lines in a hook instead of a state machine. And the graph is
where a supervisor node and real tool execution belong, which is the part worth building
on.

**What gets worse.** Latency: on this box the framework was 0.7 s slower on the one task I
could measure on both, and it has not been shown faster on any task. Operations: a server,
a worker, a WebRTC stack and a second process model, where the loop is one Python process
and a browser page. Turn-taking quality: LiveKit's own end-of-turn and adaptive
interruption models are LiveKit Cloud calls (they return 401 against a local server), so
without a cloud account the framework's turn detection is Silero VAD plus its endpointing,
which is not obviously better than the loop's measured detector.

**So: document it, do not ship it.** For this product the transport is not the problem.
The loop is faster here, it is one process, and its barge-in behaviour is already measured
and tested. What the spike actually shows is that the valuable parts of the framework
stack are the ones that are not the transport: a graph for the brain, a memory backend
with a real recall test, and tracing. Those can be added to the loop without moving the
audio path. The honest recommendation for tomorrow's pitch is the one this document
supports: LiveKit and LangGraph were evaluated and measured, the transport is a lateral
move at best on a 1 vCPU device, and the memory and tracing work is worth taking
separately.

## Not measured, and why

| Cell | Why | What it would take |
| --- | --- | --- |
| Supabase pgvector memory | no Supabase project exists; the signup was dropped from this run by instruction | a free project, `supabase/schema.sql`, `SUPABASE_DB_URL`, then the same t3 clips |
| Zep memory | no Zep project exists | a free key, `SPIKE_MEMORY=zep`, the same t3 clips |
| Langfuse traces | no Langfuse project exists; the tracer wrote local JSONL spans only | a free project and two keys; `trace.py` already calls the SDK |
| Framework t2 (tool call) | agent never heard the clip in 3 attempts (harness readiness race) | rerun after a worker restart with the readiness handshake |
| Framework t3 (recall) | needs a memory backend, and it did not run | the two rows above first |

## How to reproduce

```bash
python -m spike.livekit.measure.make_clips                       # the nine clips, once
python -m redwater --port 8765 &                                 # the loop
python -m spike.livekit.agent start &                            # the framework, needs livekit-server
python -m spike.livekit.measure.run_compare --stack current --task t1 --runs 3
python -m spike.livekit.measure.run_compare --stack livekit --task t1 --runs 3
python -m spike.livekit.measure.run_compare --stack current --task t1 --runs 1 --cutin
python -m spike.livekit.measure.analyze
```
