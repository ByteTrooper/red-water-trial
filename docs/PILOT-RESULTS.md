# Pilot build and verification

## What changed

- The live loop now shares one recogniser across sockets, moves decode and voice work off the async socket loop, bounds incoming messages/audio, and keeps utterance ownership explicit. The regression tests cover pause/restart, stale speculative results, buffer limits, and clip handling.
- Meeting context is kept separate from the instruction addressed to the device. Questions and unsupported agreement phrases are excluded from decisions. The only action remains a mock task, and it requires approval and supports undo.
- A reviewer mode serves the UI and voice socket on one origin and is designed to verify an identity at the edge, allowlist reviewers, isolate sessions, limit connections and restrict available engines. It must be configured behind the named identity proxy; this local environment has not verified a hosted sign-in flow.
- The showcase has a refreshed dark, responsive voice UI with sample speech, editable task proposals, status and timing feedback, and reviewer controls. The original showcase entry point remains available for comparison.
- Added repeatable checks for local responsiveness, ARM64 container compatibility, speech evaluation, and a QEMU guest boot.

## Results from this workspace

| Check | Result | Scope and caveat |
| --- | --- | --- |
| LibriSpeech test-clean, faster-whisper tiny.en | 6.461% WER; 3,397 / 52,576 words; 2,620 clips; median RTF 0.1048 | Laptop software evaluation. A separate prior run reported 6.7% / 0.067x; differing runs are retained as separate observations, not combined. Neither is a Pi result. |
| Keyword gate replay | 38/40 clean spoken wake examples; 0 false wakes on 24 hard decoys and 200 sampled clean-speech clips | Small, selected laptop corpus. Not a deployment false-accept rate. Wake phrases included conversational greetings; room and playback conditions are not exhaustive. |
| Noisy replay | 35/40 kitchen and 33/40 traffic wake examples; no false wakes in the tested set | Simulated/noisy audio only. |
| ARM64 container | Five scripted samples completed; one proper name was recognized as a common alternate spelling | Re-run passed in an aarch64 container (Python 3.11.18); compatibility only, no real Pi timings or audio hardware. |
| QEMU Raspberry Pi guest | Ubuntu ARM64 guest booted; Python 3.12.3; core protocol scenarios passed | Emulated Raspberry Pi 3 Model B, not Pi 5. No microphone, speaker, GPIO, thermal, I2S, or real-time performance validation. |
| Async responsiveness probe | 200 ms simulated STT delay: 0.38 ms median / 1.21 ms p95; TTS delay: 0.81 ms / 1.35 ms | 20 runs each in a synthetic localhost probe. Prior run reported 0.60 / 0.93 ms; variation is retained. These are not acoustic or end-to-end latency. |
| Browser smoke checks | 1440, 1024, 768, and 390 px; sample and fake microphone path, typed input, approval/undo, clear, reconnect, denied microphone, keyboard and reduced-motion checks; no console errors observed | Headless desktop browser. Fake microphone is not a physical-device check. Screenshots are temporary artifacts, not committed. |
| Automated tests | 180 passed with each detector, including 12 parity checks. Both optional speech tests passed separately. | The two main runs covered the same tests. Sherpa recognition and Piper WAV output each ran in a dedicated environment. Ruff and all six offline evaluations passed. |

All speech and latency figures above come from the specific laptop/emulator conditions stated. The product has not been timed or acoustically tested on a Raspberry Pi 5.

## Playback and interruption checks

The browser sends paired microphone and playback frames during Web Audio replies. The server searches 128 ms of playback history and fits up to three paths, including adjacent samples for fractional delay. Cleaned samples feed both interruption detection and the audio buffer used for transcription. Browser speech synthesis does not expose playback samples, so it uses the browser’s own echo control.

Run `python3 -m scripts.check_echo` from the backend directory. The replay mixes the showcase WAVs with a delayed copy, a reflection and seeded noise. Each trial starts with a fresh detector. The reference path uses the residual filter with a less conservative onset threshold. The unfiltered path keeps the original threshold.

