"""Generate the SSMS-ready SQL deliverables and, with --verify, prove them by building a disposable database
with sqlcmd alone and comparing it with the operational database.

Usage (from marketlab/backend):  uv run python ../scripts/export_sql.py [--verify]

01_deploy_all.sql            schema, programmable objects, security, reference rows (from database/)
02_populate_genuine_data.sql the provider data stored in the operational database, as INSERT statements
03_business_queries.sql      the 16 library queries with their default parameters
04_objects_demo.sql          views, stored procedures and functions
05_integrity_transactions.sql constraint and transaction demonstrations; every change is rolled back
"""
from __future__ import annotations

import argparse
import datetime as dt
import decimal
import json
import os
import subprocess
import sys
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from marketlab.config import Settings  # noqa: E402
from marketlab.deploy import combined_script  # noqa: E402
from marketlab.lab import SQL_TYPES  # noqa: E402

OUT = ROOT / "deliverables" / "sql"
# parents before children; operational history (jobs, revisions, rejects) is not needed to rebuild the data
TABLES = ["dbo.Industry", "dbo.Instrument", "dbo.IndexSnapshot", "dbo.IndexSnapshotMember", "dbo.TradingSession",
          "dbo.IndexPrice", "ops.ImportBatch", "dbo.DailyPrice"]


def literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, decimal.Decimal, float)):
        return str(value)
    if isinstance(value, dt.datetime):
        return f"'{value:%Y-%m-%dT%H:%M:%S}'"
    if isinstance(value, dt.date):
        return f"'{value:%Y%m%d}'"
    return "N'" + str(value).replace("'", "''") + "'"


def population(conn: pyodbc.Connection, database: str) -> str:
    out = [f"""/* MarketLab - genuine market data stored in the operational database at {dt.datetime.now():%Y-%m-%d %H:%M}.
   Sources: DNSE chart API (provider-adjusted prices, thousand VND), VNDIRECT reference data, HOSE disclosure.
   For local academic use; redistribution rights are not established. Run once, after 01_deploy_all.sql. */
USE [{database}];
GO
SET NOCOUNT ON; SET XACT_ABORT ON; SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;
GO
IF EXISTS (SELECT 1 FROM dbo.Instrument) THROW 50000, 'The database already holds data. Nothing was changed.', 1;
GO
"""]
    for table in TABLES:
        schema, name = table.split(".")
        columns = conn.execute("SELECT name, is_identity FROM sys.columns WHERE object_id = OBJECT_ID(?) AND is_computed = 0 "
                               "ORDER BY column_id", table).fetchall()
        names = ", ".join(f"[{c[0]}]" for c in columns)
        identity = any(c[1] for c in columns)
        keys = [r[0] for r in conn.execute(
            "SELECT c.name FROM sys.indexes i JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id "
            "JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id "
            "WHERE i.object_id = OBJECT_ID(?) AND i.is_primary_key = 1 ORDER BY ic.key_ordinal", table)]
        order = ", ".join(f"[{k}]" for k in keys)
        if table == "dbo.Industry":                    # self-reference: parents first
            order = "CASE WHEN ParentIndustryId IS NULL THEN 0 ELSE 1 END, " + order
        rows = conn.execute(f"SELECT {names} FROM [{schema}].[{name}] ORDER BY {order}").fetchall()
        out.append(f"\nPRINT '{table}: {len(rows)} rows';\nBEGIN TRANSACTION;\n")
        if identity:
            out.append(f"SET IDENTITY_INSERT {table} ON;\n")
        for start in range(0, len(rows), 1000):
            values = ",\n".join("(" + ",".join(literal(v) for v in row) + ")" for row in rows[start:start + 1000])
            out.append(f"INSERT {table} ({names}) VALUES\n{values};\n")
        if identity:
            out.append(f"SET IDENTITY_INSERT {table} OFF;\n")
        out.append("COMMIT;\nGO\n")
    return "".join(out)


def business_queries(conn: pyodbc.Connection, database: str) -> str:
    out = [f"/* MarketLab - business queries. Identical to app.QueryCatalog, which SQL Lab executes. */\nUSE [{database}];\nGO\nSET NOCOUNT ON;\nGO\n"]
    for qid, title, objective, concepts, text, params in conn.execute(
            "SELECT QueryId, Title, Objective, Concepts, SqlText, ParamsJson FROM app.QueryCatalog ORDER BY QueryId"):
        declare = "".join(f"DECLARE @{p['name']} {SQL_TYPES[p['type']]} = {literal(p['default']) if p['type'] in ('text', 'choice') else repr(str(p['default']))};\n"
                          for p in json.loads(params))
        out.append(f"\n/* {qid} - {title}\n   {objective}\n   Concepts: {concepts} */\nPRINT '{qid}';\n{declare}{text}\nGO\n")
    return "".join(out)


