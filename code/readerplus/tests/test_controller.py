from readerplus.controller import ReaderPlusController
from readerplus.types import GenerationResult, ReaderDecision


def test_fast_route():
    c = ReaderPlusController(confidence_threshold=0.6, margin_threshold=0.1)
    d = ReaderDecision([0.7, 0.2, 0.05, 0.05], 0, 0.7, 0.5)
    assert c.route(d) == "fast"


def test_slow_route():
    c = ReaderPlusController(confidence_threshold=0.6, margin_threshold=0.1)
    d = ReaderDecision([0.3, 0.28, 0.22, 0.2], 0, 0.3, 0.02)
    assert c.route(d) == "slow"


def test_combine_uses_votes():
    c = ReaderPlusController(alpha=0.5)
    d = ReaderDecision([0.4, 0.3, 0.2, 0.1], 0, 0.4, 0.1)
    g = GenerationResult(votes=[1, 1, 1, 0], vote_counts={0: 1, 1: 3})
    p = c.combine(d, g)
    assert p[1] > p[0]
    assert abs(sum(p) - 1.0) < 1e-9
