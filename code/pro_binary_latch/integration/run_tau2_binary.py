"""Launcher that registers the Pro-Binary-LATCH tau2 agent and runs tau2."""
from __future__ import annotations

import os
import sys
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
APP_ROOT = PROJECT.parents[1]
JUDGE_ROOT = APP_ROOT / "judgment_router_demo"
BENCH_ROOT = JUDGE_ROOT / "benchmarks"
for path in (PROJECT, PROJECT / "integration", JUDGE_ROOT, BENCH_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from latch_tau2_binary_agent import create_pro_binary_latch_agent  # noqa: E402
from tau2.registry import registry  # noqa: E402


if registry.get_agent_factory("pro_binary_latch_agent") is None:
    registry.register_agent_factory(
        create_pro_binary_latch_agent, "pro_binary_latch_agent"
    )

from tau2.cli import main  # noqa: E402


if __name__ == "__main__":
    main()
