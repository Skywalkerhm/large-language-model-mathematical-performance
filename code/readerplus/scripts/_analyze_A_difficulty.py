import duckdb
import json
from collections import defaultdict
from pathlib import Path


RAW = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/raw/hendrycks_math_test")
RESULT = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/reports/READERPLUS_RQ3_LEAKAGE_200.json")


con = duckdb.connect()
level_map = {}
for parquet in sorted(RAW.rglob("*.parquet")):
    subject = parquet.parent.name
    try:
        rows = con.execute(
            "SELECT problem, level FROM read_parquet(?)", [parquet.as_posix()]
        ).fetchall()
    except Exception:
        continue
    for idx, (problem, level) in enumerate(rows):
        level_map[(subject, idx)] = level


data = json.loads(RESULT.read_text(encoding="utf-8"))
recs = data["records"]

by_level = defaultdict(lambda: [0, 0])  # level -> [correct, total]
by_subject_level = defaultdict(lambda: [0, 0])
wrong_examples = []
for r in recs:
    sid = r["id"]
    parts = sid.split("/")
    subject = parts[1]
    idx = int(parts[2].split(".")[0])
    level = level_map.get((subject, idx), "?")
    correct = int(r["A"]["strict_correct"])
    by_level[level][0] += correct
    by_level[level][1] += 1
    by_subject_level[(subject, level)][0] += correct
    by_subject_level[(subject, level)][1] += 1
    if not correct and len(wrong_examples) < 15:
        wrong_examples.append((sid, level, r["A"].get("prediction")))

print("=== A_strict accuracy by MATH level (DEV200) ===")
for level in ["Level 1", "Level 2", "Level 3", "Level 4", "Level 5"]:
    c, t = by_level[level]
    print(f"{level}: {c}/{t} = {c/t*100:.1f}%" if t else f"{level}: 0/0")

print()
print("=== A_strict accuracy by subject x level (worst cells) ===")
cells = sorted(by_subject_level.items(), key=lambda kv: kv[1][0] / max(1, kv[1][1]))
for (subject, level), (c, t) in cells:
    if t >= 3:
        print(f"{subject} / {level}: {c}/{t} = {c/t*100:.0f}%")

print()
print("=== sample of A-WRONG questions ===")
for sid, level, pred in wrong_examples:
    print(f"{sid} [{level}] pred={pred}")
