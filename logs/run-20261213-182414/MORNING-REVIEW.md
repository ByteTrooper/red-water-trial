# Morning review - 2026-12-13 18:24

Run: `run-20261213-182414`  Worker: **HTTP model (openai adapter)**  Tasks finished: 5  ready for review: 3  blocked: 2

> Read the worker line first. A run with the deterministic stub proves the
> machinery and nothing about a model's judgement; a run with an external CLI
> is the one whose work you are judging.

## What the run produced
- [ok  ] `t-99abce11` 1.4s commit `fd8fb66` check: lint=pass, test=pass, evals=pass
- [ok  ] `t-cb818803` 1.9s commit `03fca53` check: lint=pass, test=pass, evals=pass
- [ok  ] `t-915ba44a` 2.1s commit `953e9f0` check: lint=pass, test=pass, evals=pass
- [FAIL] `t-f717ec83` 0.0s commit `-` check: lint=pass, test=pass, evals=pass
- [FAIL] `t-f717ec83` 0.0s commit `-` check: lint=pass, test=pass, evals=pass

## Blocked - read these first
- `t-f717ec83`: lint=pass, test=pass, evals=pass -> logs/run-20261213-182414/t-f717ec83.log
- `t-f717ec83`: lint=pass, test=pass, evals=pass -> logs/run-20261213-182414/t-f717ec83.log

## Commits on agent branches

- `+ agent/t-915ba44a`
- `+ agent/t-99abce11`
- `+ agent/t-cb818803`
- `+ agent/t-f717ec83`

## The last few runs

| run                    | tasks | review | stopped | worker |
| --- | --- | --- | --- | --- |
| `run-20261212-045258` | 3 | 3 | 0 | deterministic stub, no model |
| `run-20261212-050230` | 9 | 2 | 7 | deterministic stub, no model |
| `run-20261212-050406` | 0 | 0 | 0 | deterministic stub, no model |
| `run-20261212-050415` | 5 | 2 | 3 | deterministic stub, no model |
| `run-20261212-050527` | 1 | 1 | 0 | deterministic stub, no model |
| `run-20261213-182414` | 5 | 3 | 2 | HTTP model (openai adapter) |

A stopped task is the environment working: read its reason before reading it as a failure.

## Board now

```
id           status   role      owner        title
--------------------------------------------------
t-99abce11   review   builder   openai-208   Write the deploy runbook
t-cb818803   review   builder   openai-504   Answer what leaves the device
t-915ba44a   review   builder   openai-800   Record the wake-word threshold decision
t-f717ec83   blocked  builder   openai-208   Write a test that must fail the gate
```

## Do this next (5 minutes)
1. Read the blocked items above; each one names the failing check.
2. Merge what you accept: `git merge agent/<id>` after reading the diff.
3. Re-run `make check` on main. If green, commit.
4. Add anything the run got wrong to `context/DECISIONS.md` so the next run does not repeat it.
