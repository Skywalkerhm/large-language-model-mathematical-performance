from __future__ import annotations

import os
os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"

from typing import Any

from .config import SEMSTATE

_native: Any | None = None


def get_native() -> Any:
    global _native
    if _native is None:
        from demo.native_qwen import NATIVE
        NATIVE.load()
        _native = NATIVE
    return _native
