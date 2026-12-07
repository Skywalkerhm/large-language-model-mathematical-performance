from __future__ import annotations

from typing import Sequence

from .controller import ReaderPlusController
from .generator import NativeGenerator
from .reader import ReaderV3
from .types import PipelineResult


class ReaderPlusPipeline:
    """ReaderPlus v0.

    Fast path: ReaderV3 directly ranks the four candidates.
    Slow path: NativeGenerator samples option choices; Controller fuses them
    with Reader probabilities.
    """

    def __init__(self, reader: ReaderV3, generator: NativeGenerator,
                 controller: ReaderPlusController) -> None:
        self.reader = reader
        self.generator = generator
        self.controller = controller

    def run(self, question_id: str, question: str, candidates: Sequence[str]) -> PipelineResult:
        reader = self.reader.score(question, candidates)
        route = self.controller.route(reader)
        if route == "fast":
            return PipelineResult(
                question_id=question_id, route="fast", reader_answer=reader.answer_index,
                final_answer=reader.answer_index, reader_confidence=reader.confidence,
                reader_margin=reader.margin, reader_probabilities=reader.probabilities,
                native_vote_counts={}, final_probabilities=reader.probabilities)
        generation = self.generator.generate(question, candidates)
        combined = self.controller.combine(reader, generation)
        final = max(range(len(combined)), key=lambda i: combined[i])
        return PipelineResult(
            question_id=question_id, route="slow", reader_answer=reader.answer_index,
            final_answer=final, reader_confidence=reader.confidence,
            reader_margin=reader.margin, reader_probabilities=reader.probabilities,
            native_vote_counts=dict(generation.vote_counts), final_probabilities=combined)
