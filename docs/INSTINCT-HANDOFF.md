# Red Water | Instinct handoff

## Goal

Give invited MUST reviewers a private browser demo where they can speak or type, ask about a meeting, interrupt a reply, correct a proposed task, approve it and undo it. Keep the first hardware trial separate from the hosted browser trial. No hosted release or invitation is recorded here.

Work down the checklist in order. Mark items complete only with a result, revision and evidence link. Record blockers and the next owner. Prepare the release locally first. Confirm the intended domain, operator, budget and reviewer list with the project owner before publishing or contacting anyone.

**Repository update** — The pilot branch now includes the frontend, five audio samples, playback guard, echo replay and pilot results. Use the repository root and `--site showcase`. The earlier missing-file findings in the handoff report describe the previous checkout.

## 1. Reproduce the candidate from a clean checkout

- [x] Confirm the pilot branch contains `redwater/pilot.py`, `redwater/access.py`, `scripts/check_showcase.py`, the latest echo and recap changes, and the matching frontend. Compare against the local pilot work before assuming all changes reached GitHub. Read `docs/PILOT-PLAN.md` and `docs/PILOT-RESULTS.md` where available.
- [x] Package the showcase alongside the server. Use the bundled `showcase/` directory. Include `index-codex.html`, CSS, JS, the audio worklet, embedded meshes, images and all five WAVs. Make the site path explicit in CI and at startup. Verify that a fresh machine needs no private laptop paths. Preserve the original comparison page.
- [ ] Pin dependencies, Python version, model revisions and checksums. Review redistribution terms for voices, models, recordings and artwork. Cache the local English recognizer and install the eSpeak NG library and English data. Keep model caches, secrets, personal recordings and runtime logs out of the release.
- [ ] Run the following from the backend root in an isolated environment. Set the site path to match the packaged layout. The offline launch requires a cached recognizer or an explicit local model directory via `--model`.

```sh
python3 -m pip install -e ".[dev,server,stt,review]"
python3 -m ruff check redwater tests scripts team evals
python3 -m pytest -rs
python3 -m evals.run --offline
python3 -m scripts.check_echo
python3 -m scripts.check_responsiveness
HF_HUB_OFFLINE=1 python3 -m redwater.pilot --site showcase --port 8795
```

- [ ] Open http://127.0.0.1:8795/ locally. Exercise the actual voice service and guided simulation separately. Record the output of each check, including skipped tests and model availability.

The combined local candidate passed 184 tests with three optional modules skipped. Chrome passed the checks at all four widths, including guided and live entry, copy notes, five WAVs, simulated microphone, reconnect and clear. See [desktop](../showcase/proof/pilot/voice-1440.png) and [mobile](../showcase/proof/pilot/voice-390.png). Repeat on the target host.

## 2. Prepare private deployment

- [ ] Select a host using measured concurrent speech workloads, memory, cold startup and reviewer proximity. Document monthly cost, resource limits, operator, region and shutdown date. Start with one process because sessions and connection limits live in memory. Test queueing before increasing concurrency.
- [ ] Build a reproducible service package with a non-root account, read-only application assets, a writable metrics directory, restart policy and startup model preload. Stamp `REDWATER_REVISION` with the release identifier. Confirm a cold restart can recognize a sample and return playable audio.
- [ ] Serve the UI, static assets, samples and `/ws` through one HTTPS hostname. Route the complete hostname through an identity gate and private tunnel to the loopback listener. Keep the origin inaccessible directly. Verify the forwarded Host, browser Origin, WebSocket upgrade, TLS, idle timeout and reconnect behavior. Do not expose a second public static host.
- [ ] Configure Cloudflare Access or adapt the verifier for the chosen provider. For the existing implementation, configure email sign-in and exact invite lists at the edge and application. Supply `REDWATER_ACCESS_TEAM` (team slug), `REDWATER_ACCESS_AUD` (application audience), `REDWATER_INVITED_EMAILS` (comma-separated emails) and `REDWATER_REVIEW_ORIGIN` (exact HTTPS origin without trailing slash) through service configuration. Never put credentials or reviewer details in the client or handoff.
- [ ] Launch the candidate with `HF_HUB_OFFLINE=1 python3 -m redwater.pilot --review --site showcase --port 8795`. Keep local recognition, rules and a local voice for review. Confirm startup fails on incomplete identity configuration. Verify no hosted engine switch, debug route, raw metrics, source file or unlisted asset is exposed.
- [ ] Verify access on every route and socket with missing, expired, invalid, wrong-audience and uninvited identities. Test foreign origins, logout, invite revocation, active socket expiry, payload and rate limits, concurrent tabs and two reviewers using the same client ID. Confirm one reviewer cannot retrieve the other’s recap or tasks.
- [ ] Check the privacy notice before microphone permission. Explain that pre-wake speech travels to the review host. Use fictional meetings. Verify clear, reconnect expiry and sign-out. Inspect application, tunnel and identity logs for sensitive content. Define retention, deletion and who can read operational metrics.
- [ ] Add private readiness checks, error alerts, inference queue and resource monitoring. Track disconnects, timeouts and latency percentiles without storing meeting content. Rehearse rollback by disabling the route, stopping the service, restoring the previous package and configuration, then repeating the sign-in and speech smoke tests.