| Laptop replay | False stops without reference | False stops with reference | Stops during the interruption clip with reference |
| --- | --- | --- | --- |
| Initial tuning set | 18/18 | 0/18 | 18/18 |
| Stronger reflections used in tuning | 15/15 | 0/15 | 15/15 |
| +100 ppm clock mismatch, now used in tuning | 12/12 | 0/12 | 12/12 |

An interruption hit means the first detector event fell within the inserted clip. The clip contains pauses. These counts cannot establish acoustic stop latency. All three sets contributed to tuning, including the clock mismatch replay where the previous filter had 1/12 false stops. The older 4/9 cold-room figure used a different simulation. A [separate stress test](ACOUSTIC-REPLAY.md) with 96 public recordings still has 3/48 false stops under changing delay and clipping.

Chrome verified nonzero playback samples arriving alongside the microphone frames, one recognized wake phrase with a non-looping recording, and zero page errors or off-origin requests. Use the Chrome fake-audio flag with an absolute path ending in `1-wake-question.wav%noloop` and run `python3 scripts/check_showcase.py --fake-mic --out /tmp/red-water-screens` against the isolated browser on debugging port 9237 and preview on 8795. The browser check uses a simulated microphone. Acoustic coupling still requires physical hardware.

## Repeat the checks

Run from the repository root in the project environment:

```sh
python3 -m pytest -rs
python3 -m evals.run --offline
python3 -m scripts.check_echo
REDWATER_SHERPA_DIR=/path/to/zipformer python3 -m pytest -rs tests/test_stt_sherpa.py
REDWATER_PIPER_MODEL=/path/to/en_US-lessac-low.onnx python3 -m pytest -rs tests/test_tts_piper.py
PYTHONPATH=. python3 scripts/check_responsiveness.py
python3 scripts/check_arm64.py --all
PYTHONPATH=. python3 scripts/check_speech.py --data /path/to/eval-data --out /tmp/red-water-eval.json
PYTHONPATH=. python3 scripts/pi_check.py
python3 scripts/boot_pi_guest.py --packages /path/to/ubuntu-arm64-debs
```

The separate speech tests used [the 20M English streaming recognizer](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-en-20M-2023-02-17.tar.bz2) and [the low-quality Lessac voice and matching JSON](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/low). The model files were kept outside the repository.

Speech and guest scripts can be slower and require their documented local fixtures or cached assets. Keep output with each run and record the host, architecture, model, audio set, and commit/revision. The HTTP and WebSocket integration tests require loopback socket access. For the full word error run, add `--wer` and use a distinct output path. Use `python3 scripts/boot_pi_guest.py --list-packages` to see the guest package list. Run full browser checks against the candidate revision and retain screenshots at all four widths.

## Rehearse the pilot

Use the backend repository root with the bundled showcase directory inside it. Install the project in a virtual environment with `python3 -m pip install -e ".[dev,server,stt,review]"`. The preview uses the system eSpeak NG library and English data. Cache the speech model first or pass `--model` with a local model directory.

```sh
HF_HUB_OFFLINE=1 python3 -m redwater.pilot --site showcase
```

Open http://127.0.0.1:8795/ and try these steps with fictional data.

1. Choose **Share a decision**. Expect silence. Ask “Red Water, what did we decide?” and check for Friday, Ben and Thursday.
2. Stop the reply. Ask “Red Water, follow up for Ana to send the deck.” Correct the owner if needed. Approve, then undo. With two approved tasks, undo should remove just the selected task.
3. Disconnect briefly and retry in the same tab. Check that notes and pending approvals return. After the default 30-second reconnect window, retry should open a fresh meeting and remove stale notes. **Clear session** should also start fresh.
4. Repeat with a second reviewer using a separate browser profile. Check that the second person cannot retrieve the first meeting. Sign out and verify that reopening the page requires access.

