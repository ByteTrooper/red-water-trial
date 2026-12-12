from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Result:
    ok: bool
    summary: str
    log: str = ""
    files_changed: list[str] = field(default_factory=list)
    commit: str = ""


class Adapter:
    name = "base"
    worker = "worker"

    def run(self, role: str, task: dict, prompt: str, workdir: Path, timeout: int = 1800) -> Result:
        raise NotImplementedError
