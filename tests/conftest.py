"""Shared test helpers.

Ports are the interesting one. A test that boots a server on a fixed port fails when two
test runs overlap, which is exactly what happens when the agent team runs several tasks in
parallel worktrees: the queue blocked correct work three times because of it. Asking the
OS for a free port and then binding it later is still a race, so the socket is bound first
and handed to the server, which holds it from the start.
"""
from __future__ import annotations

import socket
import threading
import time

import pytest


def bound_socket() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    return sock


def port_of(sock: socket.socket) -> int:
    return sock.getsockname()[1]


def serve(app, sock: socket.socket):
    """Run uvicorn on a socket we already hold, so nothing else can take the port."""
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1",
                                           port=port_of(sock), log_level="error"))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server
        time.sleep(0.05)
    raise RuntimeError("server did not start")


@pytest.fixture()
def served_app():
    """(app_factory, start) helper: start() returns (server, port)."""
    import socket as _socket

    servers = []

    def start(app):
        sock = bound_socket()
        servers.append(serve(app, sock))
        return servers[-1], port_of(sock)

    yield start
    for server in servers:
        server.should_exit = True
    _socket  # keep the import used for type clarity in the docstring above
