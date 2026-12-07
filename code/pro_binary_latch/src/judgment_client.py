"""Minimal client for the local Fold-X 4B judgment service."""
from __future__ import annotations

import json
import os
import time
import urllib.request
import threading
from typing import Any

from .tree_spec import QuestionNode


DEFAULT_URL = "http://127.0.0.1:8791/evaluate"
DEFAULT_FOLDX_MODEL = "Fold-X-9B-Deep-v1.3"
_JUDGMENT_LOCK = threading.Lock()


def _post_json(
    url: str,
    payload: dict[str, Any],
    timeout: float = 120.0,
    api_key: str | None = None,
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _result_to_reading(result: dict[str, Any]) -> dict[str, Any]:
    probabilities = [float(value) for value in result.get("probabilities", [])]
    if len(probabilities) < 2:
        raise ValueError("binary result must contain two probabilities")
    yes_probability = float(
        result.get("yes_probability", probabilities[1])
    )
    no_probability = 1.0 - yes_probability
    choice = "yes" if yes_probability >= no_probability else "no"
    confidence = max(yes_probability, no_probability)
    margin = abs(yes_probability - no_probability)
    return {
        "answer": choice,
        "p_yes": round(yes_probability, 6),
        "p_no": round(no_probability, 6),
        "confidence": round(confidence, 6),
        "margin": round(margin, 6),
        "state": "accept" if confidence >= 0.65 and margin >= 0.12 else "verify",
        "review_disagreed": bool(result.get("review_disagreed", False)),
    }


def evaluate_questions(
    context: str,
    questions: list[dict[str, Any]],
    *,
    url: str = DEFAULT_URL,
    review_mode: str = "standard",
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[dict[str, Any], float]:
    """Send a finite-question batch to local 4B or remote Fold-X 9B.

    Local mode uses the existing ``/evaluate`` shape. Remote mode detects a
    ``/v1/systemone`` endpoint and converts the question batch to Fold-X's
    ``state`` + ``questions`` contract, then converts the answer map back to
    the local result shape.
    """
    remote = "/systemone" in url or os.environ.get("PBL_JUDGE_MODE") == "remote"
    if remote:
        resolved_key = api_key or os.environ.get("FOLDX_API_KEY", "").strip()
        if not resolved_key:
            raise ValueError("FOLDX_API_KEY is required for remote Fold-X")
        resolved_model = (
            model or os.environ.get("FOLDX_MODEL", "").strip() or DEFAULT_FOLDX_MODEL
        )
        payload = {
            "model": resolved_model,
            "review_mode": review_mode,
            "state": context[:14000],
            "questions": _remote_questions(questions),
        }
    else:
        resolved_key = None
        payload = {
            "model": "4b_judgment",
            "review_mode": review_mode,
            "context": context[:14000],
            "questions": questions,
        }
    started = time.perf_counter()
    last_error: Exception | None = None
    data: dict[str, Any] | None = None
    for attempt in range(4):
        try:
            with _JUDGMENT_LOCK:
                data = _post_json(url, payload, api_key=resolved_key)
            break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt == 3:
                break
            time.sleep(0.4 * (attempt + 1))
    if data is None:
        raise RuntimeError(f"Fold-X judgment failed after retries: {last_error}")
    if remote:
        data = _remote_results_to_local(data, questions)
    return data, time.perf_counter() - started


def _remote_questions(questions: list[dict[str, Any]]) -> dict[str, Any]:
    remote: dict[str, Any] = {}
    for question in questions:
        question_type = str(question.get("type") or "choice")
        if question_type == "binary":
            criteria = {"yes": "Yes", "no": "No"}
        elif question_type == "choice":
            options = [str(value) for value in question.get("options") or []]
            criteria = {str(index): value for index, value in enumerate(options)}
        else:
            criteria = {"yes": "Yes", "no": "No"}
            question_type = "binary"
        remote[str(question["id"])] = {
            "type": "choice",
            "instructions": str(
                question.get("question") or question.get("instructions") or ""
            ),
            "criteria": criteria,
        }
    return remote


def _remote_results_to_local(
    data: dict[str, Any],
    questions: list[dict[str, Any]],
) -> dict[str, Any]:
    answers = data.get("answers")
    if not isinstance(answers, dict):
        raise ValueError("remote Fold-X response has no answers object")
    local_results: list[dict[str, Any]] = []
    for question in questions:
        question_id = str(question["id"])
        answer = answers.get(question_id) or {}
        probabilities = answer.get("probabilities") or {}
        question_type = str(question.get("type") or "choice")
        if question_type == "binary":
            probability_values = _probability_values(probabilities)
            if "yes" in probabilities or "no" in probabilities:
                yes = float(probabilities.get("yes", 0.0))
                no = float(probabilities.get("no", 1.0 - yes))
            elif len(probability_values) >= 2:
                no, yes = probability_values[0], probability_values[1]
            else:
                choice = str(answer.get("choice") or "no").lower()
                yes = 1.0 if choice == "yes" else 0.0
                no = 1.0 - yes
            total = yes + no
            if total > 0:
                yes, no = yes / total, no / total
            index = 1 if yes >= no else 0
            local_results.append(
                {
                    "id": question_id,
                    "type": "binary",
                    "options": ["No", "Yes"],
                    "probabilities": [no, yes],
                    "answer_index": index,
                    "yes_probability": yes,
                    "review_disagreed": False,
                }
            )
            continue

        options = [str(value) for value in question.get("options") or []]
        criteria = {
            str(index): value for index, value in enumerate(options)
        }
        values = [
            float(probabilities.get(key, probabilities.get(value, 0.0)))
            for key, value in criteria.items()
        ]
        if not values:
            values = _probability_values(probabilities)
        if not values:
            values = [1.0]
        choice = str(answer.get("choice") or "")
        index = None
        if choice in criteria:
            index = int(choice)
        elif choice in options:
            index = options.index(choice)
        if index is None:
            index = max(range(len(values)), key=values.__getitem__)
        if len(values) != len(options):
            values = [1.0 if pos == index else 0.0 for pos in range(len(options))]
        total = sum(values)
        if total > 0:
            values = [value / total for value in values]
        local_results.append(
            {
                "id": question_id,
                "type": "choice",
                "options": options,
                "probabilities": values,
                "answer_index": index,
                "review_disagreed": False,
            }
        )
    return {
        "results": local_results,
        "probability_semantics": data.get("probability_semantics"),
        "selected_head": data.get("selected_head"),
        "review_views": data.get("review_views"),
        "usage": data.get("usage"),
    }


def _probability_values(probabilities: Any) -> list[float]:
    if isinstance(probabilities, dict):
        return [float(value) for value in probabilities.values()]
    if isinstance(probabilities, list):
        return [float(value) for value in probabilities]
    return []


def evaluate_binary_tree(
    context: str,
    nodes: tuple[QuestionNode, ...],
    *,
    url: str = DEFAULT_URL,
    review_mode: str = "standard",
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[dict[str, dict[str, Any]], float]:
    questions = [
        {
            "id": node.id,
            "type": "binary",
            "question": node.question,
        }
        for node in nodes
    ]
    data, elapsed = evaluate_questions(
        context,
        questions,
        url=url,
        review_mode=review_mode,
        api_key=api_key,
        model=model,
    )
    raw_results = {item["id"]: item for item in data["results"]}
    readings = {
        node.id: _result_to_reading(raw_results[node.id]) for node in nodes
    }
    return readings, elapsed


def evaluate_flat(
    context: str,
    *,
    url: str = DEFAULT_URL,
    review_mode: str = "standard",
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[dict[str, Any], float]:
    task_types = {
        "general_qa": "Answer a factual question or explain something.",
        "coding": "Write, fix, or debug code.",
        "design": "Design a system, interface, workflow, or plan.",
        "math_reasoning": "Do mathematical calculation or formal reasoning.",
        "document_analysis": "Read or compare material and form a judgment.",
        "summarization": "Compress material while keeping key facts.",
        "translation": "Translate while preserving names and format.",
        "structured_extraction": "Extract structured fields to a fixed schema.",
        "tool_use": "Call a tool to query or change external state.",
        "creative_writing": "Produce original writing or marketing copy.",
    }
    difficulty = {
        0: "No reasoning; return fixed information.",
        1: "One step, very short context, little ambiguity.",
        2: "Simple action or small edit.",
        3: "Routine task with a few steps.",
        4: "Moderate task such as a routine implementation or extraction.",
        5: "Moderately hard: multiple constraints or a complete plan.",
        6: "Complex: cross-file, multi-document, or several conditions.",
        7: "Hard: system design, complex debugging, or long reasoning.",
        8: "Very hard: architecture tradeoffs or cross-module root cause.",
        9: "Highest: frontier research, full proof, or open high-risk design.",
    }
    task_ids = list(task_types)
    difficulty_ids = list(difficulty)
    questions = [
        {
            "id": "task_type",
            "type": "choice",
            "question": "Which task type best matches the request?",
            "options": [f"{key}: {task_types[key]}" for key in task_ids],
        },
        {
            "id": "difficulty",
            "type": "choice",
            "question": "Rate the current request from 0 to 9.",
            "options": [f"{key}: {difficulty[key]}" for key in difficulty_ids],
        },
        {
            "id": "intent",
            "type": "choice",
            "question": "What is the user's main intent?",
            "options": ["query", "change", "cancel", "complaint", "mixed"],
        },
        {
            "id": "needs_confirmation",
            "type": "binary",
            "question": "Does the task require explicit user confirmation before a write action?",
        },
        {
            "id": "needs_policy_check",
            "type": "binary",
            "question": "Does the task require checking policy, eligibility, or exceptions before acting?",
        },
        {
            "id": "needs_user_info",
            "type": "binary",
            "question": "Does the task require collecting missing information from the user?",
        },
        {
            "id": "irreversible_action",
            "type": "binary",
            "question": "Could a wrong action be irreversible or high impact?",
        },
        {
            "id": "first_action",
            "type": "choice",
            "question": "What should the agent do first?",
            "options": ["lookup", "ask user", "modify", "cancel"],
        },
    ]
    data, elapsed = evaluate_questions(
        context,
        questions,
        url=url,
        review_mode=review_mode,
        api_key=api_key,
        model=model,
    )
    results = {item["id"]: item for item in data["results"]}
    parsed: dict[str, Any] = {}
    for question in questions:
        result = results[question["id"]]
        probabilities = [float(value) for value in result["probabilities"]]
        index = int(
            result.get(
                "answer_index",
                max(range(len(probabilities)), key=probabilities.__getitem__),
            )
        )
        confidence = probabilities[index]
        second = max(
            (value for pos, value in enumerate(probabilities) if pos != index),
            default=0.0,
        )
        if question["type"] == "binary":
            yes = float(result.get("yes_probability", probabilities[1]))
            answer = "yes" if yes >= 1.0 - yes else "no"
            confidence = max(yes, 1.0 - yes)
            margin = abs(2.0 * yes - 1.0)
        else:
            answer = question["options"][index]
            margin = confidence - second
        parsed[question["id"]] = {
            "answer": answer,
            "confidence": round(confidence, 6),
            "margin": round(margin, 6),
            "state": "accept" if confidence >= 0.65 and margin >= 0.12 else "verify",
        }
    return parsed, elapsed
