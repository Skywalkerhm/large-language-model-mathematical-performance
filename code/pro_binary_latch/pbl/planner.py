"""Deterministic workflow planning from a TaskParseProfile."""
from __future__ import annotations

from typing import Any


def build_workflow(profile: dict[str, Any]) -> dict[str, Any]:
    """Convert a profile into a safe, inspectable execution plan."""
    steps: list[dict[str, Any]] = []

    if profile.get("first_action") == "lookup" or profile.get(
        "needs_policy_check"
    ):
        steps.append(
            {
                "id": "retrieve",
                "kind": "read",
                "purpose": "Retrieve identifiers, current state, and policy facts.",
            }
        )
    if profile.get("needs_user_info") or profile.get("first_action") == "ask_user":
        steps.append(
            {
                "id": "clarify",
                "kind": "interaction",
                "purpose": "Ask only for the missing information required to proceed safely.",
            }
        )
    if profile.get("needs_confirmation"):
        steps.append(
            {
                "id": "confirm",
                "kind": "gate",
                "purpose": "Present the exact intended action and obtain an explicit yes.",
            }
        )

    write_count = profile.get("write_count", "none")
    if write_count == "multiple":
        steps.append(
            {
                "id": "execute_writes",
                "kind": "write",
                "purpose": "Execute each required state change, preserving dependency order.",
                "max_iterations": profile.get("write_budget", 8),
            }
        )
    elif write_count == "one":
        steps.append(
            {
                "id": "execute_write",
                "kind": "write",
                "purpose": "Execute one verified state change.",
            }
        )

    if profile.get("checkable_completion"):
        steps.append(
            {
                "id": "verify",
                "kind": "verification",
                "purpose": "Check the concrete database, device, account, or output state.",
            }
        )
    steps.append(
        {
            "id": "finish",
            "kind": "response",
            "purpose": "Report completion, blockers, or the exact remaining user action.",
        }
    )

    uncertain = list(profile.get("uncertain_nodes") or [])
    if uncertain and profile.get("risk_level") in {
        "high",
        "high_confirmation_required",
    }:
        fallback = "escalate"
    elif uncertain or profile.get("needs_user_info"):
        fallback = "clarify"
    else:
        fallback = "fallback_model"

    return {
        "profile_version": profile.get("profile_version", 1),
        "risk_level": profile.get("risk_level"),
        "uncertain_nodes": uncertain,
        "fallback": fallback,
        "steps": steps,
    }


def assess_progress(
    profile: dict[str, Any],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Classify a step result without asking a model to summarize progress."""
    step_index = int(evidence.get("step_index", 0) or 0)
    max_steps = int(evidence.get("max_steps", profile.get("max_steps", 30)) or 30)
    remaining = max(0, max_steps - step_index)

    if evidence.get("verification_passed") is True or evidence.get(
        "task_complete"
    ) is True:
        return {
            "state": "ready",
            "reason": "verified_completion",
            "remaining_steps": remaining,
        }
    if evidence.get("blocked") is True or evidence.get("error"):
        return {
            "state": "blocked",
            "reason": evidence.get("blocked_reason") or "step_error",
            "remaining_steps": remaining,
        }
    if int(evidence.get("repeated_tool_calls", 0) or 0) >= 2 or int(
        evidence.get("repeated_tool_results", 0) or 0
    ) >= 2:
        return {
            "state": "blocked",
            "reason": "repeated_action",
            "remaining_steps": remaining,
        }
    if evidence.get("user_waiting") is True and profile.get("needs_user_info"):
        return {
            "state": "clarify",
            "reason": "waiting_for_user",
            "remaining_steps": remaining,
        }
    if remaining <= 2:
        return {
            "state": "near_budget",
            "reason": "step_budget_exhausting",
            "remaining_steps": remaining,
        }
    return {
        "state": "progress",
        "reason": "normal",
        "remaining_steps": remaining,
    }
