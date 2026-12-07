import duckdb
import json
from pathlib import Path


RAW = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/raw/hendrycks_math_test")
RQ3 = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/reports/READERPLUS_RQ3_LEAKAGE_200.json")
RP_BASE = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/reports/READERPLUS_200_READERPLUS1024_BASE.json")
RP_NEAR = Path(r"C:/Users/Admin/OneDrive/app/4bapi/math/readerplus/reports/READERPLUS_200_READERPLUS1024_NEAR.json")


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


def level_of(rec_id):
    parts = rec_id.split("/")
    subject = parts[1]
    idx = int(parts[2].split(".")[0])
    return level_map.get((subject, idx), "?")


rq3 = {r["id"]: r for r in json.loads(RQ3.read_text(encoding="utf-8"))["records"]}
rp_b = {r["id"]: r for r in json.loads(RP_BASE.read_text(encoding="utf-8"))["records"]}
rp_n = {r["id"]: r for r in json.loads(RP_NEAR.read_text(encoding="utf-8"))["records"]}

for label, allowed in (("Level 4-5", {"Level 4", "Level 5"}), ("Level 5", {"Level 5"})):
    ids = [i for i in rq3 if level_of(i) in allowed]
    n = len(ids)
    A = sum(int(rq3[i]["A"]["strict_correct"]) for i in ids)
    Ae = sum(int(rq3[i]["A"]["e2e_correct"]) for i in ids)
    Bd = sum(int(rq3[i]["B_direct_base"]["correct"]) for i in ids)
    Br = sum(int(rq3[i]["B_reason_base"]["strict_correct"]) for i in ids)
    Brn = sum(int(rq3[i]["B_reason_near"]["strict_correct"]) for i in ids)
    Cb = sum(int(rq3[i]["C_base"]["correct"]) for i in ids)
    Cn = sum(int(rq3[i]["C_near"]["correct"]) for i in ids)
    mask = sum(int(rq3[i]["A_masked"]["memorization_signal"]) for i in ids)
    RB = sum(int(rp_b[i]["correct"]) for i in ids)
    RN = sum(int(rp_n[i]["correct"]) for i in ids)
    print(f"=== {label}: n={n} ===")
    print(f"A strict {A}/{n} = {A/n*100:.1f}%  (e2e {Ae/n*100:.1f}%)")
    print(f"B-direct {Bd}/{n} = {Bd/n*100:.1f}%")
    print(f"B-reason strict base {Br}/{n} = {Br/n*100:.1f}%  near {Brn}/{n} = {Brn/n*100:.1f}%")
    print(f"C-ReaderV3 base {Cb}/{n} = {Cb/n*100:.1f}%  near {Cn}/{n} = {Cn/n*100:.1f}%")
    print(f"ReaderPlus-1024 base {RB}/{n} = {RB/n*100:.1f}%  near {RN}/{n} = {RN/n*100:.1f}%")
    print(f"mask memorization {mask}/{n} = {mask/n*100:.1f}%")
    print()
