from __future__ import annotations

from collections import Counter
from typing import Sequence

from .controller import ReaderPlusController
from .generator import NativeGenerator
from .reader import ReaderV3
from .types import PipelineResult
from .verifier import RationalePRMVerifier


class RationaleReaderPlusPipeline:
    """ReaderPlus v1: Reader fast path + Native rationales + rationale-level PRM."""

    def __init__(self, reader: ReaderV3, generator: NativeGenerator,
                 prm: RationalePRMVerifier, controller: ReaderPlusController,
                 samples: int = 4) -> None:
        self.reader = reader
        self.generator = generator
        self.prm = prm
        self.controller = controller
        self.samples = samples

    def run(self, question_id: str, question: str, candidates: Sequence[str]) -> PipelineResult:
        reader = self.reader.score(question, candidates)
        if self.controller.route(reader) == "fast":
            return PipelineResult(
                question_id=question_id, route="fast", reader_answer=reader.answer_index,
                final_answer=reader.answer_index, reader_confidence=reader.confidence,
                reader_margin=reader.margin, reader_probabilities=reader.probabilities,
                native_vote_counts={}, final_probabilities=reader.probabilities)

        generated = self.generator.generate_rationales(question, candidates, samples=self.samples)
        prm_by_candidate = [[] for _ in range(4)]
        vote_counts = Counter()
        for sample in generated:
            if sample.answer_index is None:
                continue
            vote_counts[sample.answer_index] += 1
            score = self.prm.score(question, candidates[sample.answer_index], sample.rationale)
            prm_by_candidate[sample.answer_index].append(score)
        prm_scores = [max(v) if v else 0.0 for v in prm_by_candidate]
        combined = [
            self.controller.alpha * reader.probabilities[i] + (1.0 - self.controller.alpha) * prm_scores[i]
            for i in range(4)
        ]
        total = sum(combined)
        if total > 0:
            combined = [x / total for x in combined]
        final = max(range(4), key=lambda i: combined[i])
        return PipelineResult(
            question_id=question_id, route="slow", reader_answer=reader.answer_index,
            final_answer=final, reader_confidence=reader.confidence,
            reader_margin=reader.margin, reader_probabilities=reader.probabilities,
            native_vote_counts=dict(vote_counts), final_probabilities=combined)
