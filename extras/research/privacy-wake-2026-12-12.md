# Red Water: privacy and wake behaviour (section 2). Written 2026-12-12 (IST), local only.
App read only: ~/NL/job-trials/red-water/wt-vad, branch vad-endpointing, HEAD 75da573. Paths below are under redwater/.

## 1. What the browser -> service path sends and keeps

Wake check is AFTER transcription. The mic is not wake-word-gated at any point.

- Browser: getUserMedia (web/app.js:208), 16 kHz mono, 512-sample frames (app.js:213-215). EVERY frame is base64'd and sent over the websocket whenever the socket is open (app.js:226-229). There is no local wake detector; "Start listening" (index.html:25) means continuous streaming.
- Server buffers every frame, speech or silence: `frames.append(pcm)` (server.py:208). Buffer is cleared only in finish_turn (server.py:155-156). In the idle/no-speech case with browser endpointing it grows until the next speech_end, i.e. unbounded in a silent room (memory only, not written to disk).
- Server transcribes every utterance first (server.py:160, or speculative at pauses, :221) and sends the text back to the page (:167). With REDWATER_STT=deepgram or sarvam the audio WAV leaves the machine to api.deepgram.com / api.sarvam.ai (stt.py:211-221, 233, 247). Default is local faster-whisper tiny.en (config.py:41, stt.py:96-123), no network at runtime.
- Wake check happens on the transcript: session.on_transcript -> WakeGate.check (session.py:92-93; wake.py:71-76, fuzzy match, 1 edit). Non-wake text returns an "ignored" event WITH the text (session.py:96), and the page prints it (app.js:79).
- Ambient speech is retained in memory: `brain.observe(speaker, text)` runs BEFORE the wake check (session.py:89-90), so every utterance, woken or not, lands in brain.turns (brain.py:32-35). Used by summarise() (session.py:240).
- If REDWATER_LLM=groq/sarvam and a key is set, the last 40 turns of that room transcript (ambient included) are sent to the provider on every woken turn (brain.py:118-139).
- Disk: logs/metrics.jsonl and optional SQLite hold metric rows only (metrics.py:68-73; metricsdb.py:11-14). No audio, no transcripts. One exception: "heard" rows store the first 60 chars of the on-screen reference sentence, not speech (server.py:260). Server never writes WAVs.
- Session lifetime: kept in `app.state.sessions` 30 s after a drop (config.py:32, server.py:276-278), reaped lazily only when another client connects (server.py:89-91), so a lone dropped session can linger in RAM until restart. Clients without client_id are finalised (server.py:279-280). Turns are never trimmed or expired in a live session.
- Minor: page log() writes transcripts via innerHTML (app.js:21), an XSS sink for spoken/typed text.

"Clear session" does not exist. The only button is "Clear counters" (index.html:72; app.js:311-316): it resets five on-screen numbers in the browser. It does not clear the on-screen log, brain.turns, pending state, the server session, the 30 s held session, or metrics.jsonl/SQLite. It must not be described as a privacy control. Closing the socket does not delete the session either (see above).

Conclusion: the browser path is NOT silent and NOT transcription-free. It transcribes everything it hears and remembers it for the session; only the speaking is gated.

## 2. Design recommendation: two modes

Mode A, wake-only (default). Nothing leaves the mic until a sound-level detector (section 3) fires. Browser/device keeps a small rolling buffer (about 2 s) in RAM, discards it unless the detector fires; only after a wake does it stream the command audio, then returns to sleep. No transcript of non-wake speech exists anywhere. Server API: no `observe` for un-woken audio; summaries unavailable.
Mode B, meeting capture (explicit opt-in per session). Streams and transcribes everything, builds the summary the product needs. Separate button, persistent on-screen red indicator, shows the STT/LLM destination (local vs cloud), has a real "End and delete" that drops brain.turns, the held session and the frame buffer, and a retention default of in-memory only.
Rules: mode chosen by the user, never inferred; switching A -> B needs a fresh click; Mode B state is visible whenever the mic is open; cloud STT/LLM off by default in B unless named in the disclosure.

Mic-on disclosure (shown before the first mic grant, and in the status bar):
- Wake-only: "The microphone is on, but Red Water only listens for its name. It does not record or transcribe anything else, and only starts capturing audio after it hears 'Red Water'."
- Meeting capture: "The microphone is on and everything said is transcribed and kept in memory for this meeting so Red Water can summarise it. [Transcripts and audio stay on this device. / Audio is sent to NAME to be transcribed.] Press End and delete to discard it."
Do not show the wake-only text for the current build: it is untrue today (section 1).

