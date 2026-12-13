# What I used, and roughly what it cost

Rough numbers, as the brief allows. Prices are the published free-tier or list prices
at the time of the trial; nothing here was bought for the trial.

## Top-tier plans

| Tool / API | Plan | What I used it for | Rough cost |
| --- | --- | --- | --- |
| Claude (Claude Code) | Max plan, already paid for | the agent-team worker behind the `cli` adapter, and the pair-programmer for this repo | 0 extra (existing subscription) |
| GitHub | Free | private repo, history, review | $0 |

## Cost-efficient plans

| Tool / API | Plan | What I used it for | Rough cost |
| --- | --- | --- | --- |
| Groq API | free tier | optional LLM for the two souls (`REDWATER_LLM=groq`); the rule brain is the default | $0 |
| Deepgram | free credit | optional STT if the local model is too slow on the Pi | $0 within credit |
| Sarvam | free credits | optional STT/TTS for an Indian-English voice | $0 within credit |
| ElevenLabs | free tier (10k chars/month) | optional nicer TTS for the Loom recording | $0 within quota |

## Free / local

| Tool | What I used it for | Rough cost |
| --- | --- | --- |
| Python 3.10 + stdlib | the device, the harness, the evals | $0 |
| fastapi + uvicorn | websocket transport | $0 |
| faster-whisper (`tiny.en`, CPU int8) | local speech recognition, no key | $0 |
| browser `speechSynthesis` | text to speech on the device | $0 |
| ruff, pytest | lint and tests | $0 |
| graphviz | the one-page diagram | $0 |
| git worktrees | isolation between parallel agents | $0 |

## What one task costs

The worker sits behind one interface (`team/adapters/`), so the price of a task is
whatever the model behind it charges. Three options, at the published prices on 12 Dec
2026:

| Worker | How it plugs in | List price | One task |
| --- | --- | --- | --- |
| Claude Code, Max plan | `--adapter cli --agent claude` | subscription already paid | no extra charge; no per-task price to report |
| Muse Ember 1.1 | `--adapter openai` with `TEAM_API_BASE`, `TEAM_MODEL`, `TEAM_API_KEY` | free to 15 Dec 2026, then $0.07 per M input, $0.35 per M output, $0.002 cached input | **not measured here.** No key for this trial, so I am not quoting a number. Meta's own benchmark puts it near $0.077 per task; that is their figure on their suite, not a measurement of this repo |
| Any other OpenAI-compatible endpoint | same adapter, different base URL | whatever that endpoint charges | not measured here |

The trial itself spent no money: every run in `logs/` used the stub, an existing plan, or a free tier. Two of those made real calls and are recorded: the `openai` adapter run against Groq's free tier (6 logged calls, 20,440 tokens, `logs/run-20261213-18*/`), and the Sarvam text-to-speech measurement (3 runs per voice, `logs/tts-streaming*.json`). No paid call was made.
The adapter is tested against a local server that speaks the same JSON, so the wiring is
verified even though no key was used.

## Not used, and why

- **A hosted agent framework** (LangGraph, CrewAI): the trial scores whether the
  environment is understandable and reproducible. A JSON queue plus worktrees is
  ~400 lines I can explain line by line; a framework would be a dependency I would
  have to demo instead of the work.
- **A paid vector store / RAG service**: the shared context is five markdown files.
  Retrieval would be slower and less legible than reading them.
- **ESP32**: explicitly out of scope in the brief.
