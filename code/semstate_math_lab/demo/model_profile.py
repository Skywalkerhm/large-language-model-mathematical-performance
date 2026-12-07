"""Model profile discovery for SemState-Math.

The local machine has a verified Qwen3.5-4B checkpoint but no local 9B
checkpoint.  The default is therefore 4B.  Use
``SEMSTATE_MATH_MODEL_SIZE=9b`` or ``SEMSTATE_MATH_MODEL_DIR`` to select a
different backbone when one is available.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # math/semstate_math_lab
WORKSPACE = ROOT.parent.parent                       # the 4bapi workspace


@dataclass(frozen=True)
class ModelProfile:
    path: Path
    size: str
    label: str
    hidden_size: int
    num_layers: int
    min_free_gib: float

    @property
    def available(self) -> bool:
        return (self.path / "model.safetensors.index.json").is_file()


def _config_values(path: Path) -> tuple[int | None, int | None]:
    config_path = path / "config.json"
    if not config_path.is_file():
        return None, None
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    text = config.get("text_config") or config
    hidden = text.get("hidden_size")
    layers = text.get("num_hidden_layers")
    return (int(hidden) if hidden else None,
            int(layers) if layers else None)


def _size_from_hidden(hidden: int | None) -> str:
    if hidden == 2560:
        return "4b"
    if hidden == 4096:
        return "9b"
    return "custom"


def _label(size: str, hidden: int | None) -> str:
    if size in {"4b", "9b"}:
        return f"Qwen3.5-{size.upper()}"
    return f"Qwen3.5 custom ({hidden or 'unknown'} hidden)"


def _min_free_gib(size: str, hidden: int | None) -> float:
    if size == "9b" or (hidden or 0) >= 4000:
        return 20.0
    return 10.5


def _candidate_paths(size: str) -> tuple[Path, ...]:
    if size == "4b":
        return (
            ROOT / "models" / "4b",
            WORKSPACE / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b",
        )
    return (
        ROOT / "models" / "9b",
        ROOT.parent / "research" / "decision_4b9b_20261013" / "models" / "9b",
        WORKSPACE / "research" / "decision_4b9b_20261013" / "models" / "9b",
    )


def resolve_model_profile() -> ModelProfile:
    """Resolve the local backbone without importing torch or loading weights."""
    env_dir = os.environ.get("SEMSTATE_MATH_MODEL_DIR")
    requested = os.environ.get("SEMSTATE_MATH_MODEL_SIZE", "").strip().lower()
    if env_dir:
        path = Path(env_dir).expanduser().resolve()
        hidden, layers = _config_values(path)
        size = _size_from_hidden(hidden)
        return ModelProfile(path, size, _label(size, hidden), hidden or 0,
                            layers or 0, _min_free_gib(size, hidden))

    order = ("9b", "4b") if requested == "9b" else ("4b", "9b")
    for size in order:
        for path in _candidate_paths(size):
            if (path / "model.safetensors.index.json").is_file():
                hidden, layers = _config_values(path)
                inferred = _size_from_hidden(hidden) if hidden else size
                return ModelProfile(path, inferred, _label(inferred, hidden),
                                    hidden or (2560 if size == "4b" else 4096),
                                    layers or 32, _min_free_gib(inferred, hidden))

    # Keep the preferred path visible so health/status can report what is
    # missing instead of silently falling back to an undocumented model.
    path = _candidate_paths(order[0])[0]
    hidden = 2560 if order[0] == "4b" else 4096
    return ModelProfile(path, order[0], _label(order[0], hidden), hidden, 32,
                        _min_free_gib(order[0], hidden))
