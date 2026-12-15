# Hosted demo: deploy, verify, roll back

The showcase page and the voice socket, served from one origin behind one shared
login. This is the deployment the reviewers get a link to. It is not the private
review described in `docs/PILOT-PLAN.md` (that one uses Cloudflare Access and an
identity per reviewer); it is the smaller thing you can hand out in a message.

## Current deployment

| | |
| --- | --- |
| URL | <https://redwater-demo.onrender.com> |
| Host | Render, free web service, region Singapore (Southeast Asia) |
| Service | `redwater-demo`, `srv-dcf24a56e07s73ba0eig`, from Blueprint `exs-dcf23qc0916s739kh3c0` |
| Repo / branch | `ByteTrooper/red-water-trial`, `demo-live` (both services in `render.yaml`) |
| Running commit | `96cb680` on `redwater-hosted`, as the page reports it (deployed 13 Dec 2026, 22:52 IST); `autoDeploy` is `false` on both services, so a new deploy is a manual trigger |
| Start command | `python -m redwater.demo --site showcase` |
| Runtime | CPython 3.12 from `.python-version`; pip installs fastapi, uvicorn and faster-whisper with no compiler |
| Login | one shared user and password, in the vault as "Red Water demo login" |

On 15 Dec, `redwater-demo.onrender.com` did not answer at all (no response to `/health`) while
`redwater-hosted.onrender.com` answered `200 {"status":"ok"}` and its page reported revision
`96cb680`. The checks below were run on 13 Dec against the service that was live then, and are
kept as that record rather than re-dated.

### Verified on the live service

Run against <https://redwater-demo.onrender.com> on 13 Dec 2026, 10:16-10:17 IST.

| Check | Result |
| --- | --- |
| `GET /health`, no credential | `200 {"status": "ok"}` |
| `GET /`, no credential | `401`, `WWW-Authenticate: Basic realm="Red Water demo", charset="UTF-8"` |
| `GET /`, wrong password | `401` |
| `GET /css/demo.css`, no credential | `401` (the assets are behind the login too, not just the page) |
| `GET /logout` | `401`, asks for the login again |
| `GET /`, stored credential | `200`, 55,166 bytes, `<title>Red Water - Raspberry Pi 5 smart speaker</title>`, review form, no Cloudflare link |
| `GET /js/voice.js` and `/img/diagram.svg`, stored credential | `200`, 33,501 and 25,384 bytes |
| `wss /ws`, stored credential | `ready` in 0.37 s, `stt=local`, `llm=rules`, `tts=browser`, `review=true`; a typed turn came back in 0.17 s |
| `wss /ws`, no credential | refused with close code 1008 (covered by `tests/test_demo_auth.py`, not probed live) |
| The page in a browser, with the login | renders: hero with the 3D enclosure, the live prototype section with the microphone control, the recorded clips, the live state panel |
| The recogniser | `speech recognition ready` 14 s after the process started, model downloaded on the free instance, no out-of-memory restart |

### Two things that look like problems and are not

* **A deploy exits with status 2 and the log says "refusing to serve the demo: set
  REDWATER_DEMO_PASSWORD"** when the password variable is missing. That is the app
  declining to serve an unprotected demo, which is the intended behaviour. Add the
  variable and redeploy.
* **The Render GitHub app has to list this repo.** It was installed on the account with
  only `bolna-takehome` selected, so `red-water-trial` was added to it at
  <https://github.com/settings/installations/190219305>. Without that, the Blueprint
  screen never offers the repository.

## What is being served

`redwater.demo` puts four layers around the existing pilot, outermost first:

1. `SignOut` — answers `/logout`, so the page's sign-out link does not point at a
   Cloudflare route that is not there.
2. `HealthFirst` — answers `/health` without the login, and says nothing else.
3. `BasicAuth` — every other route and the websocket need the shared credential.
4. `Pilot` — the same page and voice socket as the private review: `showcase/`,
   `/ws`, review form, one exact host, no local-only diagnostics.

Files: `redwater/basicauth.py`, `redwater/demo.py`, the `public_origin` argument in
`redwater/pilot.py`, tests in `tests/test_demo.py`, settings in `render.yaml`.

## Environment variables

