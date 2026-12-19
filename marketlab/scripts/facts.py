"""One source of facts for the documents, the report and the slides: the operational database's catalogue, the
design description, the verification evidence and the requirement traceability list. Numbers are read, not typed."""
from __future__ import annotations

import json
import re
import sys
from functools import cached_property
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from marketlab.config import Settings  # noqa: E402
from marketlab.design import TABLES  # noqa: E402,F401

CONSTRUCTS = {
    "SELECT": r"\bSELECT\b", "INNER JOIN": r"\bINNER JOIN\b", "LEFT JOIN": r"\bLEFT JOIN\b", "RIGHT JOIN": r"\bRIGHT JOIN\b",
    "FULL OUTER JOIN": r"\bFULL OUTER JOIN\b", "GROUP BY": r"\bGROUP BY\b", "HAVING": r"\bHAVING\b",
    "Scalar subquery": r"(?:=|>|<)\s*\(\s*SELECT", "Table subquery": r"\bFROM\s*\(\s*SELECT", "UNION": r"\bUNION\b",
    "INTERSECT": r"\bINTERSECT\b", "EXCEPT": r"\bEXCEPT\b", "LIKE": r"\bLIKE\b", "BETWEEN": r"\bBETWEEN\b",
    "TOP": r"\bTOP\s*\(", "TOP PERCENT": r"\bPERCENT\b",
}


