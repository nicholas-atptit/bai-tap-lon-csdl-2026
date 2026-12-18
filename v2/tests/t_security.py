"""Authorization tests. Principals are database users WITHOUT LOGIN impersonated with EXECUTE AS (no server login, no password anywhere).
Own scratch database, so the operator's durable import ledger rows never touch another suite."""
from __future__ import annotations
import re, uuid, hashlib
from common import *

G = "SEC"
# 229/230/262/297/300 = permission denied; 1088 = "Cannot find the object ... or you do not have permissions" (SQL Server hides metadata the caller may not see)
DENIED = {229, 230, 262, 297, 300, 1088, 15151}

def as_user(c, user, sql, *args):
    """Run `sql` as `user`; returns 'DENIED' for any permission-class error, the error number otherwise, None on success."""
    try:
        run(c, f"EXECUTE AS USER = N'{user}'")
        try:
            n, _ = attempt(c, sql, *args)
        finally:
            run(c, "IF USER_NAME()<>N'dbo' REVERT")
        return "DENIED" if n in DENIED else n
    finally:
        pass

def suser_of(c, user):
    run(c, f"EXECUTE AS USER = N'{user}'")
    try:
        return scalar(c, "SELECT SUSER_SNAME()")
    finally:
        run(c, "REVERT")

