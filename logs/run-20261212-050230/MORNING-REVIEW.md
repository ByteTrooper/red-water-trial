# Morning review - 2026-12-12 05:03

Run: `run-20261212-050230`  Worker: **deterministic stub, no model**  Tasks finished: 9  ready for review: 2  blocked: 7

> Read the worker line first. A run with the deterministic stub proves the
> machinery and nothing about a model's judgement; a run with an external CLI
> is the one whose work you are judging.

## What the run produced
- [ok  ] `t-06b28c6f` 0.0s commit `df2feb9` check: lint=pass, test=pass, evals=pass
- [FAIL] `t-a08ee9e1` 0.0s commit `-` check: lint=pass, test=FAIL
- [FAIL] `t-ed569557` 0.0s commit `-` check: lint=pass, test=FAIL
- [FAIL] `t-60feed81` 0.0s commit `-` check: lint=pass, test=FAIL
- [FAIL] `t-6b8aad95` 0.0s commit `-` check: lint=pass, test=FAIL
- [ok  ] `t-ed569557` 0.0s commit `3213aa3` check: lint=pass, test=pass, evals=pass
- [FAIL] `t-6b8aad95` 0.0s commit `-` check: lint=pass, test=FAIL
- [FAIL] `t-a08ee9e1` 0.0s commit `-` check: lint=pass, test=FAIL
- [FAIL] `t-60feed81` 0.0s commit `-` check: lint=pass, test=FAIL

## Blocked - read these first
- `t-a08ee9e1`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-a08ee9e1.log
- `t-ed569557`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-ed569557.log
- `t-60feed81`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-60feed81.log
- `t-6b8aad95`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-6b8aad95.log
- `t-6b8aad95`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-6b8aad95.log
- `t-a08ee9e1`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-a08ee9e1.log
- `t-60feed81`: lint=pass, test=FAIL -> logs/run-20261212-050230/t-60feed81.log

## Commits on agent branches

- `+ agent/t-06b28c6f`
- `+ agent/t-60feed81`
- `+ agent/t-6b8aad95`
- `+ agent/t-a08ee9e1`
- `+ agent/t-ed569557`

## Board now

```
id           status   role      owner        title
--------------------------------------------------
t-aed29e60   archived builder   stub-528     Add ADR for stop-time measurement point
t-57a2eeb2   archived builder   stub-824     Document the metrics schema
t-931bf055   archived builder   stub-120     Write the tester's verification guide
t-f3d0d2e6   archived builder   stub-416     Write the incident note for the stuck-speaking bug
t-d8cf9554   archived builder   stub-144     Write the testing playbook
t-d57b975d   archived builder   stub-440     Write the operations note
t-97405b59   archived builder   stub-736     Write the roadmap from the evidence gaps
t-a08ee9e1   blocked  builder   stub-800     Write the architecture note
t-ed569557   review   builder   stub-688     Write the data and privacy note
t-06b28c6f   review   builder   stub-096     Write the evals guide
t-60feed81   blocked  builder   stub-392     Write the limits note
t-6b8aad95   blocked  builder   stub-504     Write the on-device runbook
```

## Do this next (5 minutes)
1. Read the blocked items above; each one names the failing check.
2. Merge what you accept: `git merge agent/<id>` after reading the diff.
3. Re-run `make check` on main. If green, commit.
4. Add anything the run got wrong to `context/DECISIONS.md` so the next run does not repeat it.
