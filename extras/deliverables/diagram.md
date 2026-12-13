# Setup diagram (one page)

```mermaid
flowchart TB
  subgraph P1["Part 1 - agent team environment"]
    ctx["context/ (rules, plan, decisions, handoff)"]
    backlog["team/backlog.json"] --> board["board: queue + file-scope leases"]
    board --> wt["git worktree per task"] --> worker["worker adapter: stub or agent CLI"]
    ctx -.-> worker
    roles["roles: planner / builder / tester / reviewer"] -.-> worker
    worker --> gate["self-check: make check (lint, tests, evals)"] --> review["MORNING-REVIEW.md"]
    night["overnight run"] -.-> board
    night --> review
  end
  subgraph P2["Part 2 - Red Water (laptop or Pi 5)"]
    person(("person")) --> client["browser client: mic, speaker, measures timing"]
    client --> wake["wake gate"] --> sm["session state machine"]
    client --> det["barge-in detector"] --> sm
    sm --> souls["souls: secretary / PM"]
    sm --> tool["mock tool: propose, approve, undo"]
    sm --> client
  end
  gate --> logs[("logs/")]
  sm --> logs
  client -.-> logs
  logs --> ev["evidence.md"]
  inst["Instinct (WhatsApp assistant): pre-trial scaffold"] -.-> backlog
```

Reads top to bottom. Part 1 is the environment: tasks are leased by file scope, run in separate worktrees by a worker (stub in all logged runs so far), gated by `make check`, and summarised in a morning review. Part 2 is the product: the browser measures timing where the speaker is, and the session state machine decides what the device may do. Both feed `logs/`, which `evidence.md` quotes. The dotted Instinct edge marks the earlier scaffold. Adapted from docs/diagram.dot (graphviz, made earlier); the repo also has docs/diagram.png.
