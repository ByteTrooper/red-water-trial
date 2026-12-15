"""Serve the showcase and voice socket on a single loopback origin."""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import os
import re
import time
from html import escape
from pathlib import Path

import uvicorn
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse

from redwater.access import Access
from redwater.config import Config
from redwater.server import create_app

ASSET = re.compile(r'(?:src|href|data-src)="((?:css|js|img|samples)/[\w.-]+\.(?:css|js|svg|png|jpg|wav))"')
LOOPBACK = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?")


def instance_line(cfg: Config, hosted: bool) -> str:
    """Which instance this is, and where the audio goes. The hosted one must not borrow
    the local-only wording: it sends audio and text to named third parties."""
    if not hosted:
        return ("Local-only review. Audio and text stay on this server: recognition, replies "
                "and voice all run here, and nothing is sent to a third party.")
    stt = {"deepgram": "Deepgram", "sarvam": "Sarvam"}.get(cfg.stt, cfg.stt)
    provider = os.environ.get("REDWATER_HOSTED_PROVIDER", "groq")
    brain = ("a hosted model" if cfg.llm == "hosted" else cfg.llm) + (
        f" ({provider})" if cfg.llm == "hosted" else "")
    tts = {"sarvam": "Sarvam", "sarvam_stream": "Sarvam", "elevenlabs": "ElevenLabs",
           "browser": "your browser", "piper": "this server", "espeak": "this server"}.get(
        cfg.tts, cfg.tts)
    return (f"Hosted demo. Audio and text leave this server: recognition by {stt}, "
            f"replies by {brain}, voice by {tts}. Calls are billed to the trial's free tiers; "
            "the panel below names every option and its cost.")


def mic_disclosure(cfg: Config) -> str:
    """First-use reminder on the hosted site, accounting for the configured providers."""
    stt = {"deepgram": "Deepgram", "sarvam": "Sarvam"}.get(cfg.stt)
    tts = {"sarvam": "Sarvam", "sarvam_stream": "Sarvam", "elevenlabs": "ElevenLabs"}.get(cfg.tts)
    note = "Use fictional details only. Room speech goes to the voice server before the wake phrase"
    if stt:
        note += f" and to {stt} for transcription"
    note += "."
    if cfg.llm == "hosted":
        provider = {"groq": "Groq", "sarvam": "Sarvam"}.get(
            os.environ.get("REDWATER_HOSTED_PROVIDER", "groq"), "the hosted model provider")
        note += f" The hosted model can send requests and recent meeting text to {provider}."
    if tts:
        note += f" Reply text goes to {tts} for speech."
    return note


def page(site: Path, mode: str):
    html = (site / "index-codex.html").read_text(encoding="utf-8")
    if mode != "local":
        html = re.sub(r"<!-- local:start -->.*?<!-- local:end -->", "", html, flags=re.S)
    html = html.replace("<head>", f'<head><meta name="redwater-runtime" content="{mode}">', 1)
    # The page states the revision it was built from. Reading that from the running
    # server keeps it true, where a hand-typed commit only gets staler.
    html = html.replace("__REDWATER_REVISION__", os.environ.get("REDWATER_REVISION", "unknown"))
    required = {*ASSET.findall(html), "js/mic-worklet.js", "img/enclosure_assembly.png"}
    assets = {}
    for name in required:
        path = (site / name).resolve(strict=True)
        if not path.is_file() or not path.is_relative_to(site.resolve()):
            raise ValueError(f"Missing or invalid static asset: {name}")
        assets["/" + name] = path
    hashes = []
    for inline in re.findall(r"<script>(.*?)</script>", html, re.S):
        digest = hashlib.sha256(inline.encode()).digest()
        hashes.append("'sha256-" + base64.b64encode(digest).decode() + "'")
    return html, assets, " ".join(hashes)


# Room for the presenter and a few reviewers on one link, without removing the global ceiling.
SHARED_DEMO_SOCKETS = 4
REVIEWER_SOCKETS = 2
TOTAL_SOCKETS = 8
SHARED_IDLE_SECONDS = 120
BUSY_CLOSE_CODE = 1013
# how long a refused socket stays open, so the client sees it open and then sees why it closed
BUSY_GRACE_S = 0.25
IDLE_CLOSE_CODE = 4001


