"""Binary question tree for the first Pro-Binary-Latch prototype.

The tree is semantic rather than a strict execution path: every node is
answered on every request so the downstream profile always has a complete
decision vector. Parent links describe which higher-level decision a node
belongs to, and are used to build a readable path to the primary intent.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QuestionNode:
    id: str
    parent: str | None
    level: int
    group: str
    question: str
    yes_meaning: str
    no_meaning: str


TREE: tuple[QuestionNode, ...] = (
    QuestionNode(
        "R0_STATE_CHANGE",
        None,
        0,
        "operation",
        "To fulfill the user's request, is at least one external state-changing action likely required?",
        "The request is expected to change an order, reservation, account, payment, item, or device state.",
        "The request can plausibly be answered without changing external state.",
    ),
    QuestionNode(
        "R1_READ_ONLY",
        "R0_STATE_CHANGE",
        1,
        "operation",
        "Is the request primarily read-only: retrieve, explain, compare, or check information with no state change?",
        "The main deliverable is information, not an external write.",
        "The main deliverable includes or depends on a state change.",
    ),
    QuestionNode(
        "W1_CANCEL",
        "R0_STATE_CHANGE",
        1,
        "intent",
        "Does the user request a cancellation?",
        "The user wants a reservation, order, subscription, or similar entity cancelled.",
        "Cancellation is not requested.",
    ),
    QuestionNode(
        "W2_RETURN",
        "R0_STATE_CHANGE",
        1,
        "intent",
        "Does the user request a return, refund, or exchange?",
        "The user wants an item returned, refunded, or exchanged.",
        "Return, refund, and exchange are not requested.",
    ),
    QuestionNode(
        "W3_MODIFY",
        "R0_STATE_CHANGE",
        1,
        "intent",
        "Does the user request modification of an existing entity such as an address, booking, profile, item, plan, or device setting?",
        "The request changes an existing entity rather than only reading it.",
        "No modification of an existing entity is requested.",
    ),
    QuestionNode(
        "W4_CREATE",
        "R0_STATE_CHANGE",
        1,
        "intent",
        "Does the user request creating, booking, or purchasing a new entity?",
        "The user wants a new order, reservation, account, or similar object.",
        "The user does not request creation of a new entity.",
    ),
    QuestionNode(
        "W5_DIAGNOSE",
        "R0_STATE_CHANGE",
        1,
        "intent",
        "Is the primary goal to diagnose or troubleshoot a malfunction?",
        "The request is mainly to find the cause of a broken or degraded state.",
        "Diagnosis is not the primary goal.",
    ),
    QuestionNode(
        "W6_COMPLAINT",
        "R0_STATE_CHANGE",
        1,
        "intent",
        "Does the user complain about service or request compensation?",
        "The user expresses a service failure or asks for compensation.",
        "No complaint or compensation request is present.",
    ),
    QuestionNode(
        "C1_MULTI_INTENT",
        "R0_STATE_CHANGE",
        1,
        "complexity",
        "Does the request contain two or more distinct deliverables that must all be completed?",
        "The user asks for multiple separate outcomes in one request.",
        "There is one primary deliverable.",
    ),
    QuestionNode(
        "C2_NEW_INTENT",
        "C1_MULTI_INTENT",
        2,
        "complexity",
        "Does this message introduce a secondary intent beyond the primary request already stated?",
        "There is a new or side intent that should be tracked separately.",
        "The message stays within one primary intent.",
    ),
    QuestionNode(
        "C3_MULTI_ENTITY",
        "C1_MULTI_INTENT",
        2,
        "complexity",
        "Does the request involve multiple orders, reservations, items, cards, accounts, or other entities that must be distinguished?",
        "More than one entity must be identified or disambiguated.",
        "One entity is sufficient for the main task.",
    ),
    QuestionNode(
        "C4_POLICY",
        "R0_STATE_CHANGE",
        1,
        "constraint",
        "Does correct completion require checking a policy, eligibility rule, entitlement, or exception before acting?",
        "A rule or eligibility check is part of the task.",
        "No policy or eligibility gate is material to the task.",
    ),
    QuestionNode(
        "C5_PRICE",
        "C4_POLICY",
        2,
        "constraint",
        "Does the request require arithmetic, budget allocation, or comparison of prices and options?",
        "The task depends on computed amounts or comparisons.",
        "No material price or budget calculation is required.",
    ),
    QuestionNode(
        "C6_MISSING_INFO",
        "C4_POLICY",
        2,
        "information",
        "Is at least one identifier or material constraint missing before a safe action can be taken?",
        "The agent needs more information before acting safely.",
        "The visible request contains enough information to proceed or to look up the facts.",
    ),
    QuestionNode(
        "C7_AMBIGUOUS",
        "C6_MISSING_INFO",
        3,
        "information",
        "Is there a material choice still open that the user must specify or approve?",
        "A choice such as which item, booking, payment method, or option is unresolved.",
        "The remaining actions are not blocked by an open choice.",
    ),
    QuestionNode(
        "C8_HIGH_RISK",
        "C4_POLICY",
        2,
        "risk",
        "Could an incorrect write be irreversible or materially harmful?",
        "A wrong action could cancel, delete, unseat, charge, or otherwise cause lasting harm.",
        "A wrong action is easily reversible or low impact.",
    ),
    QuestionNode(
        "C9_CONFIRMATION",
        "C8_HIGH_RISK",
        3,
        "risk",
        "Does the policy require explicit user confirmation before the state-changing action?",
        "The agent should present the action and obtain an explicit yes before writing.",
        "The action can proceed without a separate confirmation step.",
    ),
    QuestionNode(
        "C10_REFUSE",
        "C8_HIGH_RISK",
        3,
        "risk",
        "If eligibility fails, should the agent refuse or transfer instead of performing the action?",
        "The agent must deny or escalate when the rule is not satisfied.",
        "The agent should not refuse solely because a rule is unmet.",
    ),
    QuestionNode(
        "E1_LOOKUP",
        "R0_STATE_CHANGE",
        1,
        "execution",
        "Should the agent retrieve facts with a read-only tool lookup before asking further questions or writing?",
        "Lookup is the safest and most efficient first action.",
        "The first action should not be a tool lookup.",
    ),
    QuestionNode(
        "E2_ASK_FIRST",
        "E1_LOOKUP",
        2,
        "execution",
        "Should the agent ask the user a clarifying question before attempting any write?",
        "A user-facing clarification is required before a write.",
        "The agent can proceed to lookup or write without a clarifying question.",
    ),
    QuestionNode(
        "E3_MULTI_WRITE",
        "E1_LOOKUP",
        2,
        "execution",
        "Will completing the request require more than one state-changing tool call?",
        "The task needs multiple writes, possibly for multiple entities.",
        "One write is sufficient or no write is needed.",
    ),
    QuestionNode(
        "E4_ORDERED",
        "E3_MULTI_WRITE",
        3,
        "execution",
        "Do the required actions have a dependency order, such as fixing A before testing B?",
        "Some actions must happen before others.",
        "The actions are independent or there is only one action.",
    ),
    QuestionNode(
        "E5_EXTERNAL_EFFECT",
        "E3_MULTI_WRITE",
        3,
        "execution",
        "Will any action affect state visible outside the current conversation?",
        "A database, booking, device, account, or other external state will change.",
        "Any effect remains inside the conversation.",
    ),
    QuestionNode(
        "E6_DONE_CRITERION",
        "E5_EXTERNAL_EFFECT",
        4,
        "execution",
        "Is there a clear, checkable completion condition such as a specific database, device, or account state?",
        "Completion can be verified from concrete state or output.",
        "Completion is vague or only conversational.",
    ),
)


NODE_BY_ID: dict[str, QuestionNode] = {node.id: node for node in TREE}
INTENT_NODE_IDS: tuple[str, ...] = (
    "W1_CANCEL",
    "W2_RETURN",
    "W3_MODIFY",
    "W4_CREATE",
    "W5_DIAGNOSE",
    "W6_COMPLAINT",
    "R1_READ_ONLY",
)


def validate_tree(tree: tuple[QuestionNode, ...] = TREE) -> None:
    ids = [node.id for node in tree]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate node id")
    local = {node.id: node for node in tree}
    known = set(local)
    for node in tree:
        if node.parent is not None and node.parent not in known:
            raise ValueError(f"unknown parent for {node.id}: {node.parent}")
        if node.parent == node.id:
            raise ValueError(f"self-parent node: {node.id}")
    for node in tree:
        seen: set[str] = set()
        current: str | None = node.id
        while current is not None:
            if current in seen:
                raise ValueError(f"cycle at {current}")
            seen.add(current)
            current = local[current].parent


def path_to(node_id: str, tree: tuple[QuestionNode, ...] = TREE) -> list[str]:
    """Return root-to-node ids for a tree node."""
    local = {node.id: node for node in tree}
    if node_id not in local:
        raise ValueError(f"unknown node: {node_id}")
    path: list[str] = []
    current: str | None = node_id
    while current is not None:
        path.append(current)
        current = local[current].parent
    return list(reversed(path))


validate_tree()
