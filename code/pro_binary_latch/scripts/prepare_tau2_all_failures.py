"""Build the complete run manifest for every original tau2 reward<1 task."""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT.parents[1]
SIM_ROOT = (
    APP_ROOT
    / "judgment_router_demo"
    / "benchmarks"
    / "tau2-bench-src"
    / "tau2-bench-main"
    / "data"
    / "simulations"
)
READY_PATH = APP_ROOT / "judgment_router_demo" / "benchmarks" / "latch_tau2_ready_replay_20261106.json"
OUT = ROOT / "data" / "tau2_all_failures.json"


def first_user_message(simulation: dict) -> str:
    for message in simulation.get("messages") or []:
        if message.get("role") == "user":
            return str(message.get("content") or "")
    return ""


def main() -> int:
    ready_payload = (
        json.loads(READY_PATH.read_text(encoding="utf-8"))
        if READY_PATH.is_file()
        else {"results": []}
    )
    ready = {
        (item.get("domain"), str(item.get("task_id"))): item
        for item in ready_payload.get("results") or []
    }

    records = []
    for domain in ("airline", "retail", "telecom"):
        path = SIM_ROOT / f"latch_tau2_latency_{domain}_20261106" / "results.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        tasks = {str(task["id"]): task for task in payload.get("tasks") or []}
        for simulation in payload.get("simulations") or []:
            reward = (simulation.get("reward_info") or {}).get("reward")
            if reward is None or float(reward) >= 1.0:
                continue
            task_id = str(simulation.get("task_id"))
            task = tasks[task_id]
            instructions = (
                (task.get("user_scenario") or {}).get("instructions") or {}
            )
            ready_item = ready.get((domain, task_id), {})
            records.append(
                {
                    "domain": domain,
                    "task_id": task_id,
                    "original_reward": reward,
                    "original_termination_reason": simulation.get(
                        "termination_reason"
                    ),
                    "original_duration": simulation.get("duration"),
                    "purpose": (task.get("description") or {}).get("purpose"),
                    "scenario_instructions": instructions.get("task_instructions"),
                    "first_user_message": first_user_message(simulation),
                    "original_message_count": len(
                        simulation.get("messages") or []
                    ),
                    "ready_state_ok": bool(ready_item.get("state_already_ok")),
                    "ready_replay_pass": bool(ready_item.get("replayed_pass")),
                }
            )

    by_domain = {
        domain: [
            item for item in records if item["domain"] == domain
        ]
        for domain in ("airline", "retail", "telecom")
    }
    output = {
        "source": str(SIM_ROOT / "latch_tau2_latency_*_20261106/results.json"),
        "selection": "all simulations with original reward < 1",
        "count": len(records),
        "by_domain": {
            domain: len(items) for domain, items in by_domain.items()
        },
        "records": records,
    }
    OUT.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"wrote {OUT}: {len(records)} failures "
        f"({', '.join(f'{d}={len(items)}' for d, items in by_domain.items())})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
