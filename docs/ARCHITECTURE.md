# Architecture

Five boundaries, each with one job. Nothing reaches across two of them.

| Module | Owns | Does not own |
| --- | --- | --- |
| `team/board.py` | the queue, the file-scope leases, the lock | what a task means |
| `team/runner.py` | claim, worktree, run, check, commit | whether the work is good |
| `team/review.py` | the morning review | merging |
| `redwater/session.py` | what the device is allowed to do, as a state machine | audio, transport |
| `redwater/server.py` | the websocket, the session lifetime, the log | decisions |
| `redwater/web/app.js` | microphone, speaker, and the clock that measures both | policy |

Two rules keep it that way.

**The session is transport-free.** `Session` takes inputs and returns events. The
websocket server and the replay harness both drive the same object, which is why a number
measured headlessly means something about the device.

**The measurement lives where the physics is.** Stop time and response time are measured
in the page, because that is where the speaker and the microphone are. The server records
what the page reports and never estimates in its place.

**A claim is a lease with a heartbeat.** A worker refreshes its claim while it runs. If it
stops refreshing, the claim is stale after `TEAM_LEASE_TTL_MIN` minutes (60 by default),
and the next `teamctl run` puts the task back on the queue with the reason written on it.
That is what makes "start a run, kill it, start again" work: the second run is not stuck
behind a worker that no longer exists, and its file scope is not held hostage.

## The path of one turn

```
mic -> app.js frames -> ws -> session.on_frame (barge-in)  -> stop event -> app.js clears speaker
                          -> session.on_transcript -> wake gate -> brain -> speak event
                                                                   -> app.js speaks -> first_audio -> response_ms
```

Every arrow is one function call and every timing row is written at the arrow where it
happened, with the mode, the scenario and the commit that produced it.
