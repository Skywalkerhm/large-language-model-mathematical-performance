from __future__ import annotations

from dataclasses import dataclass

from .types import GenerationResult, ReaderDecision


@dataclass
class ReaderPlusController:
    confidence_threshold: float = 0.60
    margin_threshold: float = 0.10
    alpha: float = 0.9

    def route(self, reader: ReaderDecision) -> str:
        if reader.confidence >= self.confidence_threshold and reader.margin >= self.margin_threshold:
            return "fast"
        return "slow"

    def combine(self, reader: ReaderDecision, generation: GenerationResult) -> list[float]:
        votes = generation.vote_fraction()
        combined = [self.alpha * reader.probabilities[i] + (1.0 - self.alpha) * votes[i]
                    for i in range(len(reader.probabilities))]
        total = sum(combined)
        return [x / total for x in combined] if total > 0 else combined