class SharedReviewer:
    """The one identity a shared-login deployment has.

    Review mode expects a reviewer on the socket scope. With one shared credential there
    is exactly one. It has a shared-demo cap and an idle timeout as well as the
    shared frame, message size and lifetime limits.
    """

    subject = "demo"

    def __init__(self, lifetime_s: float = 1800.0):
        self.expires = time.time() + lifetime_s


class Pilot:
    def __init__(self, site: Path, cfg: Config, access: Access | None = None,
                 public_origin: str | None = None, hosted: bool = False):
        if access is not None and public_origin is not None:
            raise ValueError("Pick one: a Cloudflare Access identity, or one shared login.")
        self.access = access
        self.public_origin = public_origin.rstrip("/") if public_origin else None
        self.hosted = bool(hosted and self.public_origin)
        review = (access is not None or self.public_origin is not None) and not self.hosted
        self.mode = "review" if review else ("hosted" if self.hosted else "local")
        self.html, self.assets, hashes = page(site, self.mode)
        self.html = self.html.replace("__REDWATER_INSTANCE__", instance_line(cfg, self.hosted))
        self.html = self.html.replace(
            "__REDWATER_MIC_DISCLOSURE__", escape(mic_disclosure(cfg)) if self.hosted else "")
        if self.public_origin:
            # The page's sign-out link points at Cloudflare Access, which is not in front
            # of a shared-login deployment. Ours asks for the password again.
            self.html = self.html.replace('href="/cdn-cgi/access/logout"', 'href="/logout"')
        self.voice = create_app(cfg, review=review)
        self.connected: dict[str, int] = {}
        # Loom's Chrome extension injects its recorder from
        # chrome-extension://liecbddmkiiihnedobmlmillhodjkdmb and talks to loom.com, so the
        # page has to name both in frame-src, connect-src and img-src for the extension to
        # work here. Everything else, including script-src, is unchanged.
        self.policy = (
            "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
            "img-src 'self' data: blob: https://*.loom.com; "
            "style-src 'self' 'unsafe-inline'; form-action 'self'; "
            f"script-src 'self' {hashes}; worker-src 'self'; "
            "media-src 'self' blob:; "
            "frame-src 'self' chrome-extension: "
            "chrome-extension://liecbddmkiiihnedobmlmillhodjkdmb https://*.loom.com; "
            "connect-src 'self' https://*.loom.com"
        )
        if access:
            self.policy += " " + access.origin.replace("https://", "wss://")
        elif self.public_origin:
            self.policy += " " + self.public_origin.replace(
                "https://", "wss://").replace("http://", "ws://")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.voice(scope, receive, send)
        headers = Headers(scope=scope)
        ws = scope["type"] == "websocket"
        path = scope["path"]
        host = headers.get("host", "")

        async def secure(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["Content-Security-Policy"] = self.policy
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                # Loom's extension injects its camera and microphone frame from
                # chrome-extension://, an origin no narrower allowlist can name, so both
                # devices are open to every origin while this demo is being recorded.
                # Geolocation stays closed, and the CSP and other headers are untouched.
                h["Permissions-Policy"] = "camera=*, geolocation=(), microphone=*"
                h["Cache-Control"] = "private, no-store"
            await send(message)

        async def deny(code=403):
            if ws:
                await send({"type": "websocket.close", "code": 1008})
            else:
                await PlainTextResponse("Unavailable", status_code=code)(scope, receive, secure)

        if self.access:
            origin = self.access.origin
            if "https://" + host != origin:
                return await deny()
        elif self.public_origin:
            # One exact host, taken from the host's own public URL. The scheme comes from
            # that URL rather than the request, because the platform terminates TLS.
            origin = self.public_origin
            if host != self.public_origin.split("://", 1)[-1]:
                return await deny()
        else:
            if not LOOPBACK.fullmatch(host):
                return await deny()
            origin = "http://" + host
        if ws and (path != "/ws" or headers.getlist("origin") != [origin]):
            return await deny()
        if self.access:
            assertions = headers.getlist("cf-access-jwt-assertion")
            if len(assertions) != 1:
                return await deny()
            identity = await asyncio.to_thread(self.access.verify, assertions[0])
            if identity is None or identity.expires <= time.time():
                return await deny()
            if ws:
                return await self._review_socket(scope, receive, send, identity)
        elif self.public_origin and ws:
            return await self._review_socket(scope, receive, send, SharedReviewer())
        if ws:
            return await self.voice(scope, receive, send)
        if scope["method"] not in ("HEAD", "GET"):
            return await deny(405)
        if path == "/":
            return await HTMLResponse(self.html)(scope, receive, secure)
        if path in self.assets:
            return await FileResponse(self.assets[path])(scope, receive, secure)
        if path in ("/brain", "/providers") or (not self.access and path in (
                "/health", "/metrics/raw", "/metrics/summary", "/device/", "/pilot",
                "/static/app.js", "/static/styles.css")):
            # `/pilot` is the device page the local build serves at `/`: the landing page
            # makes the case, this one shows the thing working. The older `/device/` name
            # stays, so a link written before today keeps working.
            if path in ("/device/", "/pilot"):
                scope = {**scope, "path": "/", "raw_path": b"/"}
            return await self.voice(scope, receive, secure)
        return await deny(404)

    async def _review_socket(self, scope, receive, send, identity):
        who = identity.subject
        shared = isinstance(identity, SharedReviewer)
        limit = SHARED_DEMO_SOCKETS if shared else REVIEWER_SOCKETS
        if self.connected.get(who, 0) >= limit or sum(self.connected.values()) >= TOTAL_SOCKETS:
            # The caller has already passed authentication and origin checks. Accept only
            # to deliver a browser-readable busy close, not to start an app session.
            await receive()
            await send({"type": "websocket.accept"})
            # Hold the refused socket open for a moment before closing it. A close sent in
            # the same breath as the accept reaches a browser as an abnormal 1006 with no
            # reason, which is the unreadable state this branch exists to prevent.
            await asyncio.sleep(BUSY_GRACE_S)
            await send({"type": "websocket.close", "code": BUSY_CLOSE_CODE, "reason": "Demo busy"})
            return
        self.connected[who] = self.connected.get(who, 0) + 1
        until = min(identity.expires - time.time(), 1800)
        # Allow brief bursts of 32 ms frames. Enforce limits after the HTTP upgrade.
        budget, last = 256.0, time.monotonic()

        async def limited():
            nonlocal budget, last
            try:
                message = await asyncio.wait_for(receive(), SHARED_IDLE_SECONDS) if shared else await receive()
            except asyncio.TimeoutError:
                await send({"type": "websocket.close", "code": IDLE_CLOSE_CODE, "reason": "Session idle"})
                return {"type": "websocket.disconnect", "code": IDLE_CLOSE_CODE}
            if message["type"] == "websocket.receive":
                now = time.monotonic()
                budget = min(256.0, budget + (now - last) * 160) - 1
                last = now
                if budget < 0 or len(message.get("text", "")) > 16384 or "bytes" in message:
                    await send({"type": "websocket.close", "code": 1008})
                    return {"type": "websocket.disconnect", "code": 1008}
            return message

        try:
            await asyncio.wait_for(self.voice({**scope, "reviewer": who}, limited, send), until)
        except asyncio.TimeoutError:
            await send({"type": "websocket.close", "code": 1008, "reason": "Sign in again"})
        finally:
            self.connected[who] -= 1
            if not self.connected[who]:
                del self.connected[who]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--site", type=Path, required=True)
    p.add_argument("--port", type=int, default=8795)
    p.add_argument("--review", action="store_true", help="Require Access identity on all routes")
    p.add_argument("--voice", choices=("browser", "piper", "espeak"), default="espeak")
    p.add_argument("--model", default="tiny.en")
    p.add_argument("--log", default="logs/pilot.jsonl")
    args = p.parse_args()
    access = Access.from_env() if args.review else None
    os.environ.setdefault("REDWATER_REVISION", "pilot-unversioned")
    os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
    cfg = Config(stt_model=args.model, tts=args.voice, log_path=args.log)
    app = Pilot(args.site, cfg, access)
    app.voice.state.stt.preload()
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False,
                ws_max_size=65536, ws_per_message_deflate=False, access_log=False)


if __name__ == "__main__":
    main()