OBJECTS_DEMO = """/* MarketLab - views, stored procedures and functions. Read only. */
USE [{db}];
GO
SET NOCOUNT ON;
GO
PRINT 'Views';
SELECT TOP (5) * FROM dbo.vw_InstrumentProfile ORDER BY Ticker;
SELECT TOP (5) * FROM dbo.vw_LatestPrice ORDER BY Ticker;
SELECT TOP (5) * FROM dbo.vw_InstrumentCoverage ORDER BY Ticker;
SELECT TOP (5) * FROM dbo.vw_IndexConstituents ORDER BY IndexCode, AsOfDate, Ticker;
SELECT * FROM dbo.vw_IndustryPerformance ORDER BY Sector;
SELECT TOP (5) * FROM dbo.vw_ImportLedger ORDER BY BatchId DESC;
SELECT TOP (5) * FROM dbo.vw_SyncJobSummary ORDER BY JobId DESC;
SELECT * FROM dbo.vw_DataQuality;
SELECT * FROM dbo.vw_DatasetSummary;
GO
PRINT 'Stored procedures';
EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'FPT';
EXEC dbo.usp_CompareInstruments @DatasetId = 1, @Tickers = 'FPT,VNM,HPG', @FromDate = '20261201', @ToDate = '20261218';
BEGIN TRY EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'NOPE'; END TRY
BEGIN CATCH SELECT ERROR_NUMBER() AS ExpectedError, ERROR_MESSAGE() AS Message; END CATCH;
GO
PRINT 'Functions';
SELECT dbo.fn_ReturnPct(100, 107) AS ReturnPct;
DECLARE @Id int = (SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT');
SELECT TOP (10) * FROM dbo.fn_PriceHistory(1, @Id, '20261101', '20261218') ORDER BY TradeDate DESC;
SELECT * FROM dbo.fn_PeriodStatistics(1, '20260101', '20261218', @Id);
SELECT * FROM dbo.fn_IndexMembers('VN30', '20261219') ORDER BY Ticker;
GO
"""

INTEGRITY = """/* MarketLab - constraints and transactions. Every attempt either fails or is rolled back: the script leaves the
   database exactly as it found it. */
USE [{db}];
GO
SET NOCOUNT ON; SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;
GO
DECLARE @before bigint = (SELECT COUNT_BIG(*) FROM dbo.DailyPrice);
DECLARE @results TABLE(Test varchar(60), Outcome varchar(20), ErrorNumber int, Message nvarchar(400));
DECLARE @test varchar(60), @sql nvarchar(max);
DECLARE tests CURSOR LOCAL FAST_FORWARD FOR SELECT t, s FROM (VALUES
 ('PRIMARY KEY: duplicate price row',       N'INSERT dbo.DailyPrice SELECT TOP (1) * FROM dbo.DailyPrice'),
 ('FOREIGN KEY: unknown industry',          N'UPDATE TOP (1) dbo.Instrument SET IndustryId = -1'),
 ('UNIQUE: same ticker on one exchange',    N'INSERT dbo.Instrument(ExchangeId, Ticker, CompanyNameVi) SELECT TOP (1) ExchangeId, Ticker, N''x'' FROM dbo.Instrument'),
 ('NOT NULL: company name',                 N'UPDATE TOP (1) dbo.Instrument SET CompanyNameVi = NULL'),
 ('CHECK: high below low',                  N'UPDATE TOP (1) dbo.DailyPrice SET HighPrice = LowPrice - 1'),
 ('CHECK: negative volume',                 N'UPDATE TOP (1) dbo.DailyPrice SET Volume = -1'),
 ('CHECK: ticker format',                   N'UPDATE TOP (1) dbo.Instrument SET Ticker = ''a-b'''),
 ('CHECK: weekend trading session',         N'INSERT dbo.TradingSession(ExchangeId, TradeDate, SourceId) VALUES (1, ''20261219'', 1)'),
 ('TRIGGER: price outside the calendar',    N'UPDATE TOP (1) dbo.DailyPrice SET TradeDate = ''20250101''')) v(t, s);
OPEN tests; FETCH NEXT FROM tests INTO @test, @sql;
WHILE @@FETCH_STATUS = 0
BEGIN
  BEGIN TRY
    BEGIN TRANSACTION; EXEC sys.sp_executesql @sql; ROLLBACK;
    INSERT @results VALUES (@test, 'NOT BLOCKED', NULL, NULL);
  END TRY
  BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK;
    INSERT @results VALUES (@test, 'BLOCKED', ERROR_NUMBER(), ERROR_MESSAGE());
  END CATCH;
  FETCH NEXT FROM tests INTO @test, @sql;
END;
CLOSE tests; DEALLOCATE tests;

BEGIN TRANSACTION;
  INSERT dbo.Exchange(ExchangeCode, ExchangeName, DailyPriceLimitPct) VALUES ('TEST', N'Default test', 5);
  SELECT ExchangeCode, CurrencyCode AS CurrencyFilledByDefault FROM dbo.Exchange WHERE ExchangeCode = 'TEST';
ROLLBACK;

SELECT * FROM @results;
SELECT @before AS PricesBefore, COUNT_BIG(*) AS PricesAfter FROM dbo.DailyPrice;
GO
PRINT 'Transaction demonstration: COMMIT, ROLLBACK and an error inside a transaction';
EXEC app.usp_RunTransactionDemo @Scenario = 'ROLLBACK';
EXEC app.usp_RunTransactionDemo @Scenario = 'ERROR';
/* EXEC app.usp_RunTransactionDemo @Scenario = 'COMMIT';   -- adds two rows to app.TransactionDemo, on purpose */
GO
"""


