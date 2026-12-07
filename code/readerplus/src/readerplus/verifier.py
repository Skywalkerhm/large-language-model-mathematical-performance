from __future__ import annotations

from typing import Protocol, Sequence

import torch
from torch import nn

from .types import GenerationResult, ReaderDecision


class CandidateVerifier(Protocol):
    def score(self, question: str, candidates: Sequence[str],
              reader: ReaderDecision, generation: GenerationResult) -> list[float]:
        ...


class ReaderVerifier:
    """v0 verifier: use the Reader's candidate probabilities.

    A rationale-level PRM can implement the same interface later without
    changing the pipeline.
    """

    def score(self, question: str, candidates: Sequence[str],
              reader: ReaderDecision, generation: GenerationResult) -> list[float]:
        return list(reader.probabilities)


class RationalePRM:
    """Placeholder for the next ReaderPlus stage.

    The intended interface is: score a question-candidate-rationale triple.
    This class deliberately raises until a trained rationale-level PRM exists,
    so ReaderPlus does not silently pretend to have one.
    """

    def score_rationale(self, question: str, candidate: str, rationale: str) -> float:
        raise NotImplementedError("rationale-level PRM is not trained yet")

class RationalePRMModel(nn.Module):
    def __init__(self, dim: int = 2560, hidden: int = 256) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim * 4), nn.Linear(dim * 4, hidden), nn.GELU(), nn.Dropout(0.1),
            nn.Linear(hidden, 64), nn.GELU(), nn.Dropout(0.1), nn.Linear(64, 1))

    def forward(self, candidate, rationale):
        x = torch.cat((candidate, rationale, (candidate - rationale).abs(), candidate * rationale), dim=-1)
        return self.net(x).squeeze(-1)


class RationalePRMVerifier:
    """Trained rationale-level PRM for (question, candidate, rationale)."""

    def __init__(self, checkpoint=None):
        from .config import PACKAGE_ROOT
        from .rationale_features import RationaleEncoder
        from .runtime import get_native
        if checkpoint is None:
            checkpoint = PACKAGE_ROOT / "checkpoints" / "rationale_prm_v1_4b.pt"
        native = get_native()
        ckpt = torch.load(checkpoint, map_location="cpu", weights_only=True)
        self.model = RationalePRMModel(ckpt["feature_dim"], ckpt["hidden"])
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.encoder = RationaleEncoder(native.model, native.tokenizer, max_tokens=4096)

    @torch.inference_mode()
    def score(self, question: str, candidate: str, rationale: str) -> float:
        f = self.encoder.encode(question, candidate, rationale)
        logit = self.model(f.candidate[None, :], f.rationale[None, :])
        return float(torch.sigmoid(logit).item())

