# Morning review - 2026-12-11 17:08

Run: `run-20261211-170841`  Tasks finished: 5  ready for review: 3  blocked: 2

## What the run produced
- [FAIL] `t-8705f927` 0.0s commit `-` check: lint=pass, test=pass, evals=pass
  - out of scope: ['ontext/DECISIONS.md']
- [ok  ] `t-98c1d865` 0.0s commit `20fd06c` check: lint=pass, test=pass, evals=pass
- [ok  ] `t-971b3c78` 0.0s commit `c4c5d41` check: lint=pass, test=pass, evals=pass
- [ok  ] `t-82f2f4c0` 0.0s commit `04cf541` check: lint=pass, test=pass, evals=pass
- [FAIL] `t-8705f927` 0.0s commit `-` check: lint=pass, test=pass, evals=pass
  - out of scope: ['ontext/DECISIONS.md', 'logs/evals/metrics.jsonl', 'logs/evals/evals-20261211-170844.json']

## Blocked - read these first
- `t-8705f927`: lint=pass, test=pass, evals=pass -> logs/run-20261211-170841/t-8705f927.log
- `t-8705f927`: lint=pass, test=pass, evals=pass -> logs/run-20261211-170841/t-8705f927.log

## Commits on agent branches

- `+ agent/t-82f2f4c0`
- `+ agent/t-8705f927`
- `+ agent/t-971b3c78`
- `+ agent/t-98c1d865`

## Board now

```
id           status   role      owner        title
--------------------------------------------------
t-8705f927   blocked  builder   stub-008     Add ADR for stop-time measurement point
t-82f2f4c0   review   builder   stub-008     Document the metrics schema
t-971b3c78   review   builder   stub-304     Write the tester's verification guide
t-98c1d865   review   builder   stub-600     Write the incident note for the stuck-speaking bug
```

## Do this next (5 minutes)
1. Read the blocked items above; each one names the failing check.
2. Merge what you accept: `git merge agent/<id>` after reading the diff.
3. Re-run `make check` on main. If green, commit.
4. Add anything the run got wrong to `context/DECISIONS.md` so the next run does not repeat it.
