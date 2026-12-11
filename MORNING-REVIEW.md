# Morning review - 2026-12-11 17:08

Run: `run-20261211-170821`  Tasks finished: 4  ready for review: 0  blocked: 4

## What the run produced
- [FAIL] `t-b2ac467f` 0.0s commit `-` check: lint=FAIL
  - out of scope: ['ontext/DECISIONS.md']
- [FAIL] `t-097affc3` 0.0s commit `-` check: lint=FAIL
  - out of scope: ['docs/']
- [FAIL] `t-097affc3` 0.0s commit `-` check: lint=FAIL
  - out of scope: ['docs/']
- [FAIL] `t-b2ac467f` 0.0s commit `-` check: lint=FAIL
  - out of scope: ['ontext/DECISIONS.md']

## Blocked - read these first
- `t-b2ac467f`: lint=FAIL -> logs/run-20261211-170821/t-b2ac467f.log
- `t-097affc3`: lint=FAIL -> logs/run-20261211-170821/t-097affc3.log
- `t-097affc3`: lint=FAIL -> logs/run-20261211-170821/t-097affc3.log
- `t-b2ac467f`: lint=FAIL -> logs/run-20261211-170821/t-b2ac467f.log

## Commits on agent branches

- `+ agent/t-097affc3`
- `+ agent/t-b2ac467f`

## Board now

```
id           status   role      owner        title
--------------------------------------------------
t-b2ac467f   blocked  builder   stub-000     Add ADR for stop-time measurement point
t-097affc3   blocked  builder   stub-704     Document the metrics schema
```

## Do this next (5 minutes)
1. Read the blocked items above; each one names the failing check.
2. Merge what you accept: `git merge agent/<id>` after reading the diff.
3. Re-run `make check` on main. If green, commit.
4. Add anything the run got wrong to `context/DECISIONS.md` so the next run does not repeat it.
