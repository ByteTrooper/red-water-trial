# Handoff report

> **Update** — The missing showcase, audio samples, echo script and pilot results have since been packaged in this branch. See [current instructions](INSTINCT-HANDOFF.md). The findings below describe the earlier revision.

What I did with `docs/INSTINCT-HANDOFF.md`, item by item, on branch `pilot-preview` at
`3514295`. Every result below was produced by running the command shown; anything I could
not run is marked blocked or unverified with the reason, not guessed.

Environment for every result: this container, Python 3.10.12, a fresh venv at
`/tmp/venv-pilot`, `pip install -e ".[dev,server,review]"` from `pilot-preview`, no keys set,
no microphone, no browser.

## After the merge

`main` was merged into `pilot-preview` at `52e136e`, so this branch now carries the pilot
code, the held-out evaluation set and the fixes from today. Everything below was re-run on
the merged tree: ruff clean, 173 passed and 4 skipped, 7 of 7 evals pass (including the
intent set at 15 of 15), check_responsiveness unchanged, the same 5 malformed Access
configs refused, and the arm64 workflow green on that commit.

## The one blocker under all of it

`showcase/` is not in this repository on any branch, and the pilot server needs it:

- `python -m redwater.pilot --site ../showcase --port 8795` stops with
  `FileNotFoundError: '../showcase/index-codex.html'`
- `python -m scripts.pilot_smoke` stops with
  `FileNotFoundError: '/tmp/showcase/samples/1-wake-question.wav'`

The handoff says to get them from `wt-brains` and the sibling `showcase` folder. Neither
exists on this machine or on the remote. Until those files are supplied, no item that needs
the page, the samples, the fake-mic run or a served pilot can be completed honestly.

Also missing from the branch, both referenced by the handoff's own commands:
`scripts/check_echo.py` and `docs/PILOT-RESULTS.md`. And `redwater/aec.py` has no
`PlaybackGuard`, as the handoff itself notes.

## 1. Reproduce the candidate from a clean checkout

| Item | What I did | Result |
| --- | --- | --- |
| Branch has the pilot files and frontend | `git cat-file -e pilot-preview:<path>` for each file the handoff names | Present: `redwater/pilot.py`, `redwater/access.py`, `redwater/aec.py`, `scripts/check_showcase.py`, `scripts/check_responsiveness.py`, `scripts/check_arm64.py`, `scripts/boot_pi_guest.py`, `scripts/pi_check.py`, `docs/PILOT-PLAN.md`. Missing: `showcase/` (all of it), `scripts/check_echo.py`, `docs/PILOT-RESULTS.md` |
| Package the showcase alongside the server | Could not start: the files do not exist here | **Blocked**, needs the sibling folder from his laptop |
| Pin dependencies, Python, model revisions, checksums | Added `deploy/constraints.txt`, generated from `pip freeze` after the install the handoff prescribes, with the Python version in its header | Done for Python packages. Model revisions and checksums not done: no model cache on this machine to hash, and the recogniser install (`.[stt]`) is a separate download |
| Run install, ruff, pytest, evals, check_echo, check_responsiveness, pilot | Ran each command from the backend root in the venv | See the next block |
| Open the page and record every result | The page cannot be served without `showcase/` | **Blocked**, same reason |

What actually ran, verbatim results:

```
python3 -m ruff check redwater tests scripts team evals   -> All checks passed!
python3 -m pytest -rs                                     -> 157 passed, 4 skipped in 7.30s
python3 -m evals.run --offline                            -> 6 of 6 evals pass in 0.07s
python3 -m scripts.check_responsiveness                   -> stt busy median 0.19 ms, p95 0.21 ms
                                                             tts busy median 0.23 ms, p95 0.29 ms
                                                             (n=20 per stage, 200 ms injected delay)
python3 -m scripts.check_echo                             -> not run: file does not exist
python3 -m redwater.pilot --site ../showcase --port 8795   -> FileNotFoundError index-codex.html
```

The four skips, named, because a skip is not a pass: `tests/test_rust_parity.py` (no
`redwater_core` extension), `tests/test_stt_local.py` (`.[stt]` not installed),
`tests/test_stt_sherpa.py` (no `sherpa-onnx`), `tests/test_tts_piper.py` (`.[tts]` not
installed).

## 2. Prepare private deployment

Nothing in this section was executed. Every item needs an account, a host, a domain or a
decision that belongs to him, and the parent instruction is to list those rather than
half-do them.

