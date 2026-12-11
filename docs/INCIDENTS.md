# Incidents

## 2026-12-11 - the device that never listened again

**Symptom.** After the first answer, the session stayed in `SPEAKING` forever. The next
press of the button was read as "stop" instead of "wake".

**Why unit tests missed it.** Each test set up the state it needed. Nothing exercised the
*end* of a reply, so no test ever asked what happens after the device finishes talking.

**How it was found.** `scripts/smoke_ws.py` drives the real protocol in order: wake, answer,
button, permission, drop. It failed on the second step, which is the first step that needs
the previous reply to have finished.

**Fix.** `Session.on_speech_done()` returns the device to `LISTENING`, and
`on_idle_timeout()` puts it back to sleep so it is quiet unless called.

**What would have caught it earlier.** One end-to-end test that runs two turns in a row.
That is now the shape of the smoke test, and the rule for new features: if it has a state,
something must drive it twice.
