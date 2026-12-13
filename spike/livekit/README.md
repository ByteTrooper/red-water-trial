# spike/livekit — the same voice loop on LiveKit Agents, LangGraph and pgvector

A second stack beside the hand-rolled one in `redwater/`, built to be measured against
it on the same machine, the same clips, the same recogniser, the same voice and the same
model. Nothing in `redwater/` is modified: this spike imports it.

**Status: the pipeline runs end to end. The comparison table is not finished yet.**
Supabase, Langfuse and Zep need account signups and have not been wired in.

## What each piece is

| file | what it does | reused or rebuilt |
| --- | --- | --- |
| `agent.py` | LiveKit Agents worker: room, audio in/out, VAD, turn taking, barge-in | framework |
| `reuse.py` | LiveKit `stt.STT` / `tts.TTS` adapters around `redwater.stt` and `redwater.tts` | **reused** |
| wake gate | `redwater.wake.WakeGate` called from `on_user_turn_completed`, refuses the turn with `StopResponse` | **reused**, 8 lines of glue |
| `graph.py` | one LangGraph graph: `retrieve -> respond -> tools`, wrapped by `livekit-plugins-langchain`'s `LLMAdapter` | rebuilt |
| `tools.py` | the same `redwater.tools.MockTools` proposal, exposed as a LangChain tool | **reused** |
| `memory.py` | Postgres+pgvector (Supabase) and Zep behind one interface | rebuilt |
| `trace.py` | Langfuse span per turn, plus a local JSONL so a run is always readable | rebuilt |
| `measure/` | one device emulator per stack: same 20 ms frames, same clock, same clips | rebuilt |

A supervisor node would go between `START` and `retrieve` in `graph.py`, routing to a
`secretary` node and a `pm` node (the two souls `redwater.personas.Router` picks between).
It is deliberately not built.

## Run it

```bash
pip install -e ".[dev,server,stt]" livekit-agents[silero] livekit-plugins-langchain \
    langgraph langchain-openai langfuse psycopg[binary] pgvector zep-cloud fastembed soundfile shortuuid

# a local server, no account needed
livekit-server --dev --bind 127.0.0.1 &

# keys in .env (gitignored): GROQ_API_KEY, SARVAM_API_KEY, and for memory
# SUPABASE_DB_URL or ZEP_API_KEY
python -m spike.livekit.measure.make_clips        # the three tasks, spoken once
python -m spike.livekit.agent dev                 # the worker

python -m spike.livekit.measure.run_compare --stack livekit --task t1 --runs 1 --cutin
python -m spike.livekit.measure.run_compare --stack current --task t1 --runs 1 --cutin
```

`--stack current` needs the hand-rolled server up: `python -m redwater --port 8765`.

## What is measured, and where

Same definition for both stacks, at the client, on one machine:

- **time to first audio** — last speech frame sent -> first reply audio frame received.
  Each stack pays its own endpointing inside that window.
- **stop time** — first cut-in speech frame -> the agent's last voiced audio frame.
  Excludes the speaker; a browser on a real device would add its buffer.
- **time to first token** — inside each stack's own model path. The hand-rolled brain does
  one non-streaming POST, so its first token is its whole generation; the graph streams.
- **recall** — say a fact, change topic for three turns, ask for it back. Same clips, same
  scoring, against pgvector and against Zep.

## What went wrong on the way here, and why it matters

1. A microphone track published without `SOURCE_MICROPHONE` is silently ignored by the
   framework's room input. Published at 16 kHz it also came through the resample chain
   badly enough that whisper heard "Red Vorto" instead of "Red Water" and the wake gate
   refused the turn. 48 kHz fixed both.
2. Declaring the TTS plugin `streaming=True` without implementing `stream()` fails the
   turn with `NotImplementedError`; declaring it non-streaming still emits audio chunk by
   chunk, so first audio is still early.
3. LiveKit's default turn detection and adaptive barge-in are LiveKit Cloud calls
   (`agent-gateway.livekit.cloud`) and 401 against a local server. `turn_detection="vad"`
   makes the framework's turn taking Silero VAD plus its endpointing, which is the honest
   comparison against the loop's own detector.

## Not done yet

- Supabase pgvector project, Langfuse project, Zep project: all free tiers, no card
  stated on their pricing pages (read 13 Dec 2026), none signed up yet.
- The full matrix (3 tasks x 3 runs x 2 stacks, with and without a cut-in), the recall
  test on both memory backends, `COMPARISON.md` with the table and the adoption paragraph.
- A re-run of the current stack with `REDWATER_TTS=sarvam_stream`; the 7.04 s figure in
  the commit message was measured with the REST voice and is not comparable yet.
