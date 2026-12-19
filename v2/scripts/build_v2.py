"""MarketLab V2 deterministic builder (no database access).

Reads the immutable V1 synthetic fixture (data/sample/tables.json), adds the V2 synthetic extension, and writes
  v2/data/sample/tables.json + one CSV per table      (synthetic V2 data, derived)
  v2/sql/03_insert_sample_data.sql                    (idempotent, conflict-detecting loader)
  v2/sql/all_in_one.sql                               (00..08 concatenated in a fixed order)
Run:  uv run python v2/scripts/build_v2.py            (writes)     |   --check  (fails if committed files differ)
Identifiers come from the WHITELISTS below, never from input data; values are rendered by typed literal functions.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V1_JSON = ROOT / "data" / "sample" / "tables.json"
OUT_DATA = ROOT / "v2" / "data" / "sample"
SQL_DIR = ROOT / "v2" / "sql"
DB_DEFAULT = "MarketLabV2_Demo"

# table -> ordered column whitelist (data columns only) and type tags; LoadedAt/StartedAt/FinishedAt/ImportedBy use defaults.
SPEC = {
 "Market": (["MarketId","MarketCode","MarketName","CurrencyCode"], ["MarketId"]),
 "Industry": (["IndustryId","IndustryCode","IndustryName","EvidenceNote"], ["IndustryId"]),
 "Stock": (["StockId","MarketId","Ticker","CompanyName","IndustryId","IsSynthetic"], ["StockId"]),
 "StockIndex": (["IndexId","MarketId","IndexCode","IndexName"], ["IndexId"]),
 "IndexMembership": (["IndexId","StockId","ValidFrom","ValidTo","EvidenceNote"], ["IndexId","StockId","ValidFrom"]),
 "Dataset": (["DatasetId","DatasetCode","MarketId","DataKind","PriceBasis","PriceUnit","ObservedThrough","ManifestPath","ProvenanceNote",
              "AdjustmentBasis","RightsStatus","UniverseIndexId"], ["DatasetId"]),
 "TradingDay": (["DatasetId","TradeDate"], ["DatasetId","TradeDate"]),
 "ImportBatch": (["BatchId","DatasetId","SourceKind","SourceLabel","SourceSha256","RowsReceived","RowsAccepted","RowsAlreadyPresent","RowsRejected","Status"], ["BatchId"]),
 "DailyPrice": (["DatasetId","StockId","TradeDate","OpenPrice","HighPrice","LowPrice","ClosePrice","Volume","BatchId"], ["DatasetId","StockId","TradeDate"]),
 "ForecastModel": (["ModelId","ModelCode","ModelName","MethodNote"], ["ModelId"]),
 "TargetDefinition": (["TargetId","TargetCode","HorizonSessions","OutputType","LabelRule"], ["TargetId"]),
 "ModelRun": (["RunId","RunCode","ModelId","DatasetId","TargetId","TrainStart","TrainEnd","ValidationEnd","SelectedC","Threshold","EvaluationClass","SourceRun","CompletedAt"], ["RunId"]),
 "ForecastOrigin": (["RunId","OriginDate","TargetDate"], ["RunId","OriginDate"]),
 "Prediction": (["RunId","StockId","OriginDate","ProbabilityPositive"], ["RunId","StockId","OriginDate"]),
}
ORDER = list(SPEC)
INT_COLS = {"MarketId","IndustryId","StockId","IndexId","DatasetId","UniverseIndexId","BatchId","RunId","ModelId","TargetId","HorizonSessions",
            "IsSynthetic","Volume","RowsReceived","RowsAccepted","RowsAlreadyPresent","RowsRejected"}
DEC_COLS = {"OpenPrice","HighPrice","LowPrice","ClosePrice","ProbabilityPositive","SelectedC","Threshold"}
DATE_COLS = {"ValidFrom","ValidTo","ObservedThrough","TradeDate","TrainStart","TrainEnd","ValidationEnd","OriginDate","TargetDate"}
DATETIME_COLS = {"CompletedAt"}

def h(*parts) -> int:
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12], 16)

def canon_sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()

def build_tables() -> dict:
    v1 = json.loads(V1_JSON.read_text(encoding="utf-8"))
    if any(s["IsSynthetic"] != 1 or not s["Ticker"].startswith("DEMO") for s in v1["Stock"]):
        raise ValueError("V1 fixture must be entirely synthetic")
    t = {k: [dict(r) for r in v] for k, v in v1.items()}
    v1_sha = canon_sha(v1)
    # ---- indexes and memberships (V2: a second, point-in-time index)
    t["StockIndex"].append({"IndexId": 2, "MarketId": 1, "IndexCode": "DEMOPIT", "IndexName": "Chỉ số mô phỏng có thành phần thay đổi (point-in-time)"})
    ev = "Khoảng hiệu lực mô phỏng (V2)"
    pit = [(s, "2025-01-02", "2025-02-28") for s in (1, 2, 3, 4, 6)]
    pit += [(5, "2025-01-02", "2025-01-17"), (5, "2025-02-03", "2025-02-28"), (7, "2025-01-02", "2025-01-31"), (8, "2025-02-03", "2025-02-28")]
    for s, a, b in sorted(pit):
        t["IndexMembership"].append({"IndexId": 2, "StockId": s, "ValidFrom": a, "ValidTo": b, "EvidenceNote": ev})
    # ---- datasets: V1 dataset gains V2 columns; dataset 2 = alternative unit + point-in-time universe + gaps; dataset 3 = empty import sandbox
    d1 = t["Dataset"][0]
    d1.update(AdjustmentBasis="UNADJUSTED", RightsStatus="SYNTHETIC_OWN", UniverseIndexId=1)
    base = {k: d1[k] for k in ("MarketId", "DataKind", "PriceBasis", "ObservedThrough")}
    t["Dataset"].append(dict(DatasetId=2, DatasetCode="SYNTHETIC_DEMO_V2_ALT", **base, PriceUnit="Nghìn đơn vị mô phỏng (x1000)",
        ManifestPath="v2/data/sample/tables.json", ProvenanceNote="DỮ LIỆU MÔ PHỎNG V2: giá V1 nhân 1000, có khoảng trống cố ý và universe theo thời điểm.",
        AdjustmentBasis="UNADJUSTED", RightsStatus="SYNTHETIC_OWN", UniverseIndexId=2))
    t["Dataset"].append(dict(DatasetId=3, DatasetCode="SYNTHETIC_IMPORT_SANDBOX", **base, PriceUnit="Đơn vị mô phỏng",
        ManifestPath="v2/sql/11_import_demo.sql", ProvenanceNote="DỮ LIỆU MÔ PHỎNG: dataset rỗng dành cho demo nhập file có sổ cái.",
        AdjustmentBasis="UNADJUSTED", RightsStatus="SYNTHETIC_OWN", UniverseIndexId=None))
    cal = [r["TradeDate"] for r in v1["TradingDay"] if r["DatasetId"] == 1]
    for ds in (2, 3):
        t["TradingDay"] += [{"DatasetId": ds, "TradeDate": d} for d in cal]
    # ---- prices
    gaps = {(2, "2025-01-22"), (4, "2025-02-05"), (6, "2025-02-12"), (8, "2025-02-10")}   # genuine missing observations inside the membership window
    ds2 = []
    for r in v1["DailyPrice"]:
        if r["StockId"] == 8 and r["TradeDate"] < "2025-02-03":
            continue                                   # stock 8 is not yet traded/eligible before it joins the universe
        if (r["StockId"], r["TradeDate"]) in gaps:
            continue
        ds2.append({"DatasetId": 2, "StockId": r["StockId"], "TradeDate": r["TradeDate"],
                    **{c: str(Decimal(r[c]) * 1000) for c in ("OpenPrice", "HighPrice", "LowPrice", "ClosePrice")}, "Volume": r["Volume"], "BatchId": 2})
    for r in t["DailyPrice"]:
        r["BatchId"] = 1
    t["DailyPrice"] += ds2
    t["ImportBatch"] = [
        {"BatchId": 1, "DatasetId": 1, "SourceKind": "SYNTHETIC_GENERATOR", "SourceLabel": "V1 synthetic fixture data/sample/tables.json (canonical-json SHA-256)",
         "SourceSha256": v1_sha, "RowsReceived": 280, "RowsAccepted": 280, "RowsAlreadyPresent": 0, "RowsRejected": 0, "Status": "CLOSED"},
        {"BatchId": 2, "DatasetId": 2, "SourceKind": "SYNTHETIC_GENERATOR", "SourceLabel": "V2 deterministic extension derived from the V1 fixture (canonical-json SHA-256 of its rows)",
         "SourceSha256": canon_sha(ds2), "RowsReceived": len(ds2), "RowsAccepted": len(ds2), "RowsAlreadyPresent": 0, "RowsRejected": 0, "Status": "CLOSED"},
    ]
    # ---- model runs on dataset 2
    base_run = dict(ModelId=1, DatasetId=2, TargetId=1, TrainStart="2022-01-01", TrainEnd="2023-12-31", ValidationEnd="2024-12-31", SelectedC=None,
                    Threshold="0.5", EvaluationClass="SYNTHETIC_TEST", SourceRun="generated deterministic synthetic fixture (V2)", CompletedAt=None)
    t["ModelRun"].append({"RunId": 3, "RunCode": "DEMO_MODEL1_H5_ALT", **base_run})
    t["ModelRun"].append({"RunId": 4, "RunCode": "DEMO_MODEL2_H5_ALT", **{**base_run, "ModelId": 2}})
    # ---- origins/predictions on dataset 2: same origin dates as V1; only members on the origin date; run 4 omits ~10% so supports differ
    origins = sorted({(r["OriginDate"], r["TargetDate"]) for r in v1["ForecastOrigin"] if r["RunId"] == 1})
    members = {}
    for m in t["IndexMembership"]:
        if m["IndexId"] == 2:
            members.setdefault(m["StockId"], []).append((m["ValidFrom"], m["ValidTo"]))
    for run in (3, 4):
        for o, tg in origins:
            t["ForecastOrigin"].append({"RunId": run, "OriginDate": o, "TargetDate": tg})
            for s in range(1, 9):
                if not any(a <= o <= b for a, b in members.get(s, [])):
                    continue
                k = h(run, s, o)
                if run == 4 and k % 10 == 0:
                    continue
                p = f"{(k % 90_000_000 + 5_000_000) / 1e8:.8f}"
                if run == 3 and o == origins[0][0] and s in (1, 2, 3):   # boundary probabilities: 0, 1 and exactly the threshold
                    p = {1: "0", 2: "1", 3: "0.5"}[s]
                t["Prediction"].append({"RunId": run, "StockId": s, "OriginDate": o, "ProbabilityPositive": p})
    return {k: t[k] for k in ORDER}

# ------------------------------------------------------------------ SQL rendering
def lit(col: str, v) -> str:
    if v is None:
        return "NULL"
    if col in INT_COLS:
        if isinstance(v, bool) or not re.fullmatch(r"-?\d+", str(v)):
            raise ValueError(f"{col}: not an integer: {v!r}")
        return str(int(v))
    if col in DEC_COLS:
        if not re.fullmatch(r"-?\d+(\.\d+)?", str(v)):
            raise ValueError(f"{col}: not a plain decimal: {v!r}")
        return str(v)
    if col in DATE_COLS:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
            raise ValueError(f"{col}: not an ISO date: {v!r}")
        return f"N'{v}'"
    return "N'" + str(v).replace("'", "''") + "'"

def render_data_sql(tables: dict, db: str = DB_DEFAULT) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]{1,100}", db):
        raise ValueError("unsafe database name")
    out = ["-- 03 - SYNTHETIC demonstration data only. GENERATED by v2/scripts/build_v2.py - do not edit by hand.",
           "-- Idempotent: identical rows are skipped, a row with the same key but different values aborts the whole load (error 51100).",
           f"USE [{db}];", "GO", "SET NOCOUNT ON; SET XACT_ABORT ON; SET QUOTED_IDENTIFIER ON;",
           "BEGIN TRY", " BEGIN TRANSACTION;", " DECLARE @Added int;"]
    for name in ORDER:
        cols, keys = SPEC[name]
        rows = tables[name]
        if not rows:
            continue
        qcols = ",".join(f"[{c}]" for c in cols)
        join = " AND ".join(f"d.[{c}]=v.[{c}]" for c in keys)
        dc = ",".join(f"d.[{c}]" for c in cols); vc = ",".join(f"v.[{c}]" for c in cols)
        ident = name == "ImportBatch"
        if ident:
            out.append(" SET IDENTITY_INSERT dbo.[ImportBatch] ON;")
        out.append(" SET @Added=0;")
        for k in range(0, len(rows), 150):
            vals = ",\n".join("(" + ",".join(lit(c, r.get(c)) for c in cols) + ")" for r in rows[k:k + 150])
            src = f"(VALUES\n{vals}\n) v({qcols})"
            out.append(f" IF EXISTS(SELECT 1 FROM dbo.[{name}] d JOIN {src} ON {join} WHERE EXISTS(SELECT {dc} EXCEPT SELECT {vc})) THROW 51100,N'Import conflict: {name}',1;")
            # ImportBatch rows enter OPEN (the DB default) so their prices can be loaded; they are CLOSED (sealed) after DailyPrice.
            ins_cols = [c for c in cols if not (ident and c == "Status")]
            iq = ",".join(f"[{c}]" for c in ins_cols); iv = ",".join(f"v.[{c}]" for c in ins_cols)
            out.append(f" INSERT dbo.[{name}]({iq}) SELECT {iv} FROM {src} WHERE NOT EXISTS(SELECT 1 FROM dbo.[{name}] d WITH(UPDLOCK,HOLDLOCK) WHERE {join});")
            out.append(" SET @Added=@Added+@@ROWCOUNT;")
        if ident:
            out.append(" SET IDENTITY_INSERT dbo.[ImportBatch] OFF;")
        out.append(f" PRINT N'{name}: input {len(rows)} rows, inserted ' + CONVERT(nvarchar(20),@Added);")
    ids = ",".join(str(int(r["BatchId"])) for r in tables["ImportBatch"])
    out.append(f" UPDATE dbo.ImportBatch SET Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE BatchId IN({ids}) AND Status='OPEN';")
    out += [" COMMIT;", "END TRY", "BEGIN CATCH", " IF XACT_STATE()<>0 ROLLBACK;", " THROW;", "END CATCH;", "GO"]
    return "\n".join(out) + "\n"

MODULES = ["00_create_database.sql", "01_create_tables.sql", "02_constraints_indexes.sql", "03_insert_sample_data.sql",
           "04_functions.sql", "05_views.sql", "06_stored_procedures.sql", "07_security.sql", "08_finalize.sql"]

def render_all_in_one() -> str:
    parts = []
    for m in MODULES:
        parts.append(f"-- FILE: {m}\n" + (SQL_DIR / m).read_text(encoding="utf-8-sig"))
    return "\n".join(parts) + "\nSET NOEXEC OFF;\n"

V1_CONSTRAINTS = ('CK_DailyPrice_OHLC', 'CK_DailyPrice_Positive', 'CK_DailyPrice_Volume', 'CK_Dataset_Basis', 'CK_Dataset_Kind', 'CK_ForecastOrigin_Dates', 'CK_IndexMembership_Dates', 'CK_ModelRun_C', 'CK_ModelRun_Class', 'CK_ModelRun_Dates', 'CK_ModelRun_Threshold', 'CK_Prediction_Probability', 'CK_Target_Horizon', 'CK_Target_Output', 'CK_Target_Rule', 'FK_DailyPrice_Stock', 'FK_DailyPrice_TradingDay', 'FK_Dataset_Market', 'FK_ForecastOrigin_Run', 'FK_IndexMembership_Index', 'FK_IndexMembership_Stock', 'FK_ModelRun_Dataset', 'FK_ModelRun_Model', 'FK_ModelRun_Target', 'FK_Prediction_ForecastOrigin', 'FK_Prediction_Run', 'FK_Prediction_Stock', 'FK_StockIndex_Market', 'FK_Stock_Industry', 'FK_Stock_Market', 'FK_TradingDay_Dataset', 'PK_DailyPrice', 'PK_Dataset', 'PK_ForecastModel', 'PK_ForecastOrigin', 'PK_IndexMembership', 'PK_Industry', 'PK_Market', 'PK_ModelRun', 'PK_Prediction', 'PK_Stock', 'PK_StockIndex', 'PK_TargetDefinition', 'PK_TradingDay', 'UQ_Dataset_Code', 'UQ_ForecastModel_Code', 'UQ_Industry_Code', 'UQ_Market_Code', 'UQ_ModelRun_Code', 'UQ_StockIndex_Code', 'UQ_Stock_MarketTicker', 'UQ_TargetDefinition_Code', 'UQ_Target_Definition')

MIG_DIR = ROOT / "v2" / "migrations"
MIG_PLACEHOLDER = "CHANGE_ME_V1_DATABASE"

def render_migration() -> str:
    """head (pre-checks + step A1) + 01 (creates only the NEW tables) + step A2 + shared programmable modules + tail."""
    def mod(name):
        return (SQL_DIR / name).read_text(encoding="utf-8-sig").replace(DB_DEFAULT, MIG_PLACEHOLDER)
    def mig(name):
        return (MIG_DIR / name).read_text(encoding="utf-8-sig").replace("@@V1_CONSTRAINT_VALUES@@", ",".join(f"(N'{n}')" for n in V1_CONSTRAINTS))
    parts = [mig("V1_to_V2.head.sql"), "-- FILE: 01_create_tables.sql (only tables that do not exist yet are created)\n" + mod("01_create_tables.sql"), mig("V1_to_V2.stepA2.sql")]
    for m in ("02_constraints_indexes.sql", "04_functions.sql", "05_views.sql", "06_stored_procedures.sql", "07_security.sql"):
        parts.append(f"-- FILE: {m}\n" + mod(m))
    parts.append(mig("V1_to_V2.tail.sql"))
    return "\n".join(parts)

def write_csvs(tables: dict) -> dict:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    files = {}
    (OUT_DATA / "tables.json").write_text(json.dumps(tables, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name in ORDER:
        cols = SPEC[name][0]
        p = OUT_DATA / f"{name}.csv"
        with p.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n"); w.writerow(cols)
            for r in tables[name]:
                w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])
    return files

def write_text(path: Path, text: str, bom: bool):
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.replace("\r\n", "\n").encode("utf-8"))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tables = build_tables()
    data_sql = render_data_sql(tables)
    if args.check:
        ok = True
        cur = (SQL_DIR / "03_insert_sample_data.sql").read_bytes()
        if cur != b"\xef\xbb\xbf" + data_sql.encode("utf-8"):
            print("DIFF: 03_insert_sample_data.sql"); ok = False
        aio = (b"\xef\xbb\xbf" + render_all_in_one().encode("utf-8"))
        if (SQL_DIR / "all_in_one.sql").read_bytes() != aio:
            print("DIFF: all_in_one.sql"); ok = False
        if (MIG_DIR / "V1_to_V2.sql").read_bytes() != b"\xef\xbb\xbf" + render_migration().replace("\r\n", "\n").encode("utf-8"):
            print("DIFF: migrations/V1_to_V2.sql"); ok = False
        if json.loads((OUT_DATA / "tables.json").read_text(encoding="utf-8")) != json.loads(json.dumps(tables)):
            print("DIFF: data/sample/tables.json"); ok = False
        print("PASS: committed generated files match the builder" if ok else "FAIL")
        sys.exit(0 if ok else 1)
    write_csvs(tables)
    write_text(SQL_DIR / "03_insert_sample_data.sql", data_sql, True)
    write_text(SQL_DIR / "all_in_one.sql", render_all_in_one(), True)
    write_text(MIG_DIR / "V1_to_V2.sql", render_migration(), True)
    print({k: len(v) for k, v in tables.items()})

if __name__ == "__main__":
    main()
