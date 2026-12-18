"""Deployment + SQL-integrity tests. Every negative test names the exact error number it must produce."""
from __future__ import annotations
import re
from common import *

class Tx:
    """A connection with an open implicit transaction that is ALWAYS rolled back."""
    def __init__(self, db): self.db = db
    def __enter__(self): self.c = connect(self.db, autocommit=False); return self.c
    def __exit__(self, *a): self.c.rollback(); self.c.close()

MK = "INSERT dbo.Market VALUES(90001,'T90001',N'Test market','VND');"
STK2 = MK + "INSERT dbo.Stock(StockId,MarketId,Ticker,IsSynthetic) VALUES(90001,90001,'ZZ01',1);"

def snapshot(db) -> dict:
    """Row count + order-independent checksum of every table, ALL columns (detects any change a test might leak)."""
    c = connect(db); out = {}
    try:
        for (s, t) in rows(c, "SELECT SCHEMA_NAME(schema_id),name FROM sys.tables WHERE is_ms_shipped=0 ORDER BY 1,2"):
            q = f"SELECT COUNT_BIG(*),CHECKSUM_AGG(BINARY_CHECKSUM(*)) FROM [{s}].[{t}]"
            n, ck = rows(c, q)[0]
            out[f"{s}.{t}"] = (n, ck)
        return out
    finally:
        c.close()

def neg(rec, db, tid, desc, sql, number, setup="", group="INT"):
    def fn():
        with Tx(db) as c:
            if setup: run(c, setup)
            return attempt(c, sql)[0]
    rec.check(tid, group, desc, number, fn)

