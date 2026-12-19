"""Export every number, result row and SQL excerpt the slides show, from the repository and the operational database.

Run from marketlab/backend:  uv run python ../scripts/deck_data.py
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import re
import xml.etree.ElementTree as ET

from facts import ROOT, TABLES, Facts
from marketlab import lab
from marketlab.db import Db
from marketlab.lab import SQL_TYPES

f = Facts()
db = Db(f.cfg)


def show(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (decimal.Decimal, float)):
        return f"{value:.4f}".rstrip("0").rstrip(".") or "0"
    if isinstance(value, dt.datetime):
        return f"{value:%Y-%m-%d %H:%M}"
    return str(value)


def run(sql: str, *params) -> list[dict]:
    cur = f.conn.execute("SET NOCOUNT ON;\n" + sql, *params)
    out = []
    while True:
        if cur.description:
            names = [c[0] for c in cur.description]
            out.append({"columns": names, "rows": [[show(v) for v in r] for r in cur.fetchall()]})
        if not cur.nextset():
            return out


def table(result: dict, pick: list[str], take: int = 5) -> dict:
    index = [result["columns"].index(c) for c in pick]
    return {"columns": pick, "rows": [[r[i] for i in index] for r in result["rows"][:take]], "total": len(result["rows"])}


def query(qid: str) -> dict:
    q = next(q for q in f.queries if q["QueryId"] == qid)
    specs = json.loads(q["ParamsJson"])
    declare = "".join(f"DECLARE @{s['name']} {SQL_TYPES[s['type']]} = ?;\n" for s in specs)
    result = run(declare + q["SqlText"], *[s["default"] for s in specs])[0]
    return {"sql": q["SqlText"].strip(), **result, "params": ", ".join(f"@{s['name']}={s['default']}" for s in specs)}


def excerpt(kind: str, file: str, start: str) -> str:
    return f.block(kind, file, start).strip()


def lines(text: str, first: str, last: str) -> str:
    """The lines from the one containing `first` up to the one containing `last`, dedented."""
    rows = text.replace("\t", "    ").split("\n")
    a = next(i for i, r in enumerate(rows) if first in r)
    b = next(i for i in range(a, len(rows)) if last in rows[i])
    part = rows[a:b + 1]
    indent = min(len(r) - len(r.lstrip()) for r in part if r.strip())
    return "\n".join(r[indent:] for r in part)


def definition(name: str) -> str:
    return re.sub(r"\bCREATE\s+(?:OR\s+ALTER\s+)?(VIEW|PROCEDURE|FUNCTION|TRIGGER)", r"CREATE OR ALTER \1", f.definition(name)).strip()


def junit(name: str) -> list[int]:
    suite = ET.parse(ROOT / "evidence" / name).getroot().find("testsuite")
    total = int(suite.get("tests"))
    return [total - int(suite.get("failures")) - int(suite.get("errors")) - int(suite.get("skipped")), total]


live = f.live
vitest = json.loads((ROOT / "evidence" / "vitest.json").read_text(encoding="utf-8"))
integrity = {}
for case in ("PK", "FK", "UNIQUE", "NOTNULL", "CHECK", "DEFAULT", "TRIGGER"):
    row = db.query("operator", "EXEC app.usp_IntegrityDemo @Case = ?", (case,))[0]
    integrity[case] = {"outcome": row["Outcome"], "number": show(row["ErrorNumber"]),
                       "message": (row["ErrorMessage"] or f"CreatedAt = {row['DefaultValue']}").split(". ")[0]}

perf = []
for case in ("cross_section", "history"):
    out = lab.measure(db, case, runs=5)
    perf.append({"title": out["title"], "same": out["same_result"],
                 "variants": [{"label": v["label"], "reads": v["logical_reads"], "rows": v["rows_read"], "ms": v["median_ms"]}
                              for v in out["variants"]]})

fid = f.value("SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT'")
tables_sql = "versioned", "V001__tables.sql"
imp = definition("dbo.usp_ImportDailyPrices")
demo = definition("app.usp_RunTransactionDemo")
trigger = definition("dbo.trg_DailyPrice_TradingSession")
security = f.script("repeatable", "R05__security.sql")
classify = definition("dbo.fn_ClassifyImport")

data = {
    "facts": live["facts"],
    "live": {"run_at": live["run_at"][:10], "checks": len(live["checks"]),
             "passed": sum(c["status"] == "PASS" for c in live["checks"]),
             "reconciliation": [c["detail"] for c in live["checks"] if c["area"] == "reconciliation"]},
    "tests": {"database": junit("pytest_database.xml"), "ingestion": junit("pytest_ingestion_api.xml"),
              "browser": junit("pytest_browser.xml"), "ui": [vitest["numPassedTests"], vitest["numTotalTests"]]},
    "business_tables": [t for t, s in TABLES.items() if s[0] == "Business"],
    "all_tables": {t: s[0] for t, s in TABLES.items()},
    "keys": {t.split(".")[1]: {"keys": s[1], "fds": s[2]} for t, s in TABLES.items() if s[0] == "Business"},
    "foreign_keys": len(f.foreign_keys),
    "constructs": f.constructs,
    "integrity": integrity,
    "perf": perf,
    "fpt_rows": f.value("SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId WHERE i.Ticker = 'FPT'"),
    "sql": {
        "create_db": "CREATE DATABASE [MarketLab];\nGO\nALTER DATABASE [MarketLab] SET READ_COMMITTED_SNAPSHOT ON;\nGO",
        "daily_price": excerpt(*tables_sql, "CREATE TABLE dbo.DailyPrice("),
        "instrument": excerpt(*tables_sql, "CREATE TABLE dbo.Instrument("),
        "session": excerpt(*tables_sql, "CREATE TABLE dbo.TradingSession("),
        "populate": excerpt("versioned", "V003__reference_data.sql", "INSERT dbo.Exchange"),
        "load": lines(imp, "INSERT dbo.DailyPrice(", "SET @Accepted = @@ROWCOUNT"),
        "lock": lines(imp, "BEGIN TRY", "THROW 51007"),
        "catch": lines(imp, "COMMIT TRANSACTION;", "END CATCH"),
        "fn_return": excerpt("repeatable", "R01__functions.sql", "CREATE OR ALTER FUNCTION dbo.fn_ReturnPct"),
        "fn_history": excerpt("repeatable", "R01__functions.sql", "CREATE OR ALTER FUNCTION dbo.fn_PriceHistory"),
        "classify": classify[classify.rindex("    CASE\n      WHEN RuleCode IS NOT NULL OR"):classify.rindex("END AS Disposition") + 18],
        "view_latest": definition("dbo.vw_LatestPrice"),
        "proc_compare": definition("dbo.usp_CompareInstruments"),
        "demo": lines(demo, "BEGIN TRY", "END CATCH"),
        "trigger": trigger[trigger.index("CREATE OR ALTER"):],
        "start_job": lines(definition("ops.usp_StartSyncJob"), "BEGIN TRANSACTION;", "COMMIT TRANSACTION;"),
        "indexes": f.script("versioned", "V002__indexes.sql"),
        "security": security,
    },
    "queries": {qid: query(qid) for qid in ("W01", "W02", "W03", "W04", "W05", "W06", "W07", "W08", "W09", "W10", "W11", "W12", "W13", "W14", "W15", "W16")},
    "results": {
        "latest": table(run("SELECT TOP (5) * FROM dbo.vw_LatestPrice WHERE DatasetId = 1 ORDER BY Ticker")[0],
                        ["Ticker", "TradeDate", "ClosePrice", "PreviousClose", "ReturnPct", "Volume"]),
        "compare": table(run("EXEC dbo.usp_CompareInstruments @DatasetId = 1, @Tickers = 'FPT,VCB,HPG', @FromDate = '2026-01-01'")[0],
                         ["Ticker", "CommonSessions", "FirstClose", "LastClose", "PeriodReturnPct", "DailyVolatilityPct"]),
        "history": table(run("SELECT TOP (5) * FROM dbo.fn_PriceHistory(1, ?, NULL, NULL) ORDER BY TradeDate DESC", fid)[0],
                         ["TradeDate", "ClosePrice", "PreviousClose", "ReturnPct", "MovingAverage20"]),
        "demo": [run("EXEC app.usp_RunTransactionDemo @Scenario = ?", s)[-1]["rows"][0] for s in ("ROLLBACK", "ERROR")],
    },
    "views": [r["name"] for r in f.rows("SELECT name FROM sys.views ORDER BY name")],
    "procedures": [r["name"] for r in f.rows("SELECT CONCAT(SCHEMA_NAME(schema_id), '.', name) AS name FROM sys.procedures ORDER BY 1")],
}
out = ROOT / "deliverables" / "presentation"
out.mkdir(parents=True, exist_ok=True)
(out / "deck_data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
for key, value in data["sql"].items():
    print(f"== {key}: {len(value.splitlines())} lines, widest {max(map(len, value.splitlines()))}")
for qid, value in data["queries"].items():
    print(qid, len(value["rows"]), value["columns"], len(value["sql"].splitlines()))
