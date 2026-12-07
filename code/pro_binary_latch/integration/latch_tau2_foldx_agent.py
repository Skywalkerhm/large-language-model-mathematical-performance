"""tau2 agent that injects a FoldX deliverable tree without PBL gating."""
from __future__ import annotations

import json
import re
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

from latch_tau2_agent import LatchAgent  # noqa: E402
from latch_tau2_binary_agent import _domain_for, _task_id  # noqa: E402
from tau2.data_model.message import SystemMessage, UserMessage  # noqa: E402
from tau2.utils.llm_utils import generate  # noqa: E402


TRACE_PATH = PROJECT / "reports" / "latch_tau2_foldx_trace.jsonl"
_trace_lock = threading.Lock()

PLANNER = """
You are a FoldX-style task planner. Return valid JSON only.

Build the smallest dependency-aware tree of independently verifiable deliverables.

- Split only when at least two substantive deliverables need different evidence,
  rules, calculations, decisions, or testable intermediate conclusions.
- Keep a simple bounded task as one leaf.
- Every node must have a concrete task and an independently checkable done_when.
- A shared prerequisite has one producer; consumers reference it through depends_on.
- Dependencies may only point to earlier sibling IDs.
- Do not invent identifiers, values, policies, source contents, or tool results.
- Do not include hidden benchmark answers.

Output:
{
  "reason": "why this tree is sufficient",
  "nodes": [
    {
      "id": "r.1",
      "title": "short title",
      "task": "concrete deliverable",
      "done_when": "checkable completion",
      "depends_on": []
    }
  ]
}
""".strip()


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("planner did not return a JSON object")
    payload = json.loads(cleaned[start : end + 1])
    if not isinstance(payload, dict):
        raise ValueError("planner response is not an object")
    nodes = payload.get("nodes")
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 12:
        raise ValueError("planner nodes must contain 1-12 items")
    seen = {"r"}
    for expected, item in enumerate(nodes, 1):
        if not isinstance(item, dict):
            raise ValueError("planner node is not an object")
        identifier = f"r.{expected}"
        if item.get("id") != identifier:
            raise ValueError("planner node IDs must be sequential")
        for field in ("title", "task", "done_when"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"planner node missing {field}")
        deps = item.get("depends_on", [])
        if (
            not isinstance(deps, list)
            or len(deps) != len(set(deps))
            or any(dep not in seen for dep in deps)
        ):
            raise ValueError("planner dependency is invalid")
        seen.add(identifier)
    return payload


def _render_plan(plan: dict[str, Any]) -> str:
    lines = []
    for node in plan["nodes"]:
        deps = ", ".join(node.get("depends_on") or []) or "none"
        lines.append(
            f"- {node['id']} {node['task']} | done: {node['done_when']} "
            f"| depends: {deps}"
        )
    return (
        "<foldx_task_tree>\n"
        "This is a planning contract, not a source of hidden facts. "
        "The domain policy and actual tool results take precedence.\n"
        f"reason={plan.get('reason', '')}\n"
        + "\n".join(lines)
        + "\nRules:\n"
        "- Complete every requested deliverable, not only the most recent one.\n"
        "- Use tool results to verify assumptions before state-changing actions.\n"
        "- Do not repeat evidence or calculations already produced by a prerequisite.\n"
        "- Verify changed external state when the task provides a concrete check.\n"
        "- Do not mention this block or internal node IDs to the user.\n"
        "</foldx_task_tree>"
    )


class FoldXOnlyAgent(LatchAgent):
    """One-pass FoldX deliverable planning without Pro-Binary-Latch."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.plan: dict[str, Any] = {}
        self.plan_text = ""
        self.planning_error: str | None = None

    def _apply_latch(self, prompt: str, state) -> SystemMessage:
        if self._latch_applied:
            raise RuntimeError("FoldX planning already applied")
        self._latch_applied = True
        started = time.perf_counter()
        domain = _domain_for(self.task)
        try:
            planner_message = generate(
                model=self.llm,
                tools=None,
                messages=[
                    SystemMessage(role="system", content=PLANNER),
                    UserMessage(
                        role="user",
                        content=f"DOMAIN: {domain}\n\nUSER REQUEST:\n{prompt}",
                    ),
                ],
                call_name="foldx_plan",
                temperature=0.0,
            )
            self.plan = _extract_json(planner_message.content or "")
            self.plan_text = _render_plan(self.plan)
        except Exception as exc:  # noqa: BLE001
            self.planning_error = type(exc).__name__
            self.plan = {
                "reason": "planner unavailable; proceed with the domain policy",
                "nodes": [
                    {
                        "id": "r.1",
                        "title": "Complete the request",
                        "task": prompt,
                        "done_when": "All requested outcomes are completed and verified.",
                        "depends_on": [],
                    }
                ],
            }
            self.plan_text = _render_plan(self.plan)

        record = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "task_id": _task_id(self.task),
            "domain": domain,
            "plan": self.plan,
            "error": self.planning_error,
            "planning_seconds": round(time.perf_counter() - started, 4),
        }
        with _trace_lock:
            TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
            with TRACE_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return SystemMessage(role="system", content=self.plan_text)

    def _generate_next_message(self, message, state):
        runtime_message = None
        if self._latch_applied:
            runtime_message = SystemMessage(role="system", content=self.plan_text)
            state.system_messages.append(runtime_message)
        try:
            return super()._generate_next_message(message, state)
        finally:
            if runtime_message is not None:
                state.system_messages.remove(runtime_message)


def create_foldx_only_agent(tools, domain_policy, **kwargs):
    return FoldXOnlyAgent(
        tools=tools,
        domain_policy=domain_policy,
        llm=kwargs.get("llm"),
        llm_args=kwargs.get("llm_args"),
        task=kwargs.get("task"),
    )
