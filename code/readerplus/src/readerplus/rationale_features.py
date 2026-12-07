from __future__ import annotations

from dataclasses import dataclass

import torch

from src.joint_problem_features import marker_token_index


@dataclass
class RationaleFeatures:
    candidate: torch.Tensor
    rationale: torch.Tensor
    token_count: int


class RationaleEncoder:
    """Encode (question, candidate, rationale) with frozen 4B hidden states."""

    def __init__(self, model, tokenizer, max_tokens: int = 4096) -> None:
        self.model = model
        self.tokenizer = tokenizer
        self.max_tokens = max_tokens

    @torch.inference_mode()
    def encode(self, question: str, candidate: str, rationale: str) -> RationaleFeatures:
        question = question[:2000]
        rationale = rationale[:3000]
        body = (
            f"Question: {question}\n"
            f"Candidate answer: {candidate}\n[END_CANDIDATE]\n"
            f"Rationale: {rationale}\n[END_RATIONALE]\n"
            "Does the rationale support the candidate as the correct final answer?"
        )
        prompt = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": body}], tokenize=False,
            add_generation_prompt=True, enable_thinking=False)
        batch = self.tokenizer(prompt, return_offsets_mapping=True, return_tensors="pt", truncation=False)
        count = int(batch["input_ids"].shape[1])
        if count > self.max_tokens:
            raise ValueError(f"rationale prompt exceeds {self.max_tokens} tokens")
        offsets = [tuple(map(int, pair)) for pair in batch.pop("offset_mapping")[0].tolist()]
        ic = marker_token_index(offsets, prompt, "[END_CANDIDATE]")
        ir = marker_token_index(offsets, prompt, "[END_RATIONALE]")
        device = next(self.model.parameters()).device
        inputs = {k: v.to(device) for k, v in batch.items()}
        hidden = self.model.model(**inputs, use_cache=False, return_dict=True).last_hidden_state
        return RationaleFeatures(hidden[0, ic].float().cpu(), hidden[0, ir].float().cpu(), count)
