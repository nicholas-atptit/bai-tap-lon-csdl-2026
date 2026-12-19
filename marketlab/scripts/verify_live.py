"""Verification of the running application and its operational database. Read only: SELECT statements, HTTP GET
requests (plus the POST that runs a library query) and the same public provider requests the application makes.

Usage (from marketlab/backend, with the application running):
    uv run python ../scripts/verify_live.py [--url http://127.0.0.1:8010] [--skip-provider]

Writes evidence/live_verification.json and .md. Every number is measured in this run."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pyodbc
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from marketlab import providers  # noqa: E402
from marketlab.config import Settings  # noqa: E402
from marketlab.lab import SQL_TYPES  # noqa: E402

results: list[dict] = []


def check(area: str, name: str, ok: bool | None, detail: str) -> None:
    status = "NOT RUN" if ok is None else "PASS" if ok else "FAIL"
    results.append({"area": area, "check": name, "status": status, "detail": detail})
    print(f"{status:7} {area}: {name} - {detail}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8010")
    parser.add_argument("--skip-provider", action="store_true")
    args = parser.parse_args()
    cfg = Settings.from_env()
    conn = pyodbc.connect(cfg.connection_string(), autocommit=True)

    def q(sql: str, *params) -> list:
        return conn.execute(sql, *params).fetchall()

    def one(sql: str, *params):
        return conn.execute(sql, *params).fetchval()

    http = httpx.Client(base_url=args.url, timeout=300)
    health = http.get("/api/health").json()
    check("environment", "application and database", health["database"] == cfg.database,
          f"{health['database']} on SQL Server {one('SELECT CONVERT(varchar(40), SERVERPROPERTY(?))', 'ProductVersion')}, app {health['version']}")

    # -------------------------------------------------------------- provenance: nothing synthetic
    total = one("SELECT COUNT_BIG(*) FROM dbo.DailyPrice")
    by_origin = {(r[0], r[1], r[2]): r[3] for r in q(
        "SELECT d.DatasetCode, s.SourceKind, b.Channel, COUNT_BIG(*) FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId = p.DatasetId "
        "JOIN dbo.DataSource s ON s.SourceId = d.SourceId JOIN ops.ImportBatch b ON b.BatchId = p.BatchId GROUP BY d.DatasetCode, s.SourceKind, b.Channel")}
    provider_rows = by_origin.get(("DNSE_EOD", "PROVIDER", "PROVIDER_SYNC"), 0)
    check("data provenance", "every stored price came from a provider synchronization", provider_rows == total,
          "; ".join(f"{a}/{b}/{c}: {n}" for (a, b, c), n in by_origin.items()))
    datasets = [r[0] for r in q("SELECT DatasetCode FROM dbo.Dataset ORDER BY DatasetId")]
    check("data provenance", "no synthetic or demonstration dataset exists", datasets == ["DNSE_EOD", "USER_UPLOADS"], ", ".join(datasets))
    uploads = one("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId <> 1")
    check("data provenance", "user-upload dataset holds no rows", uploads == 0, f"{uploads} rows")
    staged = one("SELECT COUNT(*) FROM stg.PriceImport")
    check("data provenance", "staging table is empty", staged == 0, f"{staged} rows")
    suspicious = one("SELECT COUNT(*) FROM dbo.Instrument WHERE Ticker LIKE 'ZZ%' OR Ticker LIKE 'SYN%' OR CompanyNameEn LIKE N'%test company%' "
                     "OR CompanyNameEn LIKE N'%synthetic%'")
    check("data provenance", "no test instrument", suspicious == 0, f"{suspicious} matches")

    # -------------------------------------------------------------- integrity
    untrusted = one("SELECT (SELECT COUNT(*) FROM sys.foreign_keys WHERE is_not_trusted = 1 OR is_disabled = 1) + "
                    "(SELECT COUNT(*) FROM sys.check_constraints WHERE is_not_trusted = 1 OR is_disabled = 1)")
    check("integrity", "all foreign keys and checks are enabled and trusted", untrusted == 0, f"{untrusted} exceptions")
    cur = conn.execute("DBCC CHECKCONSTRAINTS WITH ALL_CONSTRAINTS")
    dbcc = cur.fetchall() if cur.description else []     # DBCC returns a result set only for violations
    check("integrity", "DBCC CHECKCONSTRAINTS finds no violating row", len(dbcc) == 0, f"{len(dbcc)} violations")
    off_calendar = one("SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId WHERE NOT EXISTS "
                       "(SELECT 1 FROM dbo.TradingSession t WHERE t.ExchangeId = i.ExchangeId AND t.TradeDate = p.TradeDate)")
    check("integrity", "every price falls on a recorded trading session", off_calendar == 0, f"{off_calendar} rows off calendar")
    for user in ("ml_reader", "ml_operator"):
        sysadmin, owner = q(f"EXECUTE AS USER = '{user}'; SELECT IS_SRVROLEMEMBER('sysadmin'), IS_ROLEMEMBER('db_owner'); REVERT;")[0]
        check("security", f"{user} is neither sysadmin nor db_owner", sysadmin == 0 and owner == 0, f"sysadmin={sysadmin}, db_owner={owner}")

    # -------------------------------------------------------------- object inventory
    inventory = {
        "tables": one("SELECT COUNT(*) FROM sys.tables"),
        "business_views": one("SELECT COUNT(*) FROM sys.views"),
        "stored_procedures": one("SELECT COUNT(*) FROM sys.procedures"),
        "functions": one("SELECT COUNT(*) FROM sys.objects WHERE type IN ('FN','IF','TF')"),
        "triggers": one("SELECT COUNT(*) FROM sys.triggers WHERE parent_class = 1"),
        "foreign_keys": one("SELECT COUNT(*) FROM sys.foreign_keys"),
        "check_constraints": one("SELECT COUNT(*) FROM sys.check_constraints"),
        "unique_indexes_not_pk": one("SELECT COUNT(*) FROM sys.indexes i JOIN sys.tables t ON t.object_id = i.object_id WHERE i.is_unique = 1 AND i.is_primary_key = 0"),
        "default_constraints": one("SELECT COUNT(*) FROM sys.default_constraints"),
        "library_queries": one("SELECT COUNT(*) FROM app.QueryCatalog"),
    }
    check("coursework", "minimum object counts", inventory["tables"] >= 6 and inventory["business_views"] >= 3
          and inventory["stored_procedures"] >= 3 and inventory["functions"] >= 2 and inventory["library_queries"] >= 10,
          ", ".join(f"{k}={v}" for k, v in inventory.items()))

    # -------------------------------------------------------------- interface data against direct SQL
    overview = http.get("/api/overview").json()["counts"]
    direct = q("SELECT (SELECT COUNT(*) FROM dbo.Instrument), (SELECT COUNT_BIG(*) FROM dbo.DailyPrice), "
               "(SELECT COUNT(DISTINCT TradeDate) FROM dbo.TradingSession), (SELECT MAX(TradeDate) FROM dbo.DailyPrice)")[0]
    shown = (overview["Instruments"], overview["Observations"], overview["TradingDays"], overview["LastDate"])
    expected = (direct[0], direct[1], direct[2], direct[3].isoformat())
    check("UI vs SQL", "overview indicators", shown == expected, f"shown {shown}, SQL {expected}")

    latest = {r[0]: (r[1].isoformat(), float(r[2]), int(r[3])) for r in q(
        "SELECT i.Ticker, p.TradeDate, p.ClosePrice, p.Volume FROM dbo.Instrument i CROSS APPLY (SELECT TOP (1) * FROM dbo.DailyPrice d "
        "WHERE d.InstrumentId = i.InstrumentId AND d.DatasetId = 1 ORDER BY d.TradeDate DESC) p")}
    listed = http.get("/api/market/instruments?page_size=100").json()
    mismatched = [r["Ticker"] for r in listed["rows"] if (r["TradeDate"], float(r["ClosePrice"]), int(r["Volume"])) != latest.get(r["Ticker"])]
    check("UI vs SQL", "latest close and volume of every catalogue row", not mismatched and len(listed["rows"]) == len(latest),
          f"{len(listed['rows'])} rows compared, {len(mismatched)} differ")

    stored: dict[tuple, tuple] = {}
    for r in q("SELECT i.Ticker, p.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume FROM dbo.DailyPrice p "
               "JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId WHERE p.DatasetId = 1"):
        stored[(r[0], r[1].isoformat())] = (float(r[2]), float(r[3]), float(r[4]), float(r[5]), int(r[6]))

    def as_key(row: dict) -> tuple:
        return ((row["Ticker"], str(row["TradeDate"])[:10]),
                (float(row["OpenPrice"]), float(row["HighPrice"]), float(row["LowPrice"]), float(row["ClosePrice"]), int(row["Volume"])))

    def compare(rows: list[dict]) -> tuple[bool, str]:
        exported = dict(map(as_key, rows))
        differ = sum(1 for k, v in exported.items() if stored.get(k) != v)
        return exported == stored and len(rows) == len(stored), f"{len(rows)} rows exported, {len(stored)} in SQL, {differ} differ"

    response = http.get("/api/data/export?dataset_id=1&format=csv")
    check("export", "complete CSV export equals the table", *compare(list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))))
    check("export", "complete JSON export equals the table", *compare(http.get("/api/data/export?dataset_id=1&format=json").json()["rows"]))
    sheet = load_workbook(io.BytesIO(http.get("/api/data/export?dataset_id=1&format=xlsx").content), read_only=True).active
    iterator = sheet.iter_rows(values_only=True)
    header = list(next(iterator))
    check("export", "complete XLSX export equals the table", *compare([dict(zip(header, r)) for r in iterator]))

    tables = http.get("/api/db/tables").json()["tables"]
    wrong = []
    for table in tables:
        name = table["TableName"]
        schema, short = name.split(".")
        count = one(f"SELECT COUNT_BIG(*) FROM [{schema}].[{short}]")
        shown_count = http.get(f"/api/db/tables/{name}/rows?page_size=10").json()["total"]
        if shown_count != count and not name.startswith("ops.Worker"):
            wrong.append(f"{name} {shown_count}!={count}")
    check("UI vs SQL", "row count of every table in Database Explorer", not wrong, f"{len(tables)} tables" + (f"; {wrong}" if wrong else ""))

    wrong_views = []
    views = http.get("/api/lab/views").json()["views"]
    for view in views:
        name = view["ViewName"]
        count = one(f"SELECT COUNT_BIG(*) FROM dbo.[{name}]")
        body = http.get(f"/api/lab/views/{name}").json()
        if body.get("total") != count:
            wrong_views.append(f"{name} {body.get('total')}!={count}")
    check("UI vs SQL", "row count of every view in SQL Lab", not wrong_views, f"{len(views)} views" + (f"; {wrong_views}" if wrong_views else ""))

    wrong_queries, sizes = [], []
    for query in http.get("/api/lab/queries").json()["queries"]:
        qid, specs = query["QueryId"], query["Params"]
        declare = "".join(f"DECLARE @{s['name']} {SQL_TYPES[s['type']]} = ?;\n" for s in specs)
        cur = conn.execute("SET NOCOUNT ON;\n" + declare + query["SqlText"], *[s["default"] for s in specs])
        while cur.description is None:
            cur.nextset()
        direct_count = len(cur.fetchall())
        while cur.nextset():
            pass
        body = http.post(f"/api/lab/queries/{qid}/run", json={"params": {}}).json()
        app_count = body["result_sets"][0]["row_count"]
        sizes.append(f"{qid}={app_count}")
        if app_count != direct_count:
            wrong_queries.append(f"{qid} {app_count}!={direct_count}")
    check("UI vs SQL", "row count of every business query", not wrong_queries and len(sizes) == 16, " ".join(sizes) + (f"; {wrong_queries}" if wrong_queries else ""))

    # -------------------------------------------------------------- synthetic exposure on every read endpoint
    paths = ["/api/health", "/api/overview", "/api/reference", "/api/market/instruments?page_size=100", "/api/market/statistics",
             "/api/market/instrument/FPT", "/api/market/history?ticker=FPT", "/api/market/compare?tickers=FPT,VNM",
             "/api/market/calendar?year=2026&month=12&exchange=HOSE", "/api/market/index-history?code=VNINDEX", "/api/data/imports",
             "/api/data/quality", "/api/sync", "/api/db/tables", "/api/lab/queries", "/api/lab/views", "/api/lab/procedures",
             "/api/lab/functions", "/api/lab/performance"]
    paths += [f"/api/db/tables/{t['TableName']}/rows?page_size=200" for t in tables]
    paths += [f"/api/lab/views/{v['ViewName']}" for v in views]
    paths += ["/api/market/instruments/export?format=csv", "/api/market/history/export?ticker=FPT&format=csv"]
    flagged, errors = [], []
    markers = ("synthetic", "SYN_", "test company", "ZZA", "fabricated", "forecast")
    for path in paths:
        r = http.get(path)
        if r.status_code != 200:
            errors.append(f"{path} {r.status_code}")
            continue
        text = r.content.decode("utf-8-sig", errors="replace").lower()
        hit = [m for m in markers if m.lower() in text]
        if hit:
            flagged.append(f"{path}: {hit}")
    check("application", "every read endpoint answers", not errors, f"{len(paths)} requests" + (f"; {errors}" if errors else ""))
    check("data provenance", "no synthetic or forecasting content in any response", not flagged, f"{len(paths)} responses scanned" + (f"; {flagged}" if flagged else ""))

    # -------------------------------------------------------------- independent reconciliation with the provider
    if args.skip_provider:
        check("reconciliation", "provider comparison", None, "skipped by option")
    else:
        targets = [("stock", r[0], r[0]) for r in q("SELECT Ticker FROM dbo.Instrument ORDER BY Ticker")]
        targets += [("index", providers.INDEX_SYMBOLS[r[0]], r[0]) for r in q("SELECT IndexCode FROM dbo.MarketIndex ORDER BY IndexCode")]
        first, last = q("SELECT MIN(TradeDate), MAX(TradeDate) FROM dbo.DailyPrice WHERE DatasetId = 1")[0]
        indexed: dict[tuple, tuple] = {}
        for r in q("SELECT x.IndexCode, p.TradeDate, p.OpenValue, p.HighValue, p.LowValue, p.CloseValue, p.Volume FROM dbo.IndexPrice p "
                   "JOIN dbo.MarketIndex x ON x.IndexId = p.IndexId"):
            indexed[(r[0], r[1].isoformat())] = (float(r[2]), float(r[3]), float(r[4]), float(r[5]), int(r[6]))

        def fetch(target):
            kind, symbol, code = target
            with providers.client() as client:
                try:
                    return kind, code, providers.daily_bars(client, kind, symbol, first, last), None
                except providers.ProviderError as exc:
                    return kind, code, [], str(exc)

        with ThreadPoolExecutor(max_workers=3) as pool:
            fetched = list(pool.map(fetch, targets))
        failed = [code for _, code, _, error in fetched if error]
        for kind, database in (("stock", stored), ("index", indexed)):
            provider = {(code, d.isoformat()): (o, h, low, c, v) for k, code, bars, _ in fetched if k == kind
                        for d, o, h, low, c, v in bars}
            wanted = {code for k, code, _, error in fetched if k == kind and not error}
            mine = {key: value for key, value in database.items() if key[0] in wanted}
            missing = [k for k in provider if k not in mine]
            extra = [k for k in mine if k not in provider]
            price_differs = [k for k in provider if k in mine and any(abs(a - b) > 0.0001 for a, b in zip(provider[k][:4], mine[k][:4]))]
            volume_differs = [k for k in provider if k in mine and provider[k][4] != mine[k][4]]
            label = "stock prices" if kind == "stock" else "index values"
            ok = None if not wanted else not (missing or extra or price_differs or volume_differs)
            check("reconciliation", f"{label} against DNSE, {first} to {last}", ok,
                  f"{len(wanted)} symbols, {len(provider)} provider bars, {len(mine)} stored; missing {len(missing)}, extra {len(extra)}, "
                  f"price differences {len(price_differs)}, volume differences {len(volume_differs)}"
                  + (f"; e.g. {sorted(missing + extra + price_differs + volume_differs)[:5]}" if not ok else ""))
        if failed:
            check("reconciliation", "symbols the provider did not answer for", None, ", ".join(failed))

    # -------------------------------------------------------------- evidence
    facts = {
        "observations": total,
        "instruments": one("SELECT COUNT(*) FROM dbo.Instrument"),
        "index_values": one("SELECT COUNT_BIG(*) FROM dbo.IndexPrice"),
        "sessions": one("SELECT COUNT(DISTINCT TradeDate) FROM dbo.TradingSession"),
        "first_date": str(one("SELECT MIN(TradeDate) FROM dbo.DailyPrice")),
        "last_date": str(one("SELECT MAX(TradeDate) FROM dbo.DailyPrice")),
        "missing_sessions": one("SELECT SUM(MissingSessions) FROM dbo.vw_InstrumentCoverage"),
        "expected_sessions": one("SELECT SUM(ExpectedSessions) FROM dbo.vw_InstrumentCoverage"),
        "table_rows": {f"{r[0]}.{r[1]}": r[2] for r in q(
            "SELECT SCHEMA_NAME(t.schema_id), t.name, SUM(p.rows) FROM sys.tables t JOIN sys.partitions p ON p.object_id = t.object_id "
            "AND p.index_id IN (0,1) GROUP BY t.schema_id, t.name ORDER BY 1, 2")},
        "objects": inventory,
    }
    summary = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE")}
    out = ROOT / "evidence"
    out.mkdir(exist_ok=True)
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    (out / "live_verification.json").write_text(json.dumps({"run_at": stamp, "database": cfg.database, "summary": summary,
                                                            "facts": facts, "checks": results}, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Verification of the operational database `{cfg.database}`", "", f"Run {stamp} against {args.url}.", "",
             "Result: " + ", ".join(f"{k} {v}" for k, v in summary.items()), "", "| Area | Check | Status | Measured |", "|---|---|---|---|"]
    lines += [f"| {r['area']} | {r['check']} | {r['status']} | {r['detail'].replace('|', '/')} |" for r in results]
    (out / "live_verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(summary)
    return 1 if summary["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
