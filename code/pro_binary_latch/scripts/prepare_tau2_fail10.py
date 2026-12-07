"""Extract ten genuine tau2 failures for the binary-parse pilot."""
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
OUT = ROOT / "data" / "tau2_fail10.json"

SELECTED = {
    "airline": ["7", "14", "22", "35"],
    "retail": ["9", "22", "39", "41"],
    "telecom": [
        "[mobile_data_issue]bad_network_preference|bad_vpn|data_saver_mode_on|data_usage_exceeded|user_abroad_roaming_disabled_off[PERSONA:Easy]",
        "[service_issue]lock_sim_card_pin|overdue_bill_suspension[PERSONA:Easy]",
    ],
}


def first_user_message(simulation: dict) -> str:
    for message in simulation.get("messages") or []:
        if message.get("role") == "user":
            return str(message.get("content") or "")
    return ""


def main() -> int:
    records = []
    for domain, task_ids in SELECTED.items():
        path = SIM_ROOT / f"latch_tau2_latency_{domain}_20261106" / "results.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        tasks = {str(task["id"]): task for task in payload.get("tasks") or []}
        simulations = {
            str(sim["task_id"]): sim for sim in payload.get("simulations") or []
        }
        for task_id in task_ids:
            task = tasks[task_id]
            simulation = simulations[task_id]
            reward_info = simulation.get("reward_info") or {}
            records.append(
                {
                    "domain": domain,
                    "task_id": task_id,
                    "reward": reward_info.get("reward"),
                    "termination_reason": simulation.get("termination_reason"),
                    "duration": simulation.get("duration"),
                    "purpose": (task.get("description") or {}).get("purpose"),
                    "scenario_instructions": (
                        (task.get("user_scenario") or {}).get("instructions") or {}
                    ).get("task_instructions"),
                    "first_user_message": first_user_message(simulation),
                    "initial_db_match": (reward_info.get("db_check") or {}).get(
                        "db_match"
                    ),
                    "message_count": len(simulation.get("messages") or []),
                }
            )
    OUT.write_text(
        json.dumps(
            {
                "source": str(
                    SIM_ROOT / "latch_tau2_latency_*_20261106/results.json"
                ),
                "selection": "genuine reward=0 failures, not ready-rescued",
                "count": len(records),
                "records": records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {OUT} ({len(records)} tasks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
