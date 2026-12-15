"""Serve the showcase behind one shared login, for the hosted demo.

`redwater.pilot` runs two ways on purpose: loopback only, or behind Cloudflare Access
with a real identity per reviewer. Neither fits a free host with one password handed
to a reviewer in a message, so this is that third way, built out of the same pieces:

  * the page and the voice socket still come from Pilot, in its review form, so the
    showcase hides the local-only diagnostics exactly as it does in the private review
  * the origin is checked against the host's own public URL, so a request arriving with
    somebody else's Host header is refused
  * one shared credential sits in front of every route and the socket
  * /health answers without the login so a keep-awake ping does not need the password

Run it with `python -m redwater.demo --site showcase`. docs/DEPLOY-RUNBOOK.md covers
the host, the variables, the rollback and what the login is not.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
from pathlib import Path

import uvicorn

from redwater.basicauth import (
    BasicAuth,
    HealthFirst,
    MissingCredentials,
    Readiness,
    SignOut,
    TurnLimit,
    audio_budget,
    auth_enabled,
    credentials,
    turn_limit,
    window_seconds,
)
from redwater.config import Config
from redwater.pilot import Pilot

# Render sets RENDER_EXTERNAL_URL to the service's own public URL, so a deployment
# does not have to state its own address; anywhere else, state it explicitly.
ORIGIN_VARS = ("REDWATER_DEMO_ORIGIN", "RENDER_EXTERNAL_URL")


class MissingOrigin(RuntimeError):
    """The host cannot be trusted to check Host headers, so refuse to serve."""


def origin(environ=None) -> str:
    env = os.environ if environ is None else environ
    for name in ORIGIN_VARS:
        value = env.get(name, "").strip().rstrip("/")
        if not value:
            continue
        if not value.startswith(("http://", "https://")):
            raise MissingOrigin(f"{name} must be an http(s) origin, got {value!r}")
        return value
    raise MissingOrigin(
        "refusing to serve the demo: set REDWATER_DEMO_ORIGIN to the public origin "
        "(https://<service>.onrender.com). Render sets RENDER_EXTERNAL_URL by itself."
    )


def _revision() -> str:
    """The commit actually running: the host's variable first, then this checkout's HEAD."""
    given = (os.environ.get("REDWATER_REVISION")
             or os.environ.get("RENDER_GIT_COMMIT")
             or os.environ.get("RAILWAY_GIT_COMMIT_SHA"))
    if given:
        return given[:7]
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                              cwd=str(Path(__file__).resolve().parent.parent),
                              capture_output=True, text=True, timeout=5).stdout.strip() \
            or "demo-unversioned"
    except (OSError, subprocess.SubprocessError):
        return "demo-unversioned"


def build_app(site: Path, cfg: Config, user: str, password: str, public_origin: str,
              hosted: bool = False):
    """The whole stack, outermost first: sign-out, health, readiness, login, page and socket."""
    pilot = Pilot(site, cfg, public_origin=public_origin, hosted=hosted)
    # The login is a setting, not a code path: off opens the door for a public demo,
    # anything else keeps it. The turn limit is always on, because an open page spends
    # real quota whether or not a password is in front of it.
    door = BasicAuth(pilot, user, password) if auth_enabled() else pilot
    return SignOut(Readiness(HealthFirst(TurnLimit(door, turns=turn_limit(),
                                                  window_s=window_seconds(),
                                                  audio_s=audio_budget())), cfg,
                             review=not hosted)), pilot


def _preload(pilot: Pilot) -> None:
    """Load the recogniser in the background so the port opens immediately.

    A host that waits for a port before it calls a deploy healthy will give up if the
    first thing the process does is download a model.
    """
    try:
        pilot.voice.state.stt.preload()
        print("redwater demo: speech recognition ready", file=sys.stderr)
    except Exception as exc:  # missing extra, no model, no disk: the page says so
        print(f"redwater demo: speech recognition not ready "
              f"({type(exc).__name__}: {exc}). The page falls back to typed input.",
              file=sys.stderr)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--site", type=Path, default=Path("showcase"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    p.add_argument("--voice", default=os.environ.get("REDWATER_TTS", "browser"),
                   choices=("browser", "piper", "espeak"))
    p.add_argument("--model", default=os.environ.get("REDWATER_STT_MODEL", "tiny.en"))
    p.add_argument("--log", default=os.environ.get("REDWATER_LOG", "logs/pilot.jsonl"))
    args = p.parse_args(argv)
    try:
        user, password = credentials() if auth_enabled() else ("", "")
        public_origin = origin()
    except (MissingCredentials, MissingOrigin) as exc:
        print(f"redwater demo: {exc}", file=sys.stderr)
        return 2
    # Metrics and the page stamp rows with the commit that is running. Ask git each start:
    # setdefault left a stale stamp in place for the life of the process.
    os.environ["REDWATER_REVISION"] = _revision()
    os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
    cfg = Config(
        stt=os.environ.get("REDWATER_STT", "local"),
        llm=os.environ.get("REDWATER_LLM", "rules"),
        tts=args.voice,
        stt_model=args.model,
        endpoint=os.environ.get("REDWATER_ENDPOINT", "server"),
        log_path=args.log,
    )
    hosted = os.environ.get("REDWATER_DEMO_MODE", "review").strip().lower() == "hosted"
    app, pilot = build_app(args.site, cfg, user, password, public_origin, hosted=hosted)
    threading.Thread(target=_preload, args=(pilot,), daemon=True).start()
    print(f"redwater demo: {args.site} on 0.0.0.0:{args.port} for {public_origin}, "
          f"mode={'hosted' if hosted else 'review'} stt={cfg.stt} llm={cfg.llm} tts={cfg.tts}",
          file=sys.stderr)
    uvicorn.run(app, host="0.0.0.0", port=args.port, proxy_headers=True,
                ws_max_size=65536, ws_per_message_deflate=False, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
