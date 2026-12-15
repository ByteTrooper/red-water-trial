"""One shared login in front of the hosted demo.

The pilot already has two ways to run: loopback only (a laptop, nobody else can reach
it) and Cloudflare Access (the private review, with a real identity per reviewer).
This is the third: a free host and one shared credential that can be handed to
somebody in a message.

It is a door, not authentication. Everyone who has the password is the same person,
there is no per-reviewer identity and no way to revoke one reviewer without changing
the password for all of them. docs/DEPLOY-RUNBOOK.md says that in plain words next to
the deployment steps, so nobody mistakes this for real auth.

Nothing here reads a default. If the environment is missing either half of the
credential, the app refuses to start rather than serve the demo unprotected.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import os
import secrets
import threading
import time

REALM = "Red Water demo"
USER_VAR = "REDWATER_DEMO_USER"
PASSWORD_VAR = "REDWATER_DEMO_PASSWORD"
AUTH_VAR = "REDWATER_DEMO_AUTH"
TURNS_VAR = "REDWATER_RATE_LIMIT_TURNS"
WINDOW_VAR = "REDWATER_RATE_LIMIT_WINDOW"
# A wrong guess costs a second. Cheap, stateless, and enough to make guessing the
# password over the internet pointless rather than merely rude.
FAILURE_DELAY_S = 1.0


class MissingCredentials(RuntimeError):
    """The host is not configured, so there is nothing safe to serve."""


def credentials(environ=None) -> tuple[str, str]:
    env = os.environ if environ is None else environ
    user = env.get(USER_VAR, "")
    password = env.get(PASSWORD_VAR, "")
    missing = [name for name, value in ((USER_VAR, user), (PASSWORD_VAR, password)) if not value]
    if missing:
        raise MissingCredentials(
            "refusing to serve the demo: set " + " and ".join(missing)
            + " in the host's environment (see docs/DEPLOY-RUNBOOK.md). "
            "There is deliberately no default."
        )
    return user, password


def auth_enabled(environ=None) -> bool:
    """The shared login is on unless the environment opens the door.

    One setting, no code change: the demo can be handed out openly and closed again
    by setting REDWATER_DEMO_AUTH=off and back to anything else. Off is the only way
    to open it, so a typo or a missing variable keeps the login rather than dropping it.
    """
    env = os.environ if environ is None else environ
    return env.get(AUTH_VAR, "on").strip().lower() not in ("off", "open", "none", "0", "false", "no")


def turn_limit(environ=None) -> int:
    """Turns one address may spend per window. An explicit 0 turns the ceiling off.

    A negative or unreadable value is a typo, and a typo must not remove the ceiling:
    it falls back to the default, which is the safe direction for the one setting that
    stands between an open page and somebody's keys.
    """
    env = os.environ if environ is None else environ
    try:
        value = int(env.get(TURNS_VAR, "60"))
    except ValueError:
        return 60
    return value if value >= 0 else 60


def window_seconds(environ=None) -> float:
    env = os.environ if environ is None else environ
    try:
        return max(60.0, float(env.get(WINDOW_VAR, "3600")))
    except ValueError:
        return 3600.0


AUDIO_VAR = "REDWATER_RATE_LIMIT_AUDIO"


def audio_budget(environ=None) -> float:
    """Seconds of audio one address may send per window.

    Recognition is billed by the audio minute, and it is the one cost a typed ceiling
    does not touch: a client that streams a microphone spends it without ever sending a
    `text` message. A negative or unreadable value falls back to the default, the same
    way the turn ceiling does.
    """
    env = os.environ if environ is None else environ
    try:
        value = float(env.get(AUDIO_VAR, "300"))
    except ValueError:
        return 300.0
    return value if value >= 0 else 300.0


DAILY_VAR = "REDWATER_DAILY_TURNS"


def daily_turns(environ=None) -> int:
    """Paid answers the whole demo may spend in a day, across every address.

    The hourly ceilings stop one address; this stops a link that travelled. Two hundred
    is the number the balance supports: Sarvam's speech is the only line that can run out,
    at about forty-five paise a turn, so two hundred a day is roughly six days of
    worst-case burn on what is left, and no honest panel reaches it.
    """
    env = os.environ if environ is None else environ
    try:
        value = int(env.get(DAILY_VAR, "200"))
    except ValueError:
        return 200
    return value if value >= 0 else 200


class TurnLimit:
    """A per-address ceiling on what can spend the keys: turns and audio seconds.

    A `text` message and a `speech_end` are one turn each, because both are followed by
    a model call. Audio is counted separately, by the second, because recognition is
    billed by the minute and a client that streams a microphone never sends a `text`
    message - a typed-only ceiling leaves that path open.

    Over either ceiling the page is told why in a frame it renders, and the turn is
    dropped rather than queued. A silent hang reads as a broken demo, which is worse
    than a plain sentence saying to come back later.
    """

    def __init__(self, app, turns: int = 60, window_s: float = 3600.0, clock=time.monotonic,
                 audio_s: float = 300.0, daily: int = 200):
        self.app = app
        self.turns = turns
        self.window_s = window_s
        self.clock = clock
        self.audio_s = audio_s
        self.daily = daily
        self._day: str | None = None
        self._day_turns = 0
        self._day_lock = threading.Lock()
        self.seen: dict[str, list[float]] = {}
        self.audio: dict[str, list[tuple[float, float]]] = {}

    @staticmethod
    def client(scope) -> str:
        peer = scope.get("client") or ("unknown", 0)
        return str(peer[0])

    def spent_audio(self, who: str) -> float:
        """Seconds of audio counted for `who` inside the window."""
        now = self.clock()
        self.audio[who] = [(t, sec) for t, sec in self.audio.get(who, []) if now - t < self.window_s]
        return round(sum(sec for _, sec in self.audio[who]), 1)

    def spend_audio(self, who: str, seconds: float) -> tuple[bool, int]:
        """Count `seconds` of audio for `who`, or say how long to wait."""
        used = self.spent_audio(who)
        if self.audio_s and used + seconds > self.audio_s:
            oldest = self.audio[who][0][0] if self.audio[who] else self.clock()
            wait = max(1, int((self.window_s - (self.clock() - oldest)) / 60) + 1)
            return False, wait
        self.audio.setdefault(who, []).append((self.clock(), seconds))
        return True, 0

    @staticmethod
    def seconds_of_audio(pcm_b64: str) -> float:
        """A frame is base64 of int16 mono at 16 kHz, which is what the page sends."""
        try:
            return max(0.0, len(base64.b64decode(pcm_b64 + "===")) / 2 / 16000)
        except (binascii.Error, ValueError, TypeError):
            return 0.0

    def take(self, who: str) -> tuple[bool, int]:
        """Count one turn for `who`, or say how long to wait. Never raises.

        A wait of 0 means the day's allowance is spent rather than the hour's.
        """
        now = self.clock()
        if self.daily and self.day_spent():
            return False, 0
        recent = [t for t in self.seen.get(who, []) if now - t < self.window_s]
        if self.turns and len(recent) >= self.turns:
            self.seen[who] = recent
            return False, max(1, int((self.window_s - (now - recent[0])) / 60) + 1)
        recent.append(now)
        self.seen[who] = recent
        self.spend_day()
        return True, 0

    def day_spent(self) -> bool:
        """True when the whole demo has spent its paid answers for today."""
        today = time.strftime("%Y-%m-%d")
        with self._day_lock:
            if self._day != today:
                self._day, self._day_turns = today, 0
            return bool(self.daily) and self._day_turns >= self.daily

    def spend_day(self) -> None:
        with self._day_lock:
            self._day_turns += 1

    def turn_message(self, wait: int) -> str:
        """What a person reads when the paid answers are used up. It has to be usable.

        The turn is still answered, from the built-in rules and the browser's own voice,
        which cost nothing - so the sentence says what still works instead of asking them
        to come back later.
        """
        if wait:
            return (f"This demo pays for {self.turns} answers an hour from one address, and that "
                    f"is used up. Your next answers come from the built-in rules and your "
                    f"browser's voice, which cost nothing. The paid ones return in about "
                    f"{wait} minute{'s' if wait != 1 else ''}.")
        return ("This demo has spent today's paid answers. From here they come from the "
                "built-in rules and your browser's voice, which cost nothing. The paid ones "
                "reset tomorrow.")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "websocket" or (not self.turns and not self.audio_s):
            return await self.app(scope, receive, send)
        who = self.client(scope)

        async def limited():
            message = await receive()
            if message.get("type") != "websocket.receive" or "text" not in message:
                return message
            try:
                data = json.loads(message["text"])
            except (TypeError, ValueError):
                return message
            if not isinstance(data, dict):
                return message
            kind = data.get("type")
            if kind == "audio":
                allowed, wait = self.spend_audio(who, self.seconds_of_audio(data.get("pcm", "")))
                if allowed:
                    return message
                await send({"type": "websocket.send", "text": json.dumps({
                    "type": "limited", "free": False,
                    "text": (f"This demo allows {int(self.audio_s / 60)} minutes of audio an hour "
                             f"from one address, and that is used up. The microphone is paused "
                             f"for about {wait} minute{'s' if wait != 1 else ''}; typing still "
                             f"works and the answers still come back.")})})
                return {"type": "websocket.receive", "text": json.dumps({"type": "noop"})}
            if kind not in ("text", "speech_end"):
                return message
            allowed, wait = self.take(who)
            if allowed:
                return message
            # Out of paid answers: say so, and answer the turn anyway from the built-in
            # rules and the browser's own voice, which cost nothing. A reviewer who is
            # told what still works keeps going; one who is told to come back later stops.
            await send({"type": "websocket.send", "text": json.dumps({
                "type": "limited", "free": True, "text": self.turn_message(wait)})})
            data["free"] = True
            return {"type": "websocket.receive", "text": json.dumps(data)}

        await self.app(scope, receive=limited, send=send)


class BasicAuth:
    """Wrap an ASGI app so every HTTP route and websocket needs the shared login."""

    def __init__(self, app, user: str, password: str):
        self.app = app
        self.user = user
        self.password = password

    def allowed(self, headers) -> bool:
        raw = None
        for name, value in headers:
            if name == b"authorization":
                raw = value
        if not raw or raw[:6].lower() != b"basic ":
            return False
        try:
            decoded = base64.b64decode(raw[6:].strip(), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            return False
        name, sep, password = decoded.partition(":")
        if not sep:
            return False
        # Compare both halves every time, so a wrong name and a wrong password take
        # the same work and neither leaks which one was wrong.
        user_ok = secrets.compare_digest(name.encode(), self.user.encode())
        password_ok = secrets.compare_digest(password.encode(), self.password.encode())
        return user_ok and password_ok

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if self.allowed(scope["headers"]):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        await asyncio.sleep(FAILURE_DELAY_S)
        body = b"Red Water demo: sign in with the demo user and password.\n"
        await send({"type": "http.response.start", "status": 401, "headers": [
            (b"content-type", b"text/plain; charset=utf-8"),
            (b"www-authenticate", b'Basic realm="' + REALM.encode() + b'", charset="UTF-8"'),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]})
        await send({"type": "http.response.body", "body": body})


class HealthFirst:
    """Answer the health check before the login, and nothing else.

    A keep-awake ping cannot carry a credential without the password being copied
    into a third-party service, so /health is the one path that answers without the
    login. It says nothing: no version, no commit, no configuration.
    """

    def __init__(self, app, path: str = "/health"):
        self.app = app
        self.path = path

    async def __call__(self, scope, receive, send):
        if (scope["type"] == "http" and scope["path"] == self.path
                and scope["method"] in ("GET", "HEAD")):
            body = json.dumps({"status": "ok"}).encode()
            await send({"type": "http.response.start", "status": 200, "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
            ]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)


class SignOut:
    """Make the page's sign-out link work without Cloudflare Access.

    Basic auth has no server-side session to end: the browser keeps the credential
    and re-sends it. Answering with a fresh challenge is the closest honest thing,
    and the page says the login is shared rather than personal.
    """

    def __init__(self, app, path: str = "/logout"):
        self.app = app
        self.path = path

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == self.path:
            body = (b"Signed out. This demo uses one shared login, so closing the tab "
                    b"is what actually ends the session.\n")
            await send({"type": "http.response.start", "status": 401, "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"www-authenticate", b'Basic realm="' + REALM.encode() + b'", charset="UTF-8"'),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
            ]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)

class Readiness:
    """Say whether this instance can actually serve a turn, and what it would use.

    /health is a liveness ping: Render restarts a service whose health check fails, so it
    must not fail because a third-party provider is down. This is the honest one, and it
    is deliberately a separate path: it answers with the recogniser, the voice and the
    brain the server is configured to use, each with the provider's own reason when it
    cannot run, and a status that says degraded instead of pretending.
    """

    def __init__(self, app, cfg, review: bool = False, path: str = "/ready"):
        self.app = app
        self.cfg = cfg
        self.review = review
        self.path = path

    def report(self) -> tuple[bool, dict]:
        from redwater import providers

        wanted = {"recogniser": ("stt", self.cfg.stt), "voice": ("tts", self.cfg.tts),
                  "brain": ("brain", self.cfg.llm)}
        # What each check can prove, stated per component. A key being present is not the
        # same as the provider answering: a quota-exhausted model has a key and still fails
        # every turn, so nothing here claims a turn has been proven to work.
        proves = {"stt": "the package or key this recogniser needs is present",
                  "tts": "the package, binary or key this voice needs is present",
                  "brain": "the key this model needs is present; it does not prove the "
                           "provider answers, which `make providers` does"}
        from redwater.tts import Tts

        components = {}
        for name, (family, identifier) in wanted.items():
            reason = providers.reason_for(family, identifier, self.review)
            if family == "tts" and identifier not in Tts.KINDS:
                # a name this build does not have is a configuration error: the server is
                # speaking with the browser voice, and calling that ready hides the typo
                reason = (f"REDWATER_TTS={identifier!r} is not a voice this build has "
                          f"({', '.join(Tts.KINDS)}); the browser voice is speaking instead")
            components[name] = {"id": identifier, "ok": reason is None, "reason": reason or "",
                                "proves": proves[family], "verified_by_call": False}
        ready = all(c["ok"] for c in components.values())
        return ready, {"status": "ready" if ready else "degraded", "components": components,
                       "liveness": "/health answers whether the process is up",
                       "what_this_proves": "each component has what it needs to be tried; "
                                           "no provider has been called. `make providers` is "
                                           "the check that a model answers."}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != self.path or scope["method"] not in ("GET", "HEAD"):
            return await self.app(scope, receive, send)
        ready, body = self.report()
        raw = json.dumps(body).encode()
        await send({"type": "http.response.start", "status": 200 if ready else 503,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(raw)).encode()),
                                (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": raw})
