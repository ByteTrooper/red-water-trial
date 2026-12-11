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

## Not used, and why

- **A hosted agent framework** (LangGraph, CrewAI): the trial scores whether the
  environment is understandable and reproducible. A JSON queue plus worktrees is
  ~400 lines I can explain line by line; a framework would be a dependency I would
  have to demo instead of the work.
- **A paid vector store / RAG service**: the shared context is five markdown files.
  Retrieval would be slower and less legible than reading them.
- **ESP32**: explicitly out of scope in the brief.
