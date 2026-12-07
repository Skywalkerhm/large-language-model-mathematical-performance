"""tau2 agent that executes the FoldX-PBL gated decomposition workflow."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT = Path(__file__).resolve().parents[1]
APP_ROOT = PROJECT.parents[1]
JUDGE_ROOT = APP_ROOT / "judgment_router_demo"
BENCH_ROOT = JUDGE_ROOT / "benchmarks"
for path in (PROJECT, JUDGE_ROOT, BENCH_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from latch_tau2_agent import LatchAgent, select_model  # noqa: E402
from latch_tau2_binary_agent import (  # noqa: E402
    _all_nodes_text,
    _difficulty_for,
    _domain_for,
    _task_id,
)
from src.judgment_client import evaluate_binary_tree  # noqa: E402
from src.profile import build_profile  # noqa: E402
from src.tree_spec import TREE  # noqa: E402
from tau2.data_model.message import SystemMessage, UserMessage  # noqa: E402
from tau2.utils.llm_utils import generate  # noqa: E402

from fusion_policy import (  # noqa: E402
    compile_task_envelope,
    audit_completion_gaps,
    hard_gate_violation,
    infer_profile_update,
    observe_runtime,
    render_fusion_message,
    render_gap_repair,
    render_profile_message,
    render_runtime_message,
    should_use_structured_plan,
)


TRACE_PATH = PROJECT / "reports" / "latch_tau2_fusion_trace.jsonl"
_trace_lock = threading.Lock()


class ProBinaryFusionAgent(LatchAgent):
    """Pro-LATCH with PBL constraints compiled into a persistent FoldX-style plan."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile: dict[str, Any] = {}
        self.readings: dict[str, dict[str, Any]] = {}
        self.envelope: dict[str, Any] = {}
        self.analysis_error: str | None = None
        self._fusion_text = ""
        self._gate_events: list[dict[str, Any]] = []
        self._use_structured_plan = False

    @staticmethod
    def _upfront_tree_enabled() -> bool:
        return os.environ.get("PBL_FUSION_UPFRONT_TREE", "0").strip() == "1"

    def _apply_latch(self, prompt: str, state) -> SystemMessage:
        if self._latch_applied:
            raise RuntimeError("Pro-Binary-LATCH fusion already applied")
        self._latch_applied = True
        started = time.perf_counter()
        domain = _domain_for(self.task)
        context = (
            "You are parsing a customer-service tool-use task. "
            "Judge only from the domain and the user's message. "
            "If a condition is not applicable, answer no. "
            "Do not invent identifiers, policies, or hidden facts.\n\n"
            f"DOMAIN: {domain}\n\n"
            "USER REQUEST:\n"
            f"{prompt}"
        )
        try:
            self.readings, judgment_seconds = evaluate_binary_tree(context, TREE)
            self.profile = build_profile(self.readings, nodes=TREE)
        except Exception as exc:  # noqa: BLE001
            self.analysis_error = type(exc).__name__
            judgment_seconds = 0.0
            self.readings = {}
            self.profile = {
                "primary_intent": "unknown",
                "secondary_intents": [],
                "complexity": "unknown",
                "risk_level": "unknown",
                "needs_policy_check": True,
                "needs_confirmation": True,
                "needs_user_info": True,
                "state_change": True,
                "first_action": "lookup",
                "write_count": "none",
                "ordered_actions": False,
                "external_effect": False,
                "checkable_completion": False,
                "uncertain_nodes": [],
                "profile_confidence": 0.0,
            }

        raw_profile = self.profile
        inferred_profile, dynamic_intents = infer_profile_update(raw_profile, [prompt])
        inferred_envelope = compile_task_envelope(
            inferred_profile,
            question=prompt,
            domain=domain,
            domain_policy=self.domain_policy,
        )
        use_structured = self._upfront_tree_enabled() and should_use_structured_plan(
            domain,
            inferred_profile,
            inferred_envelope,
        )
        if use_structured:
            self.profile = inferred_profile
            self.envelope = inferred_envelope
        else:
            dynamic_intents = []
            self.envelope = compile_task_envelope(
                raw_profile,
                question=prompt,
                domain=domain,
                domain_policy=self.domain_policy,
            )
        self._use_structured_plan = use_structured
        runtime = observe_runtime([])
        self._fusion_text = (
            render_fusion_message(
                self.envelope,
                runtime=runtime,
                readings_text=_all_nodes_text(self.readings)
                if self.readings
                else "unavailable",
            )
            if self._use_structured_plan
            else render_profile_message(
                self.envelope,
                readings_text=_all_nodes_text(self.readings)
                if self.readings
                else "unavailable",
            )
        )

        difficulty_score = _difficulty_for(self.profile)
        classification = {
            "task_type": "tool_use",
            "task_confidence": self.profile.get("profile_confidence", 0.0),
            "task_margin": self.profile.get("profile_confidence", 0.0),
            "difficulty_score": difficulty_score,
            "difficulty_expected_score": float(difficulty_score),
            "difficulty_confidence": self.profile.get("profile_confidence", 0.0),
        }
        if self.route_with_pro:
            model_id, litellm_model = "pro_auto", self.llm
        else:
            model_id, litellm_model = select_model(
                classification, self.models_config, self.pricing
            )
            self.llm = litellm_model

        record = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_id": _task_id(self.task),
            "domain": domain,
            "classification": classification,
            "profile": self.profile,
            "dynamic_intents": dynamic_intents,
            "planner_mode": "structured" if self._use_structured_plan else "pbl_fast",
            "readings": self.readings,
            "envelope": self.envelope,
            "selected_model": model_id,
            "litellm_model": litellm_model,
            "error": self.analysis_error,
            "judgment_seconds": round(judgment_seconds, 4),
            "agent_setup_seconds": round(time.perf_counter() - started, 4),
        }
        with _trace_lock:
            TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
            with TRACE_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return SystemMessage(role="system", content=self._fusion_text)

    def _generate_next_message(self, message, state):
        runtime_message = None
        if self._latch_applied:
            history = [*state.messages, message]
            dynamic_intents = []
            if isinstance(message, UserMessage):
                user_texts = [
                    item.content
                    for item in history
                    if isinstance(item, UserMessage) and item.content
                ]
                self.profile, dynamic_intents = infer_profile_update(self.profile, user_texts)
                self.envelope = compile_task_envelope(
                    self.profile,
                    question="\n".join(user_texts),
                    domain=_domain_for(self.task),
                    domain_policy=self.domain_policy,
                )
                self._use_structured_plan = self._upfront_tree_enabled() and should_use_structured_plan(
                    _domain_for(self.task),
                    self.profile,
                    self.envelope,
                )
                self._fusion_text = (
                    render_fusion_message(
                        self.envelope,
                        runtime=observe_runtime(history),
                        readings_text=_all_nodes_text(self.readings)
                        if self.readings
                        else "unavailable",
                    )
                    if self._use_structured_plan
                    else render_profile_message(
                        self.envelope,
                        readings_text=_all_nodes_text(self.readings)
                        if self.readings
                        else "unavailable",
                    )
                )
                if dynamic_intents:
                    with _trace_lock:
                        with TRACE_PATH.open("a", encoding="utf-8") as handle:
                            handle.write(
                                json.dumps(
                                    {
                                        "created_at": datetime.now(timezone.utc).isoformat(
                                            timespec="seconds"
                                        ),
                                        "task_id": _task_id(self.task),
                                        "event": "profile_update",
                                        "dynamic_intents": dynamic_intents,
                                        "profile": self.profile,
                                        "envelope": self.envelope,
                                    },
                                    ensure_ascii=False,
                                )
                                + "\n"
                            )
            runtime = observe_runtime(history)
            if self._use_structured_plan or dynamic_intents:
                runtime_message = SystemMessage(
                    role="system",
                    content=(
                        self._fusion_text
                        if self._use_structured_plan
                        else render_runtime_message(self.envelope, runtime=runtime)
                    ),
                )
                state.system_messages.append(runtime_message)
        try:
            assistant = super()._generate_next_message(message, state)
        finally:
            if runtime_message is not None:
                state.system_messages.remove(runtime_message)

        if not self.envelope:
            return assistant

        runtime = observe_runtime([*state.messages[:-1], message])
        violations = hard_gate_violation(assistant, self.envelope, runtime)
        gaps = audit_completion_gaps(assistant, self.envelope, runtime)
        if violations or gaps:
            audit_event = {
                "task_id": _task_id(self.task),
                "rule": "foldx_gap_audit",
                "reason": violations,
                "gaps": gaps,
                "planner_mode": "structured"
                if self._use_structured_plan
                else "pbl_fast",
            }
            self._gate_events.append(audit_event)
            with _trace_lock:
                with TRACE_PATH.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "created_at": datetime.now(timezone.utc).isoformat(
                                    timespec="seconds"
                                ),
                                "event": "gap_audit",
                                **audit_event,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
            correction = SystemMessage(
                role="system",
                content=(
                    self._fusion_text
                    + "\n"
                    + (
                        "<hard_gate_correction>\n"
                        + violations
                        + "\nDo not repeat the rejected action in this turn."
                        "\n</hard_gate_correction>"
                        if violations
                        else render_gap_repair(
                            self.envelope,
                            gaps=gaps,
                            runtime=runtime,
                        )
                    )
                ),
            )
            messages = [*state.system_messages, *state.messages, correction]
            try:
                assistant = generate(
                    model=self.llm,
                    tools=self.tools,
                    messages=messages,
                    call_name="agent_response",
                    **(self.llm_args or {}),
                )
            except Exception:
                pass
        return assistant


def create_pro_binary_fusion_agent(tools, domain_policy, **kwargs):
    return ProBinaryFusionAgent(
        tools=tools,
        domain_policy=domain_policy,
        llm=kwargs.get("llm"),
        llm_args=kwargs.get("llm_args"),
        task=kwargs.get("task"),
    )
