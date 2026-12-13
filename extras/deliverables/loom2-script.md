# Loom 2 - how AI was used (target 4:30)

Draft. Facts below are from the repo; placeholders are filled from results/*.md.

## 0:00-0:40 Who did what, openly
- Instinct (a WhatsApp assistant I run) built the scaffold before the trial window: 22 commits dated 11 Dec (first about 17:07, about 1.5 h after the brief), plus a batch early on 12 Dec before 9:30. Details: `git log --format='%h %ad %s' --date=iso`.
- Claude Code (Max plan, already paid) is the pair-programmer and the worker behind the `cli` adapter during the trial.
- Commits made after 09:30 on 12 Dec: [FILL count from git log; I counted 10 up to 15965b1, re-count at recording].
- Say: "none of the pre-trial work is presented as new."

## 0:40-1:40 How the AI was used
- Planner/builder/tester/reviewer roles as prompts in `team/roles/`; shared context in `context/`.
- Gate is run by the harness, not claimed by the worker (`make check`).
- What the stub vs a model does: [FILL from results/*.md]. Every overnight run in `logs/` used the deterministic stub worker, so none of them says anything about a model's judgement. Say this plainly.

## 1:40-3:20 One time the AI was wrong, and I caught it
Real candidate (use this one, it has a commit): `scripts/simulate_device.py` waited 120 ms per frame for the stop event. On a cold or loaded machine that missed, and `make check` failed once on a fresh clone. The code looked fine and passed on re-run, which is how it nearly slipped. Fix: 500 ms, commit 15965b1; the message records five consecutive `make check` passes afterwards. Show `git show 15965b1`.
Lesson: a passing re-run is not a pass; the first red on a cold clone is the evidence.
Alternative, only if confirmed: the earlier stop-clock bug (started when the detector fired, under-reporting by the detection window; INCIDENTS list item 9 in evidence.md).

## 3:20-4:00 What is still unexplained
- `tests/test_demo.py` has failed once via its subprocess with no root cause found [CONFIRM current status in results/*.md; the repo does not record this, so say only what you saw]. State it as open, not fixed.

## 4:00-4:30 Close
Cost: nothing extra was bought for the trial (COSTS.md). Tool table in what-you-used.md.
