import duckdb
import json
from collections import Counter, defaultdict
from pathlib import Path


RAW = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/raw/hendrycks_math_test")
DEV = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/data/paired_math_v2/DEV200.jsonl")
HOLD = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/data/paired_math_v2/HOLDOUT800_SEALED.jsonl")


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


def load(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def level_of(row):
    parts = row["id"].split("/")
    return level_map.get((parts[1], int(parts[2].split(".")[0])), "?")


dev = load(DEV)
hold = load(HOLD)
all_rows = dev + hold

print("=== subject x split ===")
sub_dev = Counter(r["subject"] for r in dev)
sub_hold = Counter(r["subject"] for r in hold)
for s in sorted(sub_dev):
    print(f"{s:30s} DEV {sub_dev[s]:3d}  HOLDOUT {sub_hold[s]:3d}  ALL {sub_dev[s]+sub_hold[s]:3d}")

print("=== level x split ===")
lev_dev = Counter(level_of(r) for r in dev)
lev_hold = Counter(level_of(r) for r in hold)
for lv in ["Level 1", "Level 2", "Level 3", "Level 4", "Level 5"]:
    print(f"{lv}: DEV {lev_dev[lv]:3d}  HOLDOUT {lev_hold[lv]:3d}  ALL {lev_dev[lv]+lev_hold[lv]:3d}")

print("=== level x subject (ALL) ===")
cell = defaultdict(Counter)
for r in all_rows:
    cell[level_of(r)][r["subject"]] += 1
for lv in ["Level 1", "Level 2", "Level 3", "Level 4", "Level 5"]:
    print(lv, dict(sorted(cell[lv].items())))
