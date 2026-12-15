<!-- record
{
  "run": "run-20261211-170821",
  "task": "t-b2ac467f",
  "title": "Add ADR for stop-time measurement point",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "blocked",
  "duration_s": 0.0,
  "commit": null,
  "files_changed": [
    "ontext/DECISIONS.md"
  ],
  "out_of_scope": [
    "ontext/DECISIONS.md"
  ],
  "silenced_tests": [],
  "selfcheck": "lint=FAIL",
  "prompt": "logs/run-20261211-170821/t-b2ac467f.prompt.md",
  "recorded": "2026-12-15T10:16:09",
  "recorded_from": "logs/run-20261211-170821 (backfilled from the run's own log)",
  "transcript": "present",
  "verdict": {
    "verdict": "CHANGES",
    "by": "gate: lint, tests, evals, scope, suppression",
    "reason": "the worker wrote outside its scope: ontext/DECISIONS.md; the gate is not green: lint=FAIL"
  }
}
-->

# t-b2ac467f - Add ADR for stop-time measurement point

**blocked** · builder · deterministic stub, no model · 0.0s · no commit

**Verdict: CHANGES** by gate: lint, tests, evals, scope, suppression - the worker wrote outside its scope: ontext/DECISIONS.md; the gate is not green: lint=FAIL

## What the worker produced

```text
[stub] role=builder task=t-b2ac467f action=Record why stop time is measured in the client at the speaker buffer, not on the server.
[stub] appended to context/DECISIONS.md
```

## What the gate measured

`lint=FAIL`

## What the worker was asked

Full prompt: `logs/run-20261211-170821/t-b2ac467f.prompt.md` (committed with the run).

```text
id: t-b2ac467f
title: Add ADR for stop-time measurement point
action: Record why stop time is measured in the client at the speaker buffer, not on the server.
files you may touch (nothing else): context/DECISIONS.md
payload: {'append': {'context/DECISIONS.md': '\n## 2026-12-12 - Reconnect keeps the utterance, not just the socket\n**What:** on a transport drop the server keeps the in-flight user utterance and the pending reply for 30 s and replays it when the socket returns.\n**Why:** "resumes the conversation" fails if the user has to repeat themselves. Keeping the utterance is what makes it a resume instead of a retry.\n**Cost:** a small server-side session buffer, and a rule that a resumed session may not change persona mid-utterance.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
