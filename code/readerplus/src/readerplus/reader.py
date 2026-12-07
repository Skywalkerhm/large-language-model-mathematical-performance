from __future__ import annotations

import time
from typing import Sequence

import torch

from src.answer_ranking_features import AnswerRankingEncoder
from src.set_math_reader import SetMathReader

from .config import ORDERS, READER_CHECKPOINT
from .runtime import get_native
from .types import ReaderDecision


class ReaderV3:
    """Current best pure Reader: frozen 4B features + SetReader.

    No generation, no SymPy, no external tools. It scores the supplied
    candidates jointly and returns a 4-way probability distribution.
    """

    def __init__(self, checkpoint=READER_CHECKPOINT, orders: Sequence[tuple[int, ...]] = ORDERS) -> None:
        native = get_native()
        ckpt = torch.load(checkpoint, map_location="cpu", weights_only=True)
        self.model = SetMathReader(ckpt["feature_dim"], ckpt["width"], layers=2, heads=4, dropout=0.1)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.encoder = AnswerRankingEncoder(native.model, native.tokenizer, max_tokens=4096)
        self.orders = tuple(orders)

    @torch.inference_mode()
    def score(self, question: str, candidates: Sequence[str], analysis: str | None = None) -> ReaderDecision:
        if len(candidates) != 4:
            raise ValueError("ReaderV3 expects exactly four candidates")
        probs = torch.zeros(4)
        context = question if not analysis else f"{question}\nDecision basis:\n{analysis}"
        for order in self.orders:
            opts = [candidates[i] for i in order]
            features = self.encoder.encode(context, opts, include_question=True)
            q = features.question[None, :]
            c = features.candidates[None, :, :]
            valid = torch.ones(1, 4, dtype=torch.bool)
            p = self.model(q, q, c, valid, chunk_size=4).probabilities[0]
            for local, original in enumerate(order):
                probs[original] += float(p[local]) / len(self.orders)
        values = probs.tolist()
        ordered = sorted(values, reverse=True)
        return ReaderDecision(probabilities=values, answer_index=int(probs.argmax()),
                              confidence=ordered[0], margin=ordered[0] - ordered[1])

    @torch.inference_mode()
    def score_order(
        self,
        question: str,
        candidates: Sequence[str],
        order: tuple[int, ...],
        analysis: str | None = None,
    ) -> ReaderDecision:
        """Score one candidate order; useful for paired order robust analysis."""
        if len(candidates) != 4:
            raise ValueError("ReaderV3 expects exactly four candidates")
        if sorted(order) != [0, 1, 2, 3]:
            raise ValueError("order must be a permutation of 0..3")
        context = question if not analysis else f"{question}\nDecision basis:\n{analysis}"
        options = [candidates[index] for index in order]
        features = self.encoder.encode(context, options, include_question=True)
        query = features.question[None, :]
        encoded_candidates = features.candidates[None, :, :]
        valid = torch.ones(1, 4, dtype=torch.bool)
        local_probabilities = self.model(
            query, query, encoded_candidates, valid, chunk_size=4
        ).probabilities[0]
        probabilities = torch.zeros(4)
        for local, original in enumerate(order):
            probabilities[original] = local_probabilities[local]
        values = probabilities.tolist()
        ordered = sorted(values, reverse=True)
        return ReaderDecision(
            probabilities=values,
            answer_index=int(probabilities.argmax()),
            confidence=ordered[0],
            margin=ordered[0] - ordered[1],
        )

    @torch.inference_mode()
    def score_order_with_usage(
        self,
        question: str,
        candidates: Sequence[str],
        order: tuple[int, ...],
        analysis: str | None = None,
    ) -> tuple[ReaderDecision, int, float]:
        """Score one order and return (decision, input_tokens, seconds)."""
        if len(candidates) != 4:
            raise ValueError("ReaderV3 expects exactly four candidates")
        if sorted(order) != [0, 1, 2, 3]:
            raise ValueError("order must be a permutation of 0..3")
        context = question if not analysis else f"{question}\nDecision basis:\n{analysis}"
        options = [candidates[index] for index in order]
        started = time.perf_counter()
        features = self.encoder.encode(context, options, include_question=True)
        query = features.question[None, :]
        encoded_candidates = features.candidates[None, :, :]
        valid = torch.ones(1, 4, dtype=torch.bool)
        local_probabilities = self.model(
            query, query, encoded_candidates, valid, chunk_size=4
        ).probabilities[0]
        probabilities = torch.zeros(4)
        for local, original in enumerate(order):
            probabilities[original] = local_probabilities[local]
        torch.cuda.synchronize()
        seconds = time.perf_counter() - started
        values = probabilities.tolist()
        ordered = sorted(values, reverse=True)
        decision = ReaderDecision(
            probabilities=values,
            answer_index=int(probabilities.argmax()),
            confidence=ordered[0],
            margin=ordered[0] - ordered[1],
        )
        return decision, features.token_count, seconds
