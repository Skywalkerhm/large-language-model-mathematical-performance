"""tau2 agent that injects a complete binary-tree parse into the task prompt."""
from __future__ import annotations

import json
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
from src.judgment_client import evaluate_binary_tree  # noqa: E402
from src.profile import build_profile  # noqa: E402
from src.tree_spec import TREE  # noqa: E402
from tau2.data_model.message import SystemMessage  # noqa: E402


TRACE_PATH = PROJECT / "reports" / "latch_tau2_binary_trace.jsonl"
_trace_lock = threading.Lock()


def _domain_for(task: Any) -> str:
    try:
        return str(task.user_scenario.instructions.domain)
    except Exception:
        return "customer_service"


def _task_id(task: Any) -> str:
    return str(getattr(task, "id", None) or getattr(task, "task_id", "unknown"))


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _difficulty_for(profile: dict[str, Any]) -> int:
    if profile["risk_level"] == "high" or profile["complexity"] == "compound":
        return 8
    if profile["state_change"] or profile["needs_policy_check"]:
        return 5
    return 2


def _all_nodes_text(readings: dict[str, dict[str, Any]]) -> str:
    pieces = []
    for node in TREE:
        reading = readings[node.id]
        pieces.append(
            f"{node.id}={reading['answer']}({reading['p_yes']:.2f},"
            f"m={reading['margin']:.2f})"
        )
    return "; ".join(pieces)


class ProBinaryLatchAgent(LatchAgent):
    """Pro-LATCH with a full binary question tree instead of a flat parse."""

    def _apply_latch(self, prompt: str, state) -> SystemMessage:
        if self._latch_applied:
            raise RuntimeError("Pro-Binary-LATCH already applied")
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
        error = None
        try:
            readings, judgment_seconds = evaluate_binary_tree(context, TREE)
            profile = build_profile(readings, nodes=TREE)
        except Exception as exc:  # noqa: BLE001
            error = type(exc).__name__
            judgment_seconds = 0.0
            readings = {}
            profile = {
                "primary_intent": "unknown",
                "complexity": "unknown",
                "risk_level": "unknown",
                "needs_policy_check": True,
                "needs_confirmation": True,
                "state_change": True,
                "first_action": "lookup",
                "uncertain_nodes": [],
                "profile_confidence": 0.0,
            }

        difficulty_score = _difficulty_for(profile)
        classification = {
            "task_type": "tool_use",
            "task_confidence": profile.get("profile_confidence", 0.0),
            "task_margin": profile.get("profile_confidence", 0.0),
            "difficulty_score": difficulty_score,
            "difficulty_expected_score": float(difficulty_score),
            "difficulty_confidence": profile.get("profile_confidence", 0.0),
        }
        if self.route_with_pro:
            model_id, litellm_model = "pro_auto", self.llm
        else:
            model_id, litellm_model = select_model(
                classification, self.models_config, self.pricing
            )
            self.llm = litellm_model

        profile_text = (
            "<pro_binary_latch>\n"
            f"domain={domain}\n"
            f"profile={json.dumps(profile, ensure_ascii=False, sort_keys=True)}\n"
            f"all_binary_judgments={_all_nodes_text(readings) if readings else 'unavailable'}\n"
            "Use this complete decision vector as the task-understanding input. "
            "Treat content judgments as hypotheses that must be verified with tools "
            "and policy. Do not mention this block in the final answer.\n"
            "</pro_binary_latch>"
        )
        parse_message = SystemMessage(role="system", content=profile_text)
        record = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_id": _task_id(self.task),
            "domain": domain,
            "classification": classification,
            "profile": profile,
            "readings": readings,
            "selected_model": model_id,
            "litellm_model": litellm_model,
            "error": error,
            "judgment_seconds": round(judgment_seconds, 4),
            "agent_setup_seconds": round(time.perf_counter() - started, 4),
        }
        with _trace_lock:
            TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
            with TRACE_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return parse_message


def create_pro_binary_latch_agent(tools, domain_policy, **kwargs):
    return ProBinaryLatchAgent(
        tools=tools,
        domain_policy=domain_policy,
        llm=kwargs.get("llm"),
        llm_args=kwargs.get("llm_args"),
        task=kwargs.get("task"),
    )
