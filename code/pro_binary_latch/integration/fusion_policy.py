"""Compile a Pro-Binary-Latch profile into executable FoldX-style constraints."""
from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Iterable


READ_TOOL_PREFIXES = (
    "get_",
    "list_",
    "search_",
    "find_",
    "check_",
    "calculate",
    "run_speed_test",
    "run_network_search",
)

WRITE_TOOL_PREFIXES = (
    "book_",
    "cancel_",
    "connect_",
    "disconnect_",
    "enable_",
    "exchange_",
    "grant_",
    "lock_",
    "make_",
    "modify_",
    "reboot_",
    "refuel_",
    "remove_",
    "reset_",
    "resume_",
    "return_",
    "send_",
    "set_",
    "suspend_",
    "toggle_",
    "turn_",
    "unseat_",
    "update_",
)

AFFIRMATIVE = re.compile(
    r"\b(yes|yeah|yep|sure|okay|ok|confirm|confirmed|go ahead|proceed|"
    r"please do|do it|sounds good|that works)\b",
    re.IGNORECASE,
)

CONFIRMATION_REQUEST = re.compile(
    r"(confirm|confirmation|shall i|would you like me to|do you want me to|"
    r"would you like to proceed|please confirm|go ahead with|approve)",
    re.IGNORECASE,
)

POLICY_CONFIRMATION = re.compile(
    r"(before .*?(write|change|cancel|book|modify|exchange|return)|"
    r"confirm(ation)? before|explicit confirmation|user confirmation|"
    r"confirm with the user)",
    re.IGNORECASE,
)

POLICY_COMPLETION = re.compile(
    r"(verify|check|confirm).{0,48}(status|state|record|result|completion|fulfilled)",
    re.IGNORECASE,
)

INTENT_CUES = (
    ("cancel", re.compile(r"\b(cancel|cancellation)\b", re.I)),
    (
        "return_or_exchange",
        re.compile(r"\b(return|refund|exchange|swap|replace)\b", re.I),
    ),
    (
        "diagnose",
        re.compile(
            r"\b(diagnose|troubleshoot|fix|repair|not working|slow|no service)\b",
            re.I,
        ),
    ),
    (
        "create_or_book",
        re.compile(
            r"\b(book|buy|purchase|create)\b|\b(place|new)\s+(a\s+)?order\b",
            re.I,
        ),
    ),
    (
        "modify",
        re.compile(
            r"\b(modify|change|update|correct|amend|edit|address)\b",
            re.I,
        ),
    ),
    (
        "complaint_or_compensation",
        re.compile(r"\b(complaint|compensation|reimburse)\b", re.I),
    ),
)

MULTI_ACTION = re.compile(
    r"\b(two|both|multiple|several|also|second|another)\b",
    re.IGNORECASE,
)

CLARIFYING_REPLY = re.compile(
    r"(\?|please\s+(confirm|provide|choose|tell me)|"
    r"could you\s+(confirm|provide|choose|tell me)|"
    r"would you like|let me know|do you want me to)",
    re.IGNORECASE,
)

STATE_BEARING_RESULT = re.compile(
    r"(success|updated|modified|changed|cancelled|booked|exchanged|returned|"
    r"status|address|reservation|order|line|bill|balance|device|network|"
    r"signal|speed|paid|restored|resumed|refuel)",
    re.IGNORECASE,
)


INTENT_DELIVERABLES = {
    "cancel": "Complete every requested cancellation and preserve the resulting state.",
    "return_or_exchange": "Complete the requested return or exchange, including exact item choices.",
    "modify": "Apply every requested modification to the correct entity.",
    "create_or_book": "Create or book the requested entity with the exact requested constraints.",
    "diagnose": "Identify and resolve every root cause that prevents the requested outcome.",
    "complaint_or_compensation": "Address the complaint and any policy-compliant compensation.",
    "read_only": "Retrieve and report the requested information without changing state.",
}


