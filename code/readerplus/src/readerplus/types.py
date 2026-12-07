from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ReaderDecision:
    probabilities: list[float]
    answer_index: int
    confidence: float
    margin: float

    @property
    def sorted_margin(self) -> float:
        ordered = sorted(self.probabilities, reverse=True)
        return ordered[0] - ordered[1] if len(ordered) > 1 else 0.0


@dataclass
class GenerationResult:
    votes: list[int] = field(default_factory=list)
    vote_counts: dict[int, int] = field(default_factory=dict)
    raw: list[str] = field(default_factory=list)

    def vote_fraction(self, count: int = 4) -> list[float]:
        total = sum(self.vote_counts.values())
        if total == 0:
            return [1.0 / count] * count
        return [self.vote_counts.get(i, 0) / total for i in range(count)]


@dataclass
class PipelineResult:
    question_id: str
    route: str
    reader_answer: int
    final_answer: int
    reader_confidence: float
    reader_margin: float
    reader_probabilities: list[float]
    native_vote_counts: dict[int, int]
    final_probabilities: list[float]
    correct: bool | None = None

@dataclass
class RationaleSample:
    rationale: str
    answer_index: int | None
    raw: str


@dataclass
class CandidateRationale:
    candidate_index: int
    rationale: str
    verdict: str | None
    raw: str

