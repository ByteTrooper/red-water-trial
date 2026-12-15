<!-- record
{
  "run": "run-20261211-170821",
  "task": "t-097affc3",
  "title": "Document the metrics schema",
  "role": "builder",
  "adapter": "stub",
  "worker": "deterministic stub, no model",
  "status": "blocked",
  "duration_s": 0.0,
  "commit": null,
  "files_changed": [
    "docs/"
  ],
  "out_of_scope": [
    "docs/"
  ],
  "silenced_tests": [],
  "selfcheck": "lint=FAIL",
  "prompt": "logs/run-20261211-170821/t-097affc3.prompt.md",
  "recorded": "2026-12-15T10:16:09",
  "recorded_from": "logs/run-20261211-170821 (backfilled from the run's own log)",
  "transcript": "present",
  "verdict": {
    "verdict": "CHANGES",
    "by": "gate: lint, tests, evals, scope, suppression",
    "reason": "the worker wrote outside its scope: docs/; the gate is not green: lint=FAIL"
  }
}
-->

# t-097affc3 - Document the metrics schema

**blocked** · builder · deterministic stub, no model · 0.0s · no commit

**Verdict: CHANGES** by gate: lint, tests, evals, scope, suppression - the worker wrote outside its scope: docs/; the gate is not green: lint=FAIL

## What the worker produced

```text
[stub] role=builder task=t-097affc3 action=Document every metric the harness records, its unit and its measurement point.
[stub] wrote docs/METRICS.md (829 bytes)
```

## What the gate measured

`lint=FAIL`

## What the worker was asked

Full prompt: `logs/run-20261211-170821/t-097affc3.prompt.md` (committed with the run).

```text
id: t-097affc3
title: Document the metrics schema
action: Document every metric the harness records, its unit and its measurement point.
files you may touch (nothing else): docs/METRICS.md
payload: {'write': {'docs/METRICS.md': '# Metrics schema\n\nEvery metric lands as one JSON line in `logs/metrics.jsonl`, written by `redwater.metrics`.\n\n| field | unit | measured where |\n| --- | --- | --- |\n| `response_ms` | ms | client: end of user speech -> first audio frame played |\n| `stop_ms` | ms | client: speech-over-device detected -> output buffer cleared |\n| `interruptions_handled` | count | harness: cut-in where the reply resumed correctly |\n| `reconnects_restored` | count | harness: transport drop where the utterance survived |\n| `words_heard_correct` | count | harness: reference words matched in the transcript |\n| `words_reference` | count | harness: reference word count for the same utterance |\n\nEvery row also carries `mode` (`before` or `after`), `scenario`, `ts` and `commit`, so a\nnumber can always be traced back to the code that produced it.\n'}}

When you are done, leave the tree in a state where `make check` passes.
Do not edit files outside your scope. Do not add secrets. Do not invent numbers.
```
