# Runbook: onboarding morning (Sat 12 Dec)

Everything here is ordered so that a broken step costs minutes, not the day.

## Before 9:30
- [ ] Agreement signed, and Chandra replied to. Nothing else matters until this is done.
- [ ] AnyDesk installed. **Do not send your own AnyDesk ID**; take the device's ID and
      connect out to their Pi.
- [ ] The client's time tracker running, timer started when work starts. Their rule: 45% activity
      minimum while tracked, and nothing automated may touch the app.
- [ ] Slack open. Core hours 9:30-13:30 IST on both days.

## During onboarding (9:30-10:15)
- [ ] Get the Pi's AnyDesk ID and confirm you can see its desktop.
- [ ] On the Pi, check: `python3 --version` (need 3.10+), `git --version`, and whether a
      browser with a microphone is available. If the Pi has no mic, say so early and
      measure on the laptop instead: the brief allows a local or virtual setup.
- [ ] Ask one question, in writing, that you actually need: whether the Loom recordings
      and the repo should be shared before or after the pitch.

## First build hour (10:15-11:15)
- [ ] `make check` on the laptop. Green means the repo is healthy before you change it.
- [ ] `make redwater`, open the page, press *Start listening*, call it by name, cut in on
      it once. That single loop is the demo; get it working before anything else.
- [ ] If the microphone does not work, type in the box instead and keep moving: the
      typed path exercises the same session, and the voice path is a separate fix.

## Measurement (do this before you polish anything)
- [ ] 20 cut-ins in `before`, 20 in `after`, 10 reconnects, 5 heard sentences each.
- [ ] `curl -s localhost:8765/metrics/summary | python -m json.tool`
- [ ] Paste both blocks into `evidence.md`, replacing the three "not measured yet" rows.
- [ ] Commit that change. It is the single most valuable commit of the two days.

## Evening
- [ ] `teamctl overnight --adapter cli --agent claude --max-minutes 240` before you stop.
- [ ] Sleep. The morning review is the point.

## Sunday
- [ ] Read `MORNING-REVIEW.md`, merge what you accept, re-run `make check`.
- [ ] Record Loom 1 and Loom 2 from `docs/LOOM-SCRIPTS.md`.
- [ ] Rehearse the pitch from `docs/PITCH.md` once, out loud, timed.
- [ ] Confirm the repo is public and the link opens for them.
