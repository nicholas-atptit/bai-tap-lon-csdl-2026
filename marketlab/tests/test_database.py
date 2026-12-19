"""Deployment, schema, constraints, permissions, views, functions, procedures and the query library."""
from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pyodbc
import pytest

from conftest import FINAL_DATE, SESSIONS, admin, scalar
from marketlab import deploy as deployment
from marketlab import lab
from marketlab.db import Db
from marketlab.design import BUSINESS, TABLES
from marketlab.errors import ApiError

OBJECTS_SQL = """SELECT CONCAT(o.type_desc COLLATE DATABASE_DEFAULT, ' ', SCHEMA_NAME(o.schema_id), '.',
  CASE WHEN o.parent_object_id = 0 THEN o.name ELSE CONCAT(OBJECT_NAME(o.parent_object_id), '.', o.name) END)
  FROM sys.objects o WHERE o.is_ms_shipped = 0 AND o.type NOT IN ('S','IT','SQ','TT')"""


def objects(cfg) -> set[str]:
    conn = admin(cfg)
    try:
        return {r[0] for r in conn.execute(OBJECTS_SQL)}
    finally:
        conn.close()


def rows(cfg, sql, *params) -> list:
    conn = admin(cfg)
    try:
        return conn.execute(sql, *params).fetchall()
    finally:
        conn.close()


# ------------------------------------------------------------------ deployment
def test_clean_deployment_applies_every_script_once(make_settings):
    cfg = make_settings()
    first = deployment.deploy(cfg)
    names = [p.name for kind in ("versioned", "repeatable") for p in deployment.scripts(kind)]
    assert first == names
    before = objects(cfg)
    assert deployment.deploy(cfg) == [] and objects(cfg) == before


def test_deployment_refuses_a_database_it_did_not_create(make_settings):
    cfg = make_settings()
    master = pyodbc.connect(cfg.connection_string("master"), autocommit=True)
    master.execute(f"CREATE DATABASE [{cfg.database}]")
    master.close()
    conn = admin(cfg)
    conn.execute("CREATE TABLE dbo.SomeoneElsesData(id int); INSERT dbo.SomeoneElsesData VALUES (1)")
    conn.close()
    with pytest.raises(RuntimeError, match="did not create"):
        deployment.deploy(cfg)
    assert scalar(cfg, "SELECT COUNT(*) FROM dbo.SomeoneElsesData") == 1
    assert scalar(cfg, "SELECT COUNT(*) FROM sys.tables") == 1


def test_an_applied_migration_cannot_be_edited(deployed):
    conn = admin(deployed)
    conn.execute("UPDATE ops.SchemaVersion SET Checksum = REPLICATE('0', 64) WHERE ScriptName = 'V001__tables.sql'")
    conn.close()
    try:
        with pytest.raises(RuntimeError, match="was changed after it was applied"):
            deployment.deploy(deployed)
    finally:
        conn = admin(deployed)
        path = deployment.SCRIPTS / "versioned" / "V001__tables.sql"
        conn.execute("UPDATE ops.SchemaVersion SET Checksum = ? WHERE ScriptName = 'V001__tables.sql'", deployment.checksum(path))
        conn.close()


@pytest.mark.skipif(shutil.which("sqlcmd") is None, reason="sqlcmd is not installed")
def test_combined_ssms_script_builds_the_same_database(deployed, make_settings):
    cfg = make_settings()
    folder = tempfile.TemporaryDirectory()
    script = Path(folder.name) / "deploy_all.sql"
    script.write_text(deployment.combined_script(cfg.database), encoding="utf-8-sig")
    run = subprocess.run(["sqlcmd", "-S", cfg.server, "-E", "-C", "-b", "-I", "-f", "65001", "-i", str(script)],
                         capture_output=True, text=True, errors="replace", timeout=300)
    folder.cleanup()
    assert run.returncode == 0, run.stdout[-2000:]
    assert objects(cfg) == objects(deployed)
    assert deployment.deploy(cfg) == []          # the checksums recorded by the script match


