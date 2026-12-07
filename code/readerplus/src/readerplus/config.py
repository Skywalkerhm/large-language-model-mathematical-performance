from __future__ import annotations

import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = PACKAGE_ROOT.parent.parent
SEMSTATE = WORKSPACE / "math" / "semstate_math_lab"

if str(SEMSTATE) not in sys.path:
    sys.path.insert(0, str(SEMSTATE))

QUESTIONS = SEMSTATE / "data" / "normalized" / "math500_five_head_numeric.jsonl"
READER_CHECKPOINT = SEMSTATE / "checkpoints" / "set_math_reader_v3_4b.pt"
READER_REPORT = SEMSTATE / "reports" / "evaluation" / "READER_IMPROVEMENTS_4ORDER.json"
NATIVE_REPORT = SEMSTATE / "reports" / "evaluation" / "MATH500_4B_READER_VS_NATIVE_4ORDER.json"
OUTPUT_DIR = PACKAGE_ROOT / "reports"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ORDERS = ((0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2))
