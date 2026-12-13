# What you used

Source: COSTS.md in the repo. "TBD" = not known; nothing here is guessed. Update from the actual accounts before submitting.

| Group | Tool | Plan | What used | Rough cost |
| --- | --- | --- | --- | --- |
| Top-tier | Claude Code | Max plan, already paid for | worker behind the `cli` adapter, pair-programmer | 0 extra (existing subscription) |
| Top-tier | WhatsApp assistant "Instinct" | TBD (plan and underlying model not recorded in the repo) | built the pre-trial scaffold (11-12 Dec) | TBD |
| Top-tier | GitHub | Free | private repo, history | $0 |
| Cost-efficient | Groq API | free tier | optional LLM for the souls; rule brain is default | $0 (used in trial: TBD) |
| Cost-efficient | Deepgram | free credit | optional STT | $0 within credit (used: TBD) |
| Cost-efficient | Sarvam | free credits | optional STT/TTS | $0 within credit (used: TBD) |
| Cost-efficient | ElevenLabs | free tier | optional TTS for the Loom | $0 within quota (used: TBD) |
| Free / local | Python 3.10, fastapi + uvicorn, faster-whisper `tiny.en`, browser speechSynthesis, ruff, pytest, graphviz, git worktrees | n/a | device, harness, evals, diagram | $0 |

Notes
- Several "optional" rows are listed in COSTS.md as options; confirm which were actually used before submitting (TBD).
- COSTS.md: the trial's logged runs used the stub or an existing plan; no per-token model was run, so there is no per-task price measured (Muse Ember list price is not a measurement).
- Hosted agent framework, paid vector store, ESP32: not used.
