<!-- record
{
  "run": "run-20261212-050415",
  "task": "t-a08ee9e1",
  "title": "Write the architecture note",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "review",
  "duration_s": 0.0,
  "commit": "6855e68",
  "files_changed": [
    "docs/ARCHITECTURE.md"
  ],
  "out_of_scope": [],
  "silenced_tests": [],
  "selfcheck": "lint=pass, test=pass, evals=pass",
  "prompt": "logs/run-20261212-050415/t-a08ee9e1.prompt.md",
  "recorded": "2026-12-15T10:16:09",
  "recorded_from": "logs/run-20261212-050415 (backfilled from the run's own log)",
  "transcript": "present",
  "verdict": {
    "verdict": "APPROVE",
    "by": "gate: lint, tests, evals, scope, suppression",
    "reason": "the gate is green: lint=pass, test=pass, evals=pass"
  }
}
-->

# t-a08ee9e1 - Write the architecture note

**review** · builder · deterministic stub, no model · 0.0s · commit `6855e68`

**Verdict: APPROVE** by gate: lint, tests, evals, scope, suppression - the gate is green: lint=pass, test=pass, evals=pass

## What the worker produced

```text
[stub] role=builder task=t-a08ee9e1 action=Explain how the modules fit and which boundary each one owns.
[stub] wrote docs/ARCHITECTURE.md (1625 bytes)
```

## What the gate measured

`lint=pass, test=pass, evals=pass`

## What the worker was asked

Full prompt: `logs/run-20261212-050415/t-a08ee9e1.prompt.md` (committed with the run).

```text
id: t-a08ee9e1
title: Write the architecture note
action: Explain how the modules fit and which boundary each one owns.
files you may touch (nothing else): docs/ARCHITECTURE.md
payload: {'write': {'docs/ARCHITECTURE.md': '# Architecture\n\nFive boundaries, each with one job. Nothing reaches across two of them.\n\n| Module | Owns | Does not own |\n| --- | --- | --- |\n| `team/board.py` | the queue, the file-scope leases, the lock | what a task means |\n| `team/runner.py` | claim, worktree, run, check, commit | whether the work is good |\n| `team/review.py` | the morning review | merging |\n| `redwater/session.py` | what the device is allowed to do, as a state machine | audio, transport |\n| `redwater/server.py` | the websocket, the session lifetime, the log | decisions |\n| `redwater/web/app.js` | microphone, speaker, and the clock that measures both | policy |\n\nTwo rules keep it that way.\n\n**The session is transport-free.** `Session` takes inputs and returns events. The\nwebsocket server and the replay harness both drive the same object, which is why a number\nmeasured headlessly means something about the device.\n\n**The measurement lives where the physics is.** Stop time and response time are measured\nin the page, because that is where the speaker and the microphone are. The server records\nwhat the page reports and never estimates in its place.\n\n## The path of one turn\n\n```\nmic -> app.js frames -> ws -> session.on_frame (barge-in)  -> stop event -> app.js clears speaker\n                          -> session.on_transcript -> wake gate -> brain -> speak event\n                                                                   -> app.js speaks -> first_audio -> response_ms\n```\n\nEvery arrow is one function call and every timing row is written at the arrow where it\nhappened, with the mode, the scenario and the commit that produced it.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