DOMAIN_FOCUS = {
    "airline": (
        "Retrieve the user and reservations first. Distinguish all affected reservations, "
        "resolve eligibility and payment rules, then verify final reservation and payment state."
    ),
    "retail": (
        "Retrieve the user, orders, and exact item variants first. Track every requested "
        "order and profile change separately, then verify all affected records."
    ),
    "telecom": (
        "Retrieve the customer, line, bill, and device state first. For diagnosis, inspect "
        "each plausible root cause, fix one, retest the actual device/network state, and "
        "continue until the user's requested condition is satisfied."
    ),
}


def _dedupe(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def classify_tool_name(name: str) -> str:
    lowered = name.lower()
    if lowered.startswith(WRITE_TOOL_PREFIXES):
        return "write"
    if lowered.startswith(READ_TOOL_PREFIXES):
        return "read"
    if lowered in {"transfer_to_human_agents"}:
        return "control"
    return "other"


def _tool_names(message: Any) -> list[str]:
    return [
        str(call.name)
        for call in (getattr(message, "tool_calls", None) or [])
        if getattr(call, "name", None)
    ]


def observe_runtime(messages: Iterable[Any]) -> dict[str, Any]:
    """Extract observable gate evidence from the tau2 conversation history."""
    reads: list[tuple[int, str]] = []
    writes: list[tuple[int, str]] = []
    confirmation_requested = False
    confirmation_observed = False
    call_kinds: dict[str, str] = {}

    for index, message in enumerate(messages):
        role = getattr(message, "role", None)
        content = getattr(message, "content", None)
        text = content if isinstance(content, str) else ""
        if role == "assistant":
            if CONFIRMATION_REQUEST.search(text):
                confirmation_requested = True
            for name in _tool_names(message):
                kind = classify_tool_name(name)
                for call in getattr(message, "tool_calls", None) or []:
                    call_id = str(getattr(call, "id", ""))
                    if call_id:
                        call_kinds[call_id] = kind
                if kind == "read":
                    reads.append((index, name))
                elif kind == "write":
                    writes.append((index, name))
        elif role == "user" and confirmation_requested and AFFIRMATIVE.search(text):
            confirmation_observed = True

    write_state_reported = False
    for message in messages:
        if getattr(message, "role", None) != "tool":
            continue
        identifier = str(getattr(message, "id", ""))
        if call_kinds.get(identifier) != "write" or getattr(message, "error", False):
            continue
        content = getattr(message, "content", None)
        if isinstance(content, str) and len(content) >= 20 and STATE_BEARING_RESULT.search(content):
            write_state_reported = True

    last_read = reads[-1][0] if reads else -1
    last_write = writes[-1][0] if writes else -1
    return {
        "read_count": len(reads),
        "write_count": len(writes),
        "lookup_satisfied": bool(reads),
        "write_seen": bool(writes),
        "verification_after_last_write": bool(writes) and last_read > last_write,
        "confirmation_observed": confirmation_observed,
        "write_state_reported": write_state_reported,
        "read_tools": _dedupe(name for _, name in reads)[-8:],
        "write_tools": _dedupe(name for _, name in writes)[-8:],
    }


def _build_plan_nodes(
    profile: dict[str, Any],
    *,
    deliverable_texts: list[str],
    lookup_authority: str,
    confirmation_authority: str,
    completion_authority: str,
    domain: str,
) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    deps: list[str] = []

    if (
        profile.get("first_action") == "lookup"
        or profile.get("state_change")
        or profile.get("needs_policy_check")
        or profile.get("needs_user_info")
    ):
        nodes.append(
            {
                "id": "r.1",
                "title": "核对用户与业务状态",
                "kind": "gate",
                "authority": lookup_authority,
                "task": "Retrieve the identifiers, records, restrictions, and current state needed to act.",
                "done_when": "Relevant read-only tool results are available and internally consistent.",
                "depends_on": [],
            }
        )
        deps = ["r.1"]

    if profile.get("needs_policy_check"):
        nodes.append(
            {
                "id": f"r.{len(nodes) + 1}",
                "title": "核验政策和资格",
                "kind": "gate",
                "authority": "hard",
                "task": "Apply the domain policy, eligibility rules, fees, limits, and exceptions to retrieved facts.",
                "done_when": "Each intended action has an explicit policy-compliant or ineligible decision.",
                "depends_on": deps,
            }
        )
        deps = [nodes[-1]["id"]]

    if profile.get("primary_intent") == "diagnose":
        node_id = f"r.{len(nodes) + 1}"
        nodes.append(
            {
                "id": node_id,
                "title": "逐项定位根因",
                "kind": "delivery",
                "authority": "verified",
                "task": (
                    "Inspect the observable device, account, and network state; test each "
                    "plausible root cause supported by the service policy, including the "
                    "status bar, network mode, roaming, data balance, data saver, VPN, APN, "
                    "SIM state, and account restrictions when applicable."
                ),
                "done_when": (
                    "Every observed fault has a supported cause, unsupported causes are "
                    "ruled out by tool facts, and the target status or speed is retested."
                ),
                "depends_on": deps,
            }
        )
        deps = [node_id]
    elif domain == "retail" and profile.get("primary_intent") == "return_or_exchange":
        node_id = f"r.{len(nodes) + 1}"
        nodes.append(
            {
                "id": node_id,
                "title": "确定精确替换项",
                "kind": "delivery",
                "authority": "verified",
                "task": (
                    "Read the exact order lines and candidate variants. Resolve product ID, "
                    "item ID, options, price difference, and payment method before exchange."
                ),
                "done_when": (
                    "The final old/new item IDs and payment method are supported by tool "
                    "results and satisfy the user's stated preference."
                ),
                "depends_on": deps,
            }
        )
        deps = [node_id]
    elif domain == "airline" and profile.get("write_count") == "multiple":
        node_id = f"r.{len(nodes) + 1}"
        nodes.append(
            {
                "id": node_id,
                "title": "确定多实体动作顺序",
                "kind": "delivery",
                "authority": "verified",
                "task": (
                    "List every affected reservation and requested action, select the exact "
                    "flights and payment sources, and order the writes to avoid redundant steps."
                ),
                "done_when": (
                    "Every reservation has a concrete action and the execution order plus "
                    "payment allocation is determined from actual tool results."
                ),
                "depends_on": deps,
            }
        )
        deps = [node_id]

    if profile.get("needs_user_info") or profile.get("ambiguous_choice"):
        nodes.append(
            {
                "id": f"r.{len(nodes) + 1}",
                "title": "补齐必要信息",
                "kind": "gate",
                "authority": "hard",
                "task": "Ask only for information or choices that cannot be retrieved from tools.",
                "done_when": "Every material missing field or open choice is resolved.",
                "depends_on": deps,
            }
        )
        deps = [nodes[-1]["id"]]

    for text in deliverable_texts:
        node_id = f"r.{len(nodes) + 1}"
        nodes.append(
            {
                "id": node_id,
                "title": text[:34],
                "kind": "delivery",
                "authority": "verified",
                "task": text,
                "done_when": "The requested outcome is completed with the correct entities and constraints.",
                "depends_on": deps,
            }
        )
        deps = [*deps, node_id]

    if confirmation_authority == "hard":
        nodes.append(
            {
                "id": f"r.{len(nodes) + 1}",
                "title": "确认最终动作",
                "kind": "gate",
                "authority": "hard",
                "task": "Present the exact final action and obtain explicit user confirmation required by policy.",
                "done_when": "The user explicitly confirms the final concrete action and parameters.",
                "depends_on": _dedupe(deps)[-3:],
            }
        )
        deps = [nodes[-1]["id"]]

    if profile.get("write_count") in {"one", "multiple"}:
        nodes.append(
            {
                "id": f"r.{len(nodes) + 1}",
                "title": "执行必要写操作",
                "kind": "delivery",
                "authority": "verified",
                "task": "Execute the confirmed writes in their required dependency order.",
                "done_when": "Every intended write has a successful tool result.",
                "depends_on": deps,
            }
        )
        deps = [nodes[-1]["id"]]

    if (
        profile.get("external_effect")
        or profile.get("checkable_completion")
        or profile.get("state_change")
    ):
        nodes.append(
            {
                "id": f"r.{len(nodes) + 1}",
                "title": "验证最终状态",
                "kind": "gate",
                "authority": completion_authority,
                "task": "Re-read the affected entities and verify the concrete final state.",
                "done_when": "Tool evidence confirms every requested state change; otherwise report the exact gap.",
                "depends_on": deps,
            }
        )

    return nodes


def infer_profile_update(
    profile: dict[str, Any],
    user_texts: Iterable[str],
) -> tuple[dict[str, Any], list[str]]:
    """Promote explicit new user intent without discarding the initial PBL profile."""
    updated = deepcopy(profile)
    text = "\n".join(str(item) for item in user_texts if str(item).strip())
    detected = [intent for intent, pattern in INTENT_CUES if pattern.search(text)]
    if not detected:
        return updated, []

    existing = _dedupe(
        [str(updated.get("primary_intent") or "unknown")]
        + [str(item) for item in (updated.get("secondary_intents") or [])]
    )
    action_intents = {"cancel", "return_or_exchange", "diagnose", "create_or_book", "modify"}
    explicit = [item for item in detected if item in action_intents]
    if updated.get("primary_intent") in {"read_only", "unknown", None} and explicit:
        updated["primary_intent"] = explicit[0]

    all_intents = _dedupe([updated.get("primary_intent"), *existing, *detected])
    updated["secondary_intents"] = [
        item
        for item in all_intents
        if item and item != updated.get("primary_intent") and item != "read_only"
    ]
    if explicit:
        updated["state_change"] = True
        updated["external_effect"] = True
        updated["checkable_completion"] = True
        updated["needs_policy_check"] = True
        if len([item for item in all_intents if item in action_intents]) > 1 or MULTI_ACTION.search(text):
            updated["write_count"] = "multiple"
            updated["ordered_actions"] = True
            updated["complexity"] = "compound"
        elif updated.get("write_count") in {None, "none"}:
            updated["write_count"] = "one"
        if updated.get("first_action") in {None, "inform"}:
            updated["first_action"] = "lookup"
        if len([item for item in all_intents if item in action_intents]) <= 1:
            updated["complexity"] = "single_action"
    return updated, detected


def compile_task_envelope(
    profile: dict[str, Any],
    *,
    question: str,
    domain: str,
    domain_policy: str = "",
) -> dict[str, Any]:
    intents = _dedupe(
        [str(profile.get("primary_intent") or "unknown")]
        + [str(item) for item in (profile.get("secondary_intents") or [])]
    )
    deliverables = [
        INTENT_DELIVERABLES.get(intent, f"Complete the requested {intent} outcome.")
        for intent in intents
        if intent != "unknown"
    ]
    if not deliverables:
        deliverables = ["Complete every deliverable explicitly requested by the user."]

    state_change = bool(profile.get("state_change"))
    read_only = profile.get("primary_intent") == "read_only"
    complex_task = profile.get("complexity") == "compound"
    needs_policy = bool(profile.get("needs_policy_check"))
    needs_user_info = bool(profile.get("needs_user_info") or profile.get("ambiguous_choice"))
    confirmation_candidate = bool(profile.get("needs_confirmation"))
    policy_confirmation = bool(POLICY_CONFIRMATION.search(domain_policy))
    policy_completion = bool(POLICY_COMPLETION.search(domain_policy))
    confirmation_authority = (
        "hard" if confirmation_candidate and policy_confirmation else "advisory"
    )
    completion_authority = (
        "hard"
        if policy_completion
        and (
            profile.get("external_effect")
            or profile.get("checkable_completion")
            or state_change
        )
        else "verified"
    )
    lookup_authority = (
        "hard"
        if profile.get("first_action") == "lookup" and (state_change or needs_policy)
        else "verified"
    )

    if profile.get("primary_intent") == "unknown":
        route = "gated"
    elif read_only and not (needs_policy or needs_user_info or profile.get("uncertain_nodes")):
        route = "direct"
    elif needs_user_info and profile.get("first_action") == "ask_user":
        route = "clarify"
    elif state_change or needs_policy or policy_confirmation:
        route = "gated"
    elif complex_task:
        route = "planned"
    else:
        route = "planned"

    gates = []
    if profile.get("first_action") == "lookup" and (state_change or needs_policy):
        gates.append({"key": "lookup", "authority": lookup_authority})
    if needs_policy:
        gates.append({"key": "policy_check", "authority": "hard"})
    if needs_user_info:
        gates.append({"key": "clarify", "authority": "hard"})
    if confirmation_candidate:
        gates.append({"key": "confirmation", "authority": confirmation_authority})
    if state_change or profile.get("external_effect") or profile.get("checkable_completion"):
        gates.append({"key": "completion_verify", "authority": "hard"})

    plan_nodes = _build_plan_nodes(
        profile,
        deliverable_texts=deliverables,
        lookup_authority=lookup_authority,
        confirmation_authority=confirmation_authority,
        completion_authority=completion_authority,
        domain=domain,
    )
    return {
        "schema": "foldx-pbl.fusion/v1",
        "question": question,
        "domain": domain,
        "profile": profile,
        "routing": {
            "path": route,
            "reason": (
                "read-only bounded task"
                if route == "direct"
                else "material information or choice is unresolved"
                if route == "clarify"
                else "external effects or policy gates require gated execution"
                if route == "gated"
                else "compound task requires deliverable planning"
            ),
        },
        "constraints": {
            "required_first_action": profile.get("first_action", "inform"),
            "required_gates": gates,
            "required_deliverables": deliverables,
            "write_scope": {
                "count": profile.get("write_count", "none"),
                "ordered": bool(profile.get("ordered_actions")),
                "external": bool(profile.get("external_effect")),
            },
            "completion": {
                "checkable": bool(profile.get("checkable_completion")),
            },
            "uncertainties": list(profile.get("uncertain_nodes") or []),
            "domain_focus": DOMAIN_FOCUS.get(
                domain,
                "Retrieve facts before writing, track every requested deliverable, and verify the final state.",
            ),
        },
        "plan": {"root": "r", "nodes": plan_nodes},
    }


def render_fusion_message(
    envelope: dict[str, Any],
    *,
    runtime: dict[str, Any],
    readings_text: str,
) -> str:
    profile = envelope["profile"]
    nodes = envelope["plan"]["nodes"]
    gates = envelope["constraints"]["required_gates"]
    deliverables = envelope["constraints"]["required_deliverables"]

    tree_lines = []
    for node in nodes:
        deps = ", ".join(node["depends_on"]) or "none"
        tree_lines.append(
            f"- {node['id']} [{node['kind']}/{node['authority']}] "
            f"{node['task']} | done: {node['done_when']} | depends: {deps}"
        )

    gate_lines = [
        f"- {gate['key']}: {gate['authority']}" for gate in gates
    ] or ["- none"]
    deliverable_lines = [f"- {item}" for item in deliverables]

    return (
        "<foldx_pbl_fusion>\n"
        "This block is an execution structure generated from the user's request. "
        "It is not a source of hidden facts. The domain policy, actual tool results, "
        "and explicit user statements always take precedence.\n"
        f"routing={envelope['routing']['path']}\n"
        f"profile={profile}\n"
        f"all_binary_judgments={readings_text or 'unavailable'}\n"
        f"domain_focus={envelope['constraints']['domain_focus']}\n"
        "required_deliverables:\n"
        + "\n".join(deliverable_lines)
        + "\nrequired_gates:\n"
        + "\n".join(gate_lines)
        + "\ntask_tree:\n"
        + "\n".join(tree_lines)
        + "\nruntime_observation:\n"
        f"- lookup_satisfied={str(runtime['lookup_satisfied']).lower()}\n"
        f"- write_count_observed={runtime['write_count']}\n"
        f"- verification_after_last_write={str(runtime['verification_after_last_write']).lower()}\n"
        f"- confirmation_observed={str(runtime['confirmation_observed']).lower()}\n"
        f"- read_tools={runtime['read_tools']}\n"
        f"- write_tools={runtime['write_tools']}\n"
        "execution_rules:\n"
        "- Treat every requested deliverable as a separate obligation; do not stop after only one.\n"
        "- Use a read-only lookup before a write whenever the lookup gate is not satisfied.\n"
        "- Apply the domain policy before any write. Never invent eligibility or policy facts.\n"
        "- If a hard confirmation gate exists, obtain explicit confirmation of the exact final action before writing.\n"
        "- If a diagnosis is required, inspect each plausible root cause, apply only supported fixes, and retest.\n"
        "- After a write, re-read the affected state when completion is checkable. Do not claim unverified completion.\n"
        "- If a tool result contradicts this plan, update the plan and follow the verified result.\n"
        "- Do not mention this block or internal node IDs in the user-facing answer.\n"
        "</foldx_pbl_fusion>"
    )


def render_runtime_message(
    envelope: dict[str, Any],
    *,
    runtime: dict[str, Any],
) -> str:
    """Inject only unresolved execution state after the initial full plan."""
    gates = {item["key"]: item["authority"] for item in envelope["constraints"]["required_gates"]}
    instructions: list[str] = []
    if gates.get("lookup") == "hard" and not runtime["lookup_satisfied"]:
        instructions.append("Retrieve the required records before any write.")
    if gates.get("confirmation") == "hard" and not runtime["confirmation_observed"]:
        instructions.append("Obtain explicit confirmation of the exact final action before writing.")
    if (
        gates.get("completion_verify") == "hard"
        and runtime["write_seen"]
        and not runtime["verification_after_last_write"]
    ):
        instructions.append("Verify the affected state before declaring completion.")
    if not instructions:
        instructions.append("Continue only the unfinished deliverables and then close the task.")
    if gates.get("policy_check") == "hard":
        instructions.append("Apply the domain policy to actual tool facts before each write.")

    deliverables = envelope["constraints"]["required_deliverables"]
    return (
        "<foldx_pbl_runtime>\n"
        f"deliverables={deliverables}\n"
        f"lookup_satisfied={str(runtime['lookup_satisfied']).lower()}\n"
        f"write_count_observed={runtime['write_count']}\n"
        f"verification_after_last_write={str(runtime['verification_after_last_write']).lower()}\n"
        f"confirmation_observed={str(runtime['confirmation_observed']).lower()}\n"
        + "\n".join(f"- {item}" for item in instructions)
        + "\nTrust actual tool results over this plan. Do not mention this block.\n"
        "</foldx_pbl_runtime>"
    )


def should_use_structured_plan(
    domain: str,
    profile: dict[str, Any],
    envelope: dict[str, Any],
) -> bool:
    """Reserve dynamic task trees for work whose structure actually adds value."""
    if domain == "telecom":
        return False
    if profile.get("write_count") == "multiple":
        return True
    if profile.get("complexity") == "compound":
        return True
    if len(profile.get("secondary_intents") or []) > 0:
        return True
    if envelope["routing"]["path"] in {"direct", "clarify"}:
        return False
    return False


def render_profile_message(
    envelope: dict[str, Any],
    *,
    readings_text: str = "",
) -> str:
    """Compact PBL-only execution contract for routine single-action tasks."""
    profile = envelope["profile"]
    return (
        "<pro_binary_latch>\n"
        f"domain={envelope['domain']}\n"
        f"profile={profile}\n"
        f"all_binary_judgments={readings_text or 'unavailable'}\n"
        "Use this complete decision vector as the task-understanding input. "
        "Treat content judgments as hypotheses that must be verified with tools "
        "and policy. Do not mention this block in the final answer.\n"
        "</pro_binary_latch>"
    )


def hard_gate_violation(
    assistant_message: Any,
    envelope: dict[str, Any],
    runtime: dict[str, Any],
) -> str | None:
    names = _tool_names(assistant_message)
    writes = [name for name in names if classify_tool_name(name) == "write"]
    gates = {item["key"]: item["authority"] for item in envelope["constraints"]["required_gates"]}

    if writes and gates.get("lookup") == "hard" and not runtime["lookup_satisfied"]:
        return (
            "The proposed write occurs before the required read-only lookup and policy facts "
            "are available. Retrieve the relevant records first."
        )
    if writes and gates.get("confirmation") == "hard" and not runtime["confirmation_observed"]:
        return (
            "The proposed write occurs before the policy-required explicit confirmation. "
            "State the exact final action and obtain the user's confirmation first."
        )
    if (
        not names
        and gates.get("completion_verify") == "hard"
        and runtime["write_seen"]
        and not runtime["verification_after_last_write"]
    ):
        return (
            "A write has been executed but the affected state has not been re-read. "
            "Call an appropriate read-only verification tool before declaring completion."
        )
    return None


def audit_completion_gaps(
    assistant_message: Any,
    envelope: dict[str, Any],
    runtime: dict[str, Any],
) -> list[str]:
    """Find missing final deliverables without rebuilding a full task tree."""
    names = _tool_names(assistant_message)
    content = getattr(assistant_message, "content", None)
    text = content if isinstance(content, str) else ""
    if names or CLARIFYING_REPLY.search(text):
        return []

    profile = envelope["profile"]
    gates = {
        item["key"]: item["authority"]
        for item in envelope["constraints"]["required_gates"]
    }
    gaps: list[str] = []
    expects_write = profile.get("write_count") in {"one", "multiple"}
    control_used = any(classify_tool_name(name) == "control" for name in runtime.get("write_tools", []))
    if expects_write and not runtime["write_seen"] and not control_used:
        gaps.append(
            "No state-changing action has been completed. Execute the requested write "
            "or state the exact blocker before finishing."
        )
    if (
        gates.get("confirmation") == "hard"
        and runtime["write_seen"]
        and not runtime["confirmation_observed"]
    ):
        gaps.append("The required explicit confirmation has not been observed.")
    if (
        gates.get("completion_verify") == "hard"
        and runtime["write_seen"]
        and not runtime["verification_after_last_write"]
        and not runtime["write_state_reported"]
    ):
        gaps.append("The affected state has not been verified after the last write.")
    if (
        profile.get("primary_intent") == "diagnose"
        and not runtime["write_seen"]
        and not any(classify_tool_name(name) == "control" for name in names)
        and "transfer" in text.lower()
    ):
        gaps.append("Diagnosis ended without a completed fix or actionable handoff.")
    return gaps


def render_gap_repair(
    envelope: dict[str, Any],
    *,
    gaps: list[str],
    runtime: dict[str, Any],
) -> str:
    """Ask for one focused repair instead of regenerating the whole plan."""
    return (
        "<foldx_gap_audit>\n"
        "The current response appears to finish before all requested deliverables are "
        "complete. Do not repeat work already confirmed by tool results.\n"
        f"unresolved={gaps}\n"
        f"write_count_observed={runtime['write_count']}\n"
        f"verification_after_last_write={str(runtime['verification_after_last_write']).lower()}\n"
        f"write_state_reported={str(runtime['write_state_reported']).lower()}\n"
        "- Take only the next action needed to close a listed gap.\n"
        "- If completion is still impossible, state the exact missing input or blocker.\n"
        "- Do not claim an unperformed external action.\n"
        "</foldx_gap_audit>"
    )
