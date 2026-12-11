# What leaves the machine

A reviewer should be able to answer this without reading the code.

| Path | Leaves the machine? | When |
| --- | --- | --- |
| Audio frames | no, by default | only if `REDWATER_STT` is `deepgram` or `sarvam` |
| Transcript text | no, by default | only if `REDWATER_LLM` is `groq` or `sarvam` |
| Reply text | no, by default | only if `REDWATER_TTS` is `sarvam` or `elevenlabs` |
| Metrics rows | never | they are written to `logs/metrics.jsonl` |

The default stack is entirely local: the browser speaks, `faster-whisper` transcribes on
the CPU, and the rule brain answers. Nothing about the meeting leaves the laptop or the
Pi unless a cloud adapter is switched on deliberately.

## What is stored

- `logs/metrics.jsonl`: numbers, the scenario, the mode and the commit. No audio, no
  transcript, no names.
- `logs/run-*/`: the agent runs. Prompts and outputs, which is the point of them.
- No audio is recorded to disk at all. The page streams frames and keeps nothing.

## Secrets

Keys live in `.env`, which is gitignored, or in the environment. `make check` runs with
no network and no keys, so a clone cannot leak one. A commit that adds a key is a failed
task, not a small mistake: `context/RULES.md` says so and the reviewer role checks it.

## The one real privacy decision

The wake gate transcribes every utterance in the room and then decides on the text. On a
local model that is a compute cost. On a cloud model it would mean sending a meeting to a
vendor. That is why the local stack is the default and why the roadmap puts a keyword
spotter in front of the recogniser.