| Item | What I did | Result |
| --- | --- | --- |
| Host, cost, region, shutdown date | Nothing: choosing and paying for a host is his | **Needs him**: provider, budget, region, shutdown date |
| Reproducible service package | Read `deploy/redwater.service` and checked it against the handoff's list | Already non-root (`User=redwater`), read-only system (`ProtectSystem=strict`, `ProtectHome=true`), `Restart=always`, model preload (`REDWATER_PRELOAD=1`), writes limited to `/opt/redwater/logs` and `/var/cache/redwater`. `REDWATER_REVISION` is not set anywhere: **not done**, needs the release identifier once a host exists |
| One HTTPS hostname, tunnel, identity gate | Nothing: needs the Cloudflare account and the domain | **Needs him** |
| Cloudflare Access config and the four env vars | Verified the application side fails closed instead of half-starting: `Access.from_env()` refuses an empty config, a malformed team slug, an empty audience, an empty invite list and a non-HTTPS origin, all with `Set the Access team, audience, exact reviewer emails and HTTPS origin.` | Application check **verified**. Edge configuration **needs him** (`REDWATER_ACCESS_TEAM`, `REDWATER_ACCESS_AUD`, `REDWATER_INVITED_EMAILS`, `REDWATER_REVIEW_ORIGIN`) |
| Launch with `--review`, confirm startup fails on incomplete identity config | Could not reach that code path: the server reads `showcase/index-codex.html` before it builds the access config | **Unverified**, blocked on the showcase. The config object itself is verified above |
| Access verification over every route and socket | In-process coverage exists in `tests/test_pilot.py` and passes; the live matrix (expired, wrong audience, uninvited, foreign origin, revoked invite, two reviewers on one client id) needs a running host | **Partly verified**, live matrix **needs him** |
| Privacy notice, retention, log hygiene | Nothing written: the wording is his to approve and the hosting is not chosen | **Needs him** |
| Readiness checks, alerts, rollback rehearsal | `deploy/redwater.service` gives restart-on-failure; there is no health endpoint or alerting in the tree, and no host to rehearse on | **Not done**, deliberately: it cannot be verified without a host |

## 3. Finish the product and engineering checks

| Item | What I did | Result |
| --- | --- | --- |
| Voice and latency by stage | Ran the repo's own in-process harness: `scripts.check_responsiveness`, 20 samples per stage with a 200 ms injected delay. Full device numbers with a microphone are in `evidence.md` and `docs/ON-DEVICE.md` | **Measured in-process**, see the numbers above. Cold and warm speech-end to audible playback on real hardware remains **unverified** here (no microphone, no browser) |
| Echo with drift, both directions, reflections | Cannot run: `scripts/check_echo.py` is not on the branch | **Blocked** |
| Wake and recognition with accents, distances, near misses | Nothing new: this branch predates the held-out set I built on `main` (32 clips, WER 10.3%, worst slices dates, pincode, times). Merging that set here is the obvious next step and I have not done it, because `main` and `pilot-preview` have diverged and the merge is a decision for him | **Not done**, with the reason |
| Meeting accuracy against labelled evidence | `tests/test_summary.py` and the summary eval pass; there is no labelled meeting set on this branch | **Partly verified** |
| Optional language engines | `tests/test_tts_fallback.py` passes; no hosted engine configured, no keys set | **Partly verified** |
| UI and accessibility at four widths | Cannot run: the page is in `showcase/` | **Blocked** |
| Browser automation with a fake mic | `scripts/check_showcase.py` exists, but it needs the page, the samples and a local Chrome on debugging port 9237. None of the three is available here; the cloud browser I can use is not that local Chrome | **Blocked** |
| Regression coverage, including the Rust extension | Suite green as above. `rust/` is present with `Cargo.toml` and `Cargo.lock`, but there is no `cargo` in this environment, so the extension and its parity test were not built | **Blocked** (no cargo) |
| ARM64 compatibility | `python -m scripts.check_arm64 --all` exists but drives docker: `PermissionError: [Errno 13] Permission denied: 'docker'` | **Blocked** (no docker access in this sandbox) |
| Physical Pi 5 | No hardware here | **Needs him** |

## 4. MUST rehearsal

Not run. It needs two fresh browser profiles, reviewer identities, a served pilot and the
showcase. What I could do without any of that is the access fail-closed check in section 2.
The rehearsal script itself is worth keeping as written; the stop conditions in it are the
right ones.

## 5. Return evidence

This file is that return, for the items above. What it cannot contain yet: screenshots, a
release decision, a rollback rehearsal, and any hosted observation, because none of those
exist. The local baseline in the handoff (180 tests per detector configuration, 0/33 false
stops on the tuning set, 1/12 on the clock-mismatch replay) is not reproduced here: this
branch's suite is 157 passed and 4 skipped with the default configuration, and the two
echo replays live in `scripts/check_echo.py`, which is missing.

## What needs him, in one list

1. The `showcase/` folder (page, CSS, JS, audio worklet, meshes, images, five WAVs), plus
   `docs/PILOT-RESULTS.md`, `scripts/check_echo.py` and the `PlaybackGuard` version of
   `redwater/aec.py`. These are on his laptop or on Codex's machine, not in the repo.
2. The Cloudflare account, the domain, the team slug and application audience, the reviewer
   email list, and the budget and shutdown date for the host.
3. A machine with docker access, or an arm64 host, for the ARM64 compatibility check.
4. `cargo`, if the Rust extension is meant to be part of the release.
5. The physical Pi 5 with its microphone and amplifier.
6. A decision on whether `pilot-preview` and `main` should be merged, and which of the two
   is the tree the reviewers see.

## What I deliberately did not do

- No deployment, no tunnel, no Access application, no invitation, and no host chosen: all of
  them spend money or act under his name, and none of them can be verified from here.
- No pinning of model revisions or checksums: I will not write a hash I have not computed.
- No changes to `main`. Everything here is on `pilot-preview`, so the green branch that the
  submission points at is untouched.
- No invented numbers. Where a check could not run, this file says blocked and gives the
  error, instead of quoting the handoff's baseline as if it were today's result.
