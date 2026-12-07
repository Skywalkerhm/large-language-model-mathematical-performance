from __future__ import annotations

from typing import Sequence

from .generator import NativeGenerator
from .reader import ReaderV3


class NativeReaderNativePipeline:
    """Native -> Reader -> Native.

    1. Native writes a decision basis (no final choice).
    2. Reader selects a candidate, optionally using the basis.
    3. Native writes a multi-step derivation justifying the Reader's choice.
    """

    def __init__(self, reader: ReaderV3, generator: NativeGenerator) -> None:
        self.reader = reader
        self.generator = generator

    def run(self, question_id: str, question: str, candidates: Sequence[str],
            use_analysis_for_reader: bool = True) -> dict:
        analysis = self.generator.generate_analysis(question, candidates)
        reader_no_analysis = self.reader.score(question, candidates)
        reader_with_analysis = self.reader.score(question, candidates, analysis=analysis)
        selected = reader_with_analysis if use_analysis_for_reader else reader_no_analysis
        solution = self.generator.generate_solution(
            question, candidates, selected.answer_index, analysis)
        return {
            "question_id": question_id,
            "analysis": analysis,
            "reader_no_analysis": reader_no_analysis,
            "reader_with_analysis": reader_with_analysis,
            "selected": selected,
            "solution": solution,
            "native_input_tokens": self.generator.last_input_tokens,
            "native_generated_tokens": self.generator.last_generated_tokens,
        }