For a private rehearsal configure `REDWATER_ACCESS_TEAM` with the team slug, `REDWATER_ACCESS_AUD` with the application audience, `REDWATER_INVITED_EMAILS` with comma-separated addresses and `REDWATER_REVIEW_ORIGIN` with the exact HTTPS origin without a trailing slash. Append `--review` to the launch command. Route the entire hostname including `/ws` through Access to the loopback process. Keep one process because reconnect state is in memory. To end the trial, disable the tunnel route, stop the process and remove trial access. Review any retained timing logs separately.

## Repeat the optional Rust check

The installed extension in the older environment failed three randomized checks. It lacked the playback onset threshold. The corrected source passed with a fresh x86-64 build loaded from an isolated directory. Rebuild before using Rust on a new host. With Maturin installed in an active development environment, run the following from the backend root.

```sh
maturin develop --locked -m rust/Cargo.toml
REDWATER_CORE=rust python3 -m pytest -rs
```

## Remaining gates

1. **Physical Pi 5:** Install the target OS, record CPU/RAM/temperature and exact package/model versions, then measure warm and cold response-time distributions, talk-over-to-silence, wake false accepts, and recognition quality with the actual microphone, amp and speaker. Repeat with power and thermal state recorded.
2. **Acoustics:** Measure first-reply echo in multiple rooms and speaker volumes. Include far-end/near-end playback, clock drift, silence, television/music, and microphone placement. Current replay does not establish room performance.
3. **Accuracy:** Expand the wake set with near-miss minimal pairs and independent speakers. Evaluate meeting decisions/owners against hand-labelled references and report misses and false proposals separately. Do not tune only to the existing replay set.
4. **Concurrency and privacy:** Run the websocket integration suite with two actual reviewer identities, expired identity, session takeover, clear, rate-limit and payload-limit cases. Confirm that raw transcripts and audio are not persisted and that only invited email identities can reach the application.
5. **Accessible browser review:** Repeat on real browsers and mobile devices, with screen reader, keyboard-only, reduced-motion, mic permission denied, reconnect, and narrow-screen checks. Include high contrast and zoom.
6. **Hosted trial:** Choose an operator, domain and identity provider; configure edge sign-in and a private origin; verify TLS/WebSocket proxying and access logs; then test using synthetic meeting content before inviting reviewers. No site has been published and no reviewers have been invited.

## Deployment outline (not performed)

Keep the single-origin ASGI app on a private host and publish it only behind an identity-aware reverse proxy/tunnel. Use a unique allowlist, short-lived sessions, secure transport, restrictive origin/CSP policy, and a private upstream that is not directly reachable from the internet. Keep API keys off the browser and do not enable hosted speech/LLM engines for a private meeting pilot without explicit data handling approval. Cloudflare Tunnel supports outbound-only connections from a private service, and Cloudflare Access supports email one-time PIN identity; validate the current provider configuration and WebSocket behavior before use: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/ and https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/one-time-pin/ and https://developers.cloudflare.com/network/websockets/.

The current reviewer code expects the deployment to supply a verified identity assertion and issuer/audience configuration. It is not itself a complete account system, invite workflow, or deployment. Review provider JWT validation requirements before configuring the edge: https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/.

## Risks

- Text-based wake matching still depends on recognition output; a quiet false wake can expose a spoken room utterance to the local recogniser. A sound-based keyword spotter remains a separate roadmap item.
- Speculative recognition and threshold-based interruption need real-device acoustic tests. The current timing probes do not establish 100–200 ms stop behavior on Pi 5.
- Meeting summarisation is deterministic heuristics, not a general understanding guarantee. A reviewer must correct the proposed owner/title and approve before the mock action runs.
- QEMU compatibility is not a Raspberry Pi 5 validation. The guest used a Pi 3 machine model and did not have audio or GPIO devices.
- Hosted deployment, identity-provider configuration, real two-person review, and physical hardware tests remain unverified.