def build(cfg: Settings, database: str) -> dict[str, str]:
    conn = pyodbc.connect(cfg.connection_string(), autocommit=True)
    try:
        return {"01_deploy_all.sql": combined_script(database),
                "02_populate_genuine_data.sql": population(conn, database),
                "03_business_queries.sql": business_queries(conn, database),
                "04_objects_demo.sql": OBJECTS_DEMO.replace("{db}", database),
                "05_integrity_transactions.sql": INTEGRITY.replace("{db}", database)}
    finally:
        conn.close()


def sqlcmd(server: str, path: Path) -> tuple[int, str]:
    run = subprocess.run(["sqlcmd", "-S", server, "-E", "-C", "-b", "-I", "-f", "65001", "-W", "-i", str(path)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    return run.returncode, run.stdout + run.stderr


def verify(cfg: Settings) -> int:
    name = f"MarketLab_t_{dt.datetime.now():%y%m%d%H%M%S}_{os.getpid()}_sql"
    work = OUT / "_verify"
    work.mkdir(parents=True, exist_ok=True)
    report, outputs = {"database": name, "scripts": {}}, {}
    conn = None
    try:
        for file, text in build(cfg, name).items():
            path = work / file
            path.write_text(text, encoding="utf-8-sig")
            code, output = sqlcmd(cfg.server, path)
            outputs[file] = output
            errors = [line for line in output.splitlines() if line.startswith("Msg ")]
            report["scripts"][file] = "PASS" if code == 0 and not errors else f"FAIL (exit {code}) {errors[:2]}"
            print(file, report["scripts"][file], flush=True)
            if code:
                print(output[-1500:])
                break
        conn = pyodbc.connect(Settings(server=cfg.server, database=name).connection_string(), autocommit=True)
        live = pyodbc.connect(cfg.connection_string(), autocommit=True)
        for table in TABLES:
            sql = f"SELECT CONCAT(COUNT_BIG(*), ':', CHECKSUM_AGG(BINARY_CHECKSUM(*))) FROM {table}"
            report.setdefault("tables", {})[table] = {"rebuilt": conn.execute(sql).fetchval(), "operational": live.execute(sql).fetchval()}
        live.close()
        same = all(v["rebuilt"] == v["operational"] for v in report["tables"].values())
        report["data_identical"] = same
        print("data identical to the operational database:", same)
        blocked = outputs.get("05_integrity_transactions.sql", "")
        report["constraint_attempts_blocked"] = blocked.count("BLOCKED") - blocked.count("NOT BLOCKED") * 2
        report["constraint_attempts_not_blocked"] = blocked.count("NOT BLOCKED")
    finally:
        if conn:
            conn.close()
        master = pyodbc.connect(cfg.connection_string("master"), autocommit=True)
        assert name.startswith("MarketLab_t_")
        if master.execute("SELECT DB_ID(?)", name).fetchval() is not None:
            master.execute(f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            master.execute(f"DROP DATABASE [{name}]")
        master.close()
        for file in work.glob("*.sql"):
            file.unlink()
        work.rmdir()
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    (evidence / "sql_scripts_verification.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    for file in ("03_business_queries.sql", "04_objects_demo.sql", "05_integrity_transactions.sql"):
        (evidence / file.replace(".sql", ".out.txt")).write_text(outputs.get(file, ""), encoding="utf-8")
    ok = report.get("data_identical") and all(v == "PASS" for v in report["scripts"].values()) and len(report["scripts"]) == 5
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    cfg = Settings.from_env()
    OUT.mkdir(parents=True, exist_ok=True)
    for file, text in build(cfg, cfg.database).items():
        (OUT / file).write_text(text, encoding="utf-8-sig")
        print(f"wrote {OUT / file} ({len(text) // 1024} kB)")
    return verify(cfg) if args.verify else 0


if __name__ == "__main__":
    sys.exit(main())
