"""Load validated JSON tree packs from the local packs directory."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .tree_spec import QuestionNode, validate_tree


PACK_DIR = Path(__file__).resolve().parent / "packs"
_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _question_node(item: dict) -> QuestionNode:
    required = {
        "id",
        "parent",
        "level",
        "group",
        "question",
        "yes_meaning",
        "no_meaning",
    }
    missing = sorted(required - set(item))
    if missing:
        raise ValueError(f"tree node missing fields: {missing}")
    return QuestionNode(
        id=str(item["id"]),
        parent=None if item["parent"] is None else str(item["parent"]),
        level=int(item["level"]),
        group=str(item["group"]),
        question=str(item["question"]),
        yes_meaning=str(item["yes_meaning"]),
        no_meaning=str(item["no_meaning"]),
    )


def load_tree_file(path: str | Path) -> tuple[QuestionNode, ...]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    raw_nodes = payload.get("nodes") if isinstance(payload, dict) else payload
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("tree file must contain a non-empty nodes list")
    nodes = tuple(_question_node(item) for item in raw_nodes)
    validate_tree(nodes)
    return nodes


def load_tree_pack(name: str = "generic") -> tuple[QuestionNode, ...]:
    if not _NAME_RE.fullmatch(name):
        raise ValueError("tree pack names may contain only letters, digits, _ and -")
    path = PACK_DIR / f"{name}.json"
    if not path.is_file():
        available = ", ".join(list_tree_packs()) or "none"
        raise ValueError(f"unknown tree pack {name!r}; available: {available}")
    return load_tree_file(path)


def list_tree_packs() -> list[str]:
    if not PACK_DIR.is_dir():
        return []
    return sorted(path.stem for path in PACK_DIR.glob("*.json"))
