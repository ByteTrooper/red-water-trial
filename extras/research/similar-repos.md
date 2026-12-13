# Red Water: similar public repos (researched 2026-12-12)

Method: stars, last-push date, licence, language from the GitHub REST API (unauthenticated) on 2026-12-12. "Last commit" = `pushed_at`, which is within a day or so of the last commit on any branch. File and feature notes come from reading each repo's page, so where a page did not show a file list I say so instead of guessing. No repo was cloned.

Nothing found matches the whole Red Water spec (wake phrase + barge-in under ~200 ms + AEC + local streaming STT + rule-based brain + Pi 5). The pieces exist separately. Ranking is by how much each helps us build it.

## Ranking

| # | Repo | Stars | Last push | Licence | Lang | Closeness |
|---|------|------:|-----------|---------|------|-----------|
| 1 | pipecat-ai/pipecat | 17750 | 2026-12-12 | BSD-2-Clause | Python | partial (best framework) |
| 2 | Lex-au/Vocalis | 316 | 2025-04-14 | Apache-2.0 | TypeScript/Python | partial (closest stack) |
| 3 | OHF-Voice/linux-voice-assistant | 786 | 2026-12-12 | Apache-2.0 | Python | partial (best Pi/wake/stop-word) |
| 4 | livekit/agents | 15571 | 2026-12-12 | Apache-2.0 | Python | partial |
| 5 | Cjayy77/chuchote | 0 | 2026-08-23 | MIT | Python | partial (closest feature list) |
| 6 | KoljaB/echoff | 9 | 2026-11-10 | Apache-2.0 | Python | partial (AEC only) |
| 7 | strands-labs/pywebrtc-audio | 26 | 2026-09-03 | Apache-2.0 | C++/Python | background (AEC lib) |
| 8 | dscripka/openWakeWord | 3009 | 2025-12-30 | Apache-2.0 | Python | background (wake word) |
| 9 | huggingface/speech-to-speech | 13970 | 2026-12-12 | Apache-2.0 | Python | background |
| 10 | OHF-Voice/wyoming + wyoming-faster-whisper + wyoming-piper | 427 / 425 / 233 | 2026-11-30 / 12-09 / 12-11 | MIT | Python | background (protocol) |
| 11 | OpenVoiceOS/ovos-core (+ ovos-dinkum-listener) | 304 (+11) | 2026-12-09 | Apache-2.0 | Python | background (personas/skills routing) |
| 12 | bernatch22/taskops | 1 | 2026-09-08 | none stated | Python | partial (harness, closest) |
| 13 | Dicklesworthstone/mcp_agent_mail_rust (Python original deprecated) | 317 (orig. 2252) | see note | "MIT+Rider" (custom) | Rust | partial (harness) |
| 14 | BloopAI/vibe-kanban | 28981 | 2026-12-05 | Apache-2.0 | Rust/TS | background (harness) |
| 15 | HeyWillow/willow | 3150 | 2026-11-01 | Apache-2.0 | C | background (ESP32 hardware) |

Also checked: rhasspy/rhasspy3 (384, 2023-12-26, MIT, archived), rhasspy/rhasspy (2751, 2025-04-22, MIT, archived), MycroftAI/mycroft-core (6607, 2024-09-08, Apache-2.0, archived), rhasspy/piper (11349, archived 2025-08, MIT; successor OHF-Voice/piper1-gpl 6610, 2026-12-11, GPL-3.0), KoljaB/RealtimeSTT (10276, 2026-11-11, Apache-2.0), snakers4/silero-vad (10879, 2026-11-26, MIT), pipecat-ai/smart-turn (1715, BSD-2), TEN-framework/ten-framework (11267, licence NOASSERTION, i.e. custom/unclear) and ten-vad (2335, NOASSERTION).

## Details

### 1. pipecat-ai/pipecat
https://github.com/pipecat-ai/pipecat . Python framework for real-time voice agents (frame pipeline of VAD, STT, LLM, TTS, transports). Active daily.
- Learn: top-level `src/pipecat/` has `audio/` (`vad/`, `turn/`, `filters/`, `mixers/`, `resamplers/`), `turns/`, `processors/`, `pipeline/`, `transports/`, `observers/`, `evals/`. Interruption = an interruption frame that flushes downstream TTS/audio queues; this is the model for our "stop within 100-200 ms" path. `smart-turn` (separate repo, BSD-2) is an end-of-turn model.
- Reuse: ideas and `audio/vad` + turn code (licence permissive). Too heavy to adopt whole on a Pi; our own FastAPI/websocket loop can copy the cancel-queue pattern.
- Closeness: partial. Caveat: I could not list files inside `audio/` and `processors/` (page showed only dirs), so confirm paths before citing.

