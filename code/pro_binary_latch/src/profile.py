"""Assemble a complete binary decision vector into a downstream task profile."""
from __future__ import annotations

from typing import Any

from .tree_spec import INTENT_NODE_IDS, NODE_BY_ID, QuestionNode, path_to


INTENT_LABELS = {
    "W1_CANCEL": "cancel",
    "W2_RETURN": "return_or_exchange",
    "W3_MODIFY": "modify",
    "W4_CREATE": "create_or_book",
    "W5_DIAGNOSE": "diagnose",
    "W6_COMPLAINT": "complaint_or_compensation",
    "R1_READ_ONLY": "read_only",
}

# More specific intents win over broader labels when both are plausible.
INTENT_SPECIFICITY = (
    "W5_DIAGNOSE",
    "W1_CANCEL",
    "W2_RETURN",
    "W4_CREATE",
    "W6_COMPLAINT",
    "W3_MODIFY",
    "R1_READ_ONLY",
)


def _yes(readings: dict[str, dict[str, Any]], node_id: str) -> float:
    return float(readings[node_id]["p_yes"])


def _choice(readings: dict[str, dict[str, Any]], node_id: str) -> str:
    return str(readings[node_id]["answer"])


def build_profile(
    readings: dict[str, dict[str, Any]],
    *,
    nodes: tuple[QuestionNode, ...],
) -> dict[str, Any]:
    missing = [node.id for node in nodes if node.id not in readings]
    if missing:
        raise ValueError(f"missing readings: {missing}")

    intent_scores = {
        INTENT_LABELS[node_id]: round(_yes(readings, node_id), 6)
        for node_id in INTENT_NODE_IDS
    }
    primary_node_id = "R1_READ_ONLY"
    for node_id in INTENT_SPECIFICITY:
        if _yes(readings, node_id) >= 0.55:
            primary_node_id = node_id
            break
    primary_intent = INTENT_LABELS[primary_node_id]
    primary_score = intent_scores[primary_intent]

    state_change = _choice(readings, "R0_STATE_CHANGE") == "yes"
    multi_intent = _yes(readings, "C1_MULTI_INTENT") >= 0.5
    multi_entity = _yes(readings, "C3_MULTI_ENTITY") >= 0.5
    policy = _yes(readings, "C4_POLICY") >= 0.5
    price = _yes(readings, "C5_PRICE") >= 0.5
    missing_info = _yes(readings, "C6_MISSING_INFO") >= 0.5
    ambiguous = _yes(readings, "C7_AMBIGUOUS") >= 0.5
    high_risk = _yes(readings, "C8_HIGH_RISK") >= 0.5
    confirmation = _yes(readings, "C9_CONFIRMATION") >= 0.5
    refuse = _yes(readings, "C10_REFUSE") >= 0.5
    lookup = _yes(readings, "E1_LOOKUP") >= 0.5
    ask_first = _yes(readings, "E2_ASK_FIRST") >= 0.5
    multi_write = _yes(readings, "E3_MULTI_WRITE") >= 0.5
    ordered = _yes(readings, "E4_ORDERED") >= 0.5
    external = _yes(readings, "E5_EXTERNAL_EFFECT") >= 0.5
    checkable = _yes(readings, "E6_DONE_CRITERION") >= 0.5

    if (
        multi_intent
        or multi_entity
        or multi_write
        or (policy and price)
        or (primary_intent == "diagnose" and policy)
    ):
        complexity = "compound"
    elif state_change:
        complexity = "single_action"
    else:
        complexity = "read_only"

    high_impact_intent = primary_intent in {"cancel", "return_or_exchange"}
    high_impact_diagnosis = primary_intent == "diagnose" and state_change
    high_impact_multi_write = high_risk and multi_write
    if (
        high_impact_intent
        or high_impact_diagnosis
        or high_impact_multi_write
        or (high_risk and primary_intent not in {"modify", "read_only"})
    ):
        risk_level = "high"
    elif state_change or high_risk:
        risk_level = "medium"
    else:
        risk_level = "low"

    if lookup and (state_change or missing_info or policy):
        first_action = "lookup"
    elif ask_first or missing_info or ambiguous:
        first_action = "ask_user"
    elif state_change:
        first_action = "write"
    else:
        first_action = "inform"

    uncertain_nodes = [
        node.id
        for node in nodes
        if readings[node.id]["confidence"] < 0.65
        or readings[node.id]["margin"] < 0.12
    ]
    accepted = [
        readings[node.id]["confidence"]
        for node in nodes
        if node.id not in uncertain_nodes
    ]
    profile_confidence = (
        round(sum(accepted) / len(accepted), 6) if accepted else 0.0
    )

    path_ids = path_to(primary_node_id, nodes)
    path = [
        f"{node_id}={readings[node_id]['answer']}" for node_id in path_ids
    ]
    decision_vector = [1 if readings[node.id]["answer"] == "yes" else 0 for node in nodes]
    write_count = "multiple" if multi_write else ("one" if state_change else "none")

    secondary_intents = [
        label
        for label, score in sorted(
            intent_scores.items(), key=lambda item: item[1], reverse=True
        )
        if label != primary_intent and score >= 0.5
    ]

    return {
        "primary_intent": primary_intent,
        "primary_intent_score": primary_score,
        "intent_scores": intent_scores,
        "secondary_intents": secondary_intents,
        "state_change": state_change,
        "complexity": complexity,
        "risk_level": risk_level,
        "needs_policy_check": policy,
        "needs_confirmation": confirmation,
        "needs_user_info": missing_info,
        "ambiguous_choice": ambiguous,
        "refuse_if_ineligible": refuse,
        "first_action": first_action,
        "write_count": write_count,
        "ordered_actions": ordered,
        "external_effect": external,
        "checkable_completion": checkable,
        "path": path,
        "decision_vector": decision_vector,
        "uncertain_nodes": uncertain_nodes,
        "profile_confidence": profile_confidence,
        "action_plan": {
            "retrieve_before_write": lookup,
            "clarify_before_write": ask_first or missing_info or ambiguous,
            "write_count": write_count,
            "ordered_actions": ordered,
            "checkable_completion": checkable,
        },
    }


def compact_profile_text(profile: dict[str, Any]) -> str:
    """Render the profile as a compact system-message hint."""
    flags = [
        f"intent={profile['primary_intent']}",
        f"complexity={profile['complexity']}",
        f"risk={profile['risk_level']}",
        f"policy={str(profile['needs_policy_check']).lower()}",
        f"confirm={str(profile['needs_confirmation']).lower()}",
        f"user_info={str(profile['needs_user_info']).lower()}",
        f"first={profile['first_action']}",
        f"writes={profile['write_count']}",
    ]
    if profile["uncertain_nodes"]:
        flags.append("verify=" + ",".join(profile["uncertain_nodes"]))
    return "<pro_binary_latch>" + " ".join(flags) + "</pro_binary_latch>"
