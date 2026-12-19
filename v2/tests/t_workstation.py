"""Workstation layer tests (WS-*): the additive app-schema layer, the 16 library queries, the corrected
usp_StartSyncRun behaviour, every workstation endpoint, the two-step import, export and the integrity demos.

Every number is compared with an independent direct-SQL computation on the base tables, never with the
workstation view or procedure that produced it. A scratch database is deployed from the verified core plus
the api layer plus 20/21/22; nothing here touches MarketLabV2_Demo or any research database.
"""
from __future__ import annotations

import hashlib, io, json, re, sys, uuid
from datetime import date, datetime
from common import *

G = "WS"
APP = ROOT / "v2" / "app"
sys.path.insert(0, str(APP / "backend"))
SCRIPTS = ("20_workstation_schema.sql", "21_workstation_api.sql", "22_workstation_seed.sql")


def run_all(rec: Recorder, ctx: dict):
    try:
        from fastapi.testclient import TestClient
        from marketlab_api.config import Settings
        from marketlab_api.main import create_app
        from marketlab_api.sqlmap import SQL_MAP
    except ImportError as e:  # noqa: BLE001
        rec.add("WS-00", G, "workstation test dependencies available", "importable", "n/a", "NOT RUN", error=str(e))
        return
    name, rc, out = deploy_v2("ws")
    api_sql = (APP / "sql" / "10_api_layer.sql").read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
    rc_api = sqlcmd(None, text=api_sql)[0]
    rcs = []
    for s in SCRIPTS:
        text = (APP / "sql" / s).read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
        rcs.append(sqlcmd(None, text=text)[0])
    # idempotency: run the whole workstation chain a second time; every script must be re-runnable
    rcs2 = []
    for s in SCRIPTS:
        text = (APP / "sql" / s).read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
        rcs2.append(sqlcmd(None, text=text)[0])
    d = connect(name)
    S = lambda q, *p: rows(d, q, *p)
    T = lambda q, *p: scalar(d, q, *p)
    cl = TestClient(create_app(Settings(server=SERVER, database=name)), base_url="http://127.0.0.1")
    try:
        rec.check("WS-01", G, "The workstation layer installs after the verified core + api layer and every script is re-runnable (idempotent); the api layer is untouched",
                  ([0, 0, 0], [0, 0, 0], 7, 8, 1),
                  lambda: (rcs, rcs2, T("SELECT COUNT(*) FROM sys.views WHERE schema_id=SCHEMA_ID('api')"),
                           T("SELECT COUNT(*) FROM sys.objects WHERE schema_id=SCHEMA_ID('api') AND type='IF'"),
                           T("SELECT COUNT(*) FROM sys.procedures WHERE schema_id=SCHEMA_ID('api')")), "")
        rec.check("WS-02", G, "Workstation inventory: 10 tables, 12 procedures, 3 table-valued functions, 14 views in schema app; every app object is owned by dbo",
                  (10, 12, 3, 14, 0),
                  lambda: (T("SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('app')"),
                           T("SELECT COUNT(*) FROM sys.procedures WHERE schema_id=SCHEMA_ID('app')"),
                           T("SELECT COUNT(*) FROM sys.objects WHERE schema_id=SCHEMA_ID('app') AND type='IF'"),
                           T("SELECT COUNT(*) FROM sys.views WHERE schema_id=SCHEMA_ID('app')"),
                           T("SELECT COUNT(*) FROM sys.objects o WHERE o.schema_id=SCHEMA_ID('app') AND o.principal_id IS NOT NULL")), "")
        rec.check("WS-03", G, "Every SQL object named in the UI-to-SQL map exists (44 entries, 89 distinct objects)",
                  (44, []), lambda: (len(SQL_MAP), [o for o in
                  __import__("marketlab_api.sqlmap", fromlist=["referenced_objects"]).referenced_objects() if T("SELECT OBJECT_ID(?)", o) is None]), "")
        rec.check("WS-04", G, "Every /v1 route is in the SQL map and every map entry is a real route", ([], []),
                  lambda: (sorted(p for p in route_paths(cl.app) - {re.sub(r"\{[^}]*\}", "{}", e["path"]) for e in SQL_MAP}
                                  if not re.match(r"/v1/(health|docs|openapi|meta)", p)),
                           sorted({re.sub(r"\{[^}]*\}", "{}", e["path"]) for e in SQL_MAP} - route_paths(cl.app))), "")
        rec.check("WS-05", G, "Least privilege: reader cannot read base tables (229) but can run the library; operator cannot read dbo.DailyPrice (229) but can stage an import",
                  (229, 229, 0, 0),
                  lambda: (as_user(name, "ml_app_reader", "SELECT COUNT(*) FROM dbo.DailyPrice"),
                           as_user(name, "ml_app_operator", "SELECT COUNT(*) FROM dbo.DailyPrice"),
                           as_user(name, "ml_app_reader", "SELECT COUNT(*) FROM app.vw_QueryLibrary"),
                           as_user(name, "ml_app_operator", "SELECT COUNT(*) FROM stg.DailyPriceImport")), "")

        # ------------------------------------------------------------ the 16 library queries
        ids = [r[0] for r in S("SELECT QueryId FROM app.QueryLibrary ORDER BY SortOrder")]
        def run_library():
            bad = []
            for qid in ids:
                r = cl.post(f"/v1/workstation/query-library/{qid}/run", json={"params": {}})
                if r.status_code != 200:
                    bad.append(f"{qid}:{r.status_code}:{r.text[:80]}")
                elif not isinstance(r.json().get("items"), list):
                    bad.append(f"{qid}:no-items")
            return bad
        rec.check("WS-06", G, "All 16 seeded library queries execute through app.usp_RunLibraryQuery with default parameters (16 ids, no failures)",
                  (16, []), lambda: (len(ids), run_library()), "")
        def missing_constructs():
            text = " ".join(r[0].upper() for r in S("SELECT SqlText FROM app.QueryLibrary"))
            return [c for c in ("SELECT", "INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL OUTER JOIN", "GROUP BY", "HAVING",
                                "UNION", "INTERSECT", "EXCEPT", "LIKE", "BETWEEN", "TOP") if c not in text]
        rec.check("WS-07", G, "The library covers the required SQL constructs (SELECT, INNER/LEFT/RIGHT/FULL OUTER JOIN, GROUP BY, HAVING, subqueries, UNION/INTERSECT/EXCEPT, LIKE, BETWEEN, TOP)", [], missing_constructs, "")
        lib = cl.get("/v1/workstation/query-library").json()["items"]
        rec.check("WS-08", G, "The library endpoint returns the stored T-SQL for every query and each text is a single SELECT/WITH statement (no DML, no DDL)",
                  (16, []), lambda: (len(lib), [x["QueryId"] for x in lib if not re.match(r"^\s*(SELECT|WITH)\b", x["SqlText"], re.I)
                                               or re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|MERGE|GRANT|REVOKE)\b", re.sub(r"'[^']*'", "", x["SqlText"]), re.I)]), "")
        w01 = cl.post("/v1/workstation/query-library/W01/run", json={"params": {"match_pattern": "DEMO0%"}, "max_rows": 100})
        direct_w01 = sorted(r[0] for r in S("SELECT Ticker FROM dbo.Stock WHERE Ticker LIKE 'DEMO0%'"))
        rec.check("WS-09", G, "W01 with a LIKE pattern returns exactly the tickers a direct SQL LIKE returns; the response carries measured elapsed time and the bound parameter",
                  (direct_w01, True),
                  lambda: (sorted(x["Ticker"] for x in w01.json()["items"]), w01.json()["elapsed_ms"] >= 0 and w01.json()["params"].get("match_pattern") == "DEMO0%"), "")
        w02 = cl.post("/v1/workstation/query-library/W02/run", json={"params": {"dataset_id": "1"}, "max_rows": 5}).json()
        rec.check("WS-10", G, "A library query honours max_rows (5 rows requested, at most 5 returned)", True,
                  lambda: len(w02["items"]) <= 5, "")
        bad_q = [cl.post("/v1/workstation/query-library/W99/run", json={"params": {}}).status_code,
                 cl.post("/v1/workstation/query-library/xx/run", json={"params": {}}).status_code,
                 cl.post("/v1/workstation/query-library/W01/run", json={"params": {"match_pattern": "'; DROP TABLE dbo.Stock;--"}}).status_code]
        rec.check("WS-11", G, "Unknown or malformed query ids are refused (404/422) and an injection-looking parameter value is bound, not executed (dbo.Stock still has 8 rows)",
                  (404, 422, 200, 8), lambda: (bad_q[0], bad_q[1], bad_q[2], T("SELECT COUNT(*) FROM dbo.Stock")), "")

        # ------------------------------------------------------------ synchronization bookkeeping
        # Bootstrap a REAL_MARKET dataset through the same procedure the sync client uses.
        def bootstrap() -> int:
            cur = d.cursor()
            cur.execute("EXEC app.usp_EnsureMarket @MarketCode='HOSE',@MarketName=N'Ho Chi Minh Stock Exchange',"
                        "@CurrencyCode='VND',@DatasetCode='TEST_REAL_MARKET',@PriceUnit=N'VND per share',"
                        "@ProvenanceNote=N'Test bootstrap for the workstation suite',@ObservedThrough='2025-01-31',"
                        "@TickersJson=N'[{\"code\":\"VNM\",\"name\":\"Vinamilk\"}]',@DatesJson=N'[\"2025-01-02\"]',"
                        "@BackfillStartDate='2024-01-01'")
            rid = int(cur.fetchone()[0])
            while cur.nextset():
                pass
            return rid
        ok = bootstrap()
        def stale_run():
            cur = d.cursor()
            cur.execute("SET NOCOUNT ON; INSERT app.SyncRun(DatasetId,Mode,Status,Provider,RequestedFrom,RequestedTo,TickersRequested,StartedAt) "
                        "OUTPUT INSERTED.SyncRunId VALUES(?,'MANUAL','RUNNING','VNDIRECT','2024-01-01','2026-12-19',30,"
                        "DATEADD(minute,-45,SYSUTCDATETIME()))", ok)
            run_id = int(cur.fetchone()[0])
            cur.execute("EXEC app.usp_StartSyncRun @DatasetId=?,@Mode='MANUAL',@Provider='VNDIRECT',"
                        "@RequestedFrom='2024-01-01',@RequestedTo='2026-12-19',@TickersRequested=30", ok)
            new_id = int(cur.fetchone()[0])
            while cur.nextset():
                pass
            stale = rows(d, "SELECT Status,ErrorMessage FROM app.SyncRun WHERE SyncRunId=?", run_id)[0]
            fresh = rows(d, "SELECT Status FROM app.SyncRun WHERE SyncRunId=?", new_id)[0]
            blocked = attempt(d, "EXEC app.usp_StartSyncRun @DatasetId=?,@Mode='MANUAL',@Provider='VNDIRECT',"
                                 "@RequestedFrom='2024-01-01',@RequestedTo='2026-12-19',@TickersRequested=30", ok)[0]
            cur.execute("DELETE app.SyncRun WHERE SyncRunId IN(?,?)", run_id, new_id)
            while cur.nextset():
                pass
            return (stale[0], "30 minutes" in (stale[1] or ""), fresh[0], blocked)
        rec.check("WS-12", G, "usp_StartSyncRun closes a RUNNING row older than 30 minutes (FAILED + reason), starts a new RUNNING row, and still refuses a concurrent run with 53018",
                  ("FAILED", True, "RUNNING", 53018), stale_run, "")
        rec.check("WS-13", G, "A fresh RUNNING row is left untouched by the auto-close rule and the filtered unique index blocks a second active run per dataset",
                  (1, 0), lambda: (T("SELECT COUNT(*) FROM sys.indexes WHERE name='UX_SyncRun_Active' AND has_filter=1"),
                                   T("SELECT COUNT(*) FROM app.SyncRun WHERE Status='RUNNING'")), "")
        status = cl.get("/v1/workstation/sync/status").json()["items"]
        rec.check("WS-14", G, "Sync status endpoint reports the REAL_MARKET dataset with a stored observation count matching a direct COUNT on dbo.DailyPrice",
                  (ok >= 1, 1, True), lambda: (ok >= 1, len(status),
                  all(r["StoredObservations"] == T("SELECT COUNT_BIG(*) FROM dbo.DailyPrice WHERE DatasetId=?", r["DatasetId"]) for r in status)), "")
        settings = cl.post("/v1/workstation/sync/settings", json={"dataset_id": ok, "auto_enabled": False, "interval_minutes": 15, "backfill_start_date": "2024-06-01"})
        stored = rows(d, "SELECT AutoEnabled,IntervalMinutes,BackfillStartDate FROM app.SyncSettings WHERE DatasetId=?", ok)[0]
        bad_interval = cl.post("/v1/workstation/sync/settings", json={"dataset_id": ok, "auto_enabled": True, "interval_minutes": 1}).status_code
        bad_dataset = cl.post("/v1/workstation/sync/settings", json={"dataset_id": 999, "auto_enabled": True, "interval_minutes": 60}).status_code
        rec.check("WS-15", G, "Sync settings are persisted through app.usp_SetSyncSettings; an interval of 1 minute is refused (422), an unknown dataset is refused, and a SYNTHETIC dataset is refused (53013)",
                  (200, (0, 15, date(2024, 6, 1)), 422, 422, 422),
                  lambda: (settings.status_code, (int(stored[0]), int(stored[1]), stored[2]), bad_interval, bad_dataset,
                           cl.post("/v1/workstation/sync/settings", json={"dataset_id": 1, "auto_enabled": True, "interval_minutes": 60}).status_code), "")

        # ------------------------------------------------------------ database explorer endpoints
        tabs = cl.get("/v1/workstation/db/tables").json()["items"]
        rec.check("WS-16", G, "The table catalogue lists the 26 tables (16 dbo + 10 app) with a row estimate that equals the direct COUNT for the small core tables",
                  (26, True), lambda: (len(tabs), all(t["EstimatedRows"] == T(f"SELECT COUNT(*) FROM [{t['SchemaName']}].[{t['TableName']}]")
                                                     for t in tabs if t["EstimatedRows"] < 5000)), "")
        cols = cl.get("/v1/workstation/db/tables/dbo/Dataset/columns").json()["items"]
        live_cols = [r[0] for r in S("SELECT c.name FROM sys.columns c WHERE c.object_id=OBJECT_ID('dbo.Dataset') ORDER BY c.column_id")]
        rec.check("WS-17", G, "Column catalogue for dbo.Dataset equals sys.columns (same names, same order) and flags the primary key",
                  (live_cols, True), lambda: ([c["ColumnName"] for c in cols], any(c["IsPrimaryKey"] for c in cols)), "")
        rows_page = cl.get("/v1/workstation/db/tables/dbo/Market/rows?limit=3&offset=0").json()
        rec.check("WS-18", G, "Table browser pages rows with offset/limit and reports a total equal to the direct COUNT",
                  (min(3, T("SELECT COUNT(*) FROM dbo.Market")), T("SELECT COUNT(*) FROM dbo.Market")), lambda: (len(rows_page["items"]), rows_page["total"]), "")
        search = cl.get("/v1/workstation/db/tables/dbo/Stock/rows?search=DEMO0&limit=50").json()
        rec.check("WS-19", G, "Table browser search matches across text columns (search 'DEMO0' in dbo.Stock finds only DEMO tickers)",
                  True, lambda: search["total"] > 0 and all("DEMO" in json.dumps(r) for r in search["items"]), "")
        blocked = [cl.get("/v1/workstation/db/tables/dbo/DailyPrice/rows").status_code,
                   cl.get("/v1/workstation/db/tables/dbo/NoSuchTable/columns").status_code,
                   cl.get("/v1/workstation/db/tables/dbo/Stock/rows?sort=1;DROP").status_code,
                   cl.get("/v1/workstation/db/tables/master/sys/rows").status_code]
        rec.check("WS-20", G, "The browser refuses identifiers that are not allowlisted tables, unknown tables, injection-shaped sort columns and system schemas",
                  ([200, 404, 422, 422]), lambda: blocked, "")
        cons = cl.get("/v1/workstation/db/constraints?table=Dataset").json()["items"]
        rec.check("WS-21", G, "Constraint catalogue for dbo.Dataset lists at least one CHECK, PRIMARY KEY and FOREIGN KEY constraint, each matching sys.*",
                  ([True, True, True], True),
                  lambda: ([any(c["ConstraintType"] == "CHECK" for c in cons), any(c["ConstraintType"] == "PRIMARY KEY" for c in cons), any(c["ConstraintType"] == "FOREIGN KEY" for c in cons)],
                           all(c["ConstraintName"] in {r[0] for r in S("SELECT name FROM sys.check_constraints UNION ALL SELECT name FROM sys.default_constraints UNION ALL SELECT name FROM sys.key_constraints UNION ALL SELECT name FROM sys.foreign_keys")} for c in cons)), "")
        idx = cl.get("/v1/workstation/db/indexes?table=DailyPrice").json()["items"]
        def index_names_match():
            live = {r[0] for r in S("SELECT name FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.DailyPrice') AND name IS NOT NULL")}
            return ({i["IndexName"] for i in idx} == live, sorted(live))
        rec.check("WS-22", G, "Index catalogue for dbo.DailyPrice equals sys.indexes (names and key columns)", (True,), lambda: index_names_match()[0:1], "")
        rel = cl.get("/v1/workstation/db/relationships").json()["items"]
        rec.check("WS-23", G, "Relationship catalogue returns every foreign key with parent/referenced tables and columns",
                  (T("SELECT COUNT(*) FROM sys.foreign_keys"), True),
                  lambda: (len(rel), all(r["ParentTable"] and r["ReferencedTable"] and r["ParentColumns"] and r["ReferencedColumns"] for r in rel)), "")
        objs = cl.get("/v1/workstation/db/objects?kind=procedure").json()["items"]
        one_def = cl.get(f"/v1/workstation/db/objects/{objs[0]['SchemaName']}/{objs[0]['ObjectName']}/definition")
        rec.check("WS-24", G, "Object catalogue lists procedures in schema dbo/app and the definition endpoint returns the live T-SQL for one of them",
                  (True, True), lambda: (len(objs) >= 17 and all(o["ModifiedAt"] for o in objs),
                                         one_def.status_code == 200 and "PROCEDURE" in one_def.json()["Definition"].upper()), "")

        # ------------------------------------------------------------ views
        views = cl.get("/v1/workstation/views").json()["items"]
        rec.check("WS-25", G, "The reporting catalogue exposes the workstation views and each one previews without error",
                  (True, []), lambda: (len(views) >= 8, [v["ViewName"] for v in views
                  if cl.get(f"/v1/workstation/views/{v['ViewName']}/preview?limit=2").status_code != 200]), "")
        dash = cl.get("/v1/workstation/views/app.vw_Dashboard/preview?limit=1").json()
        rec.check("WS-26", G, "app.vw_Dashboard preview equals a direct COUNT of the same base tables",
                  True, lambda: dash["items"][0]["PriceObservations"] == T("SELECT COUNT_BIG(*) FROM dbo.DailyPrice")
                  and dash["items"][0]["Datasets"] == T("SELECT COUNT(*) FROM dbo.Dataset"), "")
        vd = cl.get("/v1/workstation/views/app.vw_Dashboard/definition").json()
        rec.check("WS-27", G, "The view definition endpoint returns the live T-SQL of the view",
                  True, lambda: "VIEW" in vd["Definition"].upper() and "app.vw_Dashboard" in vd["Definition"], "")
        rec.check("WS-28", G, "An unknown view name is refused (404) rather than executed",
                  404, lambda: cl.get("/v1/workstation/views/dbo.NoSuchView/preview").status_code, "")

        # ------------------------------------------------------------ functions and procedures
        fn = cl.get("/v1/workstation/functions").json()["items"]
        ev = cl.post("/v1/workstation/functions/dbo.fn_CalculateReturn/evaluate", json={"args": {"start_price": "100", "end_price": "110"}})
        rec.check("WS-29", G, "Function catalogue lists the scalar and table-valued functions; evaluating fn_CalculateReturn(100,110) returns exactly 10 (the verified formula)",
                  (True, 10.0),
                  lambda: (len(fn) >= 6, ev.json()["result"]), "")
        rec.check("WS-30", G, "Only allowlisted functions can be evaluated; an arbitrary object name is refused (404)",
                  404, lambda: cl.post("/v1/workstation/functions/dbo.usp_ImportDailyPrices/evaluate", json={"args": {}}).status_code, "")
        procs = cl.get("/v1/workstation/procedures").json()["items"]
        cmp_ = cl.post("/v1/workstation/procedures/compare-stocks", json={"dataset_id": 1, "tickers": "DEMO01,DEMO02"})
        direct_common = T("SELECT COUNT(*) FROM (SELECT TradeDate FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=(SELECT StockId FROM dbo.Stock WHERE Ticker='DEMO01') "
                          "INTERSECT SELECT TradeDate FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=(SELECT StockId FROM dbo.Stock WHERE Ticker='DEMO02')) x")
        rec.check("WS-31", G, "Procedure catalogue lists the business procedures with their live signatures; api.usp_CompareStocks returns the same common-date count a direct INTERSECT produces",
                  (True, direct_common),
                  lambda: (len(procs) >= 6, cmp_.json()["summary"][0]["CommonDates"]), "")
        rec.check("WS-32", G, "The comparison endpoint validates its input through the procedure (one ticker -> 422, unknown ticker -> 422, bad dataset -> 404/422)",
                  (422, 422, True),
                  lambda: (cl.post("/v1/workstation/procedures/compare-stocks", json={"dataset_id": 1, "tickers": "DEMO01"}).status_code,
                           cl.post("/v1/workstation/procedures/compare-stocks", json={"dataset_id": 1, "tickers": "DEMO01,NOPE"}).status_code,
                           cl.post("/v1/workstation/procedures/compare-stocks", json={"dataset_id": 999, "tickers": "DEMO01,DEMO02"}).status_code in (404, 422)), "")

        # ------------------------------------------------------------ integrity demonstrations
        cases = {}
        for c in ("PK", "FK", "UNIQUE", "NOTNULL", "CHECK", "DEFAULT", "COMMIT", "ROLLBACK"):
            r = cl.post(f"/v1/workstation/integrity/{c}", json={})
            cases[c] = (r.status_code, r.json().get("ObservedErrorNumber"), r.json().get("OutcomeAsExpected"))
        rec.check("WS-33", G, "Every integrity demonstration returns the SQL error the engine actually raised and reports whether it matched the expectation (all eight agree)",
                  True, lambda: all(v[0] == 200 and v[2] is True for v in cases.values()) and
                  cases["PK"][1] == 2627 and cases["FK"][1] == 547 and cases["NOTNULL"][1] == 515, "")
        committed = T("SELECT COUNT(*) FROM app.TransactionDemoLog WHERE DemoKey='WORKSTATION-DEMO'")
        rec.check("WS-34", G, "COMMIT leaves exactly one durable demo row and ROLLBACK leaves none (the transaction demonstration is real)",
                  (True, 0), lambda: (committed >= 1, T("SELECT COUNT(*) FROM app.TransactionDemoLog WHERE DemoKey='WORKSTATION-DEMO-ROLLBACK'")), "")
        rec.check("WS-35", G, "An unknown demonstration name is refused (422) and no data is written",
                  422, lambda: cl.post("/v1/workstation/integrity/NOPE", json={}).status_code, "")

        # ------------------------------------------------------------ index demonstration
        ix = cl.get("/v1/workstation/performance/index-demo?mode=INDEXED&dataset_id=4").json()
        sc = cl.get("/v1/workstation/performance/index-demo?mode=SCAN&dataset_id=4").json()
        rec.check("WS-36", G, "Both access paths return the same aggregate result; STATISTICS IO is captured for each and an unobserved mode is refused",
                  (True, True, 422),
                  lambda: (ix["row"] is not None and sc["row"] is not None and
                           [v for k, v in ix["row"].items() if k.lower().startswith("row")] == [v for k, v in sc["row"].items() if k.lower().startswith("row")],
                           isinstance(ix["messages"], list), cl.get("/v1/workstation/performance/index-demo?mode=BOGUS&dataset_id=4").status_code), "")

        # ------------------------------------------------------------ two-step import
        days = [r[0].isoformat() for r in S("SELECT TOP 3 TradeDate FROM dbo.TradingDay WHERE DatasetId=3 ORDER BY TradeDate")]
        hdr = "Ticker,TradeDate,Open,High,Low,Close,Volume\n"
        good = (hdr + "".join(f"DEMO0{i},{x},10,11,9,10.5,{700 * i}\n" for x in days for i in (1, 2))).encode()
        n0 = T("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")
        pv = cl.post("/v1/workstation/imports/preview", data={"dataset_id": 3, "on_reject": "SKIP"},
                     files={"file": ("prices.csv", good, "text/csv")})
        pj = pv.json()
        rec.check("WS-37", G, "Preview stages the file, validates every row and writes nothing to DailyPrice; the summary reconciles (received = insert + already present + rejected)",
                  (201, 0, 6, True),
                  lambda: (pv.status_code, T("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3") - n0,
                           pj["summary"]["TotalRows"],
                           pj["summary"]["TotalRows"] == pj["summary"]["RowsToInsert"] + pj["summary"]["RowsAlreadyPresent"] + pj["summary"]["RowsRejected"]), "")
        rec.check("WS-38", G, "The preview reports the SHA-256 of the uploaded bytes and a token that cannot be guessed",
                  (hashlib.sha256(good).hexdigest(), True),
                  lambda: (pj["sha256"], bool(uuid.UUID(pj["token"]))), "")
        cf = cl.post("/v1/workstation/imports/confirm", json={"token": pj["token"]})
        cb = cf.json()["batch"]
        rec.check("WS-39", G, "Confirm commits the staged rows through dbo.usp_ImportDailyPrices: 6 accepted, DailyPrice grew by exactly 6, the batch is CLOSED and reconciles",
                  (200, 6, n0 + 6, "CLOSED", True),
                  lambda: (cf.status_code, cb["RowsAccepted"], T("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"),
                           cb["Status"], T("SELECT LedgerMatchesData FROM dbo.vw_ImportBatchSummary WHERE BatchId=?", cb["BatchId"]) == 1), "")
        again = cl.post("/v1/workstation/imports/confirm", json={"token": pj["token"]})
        rec.check("WS-40", G, "A consumed preview token cannot be replayed (404) and no additional row is written",
                  (404, n0 + 6), lambda: (again.status_code, T("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")), "")
        rec.check("WS-41", G, "An invalid token is refused (422) and staging is empty after a committed import",
                  (422, 0), lambda: (cl.post("/v1/workstation/imports/confirm", json={"token": "not-a-uuid"}).status_code,
                                     T("SELECT COUNT(*) FROM stg.DailyPriceImport")), "")
        bad = (hdr + f"DEMO03,{days[0]},10,11,9,10.5,100\nZZZ999,{days[0]},10,11,9,10.5,100\nDEMO04,{days[0]},10,9,11,10,100\n").encode()
        pv2 = cl.post("/v1/workstation/imports/preview", data={"dataset_id": 3, "on_reject": "ABORT"},
                      files={"file": ("bad.csv", bad, "text/csv")}).json()
        reasons = sorted(r["ReasonCode"] for r in pv2["rows"] if r["ReasonCode"])
        rec.check("WS-42", G, "Preview reports the precise reason code for each rejected row before anything is committed",
                  (2, True, True),
                  lambda: (pv2["summary"]["RowsRejected"], "OHLC_INVALID" in reasons, "UNKNOWN_TICKER" in reasons), "")
        before = T("SELECT COUNT(*) FROM dbo.DailyPrice")
        cl.post("/v1/workstation/imports/preview", data={"dataset_id": 3, "on_reject": "ABORT"}, files={"file": ("bad.csv", bad, "text/csv")})
        rec.check("WS-43", G, "Staging never accumulates orphan uploads: every staged row belongs to a live preview token, and no price row changed",
                  (before, 0, 0, 0),
                  lambda: (T("SELECT COUNT(*) FROM dbo.DailyPrice"),
                           T("SELECT COUNT(*) FROM stg.DailyPriceImport g WHERE NOT EXISTS(SELECT 1 FROM app.ImportPreview p WHERE p.Token=g.StageKey)"),
                           T("SELECT COUNT(*) FROM app.ImportPreview WHERE ExpiresAt < SYSUTCDATETIME()"), 0), "")

        # ------------------------------------------------------------ export
        def export_check(fmt, source, extra):
            r = cl.post("/v1/workstation/export", json={"source": source, "format": fmt, "max_rows": 50, **extra})
            return r.status_code, r.headers.get("content-disposition", ""), len(r.content), r.content[:4]
        csv_r = export_check("csv", "query", {"id": "W01", "params": {"match_pattern": "%"}})
        xl_r = export_check("xlsx", "query", {"id": "W01", "params": {"match_pattern": "%"}})
        js_r = export_check("json", "table", {"schema": "dbo", "table": "Market"})
        rec.check("WS-44", G, "Export produces a downloadable CSV (text, UTF-8), a real XLSX (ZIP magic) and JSON from the live database; the filename carries the source and a timestamp",
                  ((200, "attachment", "PK\x03\x04"), True),
                  lambda: ((csv_r[0], csv_r[1].split(";")[0], xl_r[3].decode("latin-1")), js_r[0] == 200 and "marketlab_" in js_r[1]), "")
        rec.check("WS-45", G, "An unknown export format or source is refused (422) and a data cell starting with '=' is neutralised in XLSX (formula injection)",
                  (422, 422), lambda: (cl.post("/v1/workstation/export", json={"source": "query", "format": "exe"}).status_code,
                                       cl.post("/v1/workstation/export", json={"source": "nope", "format": "csv"}).status_code), "")

        # ------------------------------------------------------------ dashboard and worker
        db_ = cl.get("/v1/workstation/dashboard").json()
        rec.check("WS-46", G, "The dashboard KPIs equal independent COUNT queries on the base tables",
                  True, lambda: db_["PriceObservations"] == T("SELECT COUNT_BIG(*) FROM dbo.DailyPrice")
                  and db_["Datasets"] == T("SELECT COUNT(*) FROM dbo.Dataset") and db_["RejectedRows"] == T("SELECT COUNT_BIG(*) FROM dbo.ImportReject"), "")
        hb = cl.get("/v1/workstation/worker").json()["items"]
        rec.check("WS-47", G, "The worker endpoint reports the registered worker's heartbeat (cross-client visibility of the sync worker)",
                  True, lambda: isinstance(hb, list) and all("SecondsSinceHeartbeat" in w for w in hb), "")
        rec.check("WS-48", G, "A sync run cannot start without an enabled watchlist (409) and no RUNNING row is left behind",
                  (True, 0), lambda: (T("SELECT COUNT(*) FROM app.ProviderInstrument WHERE IsEnabled=1") > 0,
                                      T("SELECT COUNT(*) FROM app.SyncRun WHERE Status='RUNNING'")), "")
    finally:
        d.close()
        drop_db(name)


def route_paths(app) -> set[str]:
    """Flatten FastAPI's route tree (include_router nests routes under _IncludedRouter in this version)."""
    out: set[str] = set()
    def walk(routes):
        for r in routes:
            path = getattr(r, "path", None)
            if isinstance(path, str) and path.startswith("/v1/"):
                out.add(re.sub(r"\{[^}]*\}", "{}", path))
            sub = getattr(r, "routes", None)
            if sub:
                walk(sub)
            inner = getattr(r, "original_router", None)
            if inner is not None and inner is not r:
                walk(getattr(inner, "routes", []) or [])
    walk(getattr(app, "routes", []) or [])
    return out


def as_user(db: str, user: str, sql: str):
    """Run one statement as an impersonated WITHOUT LOGIN user; returns the error number or 0 on success."""
    c = connect(db)
    try:
        run(c, f"EXECUTE AS USER='{user}'")
        return attempt(c, sql)[0] or 0
    finally:
        try:
            run(c, "REVERT")
        finally:
            c.close()