| Variable | Required | What it does |
| --- | --- | --- |
| `REDWATER_DEMO_USER` | yes | The demo user name. No default: the app exits with a clear message if it is unset. |
| `REDWATER_DEMO_PASSWORD` | yes | The shared password. No default, never in git, never logged. |
| `REDWATER_DEMO_AUTH` | no | `off`, `open`, `none`, `0`, `false` or `no` removes the shared login, for a demo that is meant to be open. Anything else, including a typo, keeps it on. |
| `REDWATER_RATE_LIMIT_TURNS` | no | Typed turns one address may spend per window, default `60`. An explicit `0` turns the ceiling off; a negative or unreadable value falls back to 60 rather than removing it. Over the ceiling the turn is still answered, from the local rules and the browser voice. |
| `REDWATER_DAILY_TURNS` | no | Paid answers the whole demo may spend in a day, across every address, default `200`. `0` turns it off. Over it, turns are answered locally instead of refused. |
| `REDWATER_RATE_LIMIT_AUDIO` | no | Seconds of audio one address may send per window, default `300` (5 minutes). Recognition is billed by the audio minute and a microphone client never sends a typed turn, so this is the ceiling that bounds that path; an explicit `0` turns it off. |
| `REDWATER_RATE_LIMIT_WINDOW` | no | The window in seconds, default `3600`, never below `60`. |
| `REDWATER_DEMO_ORIGIN` | no | The public origin, e.g. `https://redwater-demo.onrender.com`. Render sets `RENDER_EXTERNAL_URL` to the same thing, so a Render deploy can leave this out. If neither is set the app refuses to start, because the Host check would have nothing to check against. |
| `REDWATER_STT` | no | `local` (default here). The recogniser runs on the instance; no audio leaves it. |
| `REDWATER_LLM` | no | `rules`. Review mode requires it. |
| `REDWATER_TTS` | no | `browser`. The page speaks with the browser's own voice. |
| `REDWATER_STT_MODEL` | no | `tiny.en`. |
| `PORT` | set by the host | Render passes it; the app binds `0.0.0.0:$PORT`. |
| `REDWATER_LOG` | no | Where metric rows are appended. Default `logs/pilot.jsonl`, inside the instance, lost on restart. |

`.python-version` pins Python 3.12: Render's default for new services is 3.14, and the
recogniser's wheels are the part that would break there.

## Deploy

Blueprint (what `render.yaml` is for):

1. Render dashboard, New, Blueprint, pick `ByteTrooper/red-water-trial`, branch
   `demo-live`.
2. Render reads `render.yaml` and asks for `REDWATER_DEMO_USER` and
   `REDWATER_DEMO_PASSWORD`. The password comes from the vault entry, typed into the
   dashboard, and nowhere else.
3. Apply. First build takes a few minutes: the build installs fastapi, uvicorn and
   faster-whisper.

By hand, if the Blueprint flow is not available: New, Web Service, same repo and
branch, runtime Python, build `pip install -e ".[server,stt]"`, start
`python -m redwater.demo --site showcase`, health check path `/health`, plan Free,
then add the variables above.

Sign in to Render with the GitHub account that owns the repo. Nothing else is created.

## Verify

```bash
BASE=https://<service>.onrender.com
curl -s -o /dev/null -w '%{http_code}\n' $BASE/health        # 200 {"status": "ok"}
curl -s -o /dev/null -w '%{http_code}\n' $BASE/              # 401, WWW-Authenticate: Basic
curl -s -o /dev/null -w '%{http_code}\n' -u "$USER:$PASS" $BASE/   # 200, the showcase page
curl -s -o /dev/null -w '%{http_code}\n' -u "$USER:wrong" $BASE/   # 401
```

The page itself is the last check: open it with the login, confirm the showcase
renders (hero, sections, screenshots), then click a sample clip and confirm the turn
comes back. A blank shell or a page that only renders with the network tab open is a
failed deploy, not a slow one.

## Cold starts and keeping it awake

A free Render service stops after 15 minutes without traffic, and Render itself warns that
inactivity "can delay requests by 50 seconds or more". The next request waits for the
instance to boot, load the recogniser and (if the instance is new) download the model:
observed here, the process is listening 2 s after boot and the recogniser is ready 14 s
after that.

To keep it warm, an external uptime pinger has to call `/health` every 10 minutes.
`/health` is the only path that answers without the login, precisely so a pinger does
not need the password. That pinger is an account someone has to own (UptimeRobot's
free tier does it); it is not set up here.

## Roll back

* Fastest: Render, the service, Deploys, pick the previous green deploy, "Rollback".
  Nothing in git changes.
* To take the demo down entirely: Render, Settings, Suspend service (or delete it).
  The URL stops answering; the repo is untouched.
* If a bad commit is on `demo-live`: `git revert <sha>` and push. `autoDeploy` is
  off, so nothing ships until someone deploys it.

## What this login is not

One shared credential is a door, not authentication:

* everyone who has the password is the same person, and every reviewer sees the same
  metrics page (`/metrics/raw` is reachable once you are in);
* there is no session, no audit of who read what, and no way to revoke one reviewer
  without changing the password for everyone;
* the browser keeps the credential and re-sends it, so `/logout` can only ask again;
* a wrong password costs a one-second delay, which is enough to make guessing over
  the internet pointless but is not a rate limiter;
* it must stay on HTTPS. Render gives HTTPS on the `onrender.com` host; basic auth
  over plain HTTP would put the password on the wire.

For the pilot's own review (per-reviewer identity, invitations, Cloudflare Access) use
`docs/PILOT-PLAN.md` instead. That is the deployment for people who need to be
individually accountable.

## Limits of the free instance

* 0.1 CPU and 512 MB. The recogniser is the expensive part: a 9-second clip took
  about 0.36 s here on a laptop, and the free instance is roughly an order of
  magnitude slower, so a turn takes seconds, not milliseconds. Typing in the page is
  instant, and the page offers it when the recogniser is not ready.
* One instance, no disk worth keeping: metric rows written to `logs/pilot.jsonl` are
  lost on restart. Anything that must survive belongs in the repo or in the evidence
  pack, not on the instance.
* No Piper or eSpeak on the instance, so the page uses the browser's voice.