# ------------------------------------------------------------------ schema against the documented design
def test_every_table_is_documented_and_has_a_primary_key(deployed):
    tables = {r[0] for r in rows(deployed, "SELECT CONCAT(SCHEMA_NAME(schema_id), '.', name) FROM sys.tables")}
    assert tables == set(TABLES)
    assert rows(deployed, "SELECT name FROM sys.tables t WHERE OBJECTPROPERTY(t.object_id, 'TableHasPrimaryKey') = 0") == []
    assert sum(1 for t in TABLES.values() if t[0] == BUSINESS) >= 6


def test_documented_candidate_keys_are_enforced_by_unique_indexes(deployed):
    unique: dict[str, set[frozenset]] = {}
    for table, index, column in rows(deployed,
            "SELECT CONCAT(SCHEMA_NAME(t.schema_id), '.', t.name), i.name, c.name FROM sys.tables t "
            "JOIN sys.indexes i ON i.object_id = t.object_id AND i.is_unique = 1 "
            "JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.is_included_column = 0 "
            "JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id"):
        unique.setdefault(f"{table}|{index}", set()).add(column)
    have = {(key.split("|")[0], frozenset(cols)) for key, cols in unique.items()}
    for table, (_, keys, _, _) in TABLES.items():
        for key in keys:
            columns = frozenset(c.strip() for c in re.sub(r"\(nếu có\)", "", key).strip(" ()").split(","))
            assert (table, columns) in have, f"{table}: candidate key {key} has no unique index"


def test_constraints_are_named_and_trusted(deployed):
    system_named = rows(deployed, "SELECT name FROM sys.objects WHERE type IN ('PK','UQ','F','C','D') "
                                  "AND (name LIKE 'PK[_][_]%' OR name LIKE 'UQ[_][_]%' OR name LIKE 'FK[_][_]%' "
                                  "OR name LIKE 'CK[_][_]%' OR name LIKE 'DF[_][_]%')")
    assert system_named == []
    assert rows(deployed, "SELECT name FROM sys.foreign_keys WHERE is_not_trusted = 1 OR is_disabled = 1 "
                          "UNION ALL SELECT name FROM sys.check_constraints WHERE is_not_trusted = 1 OR is_disabled = 1") == []


def test_required_object_counts(deployed):
    count = lambda sql: scalar(deployed, sql)
    assert count("SELECT COUNT(*) FROM sys.views WHERE schema_id = SCHEMA_ID('dbo')") >= 3
    assert count("SELECT COUNT(*) FROM sys.procedures") >= 3
    assert count("SELECT COUNT(*) FROM sys.objects WHERE type IN ('FN','IF','TF')") >= 2
    assert count("SELECT COUNT(*) FROM app.QueryCatalog") >= 10


def test_query_library_covers_the_required_sql_constructs(deployed):
    text = " ".join(r[0] for r in rows(deployed, "SELECT SqlText FROM app.QueryCatalog")).upper()
    for construct in ["SELECT", "INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL OUTER JOIN", "GROUP BY", "HAVING",
                      "UNION", "INTERSECT", "EXCEPT", " LIKE ", " BETWEEN ", "TOP (", "PERCENT"]:
        assert construct in text, construct
    assert re.search(r"(?:=|>|<)\s*\(SELECT", text), "scalar subquery"
    assert re.search(r"FROM \(\s*SELECT", text), "table subquery"


