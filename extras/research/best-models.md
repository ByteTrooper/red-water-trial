# Best open models for a Raspberry Pi 5 voice assistant (CPU only)

Researched 2026-12-12 from model cards, repos and docs. "unverified" = not confirmed on the primary page, or only seen on a third-party blog. No Pi was available, so no number here is ours.

## Recommended stack

| Slot | Primary | Fallback |
|---|---|---|
| Wake word | openWakeWord custom "red water" (CC BY-NC-SA pre-trained models only; own-trained model is yours, check data licence) | microWakeWord (custom-trained) or Porcupine (Apache-2.0 SDK, needs Picovoice access key; unverified terms) |
| VAD | Silero VAD v5 (MIT, ~2 MB) | TEN VAD (Apache-2.0 + extra conditions, 306 KB) |
| End of utterance | Smart Turn v3.2 int8 (BSD-2, ~8 MB) layered on VAD | Plain VAD silence timeout |
| STT | Moonshine v2 Small Streaming (MIT, 123M) | Moonshine v2 Tiny Streaming (34M) or faster-whisper tiny.en / small.en |
| TTS | Piper (piper1-gpl is GPL-3.0; old rhasspy/piper MIT but archived) | Kitten TTS nano 0.8 (Apache-2.0, 15M) ; Kokoro-82M if you measure it real-time |
| LLM | Qwen3-1.7B Q4_K_M (Apache-2.0) or Gemma 3 1B | Llama 3.2 3B Q4_K_M (slow, ~4.6 tok/s) |
| AEC / NS | WebRTC AEC3 (or speexdsp) + RNNoise | DeepFilterNet3 only if CPU budget allows (unverified on Pi) |
| Speaker ID | sherpa-onnx speaker embedding (WeSpeaker/CAM++) | skip unless needed |

## 1. Wake word

| Model | Link | Licence | Facts (source) | Pi 5 numbers |
|---|---|---|---|---|
| openWakeWord | https://github.com/dscripka/openWakeWord | Code Apache-2.0; **pre-trained models CC BY-NC-SA 4.0 (non-commercial)** | README: one Pi 3 core runs 15-20 models in real time. Targets <5% false reject, <0.5 false accepts/hour (targets, not measurements). Fluent Speech Commands ~97.5% accuracy (README). Custom training: Colab notebook, synthetic TTS positives (several thousand), ~30,000 h negatives; frozen shared feature extractor + small classifier. English only. | None; Pi 3 figure only |
| microWakeWord | https://github.com/kahrendt/microWakeWord | unverified (README does not name it) | MixConv streaming model, TFLite Micro, 40 features/10 ms, inference every 30 ms. No numeric FA/h published in README. Training via Piper sample generator; README warns basic notebook output is likely not usable without tuning. Pre-trained: https://github.com/esphome/micro-wake-word-models | None |
| Porcupine | https://github.com/Picovoice/porcupine | Repo Apache-2.0; usage needs Picovoice console key, terms unverified | Supports Pi 0/3/4/5. Custom words trained on Picovoice Console (instant). Benchmark claim only vs PocketSphinx/Snowboy on Pi 3. | Supported; no numbers |

**Pick:** openWakeWord, training "red water" yourself (synthetic Piper samples + your own recordings, plus a custom verifier model for your voice to cut false triggers). The non-commercial licence applies to their shipped models, not to a model you train, but the shared feature extractor and training negatives carry the same caveat: unverified. If this ever ships commercially, get legal read or use Porcupine. Two-word phrase "red water" is short; expect to tune threshold.

## 2. VAD / end of utterance

| Model | Link | Licence | Facts | Pi 5 |
|---|---|---|---|---|
| Silero VAD | https://github.com/snakers4/silero-vad | MIT (a stray badge says CC BY-NC 4.0; check LICENSE file) | ~2 MB JIT; <1 ms per 30+ ms chunk on one CPU thread (README, hardware unstated) | No |
| TEN VAD | https://github.com/TEN-framework/ten-vad | Apache-2.0 with additional conditions (read LICENSE) | 306 KB Linux lib. RTF 0.0086 on Xeon Gold 6348 (Silero 0.0127 same machine). Claims better precision than Silero and faster speech-end detection; PR curves only as images. Linux arm64 wheel exists (glibc>=2.27). Android RTF 0.049-0.057. | No Pi numbers |
| Smart Turn v3.2 | https://github.com/pipecat-ai/smart-turn | BSD-2-Clause | Whisper-Tiny encoder + classifier, ~8M params, ~8 MB int8 CPU build; "as little as 10 ms on some CPUs", ~65 ms on a 1x cloud instance; 23 languages; fp32 GPU build ~+1% accuracy. No accuracy figure on the page. Repo has requirements_aarch64.txt. | No |

