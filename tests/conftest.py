"""Shared test helpers.

Ports are the interesting one. A test that boots a server on a fixed port fails when two
test runs overlap, which is exactly what happens when the agent team runs several tasks in
parallel worktrees: the queue blocked correct work because of it. Ask the OS for a free
port instead.
"""
from __future__ import annotations

import socket

import pytest


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture()
def port() -> int:
    return free_port()
