# Red Water pilot plan

The first live test should answer a small question. Can a reviewer, on a fresh browser, see a meeting decision, ask about it, interrupt the reply, approve a mock task and undo it without help?

| Order | Work | Pass condition |
| --- | --- | --- |
| 1 · Baseline | Replay the supplied WAVs through the current recogniser. Check room talk, wake confusions, owners and dates, plus a second user during a slow turn. | Record failures and separate synthetic audio, typed input, and real hardware. Never use a server timer as an acoustic measurement. |
| 2 · Voice loop | Give one component ownership of turn end, discard stale partials, bound idle audio, share warm models and move blocking inference off the socket loop. | A pause and restart keeps the last words. One utterance produces one final result. A stalled recogniser or voice cannot freeze another reviewer. |
| 3 · Accuracy | Trace decisions and owners to meeting speech. Keep commands and approval words out of notes. Test name variants, near misses, approval and undo. | The Friday decision and the assigned owner survive a recap. Questions never become decisions. No real actions run. Retain a list of any misses. |
| 4 · UI | Keep the dark enclosure and signal view first. Bring text, samples, next action, feedback and timing together. Show where audio goes before the mic starts. | Real browser checks at 1440, 1024, 768 and 390 px, keyboard focus, reduced motion, denied mic, dropped connection, clear, file cancellation and sample playback. |
| 5 · Device | Run the current Python code and a real WAV on ARM64 under emulation. Prepare a repeatable Pi OS check for audio devices, dependencies, service startup and a real-room trial. | ARM64 import, speech and protocol results are labelled as compatibility only. Pi timing, echo, GPIO and thermal results require a board. |
| 6 · Private review | Serve the page and socket from one origin. Gate all paths with an email allowlist and verified identity. Keep public model switching, debug routes and cross-user resume out of the pilot. | Test missing, wrong and expired identities, foreign origins, clear and reconnect with two reviewers. No deployment or invitations until separately authorised. |
| 7 · Handoff | Publish reproducible commands, measured results, data handling, rollback and the reviewer script in these docs. | Another developer can repeat the checks without private credentials. State hardware, network and sign-in limits explicitly. |

## Next gates

Run targeted regression tests after each change and repeat the browser and ARM64 checks against the final version. Use the same WAVs and engine settings on each side of a comparison. Collect real end-of-speech to playback and talk-over to silence separately. A quality regression blocks a speed change.

Before a hosted session, choose a domain and an operator, agree on invited email addresses and what test material may be sent to the host. Rehearse with two separate browsers on the intended network. Use synthetic meeting content only. Stop the trial if a private route is accessible without sign-in, a session crosses identities, or a mock action runs before approval.

## Current cycle status

- **Baseline and loop:** implemented and regression-tested. Offline WER and wake replay numbers are recorded separately in [PILOT-RESULTS.md](PILOT-RESULTS.md).
- **Accuracy:** command/context separation, conservative wake variants, question/negation exclusions, and approval/undo tests are in place. Acoustic and meeting test sets still need expansion.
- **UI:** responsive showcase flow and browser smoke checks are complete at the four target widths. Real devices, assistive technology, and full browser diversity remain unverified.
- **Pi compatibility:** ARM64 container smoke test and QEMU guest checks are complete. Neither is evidence of Pi 5 timing or physical audio behavior.
- **Private review:** same-origin app and identity-assertion gate are implemented and integration-tested. Provider setup, hosted sign-in, public exposure, and invited reviewers are not done.
- **Handoff:** reproduction notes and the hosted trial outline are in [PILOT-RESULTS.md](PILOT-RESULTS.md); the physical-board and hosted-session gates remain open.


## Local follow-up

The [latest replay and browser results](PILOT-RESULTS.md#playback-and-interruption-checks) cover playback reference capture, first-reply echo, reflected sound and clock mismatch. The spoken summary and live meeting notes share the same classification rules and meeting history. Reviewer tests cover expiry, invalid payloads and recap isolation. Both optional speech adapters passed independently. The Pi 3B guest passed the core session again and the ARM64 container passed a real wake WAV.

The separate clock mismatch test still produced one false stop. Repeat with independent speakers and recorded room responses. Physical Pi 5 device tests, mobile browsers and screen reader checks remain open.