**Pick:** Silero for speech/silence, Smart Turn on top to decide whether the user is really done (avoids cutting people off mid-sentence). It runs on the audio at end of VAD silence, so its ~tens of ms cost is paid once per utterance. Fallback: TEN VAD if Silero lags at turn ends.

## 3. Streaming STT

Your baselines: faster-whisper tiny.en 6.7% WER LS test-clean at 0.067x RT (laptop); sherpa 20M zipformer 27% WER.

| Model | Link | Licence | Accuracy | Speed | Pi 5 |
|---|---|---|---|---|---|
| Moonshine v2 Tiny Streaming | https://github.com/moonshine-ai/moonshine (paper https://arxiv.org/html/2602.12241v1) | MIT | LS clean 4.49 / other 12.09; 8-dataset avg 12.01 (paper Table 3) | 50 ms end-of-speech latency, 8.0% compute load, Apple M3 (paper Table 2) | Vendor docs claim ~210 ms (not verified on primary page) |
| Moonshine v2 Small Streaming | https://huggingface.co/UsefulSensors/moonshine-streaming-small | MIT | LS clean **2.49** / other 6.78; avg 7.84 (model card) | 148 ms, 18% load, M3 (paper); RTFx 566 on leaderboard GPU (card) | Vendor docs claim ~527 ms (unverified, measured pre-optimisation per docs) |
| Moonshine v2 Medium Streaming | same repo | MIT | LS clean 2.08 / other 5.00; avg 6.65 | 258 ms, 29% load, M3 | Vendor claim ~802 ms (unverified) |
| Moonshine v1 tiny / base | https://huggingface.co/UsefulSensors/moonshine | MIT (English). Legacy non-English: **non-commercial Community Licence** | 27M / 61M params, English only; no WER on card | n/a | Not on card |
| Whisper tiny/small via faster-whisper | https://github.com/SYSTRAN/faster-whisper | MIT | tiny.en 6.7% (your measurement) | Moonshine docs report Whisper Tiny 5,863 ms and Small 10,397 ms end-of-phrase latency on Pi 5 (vendor-reported, unverified; their comparison harness) | See left |
| sherpa-onnx streaming zipformer | https://github.com/k2-fsa/sherpa-onnx | Apache-2.0 (framework; check each model) | Your 20M model 27% WER. Larger zipformer / NeMo streaming models exist: WER unverified here | Repo has no RTF table on README | Pi supported, no numbers |
| Parakeet TDT 0.6B v3 | https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3 | CC BY 4.0 (commercial OK) | LS clean 1.93 (card) | GPU-oriented; quantized GGUF runtime exists, CPU speed unverified | Too big for Pi realtime (my judgement) |
| Vosk small | https://github.com/alphacep/vosk-api | Apache-2.0 | ~50 MB models; no WER on README | Runs on Pi | Unverified |

**Pick:** Moonshine v2 Small Streaming. On LibriSpeech clean it is 2.49% vs your 6.7% and 27%, and it is streaming, so most work happens while the user talks. The caveat: Pi 5 latencies come from Moonshine's own docs (mintlify mirror gave 410 when re-fetched, readthedocs benchmark page has no table), and the docs admit the Pi column predates a build fix. Benchmark it yourself in an afternoon: `pip install moonshine-voice`. If Small is too slow, drop to Tiny Streaming (4.49% clean is still better than faster-whisper tiny.en's 6.7% claim only on clean speech; on "other" it is 12.09). Keep faster-whisper tiny.en as a non-streaming fallback.

Hailo: Hailo-8/8L/10H whisper ports exist (unverified; not researched in detail). A Hailo-10H would be the thing to revisit for STT and LLM.

## 4. TTS

| Model | Link | Licence | Size | Speed | Pi 5 |
|---|---|---|---|---|---|
| Piper | https://github.com/OHF-Voice/piper1-gpl (old: rhasspy/piper, archived 6 Oct 2025) | **GPL-3.0** (new); MIT (old archived repo); voice licences vary per voice (check each) | tens of MB per voice (unverified) | A blog cites RTF ~0.19 (unverified, non-primary) | Blog only |
| Kokoro-82M | https://huggingface.co/hexgrad/Kokoro-82M | Apache-2.0 weights | 82M params; file size not on card | Card gives no speed. A third-party repo reports mean RTF ~0.64-0.66 on a non-Pi machine (unverified). | None found; PromptQuorum says no sourced Pi benchmark exists |
| Kitten TTS nano 0.8 | https://huggingface.co/KittenML/kitten-tts-nano-0.8 | Apache-2.0 | ~15M params, ~50 MB | none on card | None found |

