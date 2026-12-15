<!-- record
{
  "run": "run-20261211-170851",
  "task": "t-aed29e60",
  "title": "Add ADR for stop-time measurement point",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "review",
  "duration_s": 0.0,
  "commit": "2d1b7fe",
  "files_changed": [
    "context/DECISIONS.md"
  ],
  "out_of_scope": [],
  "silenced_tests": [],
  "selfcheck": "lint=pass, test=pass, evals=pass",
  "prompt": "logs/run-20261211-170851/t-aed29e60.prompt.md",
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

# t-aed29e60 - Add ADR for stop-time measurement point

**review** · builder · deterministic stub, no model · 0.0s · commit `2d1b7fe`

**Verdict: APPROVE** by gate: lint, tests, evals, scope, suppression - the gate is green: lint=pass, test=pass, evals=pass

## What the worker produced

```text
[stub] role=builder task=t-aed29e60 action=Record why stop time is measured in the client at the speaker buffer, not on the server.
[stub] appended to context/DECISIONS.md
```

## What the gate measured

`lint=pass, test=pass, evals=pass`

## What the worker was asked

Full prompt: `logs/run-20261211-170851/t-aed29e60.prompt.md` (committed with the run).

```text
id: t-aed29e60
title: Add ADR for stop-time measurement point
action: Record why stop time is measured in the client at the speaker buffer, not on the server.
files you may touch (nothing else): context/DECISIONS.md
payload: {'append': {'context/DECISIONS.md': '\n## 2026-12-12 - Reconnect keeps the utterance, not just the socket\n**What:** on a transport drop the server keeps the in-flight user utterance and the pending reply for 30 s and replays it when the socket returns.\n**Why:** "resumes the conversation" fails if the user has to repeat themselves. Keeping the utterance is what makes it a resume instead of a retry.\n**Cost:** a small server-side session buffer, and a rule that a resumed session may not change persona mid-utterance.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
