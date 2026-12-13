"""A reply that is spoken while it is still being written.

Three promises are tested here, because they are the ones the change could break:

  * the rules brain still produces exactly one sentence and the same events as before
  * a streamed reply is split at sentence boundaries and spoken in order
  * a cut-in stops the generator, so nothing written after it is ever spoken
"""
from __future__ import annotations

from redwater import personas
from redwater.brain import Chunk, RulesBrain
from redwater.config import Config
from redwater.metrics import Metrics
from redwater.replay import speech_burst
from redwater.session import INTERRUPTED, SPEAKING, Session


class PieceBrain(RulesBrain):
    """A brain that hands back a reply in pieces, like a model streaming tokens."""

    def __init__(self, pieces):
        super().__init__()
        self.pieces = pieces
        self.done = False

    def stream(self, instruction, summary=None):
        for piece in self.pieces:
            if self.done:          # the generator must stop when it is told to
                return
            yield Chunk(piece, personas.SECRETARY, {"engine": "piece", "used": "piece"})
        yield Chunk("", personas.SECRETARY, {"engine": "piece", "used": "piece"}, final=True)


def build(tmp_path, brain=None):
    cfg = Config(log_path=str(tmp_path / "metrics.jsonl"))
    return Session(cfg, brain=brain or RulesBrain(), metrics=Metrics(cfg.log_path), mode="after")


def drain(turn):
    return [batch for batch in turn]


def spoken(batches):
    return [e["text"] for batch in batches for e in batch if e["type"] == "speak"]


def test_the_rules_brain_still_speaks_one_sentence(tmp_path):
    """No key, no stream: the events are the ones the device produced before streaming."""
    session = build(tmp_path)
    session.brain.observe("Ana", "We decided to ship the narrow slice on Friday.")
    plain = session.on_transcript("Red Water, what did we decide?")
    assert [e["type"] for e in plain] == ["wake", "thinking", "speak"]

    fresh = build(tmp_path)
    fresh.brain.observe("Ana", "We decided to ship the narrow slice on Friday.")
    batches = drain(fresh.on_transcript_stream("Red Water, what did we decide?"))
    kinds = [e["type"] for batch in batches for e in batch]
    assert kinds == ["wake", "thinking", "speak", "speak_done"]
    assert len(spoken(batches)) == 1, "the rules reply is one sentence, exactly as before"


def test_a_streamed_reply_is_spoken_one_sentence_at_a_time(tmp_path):
    brain = PieceBrain(["The launch moved to ", "January. ", "Ana owns the pricing page. ",
                        "The quote is unsigned."])
    session = build(tmp_path, brain)
    batches = drain(session.on_transcript_stream("Red Water, give me the decisions"))

    said = spoken(batches)
    assert said == ["The launch moved to January.",
                    "Ana owns the pricing page.",
                    "The quote is unsigned."], said
    assert session.state == SPEAKING
    assert session.pending.reply_text == " ".join(said)
    seqs = [e["seq"] for batch in batches for e in batch if e["type"] == "speak"]
    assert seqs == [0, 1, 2]
    more = [e.get("more") for batch in batches for e in batch if e["type"] == "speak"]
    assert more == [False, True, True], "only the first sentence opens the speaker"


def test_the_first_sentence_does_not_wait_for_the_last_word(tmp_path):
    """The point of the change: speech starts on sentence one, not on the full reply."""
    brain = PieceBrain(["We decided to move the launch. ", "Then nothing else happened."])
    session = build(tmp_path, brain)
    turn = session.on_transcript_stream("Red Water, what did we decide")
    next(turn)
    second = next(turn)
    assert [e["type"] for e in second] == ["speak"]
    assert second[0]["text"] == "We decided to move the launch."


