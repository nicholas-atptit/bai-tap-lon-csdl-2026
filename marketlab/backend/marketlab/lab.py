"""SQL Lab: library queries, views, procedures, functions, transaction demonstrations and index measurements.

The browser only ever sends identifiers (from fixed lists or the catalogue) and parameter values. It can
never send SQL text.
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import re
import statistics
import time
import xml.etree.ElementTree as ET

from .db import Db, result_sets, rows_of
from .errors import ApiError

SQL_TYPES = {"text": "nvarchar(100)", "ticker": "varchar(10)", "index": "varchar(10)", "date": "date",
             "int": "int", "decimal": "decimal(18,4)", "dataset": "int"}
MAX_RESULT_ROWS = 5000

VIEWS = ["vw_LatestPrice", "vw_InstrumentProfile", "vw_InstrumentCoverage", "vw_IndexConstituents",
         "vw_IndustryPerformance", "vw_DataQuality", "vw_DatasetSummary", "vw_ImportLedger", "vw_SyncJobSummary"]

# name -> (role, parameters). usp_ImportDailyPrices is exercised from Data Management with a real file.
PROCEDURES: dict[str, tuple[str, list[dict]]] = {
    "dbo.usp_GetInstrumentSummary": ("reader", [
        {"name": "DatasetId", "label": "Tập dữ liệu", "type": "dataset", "default": "1"},
        {"name": "Ticker", "label": "Mã", "type": "ticker", "default": "FPT"}]),
    "dbo.usp_CompareInstruments": ("reader", [
        {"name": "DatasetId", "label": "Tập dữ liệu", "type": "dataset", "default": "1"},
        {"name": "Tickers", "label": "Các mã (phân tách bằng dấu phẩy)", "type": "text", "default": "FPT,VCB,HPG"},
        {"name": "FromDate", "label": "Từ ngày", "type": "date", "default": "2026-01-01"},
        {"name": "ToDate", "label": "Đến ngày", "type": "date", "default": "2026-12-31"}]),
    "app.usp_RunTransactionDemo": ("operator", [
        {"name": "Scenario", "label": "Kịch bản", "type": "choice", "choices": ["COMMIT", "ROLLBACK", "ERROR"], "default": "ROLLBACK"}]),
    "app.usp_IntegrityDemo": ("operator", [
        {"name": "Case", "label": "Ràng buộc", "type": "choice",
         "choices": ["PK", "FK", "UNIQUE", "NOTNULL", "CHECK", "DEFAULT", "TRIGGER"], "default": "CHECK"}]),
    "dbo.usp_ImportDailyPrices": ("none", []),
    "ops.usp_StartSyncJob": ("none", []),
    "ops.usp_FinishSyncJob": ("none", []),
    "ops.usp_ResolvePriceRevision": ("none", []),
    "ops.usp_LoadReferenceData": ("none", []),
    "ops.usp_LoadMarketSeries": ("none", []),
    "ops.usp_SetInstrumentTracking": ("none", []),
}

FUNCTIONS: dict[str, dict] = {
    "dbo.fn_ReturnPct": {"select": "SELECT dbo.fn_ReturnPct(?, ?) AS ReturnPct", "params": [
        {"name": "StartPrice", "label": "Giá đầu", "type": "decimal", "default": "100"},
        {"name": "EndPrice", "label": "Giá cuối", "type": "decimal", "default": "112.5"}]},
    "dbo.fn_PriceHistory": {"select": "SELECT TOP (500) h.* FROM dbo.Instrument i CROSS APPLY dbo.fn_PriceHistory(?, i.InstrumentId, ?, ?) h "
                                      "WHERE i.Ticker = ? ORDER BY h.TradeDate DESC",
        "order": ["DatasetId", "FromDate", "ToDate", "Ticker"], "params": [
        {"name": "DatasetId", "label": "Tập dữ liệu", "type": "dataset", "default": "1"},
        {"name": "Ticker", "label": "Mã", "type": "ticker", "default": "FPT"},
        {"name": "FromDate", "label": "Từ ngày", "type": "date", "default": "2026-10-01"},
        {"name": "ToDate", "label": "Đến ngày", "type": "date", "default": "2026-12-31"}]},
    "dbo.fn_PeriodStatistics": {"select": "SELECT i.Ticker, s.* FROM dbo.fn_PeriodStatistics(?, ?, ?, NULL) s "
                                          "JOIN dbo.Instrument i ON i.InstrumentId = s.InstrumentId ORDER BY s.PeriodReturnPct DESC", "params": [
        {"name": "DatasetId", "label": "Tập dữ liệu", "type": "dataset", "default": "1"},
        {"name": "FromDate", "label": "Từ ngày", "type": "date", "default": "2026-01-01"},
        {"name": "ToDate", "label": "Đến ngày", "type": "date", "default": "2026-12-31"}]},
    "dbo.fn_IndexMembers": {"select": "SELECT * FROM dbo.fn_IndexMembers(?, ?) ORDER BY Ticker", "params": [
        {"name": "IndexCode", "label": "Chỉ số", "type": "index", "default": "VN30"},
        {"name": "AsOfDate", "label": "Tính đến ngày", "type": "date", "default": "2026-12-31"}]},
    "dbo.fn_ClassifyImport": {"select": None, "params": []},
}


def convert(spec: dict, raw: object):
    """Turn a request value into the Python type of the parameter, or raise a readable error."""
    text = str(raw if raw is not None else "").strip()
    label = spec.get("label", spec["name"])
    if not text:
        raise ApiError(422, "VALIDATION_ERROR", f"Thiếu giá trị bắt buộc: {label}.")
    try:
        kind = spec["type"]
        if kind in ("int", "dataset"):
            value = int(text)
            if not 0 <= value <= 2_000_000_000:
                raise ValueError
            return value
        if kind == "decimal":
            value = decimal.Decimal(text)
            if not value.is_finite() or abs(value) >= decimal.Decimal("1e12"):
                raise ValueError
            return value
        if kind == "date":
            return dt.date.fromisoformat(text)
        if kind == "choice":
            if text.upper() not in spec["choices"]:
                raise ValueError
            return text.upper()
        if len(text) > 100:
            raise ValueError
        return text
    except (ValueError, ArithmeticError) as exc:
        raise ApiError(422, "VALIDATION_ERROR", f"{label}: '{text[:40]}' không phải giá trị hợp lệ.") from exc


def bind(specs: list[dict], values: dict) -> list:
    unknown = set(values) - {s["name"] for s in specs}
    if unknown:
        raise ApiError(422, "VALIDATION_ERROR", "Tham số không xác định: " + ", ".join(sorted(unknown)))
    return [convert(s, values.get(s["name"], s.get("default"))) for s in specs]


def _timed(db: Db, role: str, sql: str, params: list, limit: int = MAX_RESULT_ROWS) -> dict:
    """Run one statement or procedure; report every result set with its row count and the elapsed time."""
    with db.session(role) as conn:
        cur = conn.cursor()
        started = time.perf_counter()
        cur.execute(sql, *params)
        sets = []
        while True:
            if cur.description is not None:
                columns = [c[0] for c in cur.description]
                rows = rows_of(cur)
                sets.append({"columns": columns, "rows": rows[:limit], "row_count": len(rows), "truncated": len(rows) > limit})
            if not cur.nextset():
                break
        elapsed = (time.perf_counter() - started) * 1000
    return {"result_sets": sets, "elapsed_ms": round(elapsed, 1)}


def queries(db: Db) -> list[dict]:
    rows = db.query("reader", "SELECT QueryId, Title, Objective, Concepts, SqlText, ParamsJson FROM app.QueryCatalog ORDER BY QueryId")
    for row in rows:
        row["Params"] = json.loads(row.pop("ParamsJson"))
    return rows


def run_query(db: Db, query_id: str, values: dict, limit: int = MAX_RESULT_ROWS) -> dict:
    query = next((q for q in queries(db) if q["QueryId"] == query_id.upper()), None)
    if query is None:
        raise ApiError(404, "QUERY_NOT_FOUND", "Không tìm thấy truy vấn.")
    specs = query["Params"]
    bound = bind(specs, values)
    declaration = ", ".join(f"@{s['name']} {SQL_TYPES[s['type']]}" for s in specs)
    call = "EXEC sys.sp_executesql ?, ?" + "".join(f", @{s['name']} = ?" for s in specs)
    out = _timed(db, "reader", "SET NOCOUNT ON; " + call, [query["SqlText"], declaration, *bound], limit)
    out["query_id"] = query["QueryId"]
    return out


def views(db: Db) -> list[dict]:
    rows = db.query("reader",
        "SELECT v.name AS ViewName, CONVERT(nvarchar(600), e.value) AS Purpose, m.definition AS Definition FROM sys.views v "
        "JOIN sys.sql_modules m ON m.object_id = v.object_id "
        "LEFT JOIN sys.extended_properties e ON e.class = 1 AND e.major_id = v.object_id AND e.minor_id = 0 AND e.name = 'MS_Description' "
        "WHERE v.schema_id = SCHEMA_ID('dbo') ORDER BY v.name")
    return [r for r in rows if r["ViewName"] in VIEWS]


def view_rows(db: Db, name: str, column: str | None, value: str | None, sort: str | None, desc: bool,
              page: int, page_size: int) -> dict:
    view = next((v for v in VIEWS if v.lower() == name.lower()), None)
    if view is None:
        raise ApiError(404, "VIEW_NOT_FOUND", "Không tìm thấy view.")
    names = {r["name"].lower(): r["name"] for r in db.query("reader",
             "SELECT name FROM sys.columns WHERE object_id = OBJECT_ID(?) ORDER BY column_id", (f"dbo.{view}",))}

    def quoted(requested: str) -> str:
        if requested.lower() not in names:
            raise ApiError(422, "UNKNOWN_COLUMN", "Cột không tồn tại.")
        return "[" + names[requested.lower()] + "]"

    where, params = "", []
    if value:
        if not column:
            raise ApiError(422, "VALIDATION_ERROR", "Hãy chọn cột để lọc.")
        pattern = "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("[", "\\[") + "%"
        where, params = f" WHERE CONVERT(nvarchar(4000), {quoted(column)}, 126) LIKE ? ESCAPE '\\'", [pattern]
    order = f"{quoted(sort)} {'DESC' if desc else 'ASC'}" if sort else "1, 2"
    total = db.query("reader", f"SELECT COUNT_BIG(*) AS n FROM dbo.[{view}]{where}", params)[0]["n"]
    rows = db.query("reader", f"SELECT * FROM dbo.[{view}]{where} ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                    [*params, (page - 1) * page_size, page_size])
    return {"view": view, "columns": list(names.values()), "rows": rows, "total": total, "page": page, "page_size": page_size}


def _modules(db: Db, types: tuple[str, ...]) -> dict[str, dict]:
    marks = ",".join("?" * len(types))
    rows = db.query("reader",
        "SELECT CONCAT(SCHEMA_NAME(o.schema_id), '.', o.name) AS Name, o.type AS ObjectType, m.definition AS Definition, "
        "CONVERT(nvarchar(600), e.value) AS Purpose, "
        "(SELECT STRING_AGG(CONCAT(p.name, ' ', TYPE_NAME(p.user_type_id)), ', ') WITHIN GROUP (ORDER BY p.parameter_id) "
        " FROM sys.parameters p WHERE p.object_id = o.object_id AND p.parameter_id > 0) AS Signature "
        "FROM sys.objects o JOIN sys.sql_modules m ON m.object_id = o.object_id "
        "LEFT JOIN sys.extended_properties e ON e.class = 1 AND e.major_id = o.object_id AND e.minor_id = 0 AND e.name = 'MS_Description' "
        f"WHERE o.type IN ({marks})", types)
    return {r["Name"]: r for r in rows}


def procedures(db: Db) -> list[dict]:
    catalogue = _modules(db, ("P",))
    return [{**catalogue[name], "Runnable": role != "none", "Params": params}
            for name, (role, params) in PROCEDURES.items() if name in catalogue]


def run_procedure(db: Db, name: str, values: dict) -> dict:
    role, specs = PROCEDURES.get(name, ("none", []))
    if role == "none":
        raise ApiError(404, "PROCEDURE_NOT_RUNNABLE", "Thủ tục này không chạy từ Thực hành SQL.")
    bound = bind(specs, values)
    args = ", ".join(f"@{s['name']} = ?" for s in specs)
    return _timed(db, role, f"EXEC {name} {args}", bound)


def functions(db: Db) -> list[dict]:
    catalogue = _modules(db, ("FN", "IF", "TF"))
    return [{**catalogue[name], "Runnable": spec["select"] is not None, "Params": spec["params"]}
            for name, spec in FUNCTIONS.items() if name in catalogue]


def run_function(db: Db, name: str, values: dict) -> dict:
    spec = FUNCTIONS.get(name)
    if spec is None or spec["select"] is None:
        raise ApiError(404, "FUNCTION_NOT_RUNNABLE", "Hàm này không chạy từ Thực hành SQL.")
    bound = dict(zip([p["name"] for p in spec["params"]], bind(spec["params"], values)))
    order = spec.get("order") or [p["name"] for p in spec["params"]]
    out = _timed(db, "reader", spec["select"], [bound[n] for n in order])
    out["statement"] = spec["select"]
    return out


# ------------------------------------------------------------------ index measurements
PERFORMANCE = {
    "cross_section": {
        "title": "Toàn bộ mã trong một phiên",
        "explanation": "Khóa chính bắt đầu bằng DatasetId rồi InstrumentId nên không thể tìm theo riêng ngày. "
                       "IX_DailyPrice_Date bắt đầu bằng (DatasetId, TradeDate).",
        "sql": "SELECT COUNT(*) AS InstrumentCount, SUM(Volume) AS TotalVolume FROM dbo.DailyPrice WITH ({hint}) "
               "WHERE DatasetId = 1 AND TradeDate = (SELECT MAX(TradeDate) FROM dbo.TradingSession)",
        "variants": [("Chỉ khóa chính", "INDEX(PK_DailyPrice)"), ("Dùng IX_DailyPrice_Date", "INDEX(IX_DailyPrice_Date)")]},
    "history": {
        "title": "Giá đóng cửa của một mã",
        "explanation": "Quét toàn bảng đọc mọi dòng giá. IX_DailyPrice_Instrument tìm thẳng tới một mã và đã chứa "
                       "ClosePrice nên không cần tra thêm.",
        "sql": "SELECT COUNT(*) AS Sessions, AVG(ClosePrice) AS AverageClose FROM dbo.DailyPrice WITH ({hint}) "
               "WHERE InstrumentId = (SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT') AND DatasetId = 1",
        "variants": [("Quét chỉ mục clustered", "INDEX(0), FORCESCAN"), ("Tìm kiếm theo chỉ mục", "INDEX(IX_DailyPrice_Instrument)")]},
}
NS = "{http://schemas.microsoft.com/sqlserver/2004/07/showplan}"


def parse_plan(xml: str) -> dict:
    """Logical reads, rows read and operators of the access to dbo.DailyPrice in an actual execution plan."""
    reads = rows_read = 0
    operators = []
    for op in ET.fromstring(xml).iter(f"{NS}RelOp"):
        scan = op.find(f"{NS}IndexScan")
        if scan is None:
            continue
        target = scan.find(f"{NS}Object")
        if target is None or target.get("Table") != "[DailyPrice]":
            continue
        operators.append(f"{op.get('PhysicalOp')} on {target.get('Index', '').strip('[]')}")
        for counter in op.iter(f"{NS}RunTimeCountersPerThread"):
            reads += int(counter.get("ActualLogicalReads", 0))
            rows_read += int(counter.get("ActualRowsRead", counter.get("ActualRows", 0)))
    return {"logical_reads": reads, "rows_read": rows_read, "operators": operators}


def measure(db: Db, case: str, runs: int = 5) -> dict:
    spec = PERFORMANCE.get(case)
    if spec is None:
        raise ApiError(404, "CASE_NOT_FOUND", "Không tìm thấy ca đo hiệu năng.")
    out = []
    with db.session("reader") as conn:
        for label, hint in spec["variants"]:
            sql = spec["sql"].format(hint=hint)
            elapsed = []
            for _ in range(runs):
                started = time.perf_counter()
                cur = conn.execute(sql)
                result = rows_of(cur)[0]
                elapsed.append((time.perf_counter() - started) * 1000)
            conn.execute("SET STATISTICS XML ON")
            cur = conn.execute(sql)
            sets = result_sets(cur)
            conn.execute("SET STATISTICS XML OFF")
            plan = next((str(v) for s in sets for row in s for v in row.values()
                         if isinstance(v, str) and v.startswith("<ShowPlanXML")), None)
            out.append({"label": label, "statement": sql, "result": result, "median_ms": round(statistics.median(elapsed), 2),
                        "runs": runs, **(parse_plan(plan) if plan else {"logical_reads": None, "rows_read": None, "operators": []})})
    return {"case": case, "title": spec["title"], "explanation": spec["explanation"], "variants": out,
            "same_result": len({json.dumps(v["result"], sort_keys=True) for v in out}) == 1}


def performance_cases() -> list[dict]:
    return [{"id": key, "title": spec["title"], "explanation": spec["explanation"]} for key, spec in PERFORMANCE.items()]


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", text)