# ------------------------------------------------------------------ constraints (each attempt must fail)
KEY = "(SELECT MIN(InstrumentId) FROM dbo.DailyPrice)"
EXISTING = f"FROM dbo.DailyPrice WHERE InstrumentId = {KEY} AND TradeDate = '{SESSIONS[0]}'"
VIOLATIONS = {
    "primary key": f"INSERT dbo.DailyPrice SELECT * {EXISTING}",
    "foreign key": "UPDATE dbo.Instrument SET IndustryId = -1",
    "composite foreign key": f"UPDATE dbo.DailyPrice SET DatasetId = 2 WHERE InstrumentId = {KEY}",
    "unique": "INSERT dbo.Instrument(ExchangeId, Ticker, CompanyNameVi) SELECT TOP 1 ExchangeId, Ticker, N'x' FROM dbo.Instrument",
    "not null": "UPDATE dbo.Instrument SET CompanyNameVi = NULL",
    "check: high below low": f"UPDATE dbo.DailyPrice SET HighPrice = LowPrice - 1 WHERE InstrumentId = {KEY}",
    "check: zero price": f"UPDATE dbo.DailyPrice SET LowPrice = 0 WHERE InstrumentId = {KEY}",
    "check: negative volume": f"UPDATE dbo.DailyPrice SET Volume = -1 WHERE InstrumentId = {KEY}",
    "check: ticker format": "UPDATE TOP (1) dbo.Instrument SET Ticker = 'a-b'",
    "check: weekend session": "INSERT dbo.TradingSession VALUES (1, '2026-01-10', 1)",
    "check: sync interval": "UPDATE ops.SyncSchedule SET IntervalMinutes = 1",
    "check: batch counts reconcile": "UPDATE ops.ImportBatch SET RowsAccepted = RowsAccepted + 1",
    "trigger: not a trading session": f"INSERT dbo.DailyPrice SELECT DatasetId, InstrumentId, '2025-06-02', OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, BatchId {EXISTING}",
    "filtered unique: two running jobs": "INSERT ops.SyncJob(DatasetId, Mode, RequestedFrom, RequestedTo) VALUES (1,'MANUAL','2026-01-01','2026-01-02'), (1,'MANUAL','2026-01-01','2026-01-02')",
}


@pytest.mark.parametrize("statement", VIOLATIONS.values(), ids=VIOLATIONS.keys())
def test_constraint_violations_are_blocked(seeded, statement):
    conn = admin(seeded)
    try:
        with pytest.raises(pyodbc.Error):
            conn.execute("SET XACT_ABORT ON; BEGIN TRANSACTION; " + statement + "; ROLLBACK;").nextset()
    finally:
        conn.close()


def test_default_values_are_applied(deployed):
    conn = admin(deployed)
    try:
        conn.execute("BEGIN TRANSACTION")
        row = conn.execute("SET NOCOUNT ON; INSERT dbo.Exchange(ExchangeCode, ExchangeName, DailyPriceLimitPct) VALUES ('TEST', N't', 5); "
                           "SELECT CurrencyCode FROM dbo.Exchange WHERE ExchangeCode = 'TEST'").fetchval()
        conn.execute("ROLLBACK")
        assert row == "VND"
    finally:
        conn.close()


# ------------------------------------------------------------------ least privilege
@pytest.mark.parametrize("role", ["reader", "operator"])
def test_application_roles_are_not_administrators(deployed, role):
    with Db(deployed).session(role) as conn:
        assert conn.execute("SELECT IS_SRVROLEMEMBER('sysadmin')").fetchval() == 0
        assert conn.execute("SELECT IS_ROLEMEMBER('db_owner')").fetchval() == 0


@pytest.mark.parametrize("role,statement", [
    ("reader", "INSERT app.TransactionDemo(Note) VALUES (N'x')"),
    ("reader", "UPDATE dbo.Instrument SET IsTracked = 0"),
    ("reader", "DELETE FROM dbo.DailyPrice"),
    ("reader", "EXEC app.usp_RunTransactionDemo 'COMMIT'"),
    ("operator", "DELETE FROM dbo.DailyPrice"),
    ("operator", "UPDATE dbo.Instrument SET IsTracked = 0"),
    ("operator", "DROP TABLE app.TransactionDemo"),
    ("operator", "CREATE TABLE dbo.Intruder(id int)"),
])
def test_application_roles_cannot_exceed_their_grants(deployed, role, statement):
    with pytest.raises(ApiError) as caught:
        Db(deployed).sets(role, statement)
    assert caught.value.status in (403, 500)
    assert scalar(deployed, "SELECT COUNT(*) FROM sys.tables WHERE name IN ('TransactionDemo','DailyPrice')") == 2
    assert scalar(deployed, "SELECT COUNT(*) FROM sys.tables WHERE name = 'Intruder'") == 0


