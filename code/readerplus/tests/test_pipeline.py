from readerplus.pipeline import ReaderPlusPipeline
from readerplus.types import GenerationResult, ReaderDecision


class DummyReader:
    def __init__(self, decision):
        self.decision = decision

    def score(self, question, candidates):
        return self.decision


class DummyGenerator:
    def __init__(self):
        self.last_input_tokens = 10
        self.last_generated_tokens = 2

    def generate(self, question, candidates):
        return GenerationResult(votes=[0, 0, 1], vote_counts={0: 2, 1: 1})


class DummyController:
    def __init__(self, route):
        self._route = route

    def route(self, reader):
        return self._route

    def combine(self, reader, generation):
        p = [0.1, 0.2, 0.3, 0.4]
        total = sum(p)
        return [x / total for x in p]


def test_fast_path():
    d = ReaderDecision([0.7, 0.2, 0.05, 0.05], 0, 0.7, 0.5)
    pipe = ReaderPlusPipeline(DummyReader(d), DummyGenerator(), DummyController("fast"))
    r = pipe.run("q", "question", ["a", "b", "c", "d"])
    assert r.route == "fast"
    assert r.final_answer == 0
    assert r.native_vote_counts == {}


def test_slow_path():
    d = ReaderDecision([0.3, 0.28, 0.22, 0.2], 0, 0.3, 0.02)
    pipe = ReaderPlusPipeline(DummyReader(d), DummyGenerator(), DummyController("slow"))
    r = pipe.run("q", "question", ["a", "b", "c", "d"])
    assert r.route == "slow"
    assert r.native_vote_counts == {0: 2, 1: 1}
