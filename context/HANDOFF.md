# Handoff - start here

You are one person. This repo is set up so you can work like four.

## Ten-minute path
```bash
git clone <this repo> && cd red-water-trial
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,server]"       # ~1 min
make check                            # proves the repo is healthy
teamctl board                         # what is queued, claimed, in review
make redwater                         # runs the Red Water server on :8765
```

## How the team works
- `context/` is the shared brain: rules, plan, decisions, this file. Agents read it
  at the start of every task, so a decision made once is not re-litigated in chat.
- `team/board.json` is the queue. A task names the files it may touch. An agent
  claims a task, gets its own git worktree, works, self-checks, then a reviewer
  merges it. Two agents cannot hold overlapping file scopes.
- `teamctl run --parallel 4` runs the queue. `teamctl overnight` runs it
  unattended and leaves `logs/overnight-<date>/MORNING-REVIEW.md`.
- `make check` is the single command that says whether the repo is healthy:
  lint, tests, and the eval suite.

## Where things are
| Path | What |
| --- | --- |
| `context/` | rules, plan, decisions, handoff, glossary |
| `team/` | the agent team environment (board, worktrees, roles, adapters, review) |
| `redwater/` | the Red Water assistant: wake gating, barge-in, personas, mock tool, metrics |
| `redwater/web/` | the browser client (mic in, speaker out, on-screen metrics) |
| `evals/` | scripted scenarios that run without a human |
| `logs/` | every run's evidence; `evidence.md` cites these files |
| `evidence.md` | before/after numbers, how they were measured, what still fails |
| `COSTS.md` | the "what you used" table |

## If you only have five minutes
Read `context/DECISIONS.md`. It says what was chosen, what was rejected and why.
