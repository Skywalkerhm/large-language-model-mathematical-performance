"""Dependency-free HTTP profile service for other computers and apps."""
from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .judgment_client import DEFAULT_URL, evaluate_binary_tree, evaluate_questions
from .profile import build_profile, compact_profile_text
from .tree_loader import list_tree_packs, load_tree_pack


MAX_BODY_BYTES = 2 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "Pro-Binary-Latch/0.1"

    def _cors_origin(self) -> str:
        return os.environ.get("PBL_CORS_ORIGIN", "*")

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", self._cors_origin())
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self) -> bool:
        expected = os.environ.get("PBL_API_KEY", "").strip()
        if not expected:
            return True
        header = self.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(
            token.strip(), expected
        )

    def _json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            raise ValueError("empty request body")
        if length > MAX_BODY_BYTES:
            raise ValueError("request body exceeds 2 MiB")
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("request body must be a JSON object")
        return payload

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", self._cors_origin())
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "service": "pro-binary-latch",
                    "version": "0.1.0",
                    "tree_packs": list_tree_packs(),
                    "judge_url": os.environ.get("PBL_JUDGE_URL", DEFAULT_URL),
                },
            )
            return
        if self.path == "/v1/tree-packs":
            self._send_json(200, {"packs": list_tree_packs()})
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self._authorized():
            self._send_json(401, {"error": "missing or invalid bearer token"})
            return
        try:
            payload = self._json_body()
            judge_url = os.environ.get("PBL_JUDGE_URL", DEFAULT_URL)
            review_mode = os.environ.get("PBL_REVIEW_MODE", "standard")
            if self.path == "/v1/task-profile":
                context = str(payload.get("context") or "").strip()
                if not context:
                    raise ValueError("context is required")
                domain = str(payload.get("domain") or "").strip()
                if domain:
                    context = f"DOMAIN: {domain}\n\nUSER REQUEST:\n{context}"
                tree_pack = str(payload.get("tree_pack") or "generic")
                nodes = load_tree_pack(tree_pack)
                readings, seconds = evaluate_binary_tree(
                    context, nodes, url=judge_url, review_mode=review_mode
                )
                profile = build_profile(readings, nodes=nodes)
                result = {
                    "profile": profile,
                    "profile_text": compact_profile_text(profile),
                    "readings": readings,
                    "judgment_seconds": round(seconds, 4),
                    "tree_pack": tree_pack,
                    "tree_node_count": len(nodes),
                }
                if payload.get("include_readings") is False:
                    result.pop("readings", None)
                self._send_json(200, result)
                return
            if self.path == "/v1/judge":
                context = str(payload.get("context") or "").strip()
                questions = payload.get("questions")
                if not context or not isinstance(questions, list):
                    raise ValueError("context and questions list are required")
                data, seconds = evaluate_questions(
                    context, questions, url=judge_url, review_mode=review_mode
                )
                self._send_json(
                    200,
                    {
                        "results": data.get("results", []),
                        "judgment_seconds": round(seconds, 4),
                        "semantics": data.get("probability_semantics"),
                    },
                )
                return
            self._send_json(404, {"error": "not found"})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": f"{type(exc).__name__}: {exc}"})
        except Exception as exc:  # noqa: BLE001
            self._send_json(502, {"error": f"{type(exc).__name__}: {exc}"})

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(
            "%s - - [%s] %s\n"
            % (self.address_string(), self.log_date_time_string(), format % args)
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve Pro-Binary-Latch over HTTP")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8890)
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost", "::1"} and not os.environ.get(
        "PBL_API_KEY"
    ):
        print(
            "warning: serving beyond localhost without PBL_API_KEY",
            file=sys.stderr,
        )
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(
        f"Pro-Binary-Latch HTTP listening on http://{args.host}:{args.port}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
