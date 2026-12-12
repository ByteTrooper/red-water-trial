# How to verify each claim

Every claim in `evidence.md` names a log. This page names the command that produces it.

| Claim | Command | What failure looks like |
| --- | --- | --- |
| It stays quiet unless called | `python -m evals.run --offline` (`wake_precision`) | any false wake on the idle lines |
| It stops when cut in, and carries on | `python -m redwater.replay --tries 20` | `interruptions.handled` below 20 |
| A noisy room does not stop it | `python -m redwater.replay --mode before` vs `--mode after` (`room_noise`) | `false_stops` above 0 in `after` |
| A dropped socket keeps the utterance | *Reconnect test (10 drops)* in the page, then `curl -s localhost:8765/metrics/summary` | fewer than 10 of 10 restored |
| It asks before acting, and can undo | `python -m evals.run` (`permission_flow`), `python scripts/smoke_ws.py` | a task written before approval, or undo that does not restore the list |
| The microphone reaches the server at all | `./scripts/check_audio_path.sh`, then press *Start listening* and re-run it | `audio_frames` does not increase |
| The whole protocol works over a socket | `python scripts/smoke_ws.py` | any assertion in the script |
| A cut-in becomes a stop row and a reply becomes a response row | `python scripts/simulate_device.py` | no rows in the log it prints |
| The repo is healthy | `make check` | any non-zero exit |
| A finished task can only be merged if it still passes | `teamctl merge <id>` on a task whose check fails | the merge is refused with the failing check named |
| The queue runs, and refuses what it should refuse | `teamctl demo` | any of the three tasks not behaving as described, or a non-zero exit |
| A killed run does not wedge the queue | `teamctl run`, Ctrl-C mid-task, `teamctl run` again | the second run waits behind a claim nobody is refreshing (it should reclaim it and say so) |
| The environment's numbers are read, not remembered | `teamctl stats` | a run missing from the per-run table, or a "gate pass rate" on a clone with no finished tasks |
| This machine can run it at all | `teamctl doctor` | a `MISS` line, with the fix printed beside it |
| It works from a cold clone with only the documented commands | `git clone <repo> && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev,server]" && make check` | any step that needs a file, a key or a command the README does not name |

Rule for adding a claim: add the command here in the same commit that adds the number to `evidence.md`.
