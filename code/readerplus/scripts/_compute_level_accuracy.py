import duckdb
import json
from collections import defaultdict
from pathlib import Path


RAW = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/raw/hendrycks_math_test")
REP = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/reports")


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


def recs(path):
    if path.suffix == ".jsonl":
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def level_of(rid):
    p = rid.split("/")
    return level_map.get((p[1], int(p[2].split(".")[0])), "?")


rq3 = {
    r["id"]: r
    for r in recs(REP / "READERPLUS_RQ3_LEAKAGE_200.json")
    + recs(REP / "READERPLUS_HOLDOUT800_RQ3.jsonl")
}
rp = {
    r["id"]: r
    for r in recs(REP / "READERPLUS_200_READERPLUS1024_BASE.json")
    + recs(REP / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json")
}
ids = [i for i in rq3 if i in rp]

agg = defaultdict(lambda: defaultdict(int))
for i in ids:
    lv = level_of(i)
    agg[lv]["n"] += 1
    agg[lv]["A"] += int(rq3[i]["A"]["strict_correct"])
    agg[lv]["B_reason"] += int(rq3[i]["B_reason_base"]["strict_correct"])
    agg[lv]["C_reader"] += int(rq3[i]["C_base"]["correct"])
    agg[lv]["ReaderPlus"] += int(rp[i]["correct"])

print("level | n | A | B-reason | C-Reader | ReaderPlus")
for lv in ["Level 1", "Level 2", "Level 3", "Level 4", "Level 5"]:
    v = agg[lv]
    n = v["n"]
    print(
        f"{lv} | {n} | {v['A']/n*100:.1f}% | {v['B_reason']/n*100:.1f}% | "
        f"{v['C_reader']/n*100:.1f}% | {v['ReaderPlus']/n*100:.1f}%"
    )
