import duckdb
import json
from pathlib import Path
from collections import Counter


RAW = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/raw/hendrycks_math_test")
DEV200 = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/data/paired_math_v2/DEV200.jsonl")
STRICT1000 = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl")


con = duckdb.connect()
# Build source_index -> level map per subject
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


def level_distribution(path):
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    levels = Counter()
    missing = 0
    for r in rows:
        # v2 ids are paired_math_v2/<subject>/<source_index>.json
        sid = r.get("id", "")
        parts = sid.split("/")
        if len(parts) == 3 and parts[0] == "paired_math_v2":
            subject, idx = parts[1], int(parts[2].split(".")[0])
            lv = level_map.get((subject, idx))
        else:
            # strict 1000 ids are test/<subject>/<idx>.json
            subject = r.get("subject")
            idx = int(sid.split("/")[-1].split(".")[0])
            lv = level_map.get((subject, idx))
        if lv is None:
            missing += 1
        else:
            levels[lv] += 1
    return levels, missing, len(rows)


print("=== DEV200 (paired v2) level distribution ===")
levels, missing, total = level_distribution(DEV200)
print("levels:", dict(sorted(levels.items())), "missing:", missing, "total:", total)

print("=== strict 1000 level distribution ===")
levels2, missing2, total2 = level_distribution(STRICT1000)
print("levels:", dict(sorted(levels2.items())), "missing:", missing2, "total:", total2)