def test_a_cut_in_stops_the_generator_and_speaks_nothing_more(tmp_path):
    brain = PieceBrain(["First sentence is here. ", "Second sentence. ", "Third sentence."])
    session = build(tmp_path, brain)
    turn = session.on_transcript_stream("Red Water, summarise the meeting")
    opening = next(turn)                     # wake + thinking arrive together
    spoke = next(turn)                       # sentence one is being spoken
    assert [e["type"] for e in opening] == ["wake", "thinking"]
    assert spoke[0]["text"] == "First sentence is here."

    stop = []
    for _ in range(6):
        stop += session.on_frame(speech_burst(16000, 20, 0.3), playing=True, t_ms=100)
    assert any(e["type"] == "stop" for e in stop)
    assert session.state == INTERRUPTED
    assert session.stream_cancelled is True

    rest = [batch for batch in turn]
    assert [e for batch in rest for e in batch if e["type"] == "speak"] == [], \
        "nothing written after the cut-in may be spoken"


def test_the_conversation_carries_on_after_a_cut_in(tmp_path):
    """A streamed reply has no unspoken rest to resume: the rest was never generated.
    So "go on" is answered afresh, with what was already said kept in the brain's memory."""
    brain = PieceBrain(["One sentence is spoken. ", "and the second one was not. "])
    session = build(tmp_path, brain)
    turn = session.on_transcript_stream("Red Water, summarise")
    next(turn)                                # wake + thinking
    next(turn)                                # sentence one
    for _ in range(6):
        session.on_frame(speech_burst(16000, 20, 0.3), playing=True, t_ms=100)
    list(turn)                                # the generator winds down
    out = session.on_transcript("go on then")
    assert any(e["type"] == "speak" for e in out), "the device answers rather than going silent"


def test_a_decimal_is_not_a_sentence_boundary():
    assert Session.next_sentence("It cost 2.4 million") is None
    assert Session.next_sentence("It cost 2.4 million dollars. Next") == \
        "It cost 2.4 million dollars. "


def test_a_closing_curly_quote_ends_a_sentence():
    assert Session.next_sentence("He said “ship it.”  Then") == "He said “ship it.” "


def test_a_long_first_sentence_is_cut_at_a_comma_so_it_cannot_hold_the_reply_back():
    long = ("The meeting covered the launch, the pricing page, the vendor quote, the hiring "
            "plan, the support rota, the travel budget, the office move, the security review, "
            "the support contract and the on-call rota, and then it went on for a while")
    cut = Session.next_sentence(long, first=True)
    assert cut is not None and len(cut) < len(long)
    assert cut.endswith(",") or cut.endswith(":") or cut.endswith(";")


def test_a_brain_without_streaming_still_answers(tmp_path):
    class Plain:
        turns: list = []

        def observe(self, speaker, text, t=0.0):
            pass

        def respond(self, instruction, summary=None):
            from redwater.brain import Reply

            return Reply("A plain reply with no stream.", personas.SECRETARY)

    session = build(tmp_path, Plain())
    batches = drain(session.on_transcript_stream("Red Water, anything"))
    assert spoken(batches) == ["A plain reply with no stream."]


def test_the_stop_envelope_is_unchanged_when_the_reply_is_streamed(tmp_path):
    """A cut-in during a streamed reply stops in the same two frames as any other."""
    brain = PieceBrain(["First sentence is here. ", "Second sentence. ", "Third one."])
    session = build(tmp_path, brain)
    turn = session.on_transcript_stream("Red Water, summarise the meeting")
    next(turn)
    next(turn)                                # sentence one is playing
    stop = []
    frames = 0
    for _ in range(6):
        frames += 1
        stop += session.on_frame(speech_burst(16000, 20, 0.3), playing=True,
                                 t_ms=100 + frames * 20)
        if any(e["type"] == "stop" for e in stop):
            break
    assert any(e["type"] == "stop" for e in stop)
    ack = session.on_stop_ack(100 + frames * 20 + 0)
    assert ack and ack[0]["stop_ms"] <= 60.0, "two 20 ms frames is the envelope"
