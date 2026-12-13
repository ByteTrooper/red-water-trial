"""A one-page reverse proxy that adds the hosted demo's shared login and rewrites origin.

Chrome will not send basic-auth credentials to a page's subresources when they are given
in the URL, and the demo answers every route and the websocket behind one header. So the
browser talks plain HTTP to this proxy on loopback, and the proxy forwards to the real
host over TLS with the Authorization header, the Host and the Origin rewritten to the
host's own origin.

    python scripts/demo_login_proxy.py <target-host> <listen-port> <user-file> <password-file>

Needed because Chrome will not carry credentials embedded in a URL to a page's
subresources or its websocket, and the demo answers every route behind one basic-auth
header. Point the browser at http://127.0.0.1:<port>/ and this forwards to the real host
with the header, the Host and the Origin rewritten.
"""
from __future__ import annotations

import asyncio
import base64
import ssl
import sys
from pathlib import Path

TARGET = ""
PORT = 0
AUTH = ""
CTX = ssl.create_default_context()


async def pump(reader, writer):
    try:
        while True:
            chunk = await reader.read(65536)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle(client_reader, client_writer):
    try:
        head = await client_reader.readuntil(b"\r\n\r\n")
    except Exception:
        client_writer.close()
        return
    lines = head.decode("latin-1").split("\r\n")
    request = lines[0]
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    method, path, _ = request.split(" ", 2)

    out = [f"{method} {path} HTTP/1.1", f"Host: {TARGET}"]
    for k, v in headers.items():
        if k in ("host", "authorization", "connection"):
            continue
        if k == "origin":
            v = f"https://{TARGET}"
        if k == "referer" and "127.0.0.1" in v:
            v = v.replace(f"http://127.0.0.1:{PORT}", f"https://{TARGET}")
        out.append(f"{k}: {v}")
    out.append(f"Authorization: {AUTH}")
    out.append("Connection: close")
    head_out = ("\r\n".join(out) + "\r\n\r\n").encode("latin-1")

    try:
        up_reader, up_writer = await asyncio.open_connection(TARGET, 443, ssl=CTX,
                                                             server_hostname=TARGET)
    except Exception:
        client_writer.close()
        return
    up_writer.write(head_out)
    await up_writer.drain()
    await asyncio.gather(pump(client_reader, up_writer), pump(up_reader, client_writer))


async def main():
    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    print(f"proxy on 127.0.0.1:{PORT} -> {TARGET}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    TARGET = sys.argv[1]
    PORT = int(sys.argv[2])
    user = Path(sys.argv[3]).read_text().strip()
    password = Path(sys.argv[4]).read_text().strip()
    AUTH = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    asyncio.run(main())
