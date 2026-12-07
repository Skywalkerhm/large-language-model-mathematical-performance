"""Small dependency-free MCP stdio server for Pro-Binary-Latch."""
from __future__ import annotations

import json
import os
import sys
from typing import Any

from .judgment_client import DEFAULT_URL, evaluate_binary_tree, evaluate_questions
from .planner import assess_progress, build_workflow
from .profile import build_profile, compact_profile_text
from .tree_loader import load_tree_pack


SERVER_INFO = {"name": "pro-binary-latch", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


TOOLS = [
    {
        "name": "parse_task",
        "description": (
            "Run the full binary task tree and return a TaskParseProfile plus "
            "all node judgments. Use before planning a multi-step or tool task."
        ),
        "inputSchema": _schema(
            {
                "context": {"type": "string", "description": "Current user task text."},
                "domain": {"type": "string", "description": "Optional domain, e.g. retail."},
                "tree_pack": {
                    "type": "string",
                    "description": "Installed tree pack name; defaults to generic.",
                },
                "judge_url": {
                    "type": "string",
                    "description": "Fold-X /evaluate endpoint.",
                },
                "review_mode": {
                    "type": "string",
                    "enum": ["standard", "deep", "adaptive"],
                },
            },
            ["context"],
        ),
    },
    {
        "name": "plan_workflow",
        "description": (
            "Convert a TaskParseProfile into deterministic read, clarify, confirm, "
            "write, verify, and finish steps."
        ),
        "inputSchema": _schema(
            {"profile": {"type": "object", "description": "TaskParseProfile object."}},
            ["profile"],
        ),
    },
    {
        "name": "judge_decision",
        "description": (
            "Send an arbitrary finite question batch to the Fold-X judgment base. "
            "Questions use binary or choice types."
        ),
        "inputSchema": _schema(
            {
                "context": {"type": "string"},
                "questions": {"type": "array", "items": {"type": "object"}},
                "judge_url": {"type": "string"},
                "review_mode": {
                    "type": "string",
                    "enum": ["standard", "deep", "adaptive"],
                },
            },
            ["context", "questions"],
        ),
    },
    {
        "name": "assess_progress",
        "description": (
            "Classify a step result as ready, progress, clarify, blocked, or near_budget "
            "from deterministic evidence."
        ),
        "inputSchema": _schema(
            {
                "profile": {"type": "object"},
                "evidence": {"type": "object"},
            },
            ["profile", "evidence"],
        ),
    },
]


def _compose_context(context: str, domain: str | None) -> str:
    if not domain:
        return context
    return f"DOMAIN: {domain}\n\nUSER REQUEST:\n{context}"


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    judge_url = args.get("judge_url") or os.environ.get("PBL_JUDGE_URL") or DEFAULT_URL
    review_mode = (
        args.get("review_mode") or os.environ.get("PBL_REVIEW_MODE") or "standard"
    )
    if name == "parse_task":
        context = _compose_context(
            str(args["context"]), str(args.get("domain") or "")
        )
        tree_pack = str(args.get("tree_pack") or "generic")
        nodes = load_tree_pack(tree_pack)
        readings, seconds = evaluate_binary_tree(
            context, nodes, url=judge_url, review_mode=review_mode
        )
        profile = build_profile(readings, nodes=nodes)
        return {
            "profile": profile,
            "profile_text": compact_profile_text(profile),
            "readings": readings,
            "judgment_seconds": round(seconds, 4),
            "tree_node_count": len(nodes),
            "tree_pack": tree_pack,
        }
    if name == "plan_workflow":
        return build_workflow(args["profile"])
    if name == "judge_decision":
        data, seconds = evaluate_questions(
            str(args["context"]),
            list(args["questions"]),
            url=judge_url,
            review_mode=review_mode,
        )
        return {
            "results": data.get("results", []),
            "judgment_seconds": round(seconds, 4),
            "semantics": data.get("probability_semantics"),
        }
    if name == "assess_progress":
        return assess_progress(args["profile"], args["evidence"])
    raise ValueError(f"unknown tool: {name}")


def _send(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")
    if request_id is None:
        return None
    try:
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER_INFO,
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": request_id, "result": {}}
        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"tools": TOOLS},
            }
        if method == "tools/call":
            params = message.get("params") or {}
            result = _call_tool(str(params.get("name")), params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, ensure_ascii=False),
                        }
                    ],
                    "isError": False,
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"method not found: {method}"},
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32000, "message": f"{type(exc).__name__}: {exc}"},
        }


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "parse error"},
                }
            )
            continue
        response = handle(message)
        if response is not None:
            _send(response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
