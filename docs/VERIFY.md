# How to verify each claim

Every claim in `evidence.md` names a log. This page names the command that produces it.

| Claim | Command | What failure looks like |
| --- | --- | --- |
| It stays quiet unless called | `python -m evals.run --offline` (`wake_precision`) | any false wake on the idle lines |
| It stops when cut in, and carries on | `python -m redwater.replay --tries 20` | `interruptions.handled` below 20 |
| A noisy room does not stop it | `python -m redwater.replay --mode before` vs `--mode after` (`room_noise`) | `false_stops` above 0 in `after` |
| A dropped socket keeps the utterance | *Reconnect test (10 drops)* in the page, then `curl -s localhost:8765/metrics/summary` | fewer than 10 of 10 restored |
| It asks before acting, and can undo | `python -m evals.run` (`permission_flow`), `python scripts/smoke_ws.py` | a task written before approval, or undo that does not restore the list |
| The approval question is written from the action, not by the model | `python -m pytest tests/test_approval_question.py -q` | a reply that claims an action the code did not propose is spoken, or the question names something else |
| A proposal can be explained | `python -m pytest tests/test_approval_trail.py -q` | the action has no `source`, or the trail is lost by approve or undo |
| Talking over it while it is still writing stops the answer and answers you | `python -m evals.run` (`talk_over_during_generation`), `python -m pytest tests/test_talk_over.py -q` | the stale answer is spoken, or the new sentence is ignored |
| A turn only ends where it should | `python -m evals.run` (`endpoint_judgement`) | a turn ends on "remind me to", or never ends at all |
| The two device rows, measured | `python scripts/measure_device.py --runs 10` | no numbers printed, or a missed wake |
| What a hosted turn costs | `python scripts/cost_report.py --in-rate <in> --out-rate <out>` | it prints a number with no token rows behind it |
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

The README's install line adds `stt`, because the microphone needs it. This row leaves it out on
purpose: `make check` has to pass without the optional speech extra, and it does - measured on
15 Dec on a fresh clone, Python 3.10.12, lint, suite and evals green.

Rule for adding a claim: add the command here in the same commit that adds the number to `evidence.md`.
