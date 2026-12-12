"""Wrap any agent CLI as the worker.

The command template gets {prompt_file} and {workdir} substituted, so this works
with the tools people already use:

    claude  : claude -p "$(cat {prompt_file})" --permission-mode acceptEdits
    codex   : codex exec --cd {workdir} "$(cat {prompt_file})"
    aider   : aider --message-file {prompt_file} --yes

Set TEAM_AGENT_CMD to override. The adapter never parses model output for
correctness: it asks git what changed and lets the self-check decide.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
from pathlib import Path

from .base import Adapter, Result

DEFAULT_CMDS = {
    "claude": 'claude -p "$(cat {prompt_file})" --permission-mode acceptEdits',
    "codex": 'codex exec --cd {workdir} "$(cat {prompt_file})"',
    "aider": "aider --message-file {prompt_file} --yes --no-auto-commits",
}


class CliAdapter(Adapter):
    name = "cli"
    worker = "external CLI (cli adapter)"

    def __init__(self, cmd: str | None = None, agent: str | None = None):
        self.agent = agent or os.environ.get("TEAM_AGENT", "claude")
        self.cmd = cmd or os.environ.get("TEAM_AGENT_CMD") or DEFAULT_CMDS.get(self.agent)
        if not self.cmd:
            raise ValueError(f"no command for agent {self.agent!r}; set TEAM_AGENT_CMD")

    def binary(self) -> str:
        """The executable this adapter will call, for the preflight check."""
        if not self.cmd:
            return ""
        probe = self.cmd.format(prompt_file="/dev/null", workdir=".")
        parts = shlex.split(probe)
        return parts[0] if parts else ""

    def run(self, role: str, task: dict, prompt: str, workdir: Path, timeout: int = 1800) -> Result:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write(prompt)
            prompt_file = fh.name
        # Quoted and run through bash: the default templates use $(cat ...), which
        # needs a shell to expand. Without one the worker got the literal text.
        cmd = self.cmd.format(prompt_file=shlex.quote(prompt_file), workdir=shlex.quote(str(workdir)))
        try:
            proc = subprocess.run(["bash", "-c", cmd], cwd=str(workdir), capture_output=True,
                                  text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return Result(False, f"agent timed out after {timeout}s", "")
        except OSError as exc:
            return Result(False, f"could not run bash ({exc.strerror})", "")
        log = f"$ {cmd}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
        if proc.returncode == 127:
            return Result(False, f"could not run {self.binary()!r}: install it, or point "
                                 "TEAM_AGENT_CMD at the command that runs your worker", log)
        ok = proc.returncode == 0
        return Result(ok, f"agent exit {proc.returncode}", log)
