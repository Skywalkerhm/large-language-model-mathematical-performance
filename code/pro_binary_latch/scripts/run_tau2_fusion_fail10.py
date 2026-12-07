"""Run the FoldX-PBL fusion agent on selected tau2 failure tasks."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT.parents[1]
MANIFEST = ROOT / "data" / "tau2_fail10.json"
LOG_DIR = ROOT / "reports" / "logs"
PYTHON = APP_ROOT / "judgment_router_demo" / ".venv_tau2bench" / "Scripts" / "python.exe"
LAUNCHER = ROOT / "integration" / "run_tau2_fusion.py"
DEV_KEY = APP_ROOT / "judgment_router_demo" / "data" / "dev_api_key.txt"


def service_ready(url: str) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=3):
            return True
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--domain",
        choices=("airline", "retail", "telecom", "all"),
        default="all",
    )
    parser.add_argument("--task-id", action="append", default=[])
    parser.add_argument(
        "--agent",
        choices=("pbl", "foldx", "fusion"),
        default="fusion",
    )
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--save-prefix", default="pro_fusion_fail10_20261112")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--max-steps", type=int, default=30)
    parser.add_argument("--seed", type=int, default=300)
    parser.add_argument("--user-llm", default="openai/qwen3.8-max")
    args = parser.parse_args()

    if not MANIFEST.is_file():
        raise SystemExit(f"missing manifest: {MANIFEST}")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    selected = set(args.task_id)
    by_domain: dict[str, list[str]] = {}
    for record in manifest["records"]:
        if selected and record["task_id"] not in selected:
            continue
        by_domain.setdefault(record["domain"], []).append(record["task_id"])

    if not service_ready("http://127.0.0.1:8791/health"):
        raise SystemExit("4B judgment service is offline on 127.0.0.1:8791")
    if not service_ready("http://127.0.0.1:8800/api/status"):
        raise SystemExit("Pro router is offline on 127.0.0.1:8800")
    if not DEV_KEY.is_file():
        raise SystemExit(f"missing local API key: {DEV_KEY}")

    env = os.environ.copy()
    env["OPENAI_API_KEY"] = (
        env.get("OPENAI_API_KEY", "").strip()
        or DEV_KEY.read_text(encoding="utf-8").strip()
    )
    env["OPENAI_BASE_URL"] = "http://127.0.0.1:8800/v1"
    env["PYTHONUTF8"] = "1"

    domains = (
        ("airline", "retail", "telecom")
        if args.domain == "all"
        else (args.domain,)
    )
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    agent_names = {
        "pbl": "pro_binary_latch_agent",
        "foldx": "foldx_only_agent",
        "fusion": "pro_binary_fusion_agent",
    }
    started_all = time.perf_counter()
    for domain in domains:
        task_ids = by_domain.get(domain, [])
        if not task_ids:
            continue
        save_to = f"{args.save_prefix}_{domain}"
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
            agent_names[args.agent],
            "--agent-llm",
            "openai/auto",
            "--agent-llm-args",
            '{"temperature":0.0}',
            "--user-llm",
            args.user_llm,
            "--user-llm-args",
            '{"temperature":0.0,"extra_body":{"enable_thinking":false}}',
            "--communicate-judge",
            '{"model":"openai/qwen3.8-max","model_args":{"temperature":0.0}}',
            "--max-steps",
            str(args.max_steps),
            "--timeout",
            str(args.timeout),
            "--max-concurrency",
            str(args.concurrency),
            "--seed",
            str(args.seed),
            "--save-to",
            save_to,
            "--auto-resume",
        ]
        log_path = LOG_DIR / f"{save_to}.log"
        print(
            f"\n=== {domain}: {len(task_ids)} fusion tasks, "
            f"concurrency={args.concurrency}, save_to={save_to} ===",
            flush=True,
        )
        print(f"log: {log_path}", flush=True)
        started = time.perf_counter()
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command,
                cwd=str(APP_ROOT),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            assert process.stdout is not None
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            returncode = process.wait()
        elapsed = time.perf_counter() - started
        print(
            f"=== {domain} finished: exit={returncode}, "
            f"elapsed={elapsed/60:.1f} min ===",
            flush=True,
        )
        if returncode != 0:
            return returncode

    print(
        f"\nAll requested domains finished in "
        f"{(time.perf_counter() - started_all)/60:.1f} min",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