def run_all(rec: Recorder, db: str, aio_out: str, aio_rc: int):
    G = "DEP"
    c = connect(db)
    rec.check("DEP-01", G, "Fresh deployment completes (exit 0), marker COMPLETE, schema 2.0", (0, "2.0", "COMPLETE"),
        lambda: (aio_rc, scalar(c, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabSchema'"),
                 scalar(c, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabDeployState'")))
    rec.check("DEP-02", G, "Object inventory: 17 tables (16 entities + 1 staging), 6 views, 5 procedures, 6 functions, 15 triggers", (17, 6, 5, 6, 15),
        lambda: tuple(scalar(c, q) for q in [
            "SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0", "SELECT COUNT(*) FROM sys.views WHERE is_ms_shipped=0",
            "SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped=0", "SELECT COUNT(*) FROM sys.objects WHERE type IN('FN','IF','TF') AND is_ms_shipped=0",
            "SELECT COUNT(*) FROM sys.triggers WHERE is_ms_shipped=0 AND parent_class=1"]))
    rec.check("DEP-03", G, "Every FK/CHECK is enabled and trusted; no business trigger disabled", 0,
        lambda: scalar(c, """SELECT (SELECT COUNT(*) FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)+(SELECT COUNT(*) FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
                             +(SELECT COUNT(*) FROM sys.triggers WHERE is_ms_shipped=0 AND is_disabled=1)"""))
    exp_counts = {"Market": 1, "Industry": 2, "Stock": 8, "StockIndex": 2, "IndexMembership": 17, "Dataset": 3, "TradingDay": 126, "ImportBatch": 2, "DailyPrice": 534,
                  "ForecastModel": 2, "TargetDefinition": 1, "ModelRun": 4, "ForecastOrigin": 68, "Prediction": 482, "ImportReject": 0, "PriceCorrectionLog": 0}
    rec.check("DEP-04", G, "Sample-data row counts are exactly as designed", exp_counts,
        lambda: {t: scalar(c, f"SELECT COUNT_BIG(*) FROM dbo.[{t}]") for t in exp_counts})
    rec.check("DEP-05", G, "Public demo contains synthetic data only (datasets, stocks, rights)", (0, 0, 0),
        lambda: (scalar(c, "SELECT COUNT(*) FROM dbo.Dataset WHERE DataKind<>'SYNTHETIC'"), scalar(c, "SELECT COUNT(*) FROM dbo.Stock WHERE IsSynthetic<>1"),
                 scalar(c, "SELECT COUNT(*) FROM dbo.Dataset WHERE RightsStatus<>'SYNTHETIC_OWN'")))
    rec.check("DEP-06", G, "Vietnamese diacritics survive deployment (UTF-8 BOM round trip)", "Công ty mô phỏng 1",
        lambda: scalar(c, "SELECT CompanyName FROM dbo.Stock WHERE StockId=1"))
    rec.check("DEP-07", G, "No view or function reads the system clock (reproducible evaluation)", 0,
        lambda: scalar(c, "SELECT COUNT(*) FROM sys.sql_modules m JOIN sys.objects o ON o.object_id=m.object_id WHERE o.type IN('V','IF','FN','TF') AND o.is_ms_shipped=0 AND (m.definition LIKE '%SYSUTCDATETIME(%' OR m.definition LIKE '%GETDATE(%' OR m.definition LIKE '%GETUTCDATE(%' OR m.definition LIKE '%SYSDATETIME(%' OR m.definition LIKE '%SYSDATETIMEOFFSET(%' OR m.definition LIKE '%CURRENT_TIMESTAMP%')"))
    rec.check("DEP-08", G, "Deployment script has no hard-coded private filesystem path or credential", [],
        lambda: [m for m in re.findall(r"(?i)([A-Z]:\\[^\s'\"]+|password\s*=|pwd\s*=)", SQL_AIO.read_text(encoding='utf-8-sig'))])
    # re-deploy onto the same database: idempotent, nothing changes
    before = snapshot(db)
    def redeploy():
        name, rc, out = deploy_v2("x", keep_name=db)
        return (rc, snapshot(db) == before)
    rec.check("DEP-09", G, "Re-running the deployment on a deployed database exits 0 and changes no row", (0, True), redeploy)
    # refuse unrelated database
    def refuse_unrelated():
        n = new_db_name("unrel"); cm = connect("master")
        try:
            run(cm, f"CREATE DATABASE [{n}]"); cu = connect(n); run(cu, "CREATE TABLE dbo.Mine(x int); INSERT dbo.Mine VALUES(42)"); cu.close()
            _, rc, out = deploy_v2("x", keep_name=n)
            cu = connect(n); r = (rc != 0, scalar(cu, "SELECT COUNT(*) FROM sys.tables"), scalar(cu, "SELECT x FROM dbo.Mine"),
                                   "khong thuoc MarketLab 2.0" in out); cu.close(); return r
        finally:
            run(cm, f"IF DB_ID(N'{n}') IS NOT NULL BEGIN ALTER DATABASE [{n}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{n}]; END"); cm.close()
    rec.check("DEP-10", G, "Deployment REFUSES an unrelated populated database and leaves it untouched", (True, 1, 42, True), refuse_unrelated)
    def refuse_v1():
        n = new_db_name("v1mark"); cm = connect("master")
        try:
            run(cm, f"CREATE DATABASE [{n}]"); cu = connect(n)
            run(cu, "CREATE TABLE dbo.Market(MarketId int); EXEC sys.sp_addextendedproperty @name=N'MarketLabSchema',@value=N'1.0'"); cu.close()
            _, rc, out = deploy_v2("x", keep_name=n)
            cu = connect(n); r = (rc != 0, scalar(cu, "SELECT COUNT(*) FROM sys.tables"), "V1_to_V2" in out); cu.close(); return r
        finally:
            run(cm, f"IF DB_ID(N'{n}') IS NOT NULL BEGIN ALTER DATABASE [{n}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{n}]; END"); cm.close()
    rec.check("DEP-11", G, "Deployment refuses a MarketLab 1.0 database and points to the migration script", (True, 1, True), refuse_v1)
    c.close()

    # ------------------------------------------------------------------ integrity
    G = "INT"
    neg(rec, db, "INT-01", "PK rejects duplicate Market", "INSERT dbo.Market SELECT TOP(1) * FROM dbo.Market", 2627)
    neg(rec, db, "INT-02", "UNIQUE rejects duplicate MarketCode", "INSERT dbo.Market VALUES(90001,'DEMO',N'x','VND')", 2627)
    neg(rec, db, "INT-03", "Ticker unique WITHIN a market", "INSERT dbo.Stock(StockId,MarketId,Ticker,IsSynthetic) VALUES(90001,1,'DEMO01',1)", 2627)
    def same_ticker_other_market():
        with Tx(db) as c:
            run(c, STK2.replace("'ZZ01'", "'DEMO01'"))
            return scalar(c, "SELECT COUNT(*) FROM dbo.Stock WHERE Ticker='DEMO01'")
    rec.check("INT-04", G, "The same ticker string is legal in a DIFFERENT market (identity = market+ticker)", 2, same_ticker_other_market)
    neg(rec, db, "INT-05", "FK rejects unknown industry", "INSERT dbo.Stock(StockId,MarketId,Ticker,IndustryId) VALUES(90001,1,'ZZ',999999)", 547)
    neg(rec, db, "INT-06", "NOT NULL rejects missing industry name", "INSERT dbo.Industry VALUES(90001,'ZZ',NULL,N'x')", 515)
    def null_meta():
        with Tx(db) as c:
            run(c, "INSERT dbo.Stock(StockId,MarketId,Ticker,IsSynthetic) VALUES(90001,1,'ZZNULL',1)")
            return tuple(rows(c, "SELECT CompanyName,IndustryId FROM dbo.Stock WHERE StockId=90001")[0])
    rec.check("INT-07", G, "Unknown company/industry stay NULL (never fabricated)", (None, None), null_meta)
    neg(rec, db, "INT-08", "CHECK rejects non-positive price", "UPDATE dbo.DailyPrice SET OpenPrice=0,HighPrice=0,LowPrice=0,ClosePrice=0 WHERE DatasetId=1 AND StockId=1 AND TradeDate='2025-01-02'", 547)
    neg(rec, db, "INT-09", "CHECK rejects High < Low", "UPDATE dbo.DailyPrice SET HighPrice=LowPrice/2 WHERE DatasetId=1 AND StockId=1 AND TradeDate='2025-01-02'", 547)
    neg(rec, db, "INT-10", "CHECK rejects negative volume", "UPDATE dbo.DailyPrice SET Volume=-1 WHERE DatasetId=1 AND StockId=1 AND TradeDate='2025-01-02'", 547)
    neg(rec, db, "INT-11", "PK rejects a second price for (dataset,stock,date)", "INSERT dbo.DailyPrice SELECT * FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=1 AND TradeDate='2025-01-02'", 2627)
    SETUP_OPEN = "INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'MANUAL_ENTRY',N't');"
    neg(rec, db, "INT-12", "FK rejects a date outside the dataset calendar", SETUP_OPEN + "INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) SELECT 3,1,'1900-01-01',10,11,9,10,0,MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3", 547)
    neg(rec, db, "INT-13", "Trigger rejects a price dated after ObservedThrough (calendar day 2025-02-20 exists)", SETUP_OPEN + "INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) SELECT 3,1,'2025-02-20',10,11,9,10,0,MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3", 51001)
    neg(rec, db, "INT-14", "Trigger rejects a price whose stock belongs to another market than the dataset", STK2 + SETUP_OPEN + "INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) SELECT 3,90001,'2025-01-02',10,11,9,10,0,MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3", 51001)
    neg(rec, db, "INT-15", "Trigger rejects a non-synthetic stock inside a synthetic dataset", "INSERT dbo.Stock(StockId,MarketId,Ticker,IsSynthetic) VALUES(90001,1,'ZZREAL',0);" + SETUP_OPEN + "INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) SELECT 3,90001,'2025-01-02',10,11,9,10,0,MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3", 51001)
    neg(rec, db, "INT-16", "Trigger rejects inserting a price into a CLOSED (sealed) batch", SETUP_OPEN + "UPDATE dbo.ImportBatch SET Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE DatasetId=3;INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) SELECT 3,1,'2025-01-02',10,11,9,10,0,MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3", 51044)
    neg(rec, db, "INT-17", "Composite FK: a price cannot cite a batch of ANOTHER dataset", "INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) VALUES(3,1,'2025-01-02',10,11,9,10,0,1)", 547)
    neg(rec, db, "INT-18", "CHECK rejects probability > 1", "UPDATE dbo.Prediction SET ProbabilityPositive=1.1 WHERE RunId=1 AND StockId=1 AND OriginDate='2025-01-02'", 547)
    neg(rec, db, "INT-19", "CHECK rejects target date <= origin date", "UPDATE dbo.ForecastOrigin SET TargetDate=OriginDate WHERE RunId=1", 547)
    neg(rec, db, "INT-20", "Trigger rejects rewriting a stored target date (single row)", "UPDATE dbo.ForecastOrigin SET TargetDate=DATEADD(day,1,TargetDate) WHERE RunId=3 AND OriginDate='2025-01-02'", 51002)
    def multirow_update_atomic():
        with Tx(db) as c:
            n, _ = attempt(c, "UPDATE dbo.ForecastOrigin SET TargetDate=DATEADD(day,1,TargetDate) WHERE RunId=1")
            return (n, scalar(c, "SELECT COUNT(*) FROM dbo.ForecastOrigin f WHERE RunId=1 AND TargetDate=(SELECT MIN(TradeDate) FROM(SELECT TradeDate,ROW_NUMBER() OVER(ORDER BY TradeDate) rn FROM dbo.TradingDay WHERE DatasetId=1 AND TradeDate>f.OriginDate) q WHERE rn=5)"))
    rec.check("INT-21", G, "Multi-row UPDATE of 17 ForecastOrigin rows is rejected as a whole; all 17 targets still correct", (51002, 17), multirow_update_atomic)
    neg(rec, db, "INT-22", "Trigger rejects an origin on/before ValidationEnd (no look-ahead into training period)", "INSERT dbo.TradingDay VALUES(2,'2024-12-31');INSERT dbo.ForecastOrigin VALUES(3,'2024-12-31','2025-01-08')", 51002)
    neg(rec, db, "INT-23", "Trigger rejects a prediction for a stock of another market", STK2 + "INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(3,90001,'2025-01-02',0.4)", 51002)
    neg(rec, db, "INT-24", "Point-in-time universe: DEMO08 joins only on 2025-02-03, a 2025-01-02 forecast is rejected", "INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(3,8,'2025-01-02',0.4)", 51041)
    neg(rec, db, "INT-25", "Deleting a membership interval that stored forecasts rely on is rejected", "DELETE dbo.IndexMembership WHERE IndexId=2 AND StockId=7", 51043)
    neg(rec, db, "INT-26", "Shrinking a membership interval below stored forecasts is rejected", "UPDATE dbo.IndexMembership SET ValidTo='2025-01-10' WHERE IndexId=2 AND StockId=1", 51043)
    neg(rec, db, "INT-27", "Extending a membership interval (no overlap) is allowed", "UPDATE dbo.IndexMembership SET ValidTo='2025-02-10' WHERE IndexId=2 AND StockId=7", None)
    neg(rec, db, "INT-28", "Overlapping membership interval (single row) is rejected", "INSERT dbo.IndexMembership VALUES(1,1,'2025-02-01','2025-03-31',N't')", 51004)
    neg(rec, db, "INT-29", "Two NEW overlapping intervals inside ONE multi-row INSERT are rejected", "INSERT dbo.IndexMembership VALUES(2,1,'2025-03-01','2025-03-10',N't'),(2,1,'2025-03-05','2025-03-20',N't')", 51004)
    neg(rec, db, "INT-30", "Adjacent (touching, non-overlapping) intervals are allowed", "INSERT dbo.IndexMembership VALUES(2,7,'2025-02-01','2025-02-02',N't')", None)
    neg(rec, db, "INT-31", "Membership of a stock from another market is rejected", STK2 + "INSERT dbo.IndexMembership VALUES(1,90001,'2025-03-01','2025-03-31',N't')", 51003)
    neg(rec, db, "INT-32", "Stored forecasts are append-only: UPDATE is rejected", "UPDATE dbo.Prediction SET ProbabilityPositive=0.3 WHERE RunId=3 AND StockId=1 AND OriginDate='2025-01-03'", 51040)
    neg(rec, db, "INT-33", "An UPDATE that touches 0 prediction rows does not fire the immutability error", "UPDATE dbo.Prediction SET ProbabilityPositive=0.3 WHERE RunId=-1", None)
    neg(rec, db, "INT-34", "Run configuration is frozen once forecasts exist", "UPDATE dbo.ModelRun SET Threshold=0.6 WHERE RunId=1", 51006)
    neg(rec, db, "INT-35", "Run class must match dataset kind", "INSERT dbo.ModelRun VALUES(90001,'ZZ',1,3,1,'2022-01-01','2023-12-31','2024-12-31',NULL,0.5,'RETROSPECTIVE_OOS',N'x',NULL)", 51005)
    neg(rec, db, "INT-36", "Dataset semantics frozen once used (ObservedThrough)", "UPDATE dbo.Dataset SET ObservedThrough='2025-03-01' WHERE DatasetId=1", 51007)
    neg(rec, db, "INT-36b", "Dataset code frozen once used (V1 defect B-17: a rename was accepted)", "UPDATE dbo.Dataset SET DatasetCode='RENAMED_X' WHERE DatasetId=1", 51007)
    neg(rec, db, "INT-37","Universe index frozen once a run exists", "UPDATE dbo.Dataset SET UniverseIndexId=1 WHERE DatasetId=2", 51007)
    neg(rec, db, "INT-38", "Universe index may be assigned while no run exists", "UPDATE dbo.Dataset SET UniverseIndexId=2 WHERE DatasetId=3", None)
    neg(rec, db, "INT-39", "A stock that already has prices cannot change market", MK + "UPDATE dbo.Stock SET MarketId=90001 WHERE StockId=1", 51008)
    neg(rec, db, "INT-40", "Target definition frozen once used", "UPDATE dbo.TargetDefinition SET HorizonSessions=HorizonSessions+1", 51009)
    neg(rec, db, "INT-41", "Calendar insert that would change a stored horizon is rejected", "INSERT dbo.TradingDay VALUES(1,'2025-01-04')", 51022)
    neg(rec, db, "INT-42", "Calendar edit of a dataset with no forecasts is allowed", "INSERT dbo.TradingDay VALUES(3,'2025-03-03')", None)
    neg(rec, db, "INT-43", "CHECK: a synthetic dataset must carry rights SYNTHETIC_OWN", "UPDATE dbo.Dataset SET RightsStatus='WITHHELD_RIGHTS_UNESTABLISHED' WHERE DatasetId=3", 547)
    neg(rec, db, "INT-44", "CHECK: REAL_PRIVATE data may never be labelled SYNTHETIC_OWN", "INSERT dbo.Dataset(DatasetId,DatasetCode,MarketId,DataKind,PriceBasis,PriceUnit,ObservedThrough,ManifestPath,ProvenanceNote,RightsStatus) VALUES(90001,'ZZ',1,'REAL_PRIVATE','SOURCE_CLOSE',N'u','2025-01-01','m',N'p','SYNTHETIC_OWN')", 547)
    neg(rec, db, "INT-45", "CHECK: CLOSED batch counters must reconcile (received = accepted + present + rejected)", "INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,RowsReceived,RowsAccepted,Status,FinishedAt) VALUES(3,'MANUAL_ENTRY',N'x',5,1,'CLOSED',SYSUTCDATETIME())", 547)
    neg(rec, db, "INT-46", "CHECK: a FAILED batch must state a reason", "INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,Status,FinishedAt) VALUES(3,'MANUAL_ENTRY',N'x','FAILED',SYSUTCDATETIME())", 547)
    neg(rec, db, "INT-47", "CHECK: a CSV batch must carry a checksum", "INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'CSV_STAGING',N'x')", 547)
    neg(rec, db, "INT-48", "CHECK: checksum must be 64 lowercase hex characters", "INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256) VALUES(3,'CSV_STAGING',N'x','ZZ')", 547)
    neg(rec, db, "INT-49", "A CLOSED ledger row is immutable", "UPDATE dbo.ImportBatch SET SourceLabel=N'changed' WHERE BatchId=1", 51045)
    neg(rec, db, "INT-50", "Ledger rows are never deleted", SETUP_OPEN + "DELETE dbo.ImportBatch WHERE DatasetId=3", 51046)
    h64 = "a" * 64
    neg(rec, db, "INT-51", "The same source checksum cannot be registered twice for one dataset", f"INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256) VALUES(3,'CSV_STAGING',N'x','{h64}'),(3,'CSV_STAGING',N'y','{h64}')", 2601)
    neg(rec, db, "INT-52", "At most one OPEN manual batch per dataset", SETUP_OPEN + "INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'MANUAL_ENTRY',N'again')", 2601)
    def multirow_insert_atomic():
        with Tx(db) as c:
            run(c, SETUP_OPEN)
            n, _ = attempt(c, "DECLARE @b int=(SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3);INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) VALUES(3,1,'2025-01-02',10,11,9,10,5,@b),(3,2,'2025-01-02',10,9,9,10,5,@b)")
            return (n, scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"))
    rec.check("INT-53", G, "A multi-row INSERT with one invalid row inserts NOTHING (statement atomicity)", (547, 0), multirow_insert_atomic)
    def db_unchanged():
        return snapshot(db) == before
    rec.check("INT-99", G, "After every negative test the database is byte-for-byte unchanged (13+3 tables, all columns)", True, db_unchanged)