Provider references include [Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/), [email sign-in](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/one-time-pin/), [identity verification](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/) and [WebSockets](https://developers.cloudflare.com/network/websockets/).

## 3. Finish the product and engineering checks

- [ ] **Voice and latency** — Measure cold and warm speech-end to audible playback, interruption onset to silence and stage timings separately. Report sample count, median, p90, p95, misses, network and hardware. Compare identical inputs before and after each change. Test short commands, mid-sentence pauses, cancellations, stale replies, slow inference and simultaneous reviewers. Treat 100–200 ms as the talk-over target until measured on hardware.
- [ ] **Echo** — Reproduce the remaining false stop with +100 ppm drift. Sweep both drift directions, changing delays, reflections, volumes and clipped playback. Compare browser echo control with and without the reference filter. Check speech preservation during quiet and loud interruptions. Validate on fresh recordings and in multiple rooms before claiming a fix.
- [ ] **Wake and recognition** — Expand independent speakers, accents, distances, room noise, television and near misses such as “fed water” and “red waiter.” Evaluate a local sound-based wake gate against the text baseline. Record misses, false accepts per hour, WER, CPU, memory and real-time factor. Keep tuning and evaluation sets separate.
- [ ] **Meeting accuracy** — Compare voice and screen recaps against labelled evidence. Include owner spelling, dates, negation, corrections, unresolved questions, incomplete speech and commands mixed with meeting content. Verify no invented commitments, no side effects before approval and correct undo after multiple tasks. Keep actions mocked.
- [ ] **Optional language engines** — Test local model availability, timeouts, cancellations and rules fallback in local mode. Benchmark time to first audio and factual accuracy. Keep hosted processing opt-in and outside private review unless separately approved.
- [ ] **UI and accessibility** — Keep the dark theme, enclosure and signal views first, software before hardware, visible focus and reduced motion. Repeat at 1440, 1024, 768 and 390 px, 200% zoom, keyboard-only and screen reader. Check real phones and desktop browsers for permission denial, audio autoplay, disconnected mic, recording cancellation, retry, clear and sign-out. Verify no horizontal overflow, page errors or unintended external requests.
- [ ] **Browser automation** — Run `python3 scripts/check_showcase.py --fake-mic --out /tmp/red-water-screens` with the local preview and isolated Chrome debugging on port 9237. Use the absolute path of `1-wake-question.wav%noloop` for fake audio. Assert a single call and nonzero playback reference. Retain screenshots and sanitized results.
- [ ] **Regression coverage** — Run tests with the default Python detector and a freshly built Rust extension. Run Sherpa and Piper fixtures separately with local models. Exercise the team board, parallel leases, abandoned tasks, handoff, overnight recovery and self-check reports. Document the supported environments and add repeatable checks to CI.
- [ ] **Pi compatibility** — Repeat `python3 scripts/check_arm64.py --all` in the prepared ARM64 environment. Use `python3 scripts/boot_pi_guest.py --list-packages` and then `--packages` with the verified guest package directory. Label the Pi 3B guest and ARM64 results as compatibility checks.
- [ ] **Physical Pi 5** — Verify the board, power, cooling, pin assignments, I²S microphone and amplifier, GPIO button and LED. Keep the illustrated wiring labelled provisional. Run `python3 -m scripts.pi_check --board 5 --require-audio --require-speech`. Verify actual capture and playback, boot recovery, offline operation, sustained load, temperature, throttling and room acoustics. Record exact OS, dependencies and model versions.

## 4. Run the MUST rehearsal and release decision

1. Use two fresh browser profiles with different test identities. Confirm an uninvited identity cannot enter. Start with typed input, then samples, then microphone permission.
2. Say “We decided to ship Friday. Ben owns the draft by Thursday.” Expect silence. Ask “Red Water, what did we decide?” Check Friday, Ben and Thursday in the recap.
3. Interrupt a spoken reply. Verify playback stops, the next instruction is understood and the device does not respond to its own voice.
4. Ask “Red Water, follow up for Ana to send the deck.” Check the owner, edit it, reject once, then propose again, approve and undo. Verify the other reviewer sees none of this.
5. Drop and restore the connection. Test a retry after the default 30-second recovery window, clear the session and sign out. Confirm the previous meeting cannot be retrieved.
6. Record completion, confusing steps, timeouts and errors using fictional content. Collect browser and device details with the reviewer’s consent. Prepare a short reviewer guide and feedback channel. Send invitations only after the project owner approves the live trial.

**Stop the trial** if someone can bypass sign-in, read another meeting, send meeting data to an unexpected service or execute an action without approval. Disable access and verify the correction before reopening.

## 5. Return evidence

- [ ] Provide a change summary, reproducible setup, revision, screenshots, test results, skipped checks, known failures, release decision and rollback instructions. Separate laptop, emulated ARM, physical Pi and hosted observations.
- [ ] Update the showcase and documentation from measured results. Retain the local baseline below for comparison. Record every unresolved task with an owner and next action.

### Local baseline to reproduce

The previous local runs passed 180 tests with each detector configuration. Those runs overlap. Two optional speech tests passed in separate environments. Six offline evaluations passed. Chrome passed all four widths with a fake microphone. The echo tuning sets produced 0/33 false stops. A separate clock mismatch replay produced 1/12 false stops and detected 12/12 interruption clips. These are simulations. Real Pi 5 timing, room performance, mobile accessibility and hosted sign-in remain unverified.
