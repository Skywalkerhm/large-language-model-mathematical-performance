from __future__ import annotations

import re
import time
from collections import Counter
from typing import Sequence

import torch

from .config import ORDERS
from .runtime import get_native
from .types import CandidateRationale, GenerationResult, RationaleSample


def parse_option(text: str) -> int | None:
    match = re.search(r"\b([1-4])\b", text or "")
    return int(match.group(1)) - 1 if match else None


class NativeGenerator:
    """Generate K short option choices from the same local 4B model.

    This is the slow path of ReaderPlus. It uses no external tools; the same
    local 4B backbone that provides Reader features also generates candidates.
    """

    def __init__(self, samples_per_order: int = 2, temperature: float = 0.8,
                 top_p: float = 0.95, max_new_tokens: int = 8) -> None:
        if samples_per_order < 1:
            raise ValueError("samples_per_order must be positive")
        self.native = get_native()
        self.samples_per_order = samples_per_order
        self.temperature = temperature
        self.top_p = top_p
        self.max_new_tokens = max_new_tokens
        self.last_seconds = 0.0
        self.last_input_tokens = 0
        self.last_generated_tokens = 0

    def _sample(self, question: str, options: Sequence[str]) -> str:
        lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(options))
        prompt = (f"Problem: {question}\nOptions:\n{lines}\n"
                  "Return only the option number (1-4). Do not explain.")
        with self.native.lock:
            batch = self.native.tokenizer.apply_chat_template(
                [{"role": "system", "content": "You are a careful mathematical assistant. Choose exactly one option. Return only its number."},
                 {"role": "user", "content": prompt}],
                tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            generated = self.native.model.generate(
                input_ids=encoded, max_new_tokens=self.max_new_tokens, do_sample=True,
                temperature=self.temperature, top_p=self.top_p,
                pad_token_id=self.native.tokenizer.eos_token_id)
            output_ids = generated[0, encoded.shape[-1]:]
            text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_input_tokens += int(encoded.shape[-1])
            self.last_generated_tokens += int(output_ids.shape[-1])
        return text

    def generate(self, question: str, candidates: Sequence[str]) -> GenerationResult:
        if len(candidates) != 4:
            raise ValueError("NativeGenerator expects exactly four candidates")
        started = time.perf_counter()
        self.last_input_tokens = 0
        self.last_generated_tokens = 0
        raw: list[str] = []
        votes: list[int] = []
        for _ in range(self.samples_per_order):
            for order in ORDERS:
                options = [candidates[i] for i in order]
                text = self._sample(question, options)
                raw.append(text)
                local = parse_option(text)
                if local is not None:
                    votes.append(order[local])
        self.last_seconds = time.perf_counter() - started
        counts = dict(Counter(votes))
        return GenerationResult(votes=votes, vote_counts=counts, raw=raw)

    def generate_rationales(self, question: str, candidates, samples: int = 4,
                            max_new_tokens: int = 256, temperature: float = 0.7):
        if len(candidates) != 4:
            raise ValueError("NativeGenerator expects exactly four candidates")
        if samples < 1:
            raise ValueError("samples must be positive")
        started = time.perf_counter()
        self.last_input_tokens = 0
        self.last_generated_tokens = 0
        out = []
        for i in range(samples):
            order = ORDERS[i % len(ORDERS)]
            options = [candidates[j] for j in order]
            lines = "\n".join(f"{j + 1}. ${c}$" for j, c in enumerate(options))
            prompt = (f"Problem: {question}\nOptions:\n{lines}\n"
                      "Solve the problem. Reason step by step. Your last line must be exactly "
                      "'Final answer: N' where N is 1, 2, 3, or 4.")
            with self.native.lock:
                batch = self.native.tokenizer.apply_chat_template(
                    [{"role": "system", "content": "You are a careful mathematical assistant. Solve and choose one option."},
                     {"role": "user", "content": prompt}],
                    tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
                encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
                generated = self.native.model.generate(
                    input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=True,
                    temperature=temperature, top_p=self.top_p,
                    pad_token_id=self.native.tokenizer.eos_token_id)
                output_ids = generated[0, encoded.shape[-1]:]
                text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
                self.last_input_tokens += int(encoded.shape[-1])
                self.last_generated_tokens += int(output_ids.shape[-1])
            match = re.search(r"Final answer:\s*([1-4])", text, re.I)
            local = int(match.group(1)) - 1 if match else parse_option(text)
            answer = order[local] if local is not None else None
            out.append(RationaleSample(rationale=text, answer_index=answer, raw=text))
        self.last_seconds = time.perf_counter() - started
        return out

    def generate_candidate_rationales(self, question: str, candidates, samples_per_candidate: int = 1,
                                      max_new_tokens: int = 128, temperature: float = 0.7):
        if len(candidates) != 4:
            raise ValueError("NativeGenerator expects exactly four candidates")
        if samples_per_candidate < 1:
            raise ValueError("samples_per_candidate must be positive")
        started = time.perf_counter()
        self.last_input_tokens = 0
        self.last_generated_tokens = 0
        out = []
        for i, candidate in enumerate(candidates):
            for _ in range(samples_per_candidate):
                prompt = (f"Problem: {question}\nCandidate answer: ${candidate}$\n"
                          "Check whether this candidate is correct. Reason step by step. "
                          "If it is inconsistent or wrong, explain why. End with exactly one line:\n"
                          "Verdict: CORRECT\n"
                          "or\n"
                          "Verdict: INCORRECT")
                with self.native.lock:
                    batch = self.native.tokenizer.apply_chat_template(
                        [{"role": "system", "content": "You are a careful mathematical verifier. Check the given candidate."},
                         {"role": "user", "content": prompt}],
                        tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
                    encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
                    generated = self.native.model.generate(
                        input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=True,
                        temperature=temperature, top_p=self.top_p,
                        pad_token_id=self.native.tokenizer.eos_token_id)
                    output_ids = generated[0, encoded.shape[-1]:]
                    text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
                    self.last_input_tokens += int(encoded.shape[-1])
                    self.last_generated_tokens += int(output_ids.shape[-1])
                match = re.search(r"Verdict:\s*(CORRECT|INCORRECT)", text, re.I)
                verdict = match.group(1).upper() if match else None
                out.append(CandidateRationale(candidate_index=i, rationale=text, verdict=verdict, raw=text))
        self.last_seconds = time.perf_counter() - started
        return out

    def _generate_text(self, system: str, user: str, max_new_tokens: int, temperature: float) -> str:
        with self.native.lock:
            batch = self.native.tokenizer.apply_chat_template(
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            generated = self.native.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=True,
                temperature=temperature, top_p=self.top_p,
                pad_token_id=self.native.tokenizer.eos_token_id)
            output_ids = generated[0, encoded.shape[-1]:]
            text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_input_tokens += int(encoded.shape[-1])
            self.last_generated_tokens += int(output_ids.shape[-1])
        return text

    def generate_analysis(self, question: str, candidates, max_new_tokens: int = 96,
                          temperature: float = 0.3) -> str:
        lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\nOptions:\n{lines}\n"
                  "Give 3-5 concise bullet points covering the key facts, constraints, and likely pitfalls. "
                  "Do not choose a final option; only provide the basis for a decision.")
        return self._generate_text("You are a careful mathematical analyst. Provide decision basis, not the final choice.",
                                   prompt, max_new_tokens, temperature)

    def generate_solution(self, question: str, candidates, selected_index: int, analysis: str = "",
                          max_new_tokens: int = 768, temperature: float = 0.7) -> str:
        lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        selected = candidates[selected_index]
        prompt = (f"Problem: {question}\nOptions:\n{lines}\n"
                  f"The Reader has selected option {selected_index + 1}: ${selected}$.\n"
                  f"Decision basis:\n{analysis}\n"
                  "Write a concise multi-step derivation (at most 6 steps) that justifies this selected answer. "
                  "Finish with exactly 'Final answer: "
                  f"{selected_index + 1}'.")
        return self._generate_text("You are a careful mathematical writer. Justify the Reader-selected answer with a complete derivation.",
                                   prompt, max_new_tokens, temperature)

    def generate_independent_solution(self, question: str, candidates, analysis: str = "",
                                      max_new_tokens: int = 768, temperature: float = 0.7) -> str:
        """Solve independently; do not expose or justify the Reader's selected option."""
        lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\nOptions:\n{lines}\n"
                  f"Independent decision basis (model-generated and may be wrong):\n{analysis}\n"
                  "Solve the problem independently. Do not assume any option is correct. "
                  "Write at most 6 concise derivation steps, then choose exactly one option. "
                  "Your last line must be exactly 'Final answer: N' where N is 1, 2, 3, or 4. "
                  "Do not write anything after that line.")
        return self._generate_text(
            "You are a careful mathematical solver. Solve independently and choose exactly one option.",
            prompt, max_new_tokens, temperature)

    def generate_choice_from_solution(self, question: str, candidates, solution: str,
                                      max_new_tokens: int = 8) -> str:
        lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\nOptions:\n{lines}\n"
                  "A partial solution is below. Based on it, return only the option number (1-4) "
                  "that is best supported. Do not explain.\n"
                  f"Partial solution:\n{solution}")
        with self.native.lock:
            batch = self.native.tokenizer.apply_chat_template(
                [{"role": "system", "content": "You are a careful mathematical judge. Return only the option number."},
                 {"role": "user", "content": prompt}],
                tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            generated = self.native.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=False,
                pad_token_id=self.native.tokenizer.eos_token_id)
            output_ids = generated[0, encoded.shape[-1]:]
            text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_input_tokens += int(encoded.shape[-1])
            self.last_generated_tokens += int(output_ids.shape[-1])
        return text

