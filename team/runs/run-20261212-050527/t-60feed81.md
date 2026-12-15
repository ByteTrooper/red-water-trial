<!-- record
{
  "run": "run-20261212-050527",
  "task": "t-60feed81",
  "title": "Write the limits note",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "review",
  "duration_s": 0.0,
  "commit": "5ed1832",
  "files_changed": [
    "docs/LIMITS.md"
  ],
  "out_of_scope": [],
  "silenced_tests": [],
  "selfcheck": "lint=pass, test=pass, evals=pass",
  "prompt": "logs/run-20261212-050527/t-60feed81.prompt.md",
  "recorded": "2026-12-15T10:16:09",
  "recorded_from": "logs/run-20261212-050527 (backfilled from the run's own log)",
  "transcript": "present",
  "verdict": {
    "verdict": "APPROVE",
    "by": "gate: lint, tests, evals, scope, suppression",
    "reason": "the gate is green: lint=pass, test=pass, evals=pass"
  }
}
-->

# t-60feed81 - Write the limits note

**review** · builder · deterministic stub, no model · 0.0s · commit `5ed1832`

**Verdict: APPROVE** by gate: lint, tests, evals, scope, suppression - the gate is green: lint=pass, test=pass, evals=pass

## What the worker produced

```text
[stub] role=builder task=t-60feed81 action=List what this deliberately does not do, so nobody has to find out in Q&A.
[stub] wrote docs/LIMITS.md (1174 bytes)
```

## What the gate measured

`lint=pass, test=pass, evals=pass`

## What the worker was asked

Full prompt: `logs/run-20261212-050527/t-60feed81.prompt.md` (committed with the run).

```text
id: t-60feed81
title: Write the limits note
action: List what this deliberately does not do, so nobody has to find out in Q&A.
files you may touch (nothing else): docs/LIMITS.md
payload: {'write': {'docs/LIMITS.md': '# What this does not do\n\nWritten down so nobody has to discover it in Q&A.\n\n1. **One conversation at a time.** Two people talking over each other is not handled. The\n   detector picks the loudest rise and the brain answers one instruction.\n2. **No diarisation.** The transcript does not say who spoke. The meeting summary says\n   "user" because it cannot do better.\n3. **The board is one file with a lock.** Fine for one person; a team needs a real queue\n   with leases that survive a machine dying mid-task.\n4. **Echo cancellation is the browser\'s.** With it off there is none, so the before/after\n   pair compares "nothing" with "Chrome\'s canceller", not two of my own designs.\n5. **The stub worker is not a model.** The unattended runs in `logs/` prove the machinery.\n   The run with a real worker is the one whose judgement means anything, and it is the one\n   you start yourself.\n6. **No wake word model.** The gate transcribes first and decides on text. Accurate, and\n   the reason the roadmap puts a spotter in front of it.\n7. **Not on the Pi yet.** Everything measured here ran on a container or a laptop. The Pi\n   is MUST\'s device and reachable only over AnyDesk.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
