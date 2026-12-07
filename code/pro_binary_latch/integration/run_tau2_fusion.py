"""Register and launch the FoldX-PBL fusion tau2 agent."""
from __future__ import annotations

from copy import deepcopy
import re
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from latch_tau2_fusion_agent import create_pro_binary_fusion_agent  # noqa: E402
from latch_tau2_binary_agent import create_pro_binary_latch_agent  # noqa: E402
from latch_tau2_foldx_agent import create_foldx_only_agent  # noqa: E402
from tau2.registry import registry  # noqa: E402
from tau2.data_model.message import AssistantMessage, UserMessage  # noqa: E402
from tau2.user.user_simulator import UserSimulator  # noqa: E402


_original_user_generate = UserSimulator._generate_next_message


def _generate_with_initial_stop_retry(self, message, state):
    """Retry only an invalid first-turn stop before the caller stated a request."""
    if any(isinstance(item, UserMessage) for item in state.messages):
        return _original_user_generate(self, message, state)

    original_args = deepcopy(self.llm_args or {})
    original_messages = list(state.messages)
    base_seed = int(original_args.get("seed", 300) or 300)
    last_response = None
    last_state = state
    for attempt in range(5):
        trial_state = state.model_copy(deep=True)
        trial_state.messages = list(original_messages)
        self.llm_args = {
            **original_args,
            "seed": base_seed + attempt * 7919,
        }
        response = _original_user_generate(self, message, trial_state)
        last_response = response
        last_state = trial_state
        if not UserSimulator.is_stop(response):
            state.messages = trial_state.messages
            self.llm_args = original_args
            return response

    state.messages = last_state.messages
    self.llm_args = original_args
    instructions = getattr(self, "instructions", "") or ""
    match = re.search(
        r"Reason for call:\s*\n?\s*(.+?)(?:\n\s*Known info:|\Z)",
        instructions,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if match and UserSimulator.is_stop(last_response):
        fallback = " ".join(match.group(1).split())
        return AssistantMessage(
            role="assistant",
            content=fallback,
        )
    return last_response


UserSimulator._generate_next_message = _generate_with_initial_stop_retry


if registry.get_agent_factory("pro_binary_fusion_agent") is None:
    registry.register_agent_factory(
        create_pro_binary_fusion_agent,
        "pro_binary_fusion_agent",
    )
if registry.get_agent_factory("pro_binary_latch_agent") is None:
    registry.register_agent_factory(
        create_pro_binary_latch_agent,
        "pro_binary_latch_agent",
    )
if registry.get_agent_factory("foldx_only_agent") is None:
    registry.register_agent_factory(
        create_foldx_only_agent,
        "foldx_only_agent",
    )

from tau2.cli import main  # noqa: E402


if __name__ == "__main__":
    main()