class Facts:
    def __init__(self):
        self.cfg = Settings.from_env()
        self.conn = pyodbc.connect(self.cfg.connection_string(), autocommit=True)
        self.live = json.loads((ROOT / "evidence" / "live_verification.json").read_text(encoding="utf-8"))

    def rows(self, sql: str, *params) -> list[dict]:
        cur = self.conn.execute(sql, *params)
        names = [c[0] for c in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def value(self, sql: str, *params):
        return self.conn.execute(sql, *params).fetchval()

    @cached_property
    def queries(self) -> list[dict]:
        return self.rows("SELECT QueryId, Title, Objective, Concepts, SqlText, ParamsJson FROM app.QueryCatalog ORDER BY QueryId")

    @cached_property
    def constructs(self) -> dict[str, list[str]]:
        return {name: [q["QueryId"] for q in self.queries if re.search(pattern, q["SqlText"], re.I)]
                for name, pattern in CONSTRUCTS.items()}

    def columns(self, table: str) -> list[dict]:
        return self.rows(
            "SELECT c.name, TYPE_NAME(c.user_type_id) AS type, c.max_length, c.precision, c.scale, c.is_nullable, "
            "dc.definition AS default_value, "
            "CASE WHEN EXISTS (SELECT 1 FROM sys.indexes i JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id "
            "  WHERE i.object_id = c.object_id AND i.is_primary_key = 1 AND ic.column_id = c.column_id) THEN 1 ELSE 0 END AS is_pk, "
            "(SELECT TOP (1) CONCAT(OBJECT_SCHEMA_NAME(f.referenced_object_id), '.', OBJECT_NAME(f.referenced_object_id)) FROM sys.foreign_key_columns f "
            "  WHERE f.parent_object_id = c.object_id AND f.parent_column_id = c.column_id ORDER BY f.constraint_column_id) AS references_table "
            "FROM sys.columns c LEFT JOIN sys.default_constraints dc ON dc.object_id = c.default_object_id "
            "WHERE c.object_id = OBJECT_ID(?) ORDER BY c.column_id", table)

    @staticmethod
    def type_name(column: dict) -> str:
        kind = column["type"]
        if kind in ("varchar", "char"):
            return f"{kind}({'max' if column['max_length'] < 0 else column['max_length']})"
        if kind in ("nvarchar", "nchar"):
            return f"{kind}({'max' if column['max_length'] < 0 else column['max_length'] // 2})"
        if kind == "decimal":
            return f"decimal({column['precision']},{column['scale']})"
        if kind == "datetime2":
            return f"datetime2({column['scale']})"
        return "nvarchar(128)" if kind == "sysname" else kind

    @cached_property
    def foreign_keys(self) -> list[dict]:
        return self.rows(
            "SELECT f.name, CONCAT(SCHEMA_NAME(p.schema_id), '.', p.name) AS child, CONCAT(SCHEMA_NAME(r.schema_id), '.', r.name) AS parent, "
            "STRING_AGG(cp.name, ', ') WITHIN GROUP (ORDER BY k.constraint_column_id) AS columns, "
            "MAX(CONVERT(int, cp.is_nullable)) AS optional "
            "FROM sys.foreign_keys f JOIN sys.tables p ON p.object_id = f.parent_object_id JOIN sys.tables r ON r.object_id = f.referenced_object_id "
            "JOIN sys.foreign_key_columns k ON k.constraint_object_id = f.object_id "
            "JOIN sys.columns cp ON cp.object_id = k.parent_object_id AND cp.column_id = k.parent_column_id "
            "GROUP BY f.name, p.schema_id, p.name, r.schema_id, r.name ORDER BY child, f.name")

    def definition(self, name: str) -> str:
        return self.value("SELECT definition FROM sys.sql_modules WHERE object_id = OBJECT_ID(?)", name).strip()

    @staticmethod
    def script(kind: str, file: str) -> str:
        return (ROOT / "database" / kind / file).read_text(encoding="utf-8-sig")

    @classmethod
    def block(cls, kind: str, file: str, start: str) -> str:
        """The batch (up to GO) of a repository script that begins with `start`."""
        text = cls.script(kind, file)
        begin = text.index(start)
        end = re.compile(r"(?m)^GO\s*$").search(text, begin)
        return text[begin:end.start() if end else len(text)].strip()


# requirement, how it is implemented, database objects, where in the interface, test, report section
TRACE = [
    ("At least six business tables in 3NF", "database/versioned/V001__tables.sql", "11 dbo business tables", "Khám phá cơ sở dữ liệu > Bảng dữ liệu",
     "test_database: every table documented, candidate keys enforced", "4.6"),
    ("PRIMARY KEY on every table", "V001__tables.sql", "PK_* constraints", "Khám phá cơ sở dữ liệu > bảng > Cột",
     "test_database: primary key on every table", "4.8"),
    ("FOREIGN KEY / referential integrity", "V001__tables.sql", "FK_* constraints", "Khám phá cơ sở dữ liệu > Sơ đồ và quan hệ",
     "test_database: constraint violations; live: DBCC CHECKCONSTRAINTS", "4.4"),
    ("UNIQUE constraints and candidate keys", "V001, V002", "UQ_* constraints, filtered unique indexes", "Khám phá cơ sở dữ liệu > Khóa và chuẩn hóa",
     "test_database: unique violation; candidate keys", "4.5"),
    ("NOT NULL", "V001__tables.sql", "column definitions", "Thực hành SQL > Giao dịch và toàn vẹn > NOT NULL", "test_database: not null violation", "4.8"),
    ("DEFAULT", "V001__tables.sql", "DF_* constraints", "Thực hành SQL > Giao dịch và toàn vẹn > DEFAULT", "test_database: default applied", "4.8"),
    ("CHECK", "V001__tables.sql", "CK_* constraints", "Thực hành SQL > Giao dịch và toàn vẹn > CHECK", "test_database: five CHECK violations", "4.8"),
    ("Populated tables for testing", "DNSE/VNDIRECT synchronization; 02_populate_genuine_data.sql", "dbo.DailyPrice and reference tables",
     "Tổng quan, Quản lý dữ liệu", "live: reconciliation with the provider", "5.2"),
    ("At least ten business queries", "database/repeatable/R06__query_catalog.sql", "app.QueryCatalog (W01-W16)", "Thực hành SQL > Truy vấn nghiệp vụ",
     "test_database: every query runs; results on arranged data", "5.3"),
    ("Joins: INNER, LEFT, RIGHT, FULL OUTER", "R06__query_catalog.sql", "see query mapping", "Thực hành SQL > Truy vấn nghiệp vụ",
     "test_database: construct coverage", "5.3"),
    ("GROUP BY, HAVING, scalar and table subqueries", "R06__query_catalog.sql", "see query mapping", "Thực hành SQL > Truy vấn nghiệp vụ",
     "test_database: construct coverage", "5.3"),
    ("UNION / INTERSECT / EXCEPT, LIKE, BETWEEN, TOP, TOP PERCENT", "R06__query_catalog.sql", "see query mapping", "Thực hành SQL > Truy vấn nghiệp vụ",
     "test_database: construct coverage, injection attempt", "5.3"),
    ("At least three views", "database/repeatable/R02__views.sql", "9 dbo.vw_* views", "Thực hành SQL > View", "test_database: views agree with base tables", "5.4"),
    ("At least three stored procedures", "database/repeatable/R03__procedures.sql", "11 procedures", "Thực hành SQL > Thủ tục lưu trữ",
     "test_database, test_ingestion", "5.5"),
    ("At least two user-defined functions", "database/repeatable/R01__functions.sql", "5 functions", "Thực hành SQL > Hàm",
     "test_database: function results match manual calculation", "5.6"),
    ("Transactions: COMMIT, ROLLBACK, error handling", "R03__procedures.sql", "app.usp_RunTransactionDemo, dbo.usp_ImportDailyPrices",
     "Thực hành SQL > Giao dịch và toàn vẹn", "test_database: transaction demonstration; test_api: abort loads nothing", "5.7"),
    ("Concurrency and duplicate prevention", "R03__procedures.sql, V002__indexes.sql", "sp_getapplock, UX_SyncJob_Running, PK_DailyPrice",
     "Quản lý dữ liệu", "test_ingestion: concurrent job starts and imports", "5.7"),
    ("Integrity trigger", "database/repeatable/R04__triggers.sql", "trg_DailyPrice_TradingSession", "Thực hành SQL > Giao dịch và toàn vẹn > Trigger",
     "test_database: trigger violation", "5.8"),
    ("Least privilege", "database/repeatable/R05__security.sql", "ml_reader, ml_operator", "áp dụng cho mọi yêu cầu",
     "test_database: roles cannot exceed grants", "5.9"),
    ("Indexing and query optimization", "database/versioned/V002__indexes.sql", "IX_DailyPrice_Date, IX_DailyPrice_Instrument",
     "Thực hành SQL > Hiệu năng", "test_database: identical results with fewer rows read", "5.10"),
    ("Reproducible SQL Server deployment", "database/ scripts, deliverables/sql/01-05", "ops.SchemaVersion", "Start-MarketLab.ps1",
     "test_database: clean, repeated and sqlcmd deployment", "9"),
    ("Instrument management (add, stop or resume tracking)", "reference.py, ops.usp_SetInstrumentTracking", "dbo.Instrument.IsTracked",
     "Dữ liệu thị trường > Danh mục chứng khoán / Chi tiết mã", "test_ingestion: instrument management", "7"),
    ("CSV/XLSX import with validation", "backend importing.py, dbo.usp_ImportDailyPrices", "stg.PriceImport, dbo.fn_ClassifyImport, ops.ImportReject",
     "Quản lý dữ liệu > Nhập tệp", "test_api, test_browser: import", "7"),
    ("Export (CSV, XLSX, JSON)", "backend exporting.py", "parameterized SELECT", "Nút Xuất trên các trang", "live: exports equal the table", "7"),
    ("Automatic and manual synchronization", "backend sync.py, worker.py", "ops.SyncSchedule, ops.SyncJob, ops.SyncJobItem",
     "Quản lý dữ liệu > Đồng bộ", "test_ingestion", "6"),
]


# slides that present each TRACE row, by deck key (numbers come from the built deck)
TRACE_SLIDES = [
    ("tables", "normal_forms"), ("create",), ("erd_market", "erd_reference"), ("create",), ("create",), ("create",), ("create", "txn"),
    ("data",), ("query_lib",), ("join",), ("having",), ("query_lib",), ("objects",), ("objects",), ("objects",), ("txn",), ("txn",),
    ("objects",), ("index_security",), ("index_security",), ("operation", "verification"), ("app_history",), ("app_import",),
    ("app_history", "app_sync"), ("app_sync",),
]


def trace_slides() -> list[str]:
    outline = json.loads((ROOT / "deliverables" / "presentation" / "deck_outline.json").read_text(encoding="utf-8"))
    number = {s["key"]: s["number"] for s in outline}
    assert len(TRACE_SLIDES) == len(TRACE)
    return [", ".join(str(number[k]) for k in keys) for keys in TRACE_SLIDES]