### 2. Lex-au/Vocalis
https://github.com/Lex-au/Vocalis . React frontend + FastAPI backend, faster-whisper STT, any OpenAI-style LLM, Orpheus/Kokoro TTS, mid-speech interruption, websockets. Same stack shape as ours (FastAPI + websockets + browser client + faster-whisper).
- Reuse/learn: `backend/services/transcription.py` (VAD + faster-whisper, `base.en`), `services/tts.py`, `services/llm.py`; frontend interrupt detector and backend interrupt handler (file names not shown on the page).
- Flags: no commits since 2025-04 (effectively stale). Latency claims are inconsistent in its own README (headline under 500 ms vs 0.61 s round trip); treat as marketing. No wake word, no AEC, no Pi.
- Closeness: partial, closest stack.

### 3. OHF-Voice/linux-voice-assistant
https://github.com/OHF-Voice/linux-voice-assistant . Home Assistant (Open Home Foundation) satellite for Linux boxes, ESPHome protocol. Local wake word (openWakeWord / microWakeWord, two at once), a stop word active only while TTS/announcements play, WebRTC noise suppression, prebuilt Pi image (PiCompose), recommended Pi Zero 2W / Pi 3 with mic HATs.
- Reuse: `linux_voice_assistant/` for the wake-word loop, stop-word-only-during-playback idea (cheap barge-in), `wakewords/`, Docker packaging for Pi.
- Flags: the page does not describe real barge-in or AEC details. Its predecessor rhasspy/wyoming-satellite (1241 stars, MIT) is archived (last push 2026-01-24).
- Closeness: partial, best Pi reference.

### 4. livekit/agents
https://github.com/livekit/agents . Realtime voice agent framework, WebRTC via LiveKit.
- Learn: `livekit-agents/livekit/agents/voice/` has `agent_activity.py`, `agent_session.py`, `audio_recognition.py`, `endpointing.py`, `speech_handle.py`, `turn.py`, `filler_scheduler.py`, `_turn_hooks.py` (listing may be incomplete). `speech_handle.py` (interruptible speech object) and `endpointing.py` are the useful designs for resume-or-answer after interruption.
- Reuse: design only; depends on LiveKit server for transport.
- Closeness: partial.

### 5. Cjayy77/chuchote
https://github.com/Cjayy77/chuchote . Local-first hands-free assistant: openWakeWord, Silero VAD, faster-whisper, Piper, Ollama; `--barge-in wake|vad|off`. Wake-word barge-in described as "echo-robust, works with open speakers". Closest feature list to ours.
- Flags: 0 stars, created 2026, one author, no Pi mention, no real AEC (README names none). First-run model downloads need network. Use as a reading reference, not a dependency.
- Reuse: `chuchote/config.py` and the barge-in mode design (file layout inside the package not visible to me).

### 6. KoljaB/echoff
https://github.com/koljab/echoff . Captures system output as echo reference, aligns with mic, runs WebRTC AEC before the app reads the mic. Python 3.11+, Linux via PipeWire tools, Windows via WASAPI. API: `AecCapture`, `WebRtcAecProcessor`, `StreamingWebRtcAecProcessor`. Apache-2.0 (releases up to 0.3.0 were MIT). Alpha. Useful for time-alignment logic. Note: our browser client gets browser AEC for free; on a Pi with a loopback reference this is the model.

### 7. strands-labs/pywebrtc-audio
https://github.com/strands-labs/pywebrtc-audio . Python bindings for WebRTC audio processing (echo cancellation, noise suppression, VAD), with a bidirectional-agent example. Likely the easiest route to AEC in Python on Pi 5 (verify aarch64 wheels). 26 stars, young.

### 8. dscripka/openWakeWord
https://github.com/dscripka/openWakeWord . Apache-2.0 wake word framework with custom-phrase training; "red water" needs a custom model (synthetic-data training notebook is in the repo). Code is Apache-2.0 but some pretrained models carry other licences; check before shipping. Last push 2025-12-30 (slowing, not abandoned).

### 9. huggingface/speech-to-speech
https://github.com/huggingface/speech-to-speech . Modular VAD, STT, LLM, TTS pipeline with swappable open models. Background reading for the "LLM swappable" seam. Active.

