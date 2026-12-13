# Hosted demo: deploy, verify, roll back

The showcase page and the voice socket, served from one origin behind one shared
login. This is the deployment the reviewers get a link to. It is not the private
review described in `docs/PILOT-PLAN.md` (that one uses Cloudflare Access and an
identity per reviewer); it is the smaller thing you can hand out in a message.

**Railway is the primary deployment. Render is the documented fallback.**

## Current deployment

| | |
| --- | --- |
| URL | <https://red-water-trial-production.up.railway.app> |
| Host | Railway, trial account, region US West (California) |
| Project / service | `vivacious-connection`, `6a057997-08a3-498b-90c4-cbcc4921d274` / `9664fef0-a316-4eef-92f2-7eb1fe0d2414` |
| Environment | `c5372af3-feed-4951-83e9-7a43da58631c` |
| Repo / branch | `ByteTrooper/red-water-trial`, `pilot-preview` |
| Build | the `Dockerfile` at the repo root (Railway detects it), first added in `4e7c409` |
| Runtime | `python:3.12-slim`, `pip install -e ".[server,stt]"` at build time, `tiny.en` downloaded into the image at build time |
| Start | the image's own CMD: `python -m redwater.demo --site showcase` |
| Replica limits | 2 vCPU / 1 GB on the trial (Render's free instance is 0.1 CPU / 512 MB) |
| Login | one shared user and password, in the vault as "Red Water demo login" (allowed on railway.com as well as the Render host) |

### Verified on the live service

Run against the URL above on 13 Dec 2026, 10:53-10:54 IST, from outside the host.

| Check | Result |
| --- | --- |
| `GET /health`, no credential | `200 {"status": "ok"}`, 0.22 s |
| `GET /`, no credential | `401` |
| `GET /`, wrong password | `401` |
| `GET /css/demo.css`, no credential | `401` (the assets are behind the login too) |
| `GET /`, stored credential | `200`, 55,166 bytes, `<title>Red Water - Raspberry Pi 5 smart speaker</title>`, 0.30 s |
| `wss /ws`, stored credential | `ready` with `stt=local llm=rules tts=browser`; a typed turn came back in 0.086 s |
| Speech to text | a 2.97 s clip transcribed 0.25 s after the clip ended (3.22 s from the first frame), wake, thinking and speak in the same 3.22 s |
| The page in a browser, with the login | renders: hero, live prototype section, microphone control, the recorded clips, the live state panel |

For comparison, the same checks on the Render free instance: typed turn 0.17 s,
recogniser ready 14 s after start, and a 9 second clip took seconds to transcribe.
That is the whole reason Railway is primary.

## Deploying on Railway

1. Railway project, service from `ByteTrooper/red-water-trial`, branch `pilot-preview`.
   The Railway GitHub app must list that repo.
2. Builder: Dockerfile (detected automatically once `Dockerfile` is on the branch).
3. Variables: `REDWATER_DEMO_USER`, `REDWATER_DEMO_PASSWORD` (from the vault),
   `REDWATER_DEMO_ORIGIN=https://<service>.up.railway.app`, `PORT=8080`,
   `REDWATER_STT=local`, `REDWATER_LLM=rules`, `REDWATER_TTS=browser`,
   `REDWATER_STT_MODEL=tiny.en`.
4. Settings, Networking, Generate Domain, target port 8080.
5. Deploy. The first build is slow because the image downloads the recogniser.

### Two gotchas that cost real time

* **A custom start command silently overrides the Dockerfile CMD.** If the service has
  anything in Settings, Build, Start Command, Railway runs that instead of the image's
  CMD. The symptom is a deploy that reports success and then logs "Stopping VM for
  replica 1", and the public URL answering `404` with the app never listening. Clear
  the field and redeploy. Check this first whenever a Dockerfile deploy 404s.
* **`REDWATER_DEMO_ORIGIN` has to be set by hand.** Render injects
  `RENDER_EXTERNAL_URL`; Railway does not, and the app refuses to start without one of
  them because the Host check would have nothing to check against. After changing the
  domain, update this variable in the same deploy.

### What the trial does and does not give

* The account is on Railway's trial: 30 days or $5 of usage, whichever runs out first.
  The dashboard shows the countdown ("30 days or $5.00 left"), not a date, so read the
  remaining days off the dashboard rather than trusting a date written here.
* **Trial services do not sleep.** After the trial the workspace drops to the Free
  plan, where container services sleep after 5 to 10 minutes without outbound traffic
  and wake on the next request, with no published wake time. A reviewer who clicks a
  sleeping service waits for the wake and then for the recogniser; for a pitch, pay the
  $5/month Hobby plan or move back to Render with the keep-awake Worker.
* Usage is metered with a lag of about an hour, so the usage page can read `$0.00`
  while a service is running. Read the real figure there before promising how long the
  credit lasts.

## Fallback: Render

Everything below still works and is the fallback if Railway is unavailable. The Render
service is deliberately left running.

| | |
| --- | --- |
| URL | <https://redwater-demo.onrender.com> |
| Host | Render, free web service, region Singapore (Southeast Asia) |
| Service | `redwater-demo`, `srv-dcf24a56e07s73ba0eig`, from Blueprint `exs-dcf23qc0916s739kh3c0` |
| Running commit | `ef5746f` (deployed 13 Dec 2026, 10:13 IST) |
| Start command | `python -m redwater.demo --site showcase` |

Verified there on 13 Dec 2026, 10:16-10:17 IST: `/health` 200; `/` 401 without a
credential and with a wrong one; `/css/demo.css` 401; `/` 200 with the stored
credential (55,166 bytes, correct title); `/logout` 401; `wss /ws` ready in 0.37 s
with a typed turn back in 0.17 s; recogniser ready 14 s after start with no
out-of-memory restart.

### Deploy on Render (Blueprint)

1. Render dashboard, New, Blueprint, pick `ByteTrooper/red-water-trial`, branch
   `pilot-preview`.
2. Render reads `render.yaml` and asks for `REDWATER_DEMO_USER` and
   `REDWATER_DEMO_PASSWORD`. The password comes from the vault entry, typed into the
   dashboard, and nowhere else.
3. Apply. First build takes a few minutes.

By hand: New, Web Service, same repo and branch, runtime Python, build
`pip install -e ".[server,stt]"`, start `python -m redwater.demo --site showcase`,
health check path `/health`, plan Free, then the variables.

### Two Render things that look like problems and are not

* **A deploy exits with status 2 and the log says "refusing to serve the demo: set
  REDWATER_DEMO_PASSWORD"** when the password variable is missing. That is the app
  declining to serve an unprotected demo. Add the variable and redeploy.
* **The Render GitHub app has to list this repo.** It was installed with only
  `bolna-takehome` selected, so `red-water-trial` was added at
  <https://github.com/settings/installations/190219305>. Without that, the Blueprint
  screen never offers the repository.

### Render cold starts and keeping it awake

A free Render service stops after 15 minutes without traffic, and Render warns that
inactivity "can delay requests by 50 seconds or more". A keep-awake Worker pings
`/health` every five minutes; it points at the Render host today because Render is the
fallback. `/health` is the only path that answers without the login, precisely so a
pinger does not need the password.

## What is being served

`redwater.demo` puts four layers around the existing pilot, outermost first:

1. `SignOut` - answers `/logout`, so the page's sign-out link does not point at a
   Cloudflare route that is not there.
2. `HealthFirst` - answers `/health` without the login, and says nothing else.
3. `BasicAuth` - every other route and the websocket need the shared credential.
4. `Pilot` - the same page and voice socket as the private review: `showcase/`,
   `/ws`, review form, one exact host, no local-only diagnostics.

Files: `redwater/basicauth.py`, `redwater/demo.py`, the `public_origin` argument in
`redwater/pilot.py`, tests in `tests/test_demo.py`, settings in `render.yaml` and
`Dockerfile`.

## Environment variables

| Variable | Required | What it does |
| --- | --- | --- |
| `REDWATER_DEMO_USER` | yes | The demo user name. No default: the app exits with a clear message if it is unset. |
| `REDWATER_DEMO_PASSWORD` | yes | The shared password. No default, never in git, never logged. |
| `REDWATER_DEMO_ORIGIN` | on Railway yes | The public origin, e.g. `https://red-water-trial-production.up.railway.app`. Render sets `RENDER_EXTERNAL_URL` to the same thing, so a Render deploy can leave this out. If neither is set the app refuses to start. |
| `REDWATER_STT` | no | `local` (default here). The recogniser runs on the instance; no audio leaves it. |
| `REDWATER_LLM` | no | `rules`. Review mode requires it. |
| `REDWATER_TTS` | no | `browser`. The page speaks with the browser's own voice. |
| `REDWATER_STT_MODEL` | no | `tiny.en`. |
| `PORT` | set by the host | Render passes it; the app binds `0.0.0.0:$PORT`. On Railway it is set to `8080` to match the domain's target port. |
| `REDWATER_LOG` | no | Where metric rows are appended. Default `logs/pilot.jsonl`, inside the instance, lost on restart. |

## Verify

```bash
BASE=https://red-water-trial-production.up.railway.app
curl -s -o /dev/null -w '%{http_code}\n' $BASE/health        # 200 {"status": "ok"}
curl -s -o /dev/null -w '%{http_code}\n' $BASE/              # 401
curl -s -o /dev/null -w '%{http_code}\n' -u "$USER:$PASS" $BASE/   # 200, the showcase page
curl -s -o /dev/null -w '%{http_code}\n' -u "$USER:wrong" $BASE/   # 401
```

The page itself is the last check: open it with the login, confirm the showcase
renders, then click a sample clip and confirm the turn comes back. A blank shell is a
failed deploy, not a slow one.

## Roll back

* Railway: Deployments, pick the previous green deployment, Redeploy. Nothing in git
  changes.
* Or point reviewers back at Render: the service is still running at
  <https://redwater-demo.onrender.com>, and the keep-awake Worker still targets it.
* If a bad commit is on `pilot-preview`: `git revert <sha>` and push.

## What this login is not

One shared credential is a door, not authentication:

* everyone who has the password is the same person, and every reviewer sees the same
  metrics page (`/metrics/raw` is reachable once you are in);
* there is no session, no audit of who read what, and no way to revoke one reviewer
  without changing the password for everyone;
* the browser keeps the credential and re-sends it, so `/logout` can only ask again;
* a wrong password costs a one-second delay, which is enough to make guessing over
  the internet pointless but is not a rate limiter;
* it must stay on HTTPS. Both hosts give HTTPS on their own domain; basic auth over
  plain HTTP would put the password on the wire.

For the pilot's own review (per-reviewer identity, invitations, Cloudflare Access) use
`docs/PILOT-PLAN.md` instead.
