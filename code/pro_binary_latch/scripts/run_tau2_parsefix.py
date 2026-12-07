"""Rerun only tasks affected by a 4B parse HTTP error."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT.parents[1]
MANIFEST = ROOT / "data" / "tau2_parsefix_tasks.json"
PYTHON = APP_ROOT / "judgment_router_demo" / ".venv_tau2bench" / "Scripts" / "python.exe"
LAUNCHER = ROOT / "integration" / "run_tau2_binary.py"


def main() -> int:
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    env = os.environ.copy()
    env["OPENAI_BASE_URL"] = "http://127.0.0.1:8800/v1"
    env["PYTHONUTF8"] = "1"
    if not env.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is required")
    for domain in ("airline", "retail", "telecom"):
        task_ids = payload.get("task_ids", {}).get(domain, [])
        if not task_ids:
            continue
        save_to = f"pro_binary_parsefix_{domain}_20261106"
        command = [
            str(PYTHON),
            str(LAUNCHER),
            "run",
            "--benchmark",
            "none",
            "--domain",
            domain,
            "--task-ids",
            *task_ids,
            "--agent",
            "pro_binary_latch_agent",
            "--agent-llm",
            "openai/auto",
            "--agent-llm-args",
            '{"temperature":0.0}',
            "--user-llm",
            "openai/qwen3.7-plus",
            "--user-llm-args",
            '{"temperature":0.0,"extra_body":{"enable_thinking":false}}',
            "--communicate-judge",
            '{"model":"openai/qwen3.8-max","model_args":{"temperature":0.0}}',
            "--max-steps",
            "30",
            "--timeout",
            "120",
            "--max-concurrency",
            "3",
            "--seed",
            "300",
            "--save-to",
            save_to,
            "--auto-resume",
        ]
        print(
            f"\n=== parsefix {domain}: {len(task_ids)} tasks -> {save_to} ===",
            flush=True,
        )
        returncode = subprocess.call(command, cwd=str(APP_ROOT), env=env)
        if returncode != 0:
            return returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
