"""Apply the official ready-state replay to all sessionless Pro-Binary runs."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT.parents[1]
TAU2_ROOT = APP_ROOT / "judgment_router_demo" / "benchmarks" / "tau2-bench-src" / "tau2-bench-main"
sys.path.insert(0, str(TAU2_ROOT / "src"))

from tau2.data_model.semantic_communication import CommunicateScoring  # noqa: E402
from tau2.data_model.simulation import SimulationRun, TerminationReason  # noqa: E402
from tau2.data_model.tasks import RewardType, Task  # noqa: E402
from tau2.evaluator.evaluator import EvaluationType, evaluate_simulation  # noqa: E402
from tau2.evaluator.evaluator_action import ActionEvaluator  # noqa: E402
from tau2.evaluator.evaluator_env import EnvironmentEvaluator  # noqa: E402
from tau2.registry import registry  # noqa: E402


SIM_ROOT = TAU2_ROOT / "data" / "simulations"
RUNS = {
    domain: SIM_ROOT
    / f"{os.environ.get('PRO_BINARY_RUN_PREFIX', 'pro_binary_allfail_sessionless_c3')}_{domain}_20261106"
    / "results.json"
    for domain in ("airline", "retail", "telecom")
}
OUT = ROOT / "reports" / os.environ.get(
    "PRO_BINARY_REVIEW_OUTPUT", "tau2_all_failures_ready_review.json"
)

SCORING = CommunicateScoring.model_validate(
    {
        "scorer": "semantic",
        "judge": {
            "model": "openai/qwen3.8-max",
            "model_args": {"temperature": 0.0},
            "prompt_version": "communicate-semantic-v1",
        },
    }
)


def reward_type_values(task: Task) -> set[str]:
    criteria = task.evaluation_criteria
    if criteria is None:
        return set()
    return {
        item.value if isinstance(item, RewardType) else str(item)
        for item in criteria.reward_basis
    }


def main() -> int:
    results = []
    for domain, path in RUNS.items():
        payload = json.loads(path.read_text(encoding="utf-8"))
        tasks = {
            str(item["id"]): Task.model_validate(item)
            for item in payload.get("tasks") or []
        }
        for raw in payload.get("simulations") or []:
            task_id = str(raw.get("task_id"))
            raw_reward = (raw.get("reward_info") or {}).get("reward")
            record = {
                "domain": domain,
                "task_id": task_id,
                "raw_reward": raw_reward,
                "termination_reason": raw.get("termination_reason"),
                "duration": raw.get("duration"),
                "ready_state_ok": False,
                "ready_reward": raw_reward,
                "ready_pass": raw_reward == 1.0,
            }
            if raw.get("termination_reason") not in {"timeout", "max_steps"}:
                results.append(record)
                continue
            task = tasks[task_id]
            basis = reward_type_values(task)
            applies = bool(basis & {"DB", "ENV_ASSERTION", "ACTION"})
            record["reward_basis"] = sorted(basis)
            if not applies:
                results.append(record)
                continue
            try:
                simulation = SimulationRun.model_validate(raw)
                env_reward = EnvironmentEvaluator.calculate_reward(
                    environment_constructor=registry.get_env_constructor(domain),
                    task=task,
                    full_trajectory=simulation.messages,
                    solo_mode=False,
                    env_kwargs={},
                    strict_replay=False,
                )
                action_ok = True
                if "ACTION" in basis:
                    action_info = ActionEvaluator.calculate_reward(
                        task=task,
                        full_trajectory=simulation.messages,
                        tool_types=None,
                    )
                    action_ok = action_info.reward == 1.0
                state_ok = env_reward.reward == 1.0 and action_ok
                record["ready_state_ok"] = state_ok
                if state_ok:
                    completed = simulation.model_copy(
                        update={
                            "termination_reason": TerminationReason.AGENT_STOP
                        }
                    )
                    final_reward = evaluate_simulation(
                        simulation=completed,
                        task=task,
                        evaluation_type=EvaluationType.ALL,
                        solo_mode=False,
                        domain=domain,
                        strict_replay=False,
                        communicate_scoring=SCORING,
                    )
                    record["ready_reward"] = final_reward.reward
                    record["ready_pass"] = final_reward.reward == 1.0
            except Exception as exc:  # noqa: BLE001
                record["error"] = type(exc).__name__
                record["error_message"] = str(exc)[:400]
            results.append(record)

    summary = {
        "count": len(results),
        "raw_passes": sum(item["raw_reward"] == 1.0 for item in results),
        "ready_passes": sum(bool(item["ready_pass"]) for item in results),
        "by_domain": {
            domain: {
                "count": sum(item["domain"] == domain for item in results),
                "raw_passes": sum(
                    item["domain"] == domain and item["raw_reward"] == 1.0
                    for item in results
                ),
                "ready_passes": sum(
                    item["domain"] == domain and bool(item["ready_pass"])
                    for item in results
                ),
            }
            for domain in RUNS
        },
    }
    OUT.write_text(
        json.dumps(
            {"summary": summary, "results": results},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
