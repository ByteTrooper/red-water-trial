"""Environment for the spike: the repo's .env, then the spike's own overrides.

Keys are never written into this file or into git. `REDWATER_KEYS_FILE` (or the
default path below) points at a dotenv file outside the repo that holds them.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(extra: str | None = None) -> dict[str, str]:
    for path in [ROOT / ".env", Path(extra or os.environ.get("SPIKE_ENV", "")) if (extra or os.environ.get("SPIKE_ENV")) else None]:
        if path and path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return dict(os.environ)


def require(*names: str) -> None:
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise SystemExit(f"missing env: {', '.join(missing)}")
