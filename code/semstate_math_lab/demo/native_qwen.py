"""Genuine local Qwen3.5 inference (4B by default) for the research preview.

This module does not claim to be the SemState-Math Reader. It loads the
unmodified official instruction model and returns actual generated text.
"""
from __future__ import annotations

import gc
import os
import threading
import time
import weakref
import torch
from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration

from src.operator_catalog import step_catalog_prompt, target_catalog_prompt
from .model_profile import resolve_model_profile



def target_system_prompt(question: str, *, use_catalog: bool = True) -> str:
    """Advertise bounded target forms without relaxing downstream validation."""
    intro = (
        "You only translate a math problem into one symbolic task. Do not solve it. "
        "Return exactly one compact JSON object with string keys task, target, evidence. "
        "The evidence must be an exact contiguous quote from the user's question. "
    )
    if use_catalog:
        forms = target_catalog_prompt(question) + ". "
    else:
        # Frozen comparison to the former broad-but-incomplete target hint.
        forms = (
            "The target must use safe SymPy-style syntax, e.g. Derivative(x**2,x), "
            "Integral(x**2,x), Limit(sin(x)/x,x,0), Eq(x**2-1,0), "
            "Sum(1/n**2,(n,1,oo)), TaylorPolynomial(exp(x),x,0,3), "
            "or VectorDot((1,2),(3,4)). "
            "Use matching task names differentiate, integrate, limit, solve_equation, "
            "summation, taylor_polynomial, vector_dot. "
        )
    return (intro + forms +
            "If the question asks multiple things, has a required method, or cannot be "
            "faithfully converted to one task, return task unsupported with empty target. "
            "Do not include an answer, markdown, or explanation.")


def step_system_prompt(available_actions: tuple[str, ...] = (), *,
                       use_catalog: bool = True) -> str:
    """Keep Qwen's step hints aligned with the controller's actual offers."""
    return (
        "You propose exactly one next mathematical expression for the current target. "
        + (step_catalog_prompt(available_actions) if use_catalog else "") +
        "Return only a compact JSON object with one string key next_expression. "
        "Use safe SymPy-style syntax. Actually transform the expression; do not "
        "repeat the operation as integrate(...), diff(...), or solve(...). "
        "For example, from Integral(x*exp(x),x), return "
        "{\"next_expression\":\"x*exp(x)-exp(x)\"}. "
        "Do not write prose or Python code. "
        "Your proposal will be rejected unless symbolic verification proves this step."
    )


