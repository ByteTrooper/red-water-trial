"""A cost per meeting has to start from the provider's own numbers.

The rules brain is local and reports nothing, which is correct: a local answer costs no
tokens and the log must not pretend it does. A hosted reply carries the usage block the
provider sent, and that is what the session writes down.
"""
import json

from redwater import personas
from redwater.brain import HostedBrain, Reply, RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.session import Session


def hosted(monkeypatch, usage):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    brain = HostedBrain(provider="groq")
    body = {"choices": [{"message": {"content": "Nothing decided yet."}}]}
    if usage is not None:
        body["usage"] = usage
    monkeypatch.setattr(brain, "_post", lambda url, payload, headers: body)
    return brain


def test_a_hosted_reply_carries_the_token_counts_it_was_sent(monkeypatch):
    brain = hosted(monkeypatch, {"prompt_tokens": 1200, "completion_tokens": 80})
    reply = brain.respond("what did we decide")
    assert reply.usage == {"in": 1200, "out": 80}
    assert reply.info()["usage"] == {"in": 1200, "out": 80}


def test_a_provider_that_reports_no_usage_records_nothing(monkeypatch):
    brain = hosted(monkeypatch, None)
    reply = brain.respond("what did we decide")
    assert reply.usage is None, "no usage block means no number, not a zero"


def test_the_session_writes_the_counts_to_the_log(monkeypatch, tmp_path):
    brain = hosted(monkeypatch, {"prompt_tokens": 900, "completion_tokens": 60})
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    session = Session(cfg, brain=brain, metrics=Metrics(cfg.log_path), mode="after")
    session.on_transcript("Red Water, what did we decide")
    path = tmp_path / "metrics.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] \
        if path.exists() else []
    token_rows = [r for r in rows if r.get("scenario") == "tokens"]
    assert token_rows, "a hosted turn must leave a token row"
    assert token_rows[-1]["tokens_in"] == 900 and token_rows[-1]["tokens_out"] == 60


def test_the_local_rules_brain_writes_no_token_row(tmp_path):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    session = Session(cfg, brain=RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")
    session.on_transcript("Red Water, what did we decide")
    path = tmp_path / "metrics.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] \
        if path.exists() else []
    assert not [r for r in rows if r.get("scenario") == "tokens"], "a local answer costs no tokens"


def test_a_reply_without_usage_is_still_a_reply(tmp_path):
    class Plain(RulesBrain):
        def respond(self, instruction, summary=None):
            return Reply("Nothing decided yet.", personas.SECRETARY)

    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    session = Session(cfg, brain=Plain(), metrics=Metrics(cfg.log_path), mode="after")
    out = session.on_transcript("Red Water, what did we decide")
    assert any(e["type"] == "speak" for e in out)
