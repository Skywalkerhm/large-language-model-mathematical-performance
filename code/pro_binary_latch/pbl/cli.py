"""Command-line interface for Pro-Binary-Latch."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from .judgment_client import DEFAULT_URL, evaluate_binary_tree, evaluate_questions
from .planner import assess_progress, build_workflow
from .profile import build_profile, compact_profile_text
from .tree_loader import list_tree_packs, load_tree_file, load_tree_pack


def _read_text(value: str | None, file: str | None) -> str:
    if value:
        return value
    if file:
        return Path(file).read_text(encoding="utf-8")
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise ValueError("provide --text, --file, or stdin")


def _read_json(file: str | None) -> Any:
    if file and file != "-":
        return json.loads(Path(file).read_text(encoding="utf-8"))
    return json.load(sys.stdin)


def _compose_context(text: str, domain: str | None) -> str:
    if not domain:
        return text
    return f"DOMAIN: {domain}\n\nUSER REQUEST:\n{text}"


def cmd_parse(args: argparse.Namespace) -> int:
    text = _read_text(args.text, args.file)
    nodes = (
        load_tree_file(args.tree_file)
        if args.tree_file
        else load_tree_pack(args.tree_pack)
    )
    readings, seconds = evaluate_binary_tree(
        _compose_context(text, args.domain),
        nodes,
        url=args.judge_url,
        review_mode=args.review_mode,
        api_key=args.api_key,
        model=args.foldx_model,
    )
    profile = build_profile(readings, nodes=nodes)
    if args.compact:
        print(compact_profile_text(profile))
        return 0
    print(
        json.dumps(
            {
                "profile": profile,
                "readings": readings,
                "judgment_seconds": round(seconds, 4),
                "tree_node_count": len(nodes),
                "tree_pack": args.tree_pack if not args.tree_file else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    profile = _read_json(args.profile_file)
    print(json.dumps(build_workflow(profile), ensure_ascii=False, indent=2))
    return 0


def cmd_judge(args: argparse.Namespace) -> int:
    payload = _read_json(args.questions_file)
    data, seconds = evaluate_questions(
        str(payload["context"]),
        list(payload["questions"]),
        url=args.judge_url,
        review_mode=args.review_mode,
        api_key=args.api_key,
        model=args.foldx_model,
    )
    print(
        json.dumps(
            {
                "results": data.get("results", []),
                "judgment_seconds": round(seconds, 4),
                "semantics": data.get("probability_semantics"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    profile = json.loads(
        Path(args.profile_file).read_text(encoding="utf-8")
        if args.profile_file != "-"
        else sys.stdin.read()
    )
    evidence = json.loads(
        Path(args.evidence_file).read_text(encoding="utf-8")
        if args.evidence_file != "-"
        else "{}"
    )
    print(
        json.dumps(
            assess_progress(profile, evidence), ensure_ascii=False, indent=2
        )
    )
    return 0


def cmd_serve_mcp(_: argparse.Namespace) -> int:
    from .mcp_server import main as mcp_main

    return mcp_main()


def cmd_serve_http(args: argparse.Namespace) -> int:
    from .http_server import main as http_main

    return http_main(["--host", args.host, "--port", str(args.port)])


def cmd_tree_list(_: argparse.Namespace) -> int:
    packs = []
    for name in list_tree_packs():
        try:
            nodes = load_tree_pack(name)
            packs.append({"name": name, "node_count": len(nodes)})
        except Exception as exc:  # noqa: BLE001
            packs.append({"name": name, "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps({"packs": packs}, ensure_ascii=False, indent=2))
    return 0


def cmd_tree_validate(args: argparse.Namespace) -> int:
    nodes = load_tree_file(args.tree_file)
    print(
        json.dumps(
            {
                "valid": True,
                "tree_file": str(Path(args.tree_file).resolve()),
                "node_count": len(nodes),
                "node_ids": [node.id for node in nodes],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pbl", description="Pro-Binary-Latch CLI")
    parser.add_argument(
        "--judge-url", default=os.environ.get("PBL_JUDGE_URL", DEFAULT_URL)
    )
    parser.add_argument(
        "--review-mode",
        choices=["standard", "deep", "adaptive"],
        default=os.environ.get("PBL_REVIEW_MODE", "standard"),
    )
    parser.add_argument("--api-key", help="Fold-X API key; defaults to FOLDX_API_KEY")
    parser.add_argument("--foldx-model", help="Remote Fold-X model id")
    sub = parser.add_subparsers(dest="command", required=True)

    parse = sub.add_parser("parse", help="Generate a full binary tree profile")
    parse.add_argument("--text")
    parse.add_argument("--file")
    parse.add_argument("--domain")
    parse.add_argument("--compact", action="store_true")
    parse.add_argument("--tree-pack", default="generic")
    parse.add_argument("--tree-file")
    parse.set_defaults(func=cmd_parse)

    plan = sub.add_parser("plan", help="Build a deterministic workflow from a profile")
    plan.add_argument("profile_file")
    plan.set_defaults(func=cmd_plan)

    judge = sub.add_parser("judge", help="Call Fold-X with JSON questions")
    judge.add_argument("questions_file")
    judge.set_defaults(func=cmd_judge)

    check = sub.add_parser("check", help="Classify progress evidence")
    check.add_argument("profile_file")
    check.add_argument("evidence_file")
    check.set_defaults(func=cmd_check)

    serve = sub.add_parser("serve-mcp", help="Start MCP over stdio")
    serve.set_defaults(func=cmd_serve_mcp)

    http = sub.add_parser("serve-http", help="Start HTTP profile service")
    http.add_argument("--host", default="127.0.0.1")
    http.add_argument("--port", type=int, default=8890)
    http.set_defaults(func=cmd_serve_http)

    tree = sub.add_parser("tree", help="Inspect or validate local tree packs")
    tree_sub = tree.add_subparsers(dest="tree_command", required=True)
    tree_list = tree_sub.add_parser("list", help="List installed tree packs")
    tree_list.set_defaults(func=cmd_tree_list)
    tree_validate = tree_sub.add_parser("validate", help="Validate a tree JSON file")
    tree_validate.add_argument("tree_file")
    tree_validate.set_defaults(func=cmd_tree_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:  # noqa: BLE001
        print(f"pbl: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
