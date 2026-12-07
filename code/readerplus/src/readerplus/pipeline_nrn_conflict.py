from __future__ import annotations

import re
from typing import Sequence

from .generator import NativeGenerator
from .reader import ReaderV3


def parse_final_answer(text: str) -> int | None:
    match = re.search(r"Final answer:\s*([1-4])", text or "", re.I)
    return int(match.group(1)) - 1 if match else None


class ConflictAwareNRNPipeline:
    """Native -> Reader -> Native with a confidence-gated conflict resolver."""

    def __init__(self, reader: ReaderV3, generator: NativeGenerator,
                 confidence_threshold: float = 0.40) -> None:
        self.reader = reader
        self.generator = generator
        self.confidence_threshold = confidence_threshold

    def run(self, question_id: str, question: str, candidates: Sequence[str]) -> dict:
        analysis = self.generator.generate_analysis(question, candidates)
        reader = self.reader.score(question, candidates, analysis=analysis)
        solution = self.generator.generate_solution(question, candidates, reader.answer_index, analysis)
        native_final = parse_final_answer(solution)
        conflict = native_final is not None and native_final != reader.answer_index
        final = reader.answer_index
        corrected = False
        if conflict and reader.confidence < self.confidence_threshold:
            final = native_final
            corrected = True
        return {"question_id": question_id, "analysis": analysis, "reader": reader,
                "solution": solution, "native_final_index": native_final,
                "conflict": conflict, "corrected": corrected, "final_index": final,
                "native_input_tokens": self.generator.last_input_tokens,
                "native_generated_tokens": self.generator.last_generated_tokens}