**Pick:** Piper for the Pi (small VITS voices, proven on Pi in the community; mind GPL-3.0 if you redistribute). Quality jump: Kokoro, but test RTF on the Pi first; stream sentence by sentence so first audio arrives early. Kitten nano as the tiny fallback.

## 5. Small LLMs (llama.cpp, Pi 5)

| Model | Link | Licence | Pi 5 tokens/s (generation) | Source |
|---|---|---|---|---|
| Llama 3.2 3B | https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct | Llama community licence (use restrictions) | 4.61 (8 GB, CPU), 4.88 (16 GB) | geerlingguy/ai-benchmarks (quant unstated; backend unstated for CPU rows) |
| Gemma 3 1B Q4_K_M | https://huggingface.co/google/gemma-3-1b-it | Gemma terms (not OSI) | 11.5 (one arXiv-sourced table, Ollama/Llamafile); 11.2 elsewhere; 18-22 on one blog (unverified) | secondary summaries, unverified |
| Qwen3 1.7B | https://huggingface.co/Qwen/Qwen3-1.7B-GGUF | Apache-2.0 | ~8.1 (thinking off, runtime unclear, blog) | unverified. Q8_0 is 1.83 GB per the card |
| Qwen3 0.6B Q4_K_M | https://developer.arm.com/ai/models/hugging-face/Arm/qwen3-0-6b-base-q4-k-m-llamacpp-raspberrypi5/qwen3-0.6b-base-q4_k_m-gguf | Apache-2.0 | not extracted | Arm page exists, numbers unverified |
| SmolLM3 3B, Phi | not researched | | unverified | |

All generation-speed only; prompt-processing speed (prefill) on a Pi matters for latency and was not found. For voice, the number to watch is time to first sentence, so keep prompts short and use `/no_think` for Qwen3.

**Pick:** Qwen3-1.7B Q4_K_M (Apache-2.0, best quality per tok/s in this range), with Gemma 3 1B when speed matters most. Avoid 3B for conversational latency (~4.6 tok/s).

## 6. Echo cancellation / noise suppression

| Model | Link | Licence | Notes |
|---|---|---|---|
| RNNoise | https://github.com/xiph/rnnoise | BSD-3-Clause | Tiny GRU, classic cheap NS; README gives no CPU numbers (unverified on Pi). Mono NS only, no echo cancel |
| DeepFilterNet3 | https://github.com/Rikorose/DeepFilterNet | MIT or Apache-2.0 | Better quality than RNNoise; LADSPA plugin for PipeWire; README gives no size/RTF (Pi cost unverified) |
| WebRTC AEC3 / speexdsp | libwebrtc audio processing / https://github.com/xiph/speexdsp | BSD (both; from memory, unverified on pages here) | Real echo canceller using the speaker output as reference. This is the slot that matters if the Pi plays TTS through speakers while listening |

**Pick:** WebRTC audio processing (AEC3 + NS) via PipeWire/PulseAudio `module-echo-cancel`, RNNoise optional. Neural AEC: not researched, no clear Pi-ready model found.

## 7. Speaker ID

sherpa-onnx supports speaker verification/diarization (Apache-2.0, https://github.com/k2-fsa/sherpa-onnx). WeSpeaker ResNet34 / CAM++ / ECAPA pretrained models (https://github.com/wenet-e2e/wespeaker/blob/master/docs/pretrained.md): VoxCeleb-trained, CC BY 4.0 per page; param counts and EER not on that page (unverified). Only add if "red water" must respond to one person; otherwise skip.

## Three changes most likely to help

1. **Swap STT to Moonshine v2 Small Streaming** (2.49% vs 6.7% LS clean per cards) and measure real Pi 5 latency; drop the 20M zipformer (27%).
2. **Add Smart Turn v3.2 after Silero VAD** to fix cut-offs and cut dead air before the reply; ~8 MB, BSD-2.
3. **Train a custom openWakeWord "red water" model with a speaker verifier, and add AEC (WebRTC AEC3) with the TTS output as reference** so the assistant does not trigger on, or transcribe, its own speech.

## Caveats

- Nothing was run on a Pi. Pi 5 STT numbers are vendor-docs only and likely stale; LLM numbers mix runtimes.
- openWakeWord pre-trained models are non-commercial; Piper (new) is GPL-3.0; Moonshine legacy non-English models are non-commercial (v2 English streaming is MIT).
- Not researched: Hailo model zoo, SmolLM3/Phi numbers, whisper.cpp on Pi, neural AEC.
