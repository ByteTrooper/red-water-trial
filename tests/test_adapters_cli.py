"""The CLI adapter must hand the prompt to the worker as text, not as a shell snippet.

The default templates read the prompt file with `$(cat {prompt_file})`. When the command
was split with shlex and handed to subprocess without a shell, the worker received the
literal string `$(cat /tmp/agent.md)` and never saw its task. These tests pin the argv the
worker actually gets.
"""
from pathlib import Path

from team.adapters.cli import DEFAULT_CMDS, CliAdapter

FAKE = """#!/bin/bash
printf '%s\\n' "$#" > "$(dirname "$0")/argc"
for a in "$@"; do printf '%s\\0' "$a" >> "$(dirname "$0")/argv"; done
exit 0
"""


def _agent(tmp_path: Path) -> Path:
    path = tmp_path / "fake_agent.sh"
    path.write_text(FAKE)
    path.chmod(0o755)
    return path


def _argv(tmp_path: Path) -> list[str]:
    raw = (tmp_path / "argv").read_bytes()
    return [part.decode() for part in raw.split(b"\0")[:-1]]


def test_prompt_arrives_as_one_argument_not_a_shell_snippet(tmp_path):
    agent = _agent(tmp_path)
    prompt = "TASK 7: create notes/hello.txt\nsecond line of the prompt\n"
    adapter = CliAdapter(cmd=f'{agent} -p "$(cat {{prompt_file}})"')
    result = adapter.run("worker", {}, prompt, tmp_path)
    assert result.ok, result.log
    assert _argv(tmp_path) == ["-p", prompt.strip()], "the worker got the prompt text, whole"
    assert not any("$(cat" in a for a in _argv(tmp_path))


def test_every_default_template_reaches_the_worker_intact(tmp_path):
    """The shipped templates are the ones people run; each must arrive expanded and whole."""
    for name, template in DEFAULT_CMDS.items():
        work = tmp_path / name
        work.mkdir()
        agent = _agent(work)
        cmd = template.replace("claude", str(agent), 1).replace("codex", str(agent), 1)
        cmd = cmd.replace("aider", str(agent), 1).replace("{workdir}", str(work))
        adapter = CliAdapter(cmd=cmd, agent=name)
        prompt = "TASK 1: touch a file\n"
        result = adapter.run("worker", {}, prompt, work)
        assert result.ok, (name, result.log)
        argv = _argv(work)
        assert not any("$(cat" in a for a in argv), (name, argv)
        if "$(cat" in template:
            # the template reads the prompt file itself: the text must arrive expanded
            assert prompt.strip() in argv, (name, argv)
        else:
            # aider takes the file by path, so the prompt travels in the file
            given = [a for a in argv if a.endswith(".md")]
            assert given and Path(given[0]).read_text() == prompt, (name, argv)
