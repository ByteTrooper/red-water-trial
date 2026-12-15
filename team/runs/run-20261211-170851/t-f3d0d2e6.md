<!-- record
{
  "run": "run-20261211-170851",
  "task": "t-f3d0d2e6",
  "title": "Write the incident note for the stuck-speaking bug",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "review",
  "duration_s": 0.0,
  "commit": "d92058b",
  "files_changed": [
    "docs/INCIDENTS.md"
  ],
  "out_of_scope": [],
  "silenced_tests": [],
  "selfcheck": "lint=pass, test=pass, evals=pass",
  "prompt": "logs/run-20261211-170851/t-f3d0d2e6.prompt.md",
  "recorded": "2026-12-15T10:16:09",
  "recorded_from": "logs/run-20261211-170851 (backfilled from the run's own log)",
  "transcript": "present",
  "verdict": {
    "verdict": "APPROVE",
    "by": "gate: lint, tests, evals, scope, suppression",
    "reason": "the gate is green: lint=pass, test=pass, evals=pass"
  }
}
-->

# t-f3d0d2e6 - Write the incident note for the stuck-speaking bug

**review** · builder · deterministic stub, no model · 0.0s · commit `d92058b`

**Verdict: APPROVE** by gate: lint, tests, evals, scope, suppression - the gate is green: lint=pass, test=pass, evals=pass

## What the worker produced

```text
[stub] role=builder task=t-f3d0d2e6 action=Record the bug where the session never left SPEAKING, how it was found, and what would have caught it earlier.
[stub] wrote docs/INCIDENTS.md (974 bytes)
```

## What the gate measured

`lint=pass, test=pass, evals=pass`

## What the worker was asked

Full prompt: `logs/run-20261211-170851/t-f3d0d2e6.prompt.md` (committed with the run).

```text
id: t-f3d0d2e6
title: Write the incident note for the stuck-speaking bug
action: Record the bug where the session never left SPEAKING, how it was found, and what would have caught it earlier.
files you may touch (nothing else): docs/INCIDENTS.md
payload: {'write': {'docs/INCIDENTS.md': '# Incidents\n\n## 2026-12-11 - the device that never listened again\n\n**Symptom.** After the first answer, the session stayed in `SPEAKING` forever. The next\npress of the button was read as "stop" instead of "wake".\n\n**Why unit tests missed it.** Each test set up the state it needed. Nothing exercised the\n*end* of a reply, so no test ever asked what happens after the device finishes talking.\n\n**How it was found.** `scripts/smoke_ws.py` drives the real protocol in order: wake, answer,\nbutton, permission, drop. It failed on the second step, which is the first step that needs\nthe previous reply to have finished.\n\n**Fix.** `Session.on_speech_done()` returns the device to `LISTENING`, and\n`on_idle_timeout()` puts it back to sleep so it is quiet unless called.\n\n**What would have caught it earlier.** One end-to-end test that runs two turns in a row.\nThat is now the shape of the smoke test, and the rule for new features: if it has a state,\nsomething must drive it twice.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