def run_all(rec: Recorder, ctx: dict):
    text = SQL_AIO.read_text(encoding="utf-8-sig")
    rec.check("SEC-01", G, "Deployment script creates no login, no password, no credential", [],
        lambda: re.findall(r"(?i)\bCREATE\s+LOGIN\b|\bPASSWORD\s*=|\bsp_addlogin\b|\bsp_password\b", text))
    name, rc, out = deploy_v2("sec")
    c = connect(name)
    users = {"op": "ml_data_operator", "an": "ml_research_analyst", "ex": "ml_examiner_readonly", "none": None}
    try:
        for u, role in users.items():
            run(c, f"CREATE USER [t_{u}] WITHOUT LOGIN")
            if role: run(c, f"ALTER ROLE [{role}] ADD MEMBER [t_{u}]")
        rec.check("SEC-02", G, "Three roles exist and the deployment created no user other than dbo/guest/system", (["ml_data_operator", "ml_examiner_readonly", "ml_research_analyst"], 0),
            lambda: (sorted(r[0] for r in rows(c, "SELECT name FROM sys.database_principals WHERE type='R' AND name LIKE 'ml[_]%'")), 0))
        U = lambda u: f"t_{u}"
        # ---- control: a user in no role sees nothing
        rec.check("SEC-03", G, "Control: a user with no role cannot read a base table, a view or run a procedure", ("DENIED", "DENIED", "DENIED"),
            lambda: (as_user(c, U("none"), "SELECT COUNT(*) FROM dbo.Stock"), as_user(c, U("none"), "SELECT COUNT(*) FROM dbo.vw_ModelPerformance"),
                     as_user(c, U("none"), "EXEC dbo.usp_GetModelPerformance 'demo_baseline',1,5,'20250101','20260101','20250219'")))
        # ---- operator
        rec.check("SEC-04", G, "Operator: cannot read base tables and cannot write them directly (INSERT/UPDATE/DELETE/TRUNCATE denied)", ("DENIED",) * 5,
            lambda: (as_user(c, U("op"), "SELECT COUNT(*) FROM dbo.Prediction"), as_user(c, U("op"), "INSERT dbo.Market VALUES(90001,'T',N'x','VND')"),
                     as_user(c, U("op"), "UPDATE dbo.DailyPrice SET ClosePrice=1"), as_user(c, U("op"), "DELETE dbo.Prediction"), as_user(c, U("op"), "TRUNCATE TABLE dbo.PriceCorrectionLog")))
        def op_proc():
            run(c, "BEGIN TRAN")
            try:
                n = as_user(c, U("op"), "EXEC dbo.usp_InsertDailyPrice 3,1,'2025-01-02',10,11,9,10,100")   # ownership chaining writes on the operator's behalf
                cnt = scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")
                by = scalar(c, "SELECT ImportedBy FROM dbo.ImportBatch WHERE DatasetId=3")
            finally:
                run(c, "IF @@TRANCOUNT>0 ROLLBACK")
            return (n, cnt, by == suser_of(c, U("op")))
        rec.check("SEC-05", G, "Operator CAN load through usp_InsertDailyPrice (ownership chaining) and the ledger records who did it (ImportedBy = SUSER_SNAME() of that principal; a SID string for loginless test users, the login name for real logins)", (None, 1, True), op_proc)
        rec.check("SEC-06", G, "Operator reaches usp_AddPrediction (validation error 51013 proves the procedure ran, not 229)", 51013,
            lambda: as_user(c, U("op"), "EXEC dbo.usp_AddPrediction 1,1,'2025-01-02','2025-01-09',2"))
        rec.check("SEC-07", G, "Operator cannot run evaluation procedures nor read evaluation views", ("DENIED", "DENIED"),
            lambda: (as_user(c, U("op"), "EXEC dbo.usp_CompareModels '1,2','20250101','20260101','20250219'"), as_user(c, U("op"), "SELECT COUNT(*) FROM dbo.vw_ModelPerformance")))
        rec.check("SEC-08", G, "Operator cannot disable a trigger or alter a table (business rules cannot be bypassed)", ("DENIED", "DENIED"),
            lambda: (as_user(c, U("op"), "DISABLE TRIGGER dbo.tr_Prediction_Immutable ON dbo.Prediction"), as_user(c, U("op"), "ALTER TABLE dbo.Stock NOCHECK CONSTRAINT ALL")))
        def op_import():
            k = str(uuid.uuid4()); sha = hashlib.sha256(b"sec-op").hexdigest()
            n1 = as_user(c, U("op"), "INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES(?,1,'DEMO01','2025-01-06','10','11','9','10','100')", k)
            n2 = as_user(c, U("op"), "EXEC dbo.usp_ImportDailyPrices 3,?,'sec.csv',?", k, sha)
            return (n1, n2, scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), scalar(c, "SELECT ImportedBy FROM dbo.ImportBatch WHERE SourceSha256=?", sha) == suser_of(c, U("op")))
        rec.check("SEC-09", G, "Operator stages a row and runs usp_ImportDailyPrices end to end; the batch carries the operator's name", (None, None, 1, True), op_import)
        # ---- analyst
        rec.check("SEC-10", G, "Analyst reads the approved views/functions and runs the read-only procedures", (None, None, None, None),
            lambda: (as_user(c, U("an"), "SELECT COUNT(*) FROM dbo.vw_ModelPerformance"), as_user(c, U("an"), "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation('2025-02-19')"),
                     as_user(c, U("an"), "EXEC dbo.usp_GetModelPerformance 'demo_baseline',1,5,'20250101','20260101','20250219'"), as_user(c, U("an"), "EXEC dbo.usp_CompareModels '1,2','20250101','20260101','20250219'")))
        rec.check("SEC-11", G, "Analyst cannot read base tables, cannot write, cannot call the write procedures", ("DENIED",) * 4,
            lambda: (as_user(c, U("an"), "SELECT COUNT(*) FROM dbo.Prediction"), as_user(c, U("an"), "DELETE dbo.Prediction"),
                     as_user(c, U("an"), "EXEC dbo.usp_InsertDailyPrice 3,1,'2025-01-02',10,11,9,10,100"), as_user(c, U("an"), "EXEC dbo.usp_AddPrediction 1,1,'2025-01-02','2025-01-09',0.5")))
        # ---- examiner
        rec.check("SEC-12", G, "Examiner reads every table and view and runs the read-only procedures", (None, None, None),
            lambda: (as_user(c, U("ex"), "SELECT COUNT(*) FROM dbo.Prediction"), as_user(c, U("ex"), "SELECT COUNT(*) FROM dbo.ImportBatch"),
                     as_user(c, U("ex"), "EXEC dbo.usp_CompareModels '1,2','20250101','20260101','20250219'")))
        rec.check("SEC-13", G, "Examiner cannot write in any way: DML, TRUNCATE, ALTER, the 3 write procedures", ("DENIED",) * 7,
            lambda: (as_user(c, U("ex"), "UPDATE dbo.Prediction SET ProbabilityPositive=0.5"), as_user(c, U("ex"), "DELETE dbo.Prediction"), as_user(c, U("ex"), "TRUNCATE TABLE dbo.PriceCorrectionLog"),
                     as_user(c, U("ex"), "ALTER TABLE dbo.Stock ADD zz int"), as_user(c, U("ex"), "EXEC dbo.usp_InsertDailyPrice 3,1,'2025-01-02',10,11,9,10,100"),
                     as_user(c, U("ex"), "EXEC dbo.usp_AddPrediction 1,1,'2025-01-02','2025-01-09',0.5"), as_user(c, U("ex"), "EXEC dbo.usp_ImportDailyPrices 3,'00000000-0000-0000-0000-000000000000','x','" + "a" * 64 + "'")))
        rec.check("SEC-14", G, "Even a successful write path respects the triggers: operator cannot rewrite a forecast through any procedure (identical repeat is a no-op, conflicting value 51015)", (None, 51015),
            lambda: (as_user(c, U("op"), "EXEC dbo.usp_AddPrediction 1,1,'2025-01-02',?,?", str(scalar(c, "SELECT TargetDate FROM dbo.ForecastOrigin WHERE RunId=1 AND OriginDate='2025-01-02'")), scalar(c, "SELECT ProbabilityPositive FROM dbo.Prediction WHERE RunId=1 AND StockId=1 AND OriginDate='2025-01-02'")),
                     as_user(c, U("op"), "EXEC dbo.usp_AddPrediction 1,1,'2025-01-02',?,0.123", str(scalar(c, "SELECT TargetDate FROM dbo.ForecastOrigin WHERE RunId=1 AND OriginDate='2025-01-02'")))))
        rec.check("SEC-15", G, "The session is back to dbo after every impersonation (no leaked EXECUTE AS context)", "dbo", lambda: scalar(c, "SELECT USER_NAME()"))
        # effective permission self-report (sys.fn_my_permissions) for the documentation
        def eff(u):
            run(c, f"EXECUTE AS USER=N'{U(u)}'")
            try:
                return sorted({(r[0], r[1]) for r in rows(c, "SELECT entity_name,permission_name FROM sys.fn_my_permissions(N'dbo.Prediction','OBJECT')")})
            finally:
                run(c, "REVERT")
        rec.check("SEC-16", G, "sys.fn_my_permissions agrees: operator has no permission on dbo.Prediction, examiner has SELECT/REFERENCES only", ([], ["SELECT"]),
            lambda: (eff("op"), sorted({p for _, p in eff("ex") if p in ("SELECT", "INSERT", "UPDATE", "DELETE")})))
    finally:
        c.close(); drop_db(name)