# ------------------------------------------------------------------ views and functions
def test_views_agree_with_the_base_tables(seeded):
    total = scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice")
    assert total == 4 * len(SESSIONS)
    assert scalar(seeded, "SELECT SUM(Observations) FROM dbo.vw_InstrumentCoverage") == total
    assert scalar(seeded, "SELECT SUM(Observations) FROM dbo.vw_DatasetSummary") == total
    assert scalar(seeded, "SELECT COUNT(*) FROM dbo.vw_LatestPrice WHERE TradeDate = ?", FINAL_DATE) == 4
    assert scalar(seeded, "SELECT SUM(MissingSessions) FROM dbo.vw_InstrumentCoverage") == 0
    assert scalar(seeded, "SELECT SUM(RowsAccepted) FROM dbo.vw_ImportLedger") == total


def test_price_history_function_matches_a_manual_calculation(seeded):
    data = Db(seeded).query("reader", "SELECT h.* FROM dbo.Instrument i CROSS APPLY dbo.fn_PriceHistory(1, i.InstrumentId, NULL, NULL) h "
                                      "WHERE i.Ticker = 'ZZA' ORDER BY h.TradeDate")
    closes = [r["ClosePrice"] for r in data]
    assert data[0]["PreviousClose"] is None and data[0]["ReturnPct"] is None and data[18]["MovingAverage20"] is None
    assert data[19]["MovingAverage20"] == pytest.approx(sum(closes[:20]) / 20, abs=1e-4)
    assert data[5]["ReturnPct"] == pytest.approx((closes[5] / closes[4] - 1) * 100, abs=1e-4)


def test_period_statistics_and_scalar_function(seeded):
    one = Db(seeded).query("reader", "SELECT s.* FROM dbo.fn_PeriodStatistics(1, NULL, NULL, NULL) s JOIN dbo.Instrument i "
                                     "ON i.InstrumentId = s.InstrumentId WHERE i.Ticker = 'ZZB'")[0]
    assert one["Sessions"] == len(SESSIONS)
    assert one["PeriodReturnPct"] == pytest.approx((one["LastClose"] / one["FirstClose"] - 1) * 100, abs=1e-4)
    assert Db(seeded).query("reader", "SELECT dbo.fn_ReturnPct(0, 5) AS a, dbo.fn_ReturnPct(NULL, 5) AS b")[0] == {"a": None, "b": None}


def test_index_members_follow_the_snapshot_date(seeded):
    members = lambda day: [r["Ticker"] for r in Db(seeded).query("reader", "SELECT Ticker FROM dbo.fn_IndexMembers('VN30', ?) ORDER BY Ticker", (day,))]
    assert members(dt.date(2026, 1, 9)) == []
    assert members(dt.date(2026, 2, 1)) == ["ZZA", "ZZB"]
    assert members(dt.date(2026, 12, 31)) == ["ZZA", "ZZC"]


# ------------------------------------------------------------------ query library
def test_every_library_query_runs_with_its_defaults(seeded):
    db = Db(seeded)
    catalogue = lab.queries(db)
    assert len(catalogue) == 16
    for query in catalogue:
        result = lab.run_query(db, query["QueryId"], {})
        assert result["result_sets"], query["QueryId"]


def test_query_results_match_the_arranged_data(seeded):
    db = Db(seeded)
    run = lambda qid, **p: lab.run_query(db, qid, p)["result_sets"][0]["rows"]
    changes = {r["Ticker"]: r["Change"] for r in run("W04")}
    assert changes == {"ZZA": "Giữ nguyên", "ZZB": "Bị loại", "ZZC": "Mới vào"}
    assert [r["Ticker"] for r in run("W09")] == ["ZZA"]
    assert [r["Ticker"] for r in run("W10")] == ["ZZB"]
    assert [r["ResultRows"] for r in run("W11")] == [3, 4]
    assert run("W06") == []                                        # no missing session
    assert [r["Ticker"] for r in run("W01", Pattern="ZZ_")] == ["ZZH", "ZZA", "ZZB", "ZZC"]
    assert len(run("W07", TopN="3")) == 3
    assert len(run("W02")) == 4