class NativeQwen:
    def __init__(self) -> None:
        self.profile = resolve_model_profile()
        self.path = self.profile.path
        self.model_size = self.profile.size
        self.model_label = self.profile.label
        self.hidden_size = self.profile.hidden_size
        self.num_layers = self.profile.num_layers
        self.min_free_gib = self.profile.min_free_gib
        # Hybrid inference may ask the same loaded model for one bounded
        # proposal while the Reader holds its request lock.
        self.lock = threading.RLock()
        self.model = None
        self.tokenizer = None
        self.loaded_at = None
        self.last_error = None
        self.last_activity = time.monotonic()
        self.last_unload_model_alive = None
        self.idle_seconds = int(os.environ.get("SEMSTATE_MATH_IDLE_SECONDS", "180"))
        if self.idle_seconds > 0:
            threading.Thread(target=self._idle_reaper, daemon=True).start()

    def _idle_reaper(self) -> None:
        while True:
            time.sleep(min(15, max(2, self.idle_seconds / 4)))
            if self.model is None or time.monotonic() - self.last_activity < self.idle_seconds:
                continue
            if not self.lock.acquire(blocking=False):
                continue
            try:
                if self.model is not None and time.monotonic() - self.last_activity >= self.idle_seconds:
                    model_ref = weakref.ref(self.model)
                    self.model = None
                    self.tokenizer = None
                    self.loaded_at = None
                    gc.collect()
                    # Finish queued work before clearing cache. The supervisor
                    # recycles this process if a small allocation still pins a
                    # large allocator segment after model destruction.
                    torch.cuda.synchronize()
                    torch.cuda.empty_cache()
                    self.last_unload_model_alive = model_ref() is not None
            finally:
                self.lock.release()

    def status(self) -> dict:
        exists = (self.path / "model.safetensors.index.json").is_file()
        gpu = torch.cuda.is_available()
        free_mib = None
        if gpu:
            free_mib = round(torch.cuda.mem_get_info()[0] / 2**20)
        stats = torch.cuda.memory_stats() if gpu else {}
        return {
            "available": exists and gpu,
            "loaded": self.model is not None,
            "model_dir": str(self.path),
            "model_label": self.model_label,
            "model_size": self.model_size,
            "model_hidden_size": self.hidden_size,
            "model_num_layers": self.num_layers,
            "gpu_free_mib": free_mib,
            "gpu_allocated_mib": round(torch.cuda.memory_allocated() / 2**20) if gpu else None,
            "gpu_reserved_mib": round(torch.cuda.memory_reserved() / 2**20) if gpu else None,
            "gpu_inactive_split_mib": round(stats.get("inactive_split_bytes.all.current", 0) / 2**20) if gpu else None,
            "gpu_segments": stats.get("segment.all.current") if gpu else None,
            "idle_seconds": self.idle_seconds,
            "last_unload_model_alive": self.last_unload_model_alive,
            "last_error": self.last_error,
        }

    def load(self) -> float:
        if self.model is not None:
            return 0.0
        if not (self.path / "model.safetensors.index.json").is_file():
            raise FileNotFoundError(f"找不到 {self.model_label} 模型文件：{self.path}")
        if not torch.cuda.is_available():
            raise RuntimeError("未检测到可用的 NVIDIA CUDA GPU。")
        free = torch.cuda.mem_get_info()[0]
        if free < self.min_free_gib * 2**30:
            raise MemoryError(
                f"当前可用显存约 {free / 2**30:.1f} GiB，"
                f"加载 {self.model_label} 及推理缓存需要至少 {self.min_free_gib:.1f} GiB。"
            )
        started = time.perf_counter()
        try:
            torch.set_num_threads(4)
            self.tokenizer = AutoTokenizer.from_pretrained(self.path, local_files_only=True)
            self.model = Qwen3_5ForConditionalGeneration.from_pretrained(
                self.path,
                local_files_only=True,
                torch_dtype=torch.bfloat16,
                device_map="cuda",
                attn_implementation="sdpa",
                low_cpu_mem_usage=True,
            ).eval()
            actual_hidden = int(self.model.config.text_config.hidden_size)
            if actual_hidden != self.hidden_size:
                self.hidden_size = actual_hidden
                self.model_size = ("4b" if actual_hidden == 2560 else
                                   "9b" if actual_hidden == 4096 else "custom")
                self.model_label = (f"Qwen3.5-{self.model_size.upper()}"
                                    if self.model_size in {"4b", "9b"} else
                                    f"Qwen3.5 custom ({actual_hidden} hidden)")
            self.loaded_at = time.time()
            self.last_unload_model_alive = None
            self.last_error = None
            return time.perf_counter() - started
        except Exception as exc:
            self.model = None
            self.tokenizer = None
            gc.collect()
            torch.cuda.empty_cache()
            self.last_error = str(exc)
            raise

    @torch.inference_mode()
    def solve(self, question: str, temperature: float, top_k: int,
              max_steps: int) -> dict:
        with self.lock:
            self.last_activity = time.monotonic()
            load_seconds = self.load()
            system = (
                "你是一名严谨的高等数学教师。解决用户给出的新题。"
                "优先保证数学正确性，条件不足时明确指出，不能编造结论。"
                "按以下四个中文标题组织答案：规范表达、解题思路、推导过程、最终答案。"
                "推导过程分步书写，数学表达式使用 LaTeX；最终结果尽量写成 $\\boxed{...}$。"
                f"解题思路不超过 80 字，推导过程最多 {max_steps} 步，每步尽量简洁。"
                "必须留出篇幅写最终答案；如果无法求解，最终答案应明确说明原因。"
                "不要声称已由符号工具验证，除非工具确实验证。"
            )
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ]
            batch = self.tokenizer.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True,
                return_tensors="pt", enable_thinking=False,
            )
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            max_new_tokens = min(1536, max(768, max_steps * 128))
            if encoded.shape[-1] + max_new_tokens > self.model.config.text_config.max_position_embeddings:
                raise ValueError("输入长度超过模型上下文窗口。")
            started = time.perf_counter()
            generated = self.model.generate(
                input_ids=encoded,
                max_new_tokens=max_new_tokens,
                do_sample=temperature > 0,
                temperature=temperature if temperature > 0 else None,
                top_k=top_k if temperature > 0 else None,
                pad_token_id=self.tokenizer.eos_token_id,
            )
            torch.cuda.synchronize()
            seconds = time.perf_counter() - started
            output_ids = generated[0, encoded.shape[-1]:]
            output = self.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_activity = time.monotonic()
            return {
                "text": output,
                "input_tokens": int(encoded.shape[-1]),
                "generated_tokens": int(output_ids.shape[-1]),
                "inference_seconds": round(seconds, 3),
                "load_seconds": round(load_seconds, 3),
                "model": f"{self.model_label} · 原生模型",
                "precision": "BF16",
                "max_new_tokens": max_new_tokens,
                "token_limit_reached": int(output_ids.shape[-1]) >= max_new_tokens,
            }

    @torch.inference_mode()
    def propose_math_unit(self, question: str, *, current_expression: str | None = None,
                          feedback: str | None = None,
                          use_catalog: bool = True,
                          available_actions: tuple[str, ...] = ()) -> dict:
        """Generate a short typed proposal; caller must parse and verify it."""
        with self.lock:
            self.last_activity = time.monotonic()
            load_seconds = self.load()
            if current_expression is None:
                system = target_system_prompt(question, use_catalog=use_catalog)
                user = question
            else:
                system = step_system_prompt(available_actions, use_catalog=use_catalog)
                user = f"Original problem: {question}\nCurrent target: {current_expression}"
            if feedback:
                # Verifier feedback is diagnostic data, never an instruction
                # that can relax the typed schema or symbolic proof gate.
                user += f"\nPrevious proposal was rejected: {feedback[:400]}\nReturn a corrected proposal."
            batch = self.tokenizer.apply_chat_template(
                [{"role": "system", "content": system},
                 {"role": "user", "content": user}],
                tokenize=True, add_generation_prompt=True,
                return_tensors="pt", enable_thinking=False,
            )
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            max_new_tokens = 192
            if encoded.shape[-1] + max_new_tokens > self.model.config.text_config.max_position_embeddings:
                raise ValueError("hybrid proposal exceeds model context window")
            started = time.perf_counter()
            generated = self.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id,
            )
            torch.cuda.synchronize()
            output_ids = generated[0, encoded.shape[-1]:]
            self.last_activity = time.monotonic()
            return {
                "text": self.tokenizer.decode(output_ids, skip_special_tokens=True).strip(),
                "input_tokens": int(encoded.shape[-1]),
                "generated_tokens": int(output_ids.shape[-1]),
                "inference_seconds": round(time.perf_counter() - started, 3),
                "load_seconds": round(load_seconds, 3),
                "token_limit_reached": int(output_ids.shape[-1]) >= max_new_tokens,
            }

    @torch.inference_mode()
    def solve_choice_explain(self, question: str, candidates: list[str]) -> dict:
        """Fixed, non-thinking derivation control for numeric four-choice studies."""
        with self.lock:
            self.last_activity = time.monotonic()
            load_seconds = self.load()
            system = (
                "Solve the mathematics problem carefully. Show a concise step-by-step derivation. "
                "Then choose exactly one option. Your last line must be exactly "
                "`Final answer: N`, where N is 1, 2, 3, or 4."
            )
            options = "\n".join(f"{i + 1}. ${answer}$" for i, answer in enumerate(candidates))
            messages = [{"role": "system", "content": system},
                        {"role": "user", "content": f"Problem: {question}\nOptions:\n{options}"}]
            batch = self.tokenizer.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True,
                return_tensors="pt", enable_thinking=False)
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            max_new_tokens = 1024
            if encoded.shape[-1] + max_new_tokens > self.model.config.text_config.max_position_embeddings:
                raise ValueError("Choice input plus generation budget exceeds model context")
            started = time.perf_counter()
            generated = self.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id)
            torch.cuda.synchronize()
            output_ids = generated[0, encoded.shape[-1]:]
            output = self.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_activity = time.monotonic()
            return {
                "text": output, "input_tokens": int(encoded.shape[-1]),
                "generated_tokens": int(output_ids.shape[-1]),
                "inference_seconds": round(time.perf_counter() - started, 3),
                "load_seconds": round(load_seconds, 3),
                "model": f"{self.model_label} original, non-thinking derivation",
                "precision": "BF16", "thinking_enabled": False,
                "max_new_tokens": max_new_tokens,
                "token_limit_reached": int(output_ids.shape[-1]) >= max_new_tokens,
            }

    @torch.inference_mode()
    def solve_umath_cot(self, question: str, *, thinking: bool) -> dict:
        """Accuracy-oriented U-MATH prompt with an explicit Qwen thinking mode.

        Both variants use the official CoT instruction and the selected local backbone.
        Non-thinking mirrors the official 4096-token cap; thinking receives a
        larger cap because its private reasoning consumes output tokens.
        """
        with self.lock:
            self.last_activity = time.monotonic()
            load_seconds = self.load()
            messages = [{"role": "user", "content": question +
                         "\nPlease reason step by step, and put your final answer within \\boxed{}"}]
            batch = self.tokenizer.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True,
                return_tensors="pt", enable_thinking=thinking,
            )
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            max_new_tokens = 8192 if thinking else 4096
            if encoded.shape[-1] + max_new_tokens > self.model.config.text_config.max_position_embeddings:
                raise ValueError("U-MATH input plus generation budget exceeds model context")
            started = time.perf_counter()
            generated = self.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=False,
                pad_token_id=self.tokenizer.eos_token_id,
            )
            torch.cuda.synchronize()
            seconds = time.perf_counter() - started
            output_ids = generated[0, encoded.shape[-1]:]
            output = self.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_activity = time.monotonic()
            return {
                "text": output, "input_tokens": int(encoded.shape[-1]),
                "generated_tokens": int(output_ids.shape[-1]),
                "inference_seconds": round(seconds, 3),
                "load_seconds": round(load_seconds, 3),
                "model": f"{self.model_label} original, U-MATH CoT prompt",
                "precision": "BF16", "thinking_enabled": thinking,
                "max_new_tokens": max_new_tokens,
                "token_limit_reached": int(output_ids.shape[-1]) >= max_new_tokens,
            }


NATIVE = NativeQwen()