### 10. Wyoming protocol (OHF-Voice/wyoming, wyoming-faster-whisper, wyoming-piper)
https://github.com/OHF-Voice/wyoming . MIT, Python, simple peer-to-peer streaming protocol for wake/STT/TTS. `wyoming-faster-whisper` and `wyoming-piper` are small, readable wrappers of the exact two engines we use: good for streaming chunk handling. The older rhasspy3 (archived 2023) and Rhasspy 2.5 (archived 2025) are history only.

### 11. OpenVoiceOS/ovos-core (+ ovos-dinkum-listener, ovos-audio)
https://github.com/OpenVoiceOS/ovos-core . Mycroft successor (Mycroft itself archived 2024-09). Intent routing across skills/personas via a message bus; `ovos-dinkum-listener` is the voice loop (wake, VAD, STT) and `ovos-audio` the playback daemon. Learn from the persona/skill routing and the listener state machine. Heavy; do not adopt.

### 12. bernatch22/taskops
https://github.com/bernatch22/taskops . Shared task board for Claude Code agents: atomic claims, leases (one live-store row = one winner), one worktree per card pinned to its branch, git hooks (post-commit stamping), roles (owner, orchestrator, worker, verifier), MCP tools, `taskops tidy`. Python, `src/taskops/{core,store,gitwork}`; layering enforced by tests.
- Closest match to our board/leases/worktrees/roles harness. Flags: 1 star, no licence stated on the page (checked the API: none), so we cannot legally copy code; read for design only.

### 13. Dicklesworthstone/mcp_agent_mail_rust
https://github.com/Dicklesworthstone/mcp_agent_mail_rust . MCP server giving agents mailboxes plus advisory file-reservation leases (glob, exclusive/shared, TTL, pre-commit guard enforces). Git archive + SQLite. 317 stars. The Python original (Dicklesworthstone/mcp_agent_mail, 2252 stars) is marked deprecated. Licence is a custom "MIT+Rider" naming OpenAI/Anthropic: unclear, do not copy code. Last-commit date not captured for the Rust repo.

### 14. BloopAI/vibe-kanban
https://github.com/BloopAI/vibe-kanban . Apache-2.0, Rust/TS, kanban board that runs Claude Code/Codex etc. each in its own worktree. 28981 stars, last push 2026-12-05. Background for board UX and worktree lifecycle. Related smaller ones, all verified: smtg-ai/claude-squad (8965, 2026-11-13, AGPL-3.0, Go, tmux + worktrees; AGPL is a copy-left risk), ForgeAILab/forge (30, 2026-12-10, MIT, Rust, per-task worktree + CI gate + review), epatel/claude-agents-dashboard (8, MIT, scrum board), danrex/fleet (2, MIT, bash + git), ealt/garth (5, MIT), mikeyobrien/ralph-orchestrator (3226, 2026-12-10, MIT), Dicklesworthstone/ntm (474, tmux control plane, NOASSERTION), pikehouse/crew (0, no licence).

### 15. HeyWillow/willow
https://github.com/HeyWillow/willow . Self-hosted Echo/Google Home alternative on ESP32-S3 (ESP-IDF, C). 3150 stars, Apache-2.0, last push 2026-11-01. I could not confirm wake engine, AEC or barge-in from the page. Background: shows the hardware-AFE approach, not applicable to Pi 5 Python.

## Gaps and cautions
- Nothing public combines wake phrase + measured sub-200 ms barge-in + AEC + a rule-based brain. That combination is our differentiator; budget time to measure it ourselves.
- Pi 5 evidence is thin: only linux-voice-assistant (Pi image) and blog posts (e.g. a dev.to Pi 5 local voice write-up) were found; no repo documents Pi 5 AEC + barge-in numbers.
- Stale: Vocalis (Apr 2025), Rhasspy 2.5/rhasspy3, Mycroft, Piper original, wyoming-satellite (all archived). Piper moved to OHF-Voice/piper1-gpl and is GPL-3.0: this matters for shipping our product with Piper embedded.
- Unclear licence: taskops (none), crew (none), winterfresh (none; also cloud-based), ten-framework/ten-vad (NOASSERTION), mcp_agent_mail (custom rider), aec3-rs (NOASSERTION).
- Rate limiting stopped API checks partway, so file-level notes for pipecat/livekit/Vocalis come from web pages and may be incomplete.
