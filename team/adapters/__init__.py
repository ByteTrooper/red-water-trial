from .base import Adapter, Result  # noqa: F401
from .stub import StubAdapter  # noqa: F401

__all__ = ["Adapter", "Result", "StubAdapter", "get_adapter"]


def get_adapter(name: str, **kw):
    if name == "stub":
        return StubAdapter()
    if name == "cli":
        from .cli import CliAdapter

        return CliAdapter(**kw)
    if name == "openai":
        from .openai import OpenAiAdapter

        return OpenAiAdapter(**kw)
    raise ValueError(f"unknown adapter {name!r}: use 'stub', 'cli' or 'openai'")
