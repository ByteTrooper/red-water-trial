"""One git worktree per task, so parallel agents get real, separate filesystems."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def _run(args: list[str], cwd: str | Path) -> str:
    done = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True)
    if done.returncode:
        # git's own words are the only useful thing here; without them a CI failure is a
        # bare "exit status 128" and nobody can tell which git rule refused the command
        raise subprocess.CalledProcessError(
            done.returncode, args, output=done.stdout,
            stderr=(done.stderr or "").strip() or "(git said nothing)")
    return done.stdout.strip()


def _run_raw(args: list[str], cwd: str | Path) -> str:
    """No stripping: git's porcelain output starts with a space for modified files."""
    return subprocess.run(args, cwd=str(cwd), check=True, capture_output=True,
                          text=True).stdout


def create(repo: str | Path, task_id: str, base: str = "HEAD") -> Path:
    """Create (or reuse) a worktree on branch agent/<task_id>. Returns its path."""
    repo = Path(repo).resolve()
    wt = repo / ".wt" / task_id
    branch = f"agent/{task_id}"
    if wt.exists():
        return wt
    wt.parent.mkdir(exist_ok=True)
    branches = _run(["git", "branch", "--list", branch], repo)
    if branches.strip():
        _run(["git", "worktree", "add", str(wt), branch], repo)
    else:
        try:
            _run(["git", "worktree", "add", "-b", branch, str(wt), base], repo)
        except subprocess.CalledProcessError as exc:
            # two workers can race for the same branch; if it now exists, use it
            if "already exists" in str(exc.stderr):
                _run(["git", "worktree", "add", str(wt), branch], repo)
            else:
                raise
    return wt


def remove(repo: str | Path, task_id: str, delete_branch: bool = False) -> None:
    repo = Path(repo).resolve()
    wt = repo / ".wt" / task_id
    if wt.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=str(repo),
                       capture_output=True, text=True)
    if delete_branch:
        subprocess.run(["git", "branch", "-D", f"agent/{task_id}"], cwd=str(repo),
                       capture_output=True, text=True)
    shutil.rmtree(wt, ignore_errors=True)


def changed_files(wt: str | Path) -> list[str]:
    # strip only the trailing newline: a leading space is part of the XY status code,
    # and stripping it shifts every path by one character
    # -uall: list files, not collapsed directories. Without it a new directory shows as
    # "docs/" and every task that creates a file in a new folder looks out of scope.
    out = _run_raw(["git", "status", "--porcelain", "-uall"], wt).rstrip("\n")
    files = []
    for line in out.splitlines():
        if len(line) > 3:
            path = line[3:].strip().strip('"')
            if " -> " in path:            # renames: take the destination
                path = path.split(" -> ", 1)[1].strip().strip('"')
            files.append(path)
    return files


def commit_all(wt: str | Path, message: str) -> str:
    _run(["git", "add", "-A"], wt)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(wt))
    if staged.returncode == 0:
        return ""
    # a machine with no global git identity cannot commit, and the harness must not
    # depend on whoever runs it having configured git
    _run(["git", "-c", "user.name=Red Water", "-c", "user.email=harness@redwater.invalid",
          "commit", "-m", message], wt)
    return _run(["git", "rev-parse", "--short", "HEAD"], wt)


def diffstat(wt: str | Path, base: str = "main") -> str:
    try:
        return _run(["git", "diff", "--stat", f"{base}...HEAD"], wt)
    except subprocess.CalledProcessError:
        return ""