def test_parameters_cannot_inject_sql(seeded):
    result = lab.run_query(Db(seeded), "W01", {"Pattern": "'; DROP TABLE dbo.DailyPrice; --"})
    assert result["result_sets"][0]["rows"] == []
    assert scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice") == 4 * len(SESSIONS)


# ------------------------------------------------------------------ procedures and transaction demonstrations
def test_summary_and_comparison_procedures(seeded):
    db = Db(seeded)
    profile, periods, memberships = db.sets("reader", "EXEC dbo.usp_GetInstrumentSummary 1, 'ZZA'")
    assert profile[0]["Ticker"] == "ZZA" and [p["PeriodName"] for p in periods] == ["1 tháng", "3 tháng", "1 năm", "Toàn bộ"]
    assert {m["SourceCode"] for m in memberships} == {"HOSE_DISCLOSURE", "VNDIRECT"}
    summary, series = db.sets("reader", "EXEC dbo.usp_CompareInstruments 1, 'ZZA,ZZB'")
    assert [s["Ticker"] for s in summary] == ["ZZA", "ZZB"] and series[0]["IndexedTo100"] == 100.0
    for sql, code in [("EXEC dbo.usp_CompareInstruments 1, 'ZZA'", "SQL_51013"), ("EXEC dbo.usp_CompareInstruments 1, 'ZZA,NOPE'", "SQL_51010"),
                      ("EXEC dbo.usp_CompareInstruments 1, 'ZZA,ZZB', '2026-03-01', '2026-02-01'", "SQL_51012"),
                      ("EXEC dbo.usp_GetInstrumentSummary 1, 'NOPE'", "SQL_51010")]:
        with pytest.raises(ApiError) as caught:
            db.sets("reader", sql)
        assert caught.value.code == code


@pytest.mark.parametrize("scenario,added", [("COMMIT", 2), ("ROLLBACK", 0), ("ERROR", 0)])
def test_transaction_demonstration(deployed, scenario, added):
    before = scalar(deployed, "SELECT COUNT(*) FROM app.TransactionDemo")
    result = Db(deployed).query("operator", "EXEC app.usp_RunTransactionDemo @Scenario = ?", (scenario,))[0]
    assert result["RowsAfter"] - result["RowsBefore"] == added
    assert scalar(deployed, "SELECT COUNT(*) FROM app.TransactionDemo") - before == added


@pytest.mark.parametrize("case", ["PK", "FK", "UNIQUE", "NOTNULL", "CHECK", "DEFAULT", "TRIGGER"])
def test_integrity_demonstration_changes_nothing(seeded, case):
    state = ("SELECT CONCAT((SELECT COUNT(*) FROM dbo.DailyPrice), '/', (SELECT CHECKSUM_AGG(CHECKSUM(*)) FROM dbo.DailyPrice), '/', "
             "(SELECT CHECKSUM_AGG(CHECKSUM(*)) FROM dbo.Instrument), '/', (SELECT COUNT(*) FROM app.TransactionDemo))")
    before = scalar(seeded, state)
    result = Db(seeded).query("operator", "EXEC app.usp_IntegrityDemo @Case = ?", (case,))[0]
    assert result["Outcome"] == ("DEFAULT_APPLIED" if case == "DEFAULT" else "BLOCKED"), result
    assert scalar(seeded, state) == before


def test_performance_cases_return_identical_results_with_less_reading(seeded):
    for case in ("cross_section", "history"):
        out = lab.measure(Db(seeded), case, runs=2)
        first, second = out["variants"]
        assert out["same_result"] and second["rows_read"] < first["rows_read"], out