## 3. Sound-based wake backends for "Red Water" (retrieved 2026-12-12 from project pages)

| Backend | Licence | Custom phrase | Pi CPU (published) | Network/keys | Verdict |
|---|---|---|---|---|---|
| openWakeWord (github.com/dscripka/openWakeWord) | Code Apache-2.0; bundled pretrained models CC BY-NC-SA 4.0 (data of restrictive licence). Our own trained model is ours. | Colab notebook, "under an hour"; 100% synthetic TTS clips, "several thousand" positives; negatives from large corpora. Near-miss ("fed water") must be added as adversarial negatives. English only | README: "a single core of a Raspberry Pi 3 can run 15-20 openWakeWord models simultaneously in real-time" (no % given) | pip + one-time model download; none at runtime, no key | Prototype this |
| Porcupine (github.com/Picovoice/porcupine) | Repo Apache-2.0 (page does not say if it covers models/keys) | Picovoice Console web, "in seconds" (cloud step) | Picovoice FAQ: "about 1 MB of memory and less than 4% of a single core on a Raspberry Pi 3" | Needs AccessKey from console; I could NOT verify free-plan/commercial terms or runtime internet need (pricing page fetch returned empty). Treat as unverified | Fast and accurate but vendor-bound; check terms before relying |
| microWakeWord (github.com/kahrendt/microWakeWord) | Apache-2.0 (LICENSE file) | Piper-generated samples, training notebook "most likely not usable" without tuning | none published | no | Targets TFLite-Micro/ESP32; not the Pi path. Skip |
| Vosk keyword grammar (alphacephei.com/vosk) | Page and README state no licence; repo unchecked (believed Apache-2.0, unverified) | Grammar list needs no training, but I could not confirm grammar docs on the page | none published (says "works offline" on Pi) | offline | This is still full ASR: near-miss relies on the grammar plus [unk]; reproduces today's transcribe-then-match. Not a true sound-level gate |
| sherpa-onnx KWS (k2-fsa.github.io/sherpa/onnx/kws) | Repo Apache-2.0; per-model licence not stated on page | Plain-text keyword + boost/threshold, no retraining; tokens via text2token | none published ("Cortex A7 suitable" for one small model only) | offline | Strong second candidate: easy phrase change; English model is 3.3M gigaspeech zipformer. Needs measured near-miss test |

## 4. Feasibility test (LAPTOP-SIMULATED, not Pi)
Setup: `~/NL/job-trials/red-water/venv-wake` (uv venv, py3.12, openwakeword 0.6.0 + onnxruntime). Pretrained models downloaded into `wake-test/models` (data only, not executed). No custom "red water" model was trained (training is a Colab/GPU job, out of scope). Stand-in: the pretrained "hey jarvis" model with Piper (lessac-medium) synthesized phrases in `wake-test/audio`; script kept outside the data dir. Threshold 0.5. Single speaker, synthetic voice, n=6: indicative only.

| clip | peak score | result |
|---|---|---|
| "hey jarvis" | 0.998 | accept |
| "hey jarvis please add a task" | 0.979 | accept |
| "hey travis" (near miss) | 0.800 | ACCEPT (false accept) |
| "hay harvest" | 0.287 | reject |
| "hey service" | 0.001 | reject |
| 4 s unrelated sentence | 0.000 | reject |
Cost on this laptop (x86, 8 cores): 4.5-7.7 ms per 80 ms frame, single-thread onnxruntime, i.e. about 6-10% of real time here. NOT a Pi 5 figure; measure on the Pi.
Takeaway: a generic pretrained phrase model really does accept a close rhyme ("hey travis"). So "fed water" rejection is not a given; a custom model needs explicit near-miss negatives and a Pi-measured false-accept test. Also keep a transcript confirm step (the existing WakeGate) as a second gate after a sound trigger.

## Recommendation
Prototype openWakeWord with a custom synthetic-trained "red water" model (Piper clips, adversarial negatives: fed water, red letter, bed water, read water, red otter), threshold tuned on real recordings; keep the existing transcript WakeGate as a confirmer on the post-wake audio. Runner-up: sherpa-onnx KWS.
Risks: all-synthetic training can mismatch real mouths and rooms; false-accept rate must be measured on hours of real meeting audio, on the Pi; openWakeWord pretrained models are non-commercial (we train our own); Porcupine terms unverified; English-only.
