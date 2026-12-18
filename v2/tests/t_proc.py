"""Stored-procedure tests: validation, idempotency, provenance, transaction contract (own transaction vs caller savepoint)."""
from __future__ import annotations
from common import *
from t_integrity import Tx, snapshot

G = "PROC"
RUN = "INSERT dbo.ModelRun VALUES(90001,'SCN_A',1,3,1,'2022-01-01','2023-12-31','2024-12-31',NULL,0.5,'SYNTHETIC_TEST',N'scenario',NULL);"
INS = "EXEC dbo.usp_InsertDailyPrice @DatasetId=3,@StockId=?,@TradeDate=?,@OpenPrice=?,@HighPrice=?,@LowPrice=?,@ClosePrice=?,@Volume=?"

def ins(c, s=1, d="2025-01-02", o=10, h=11, l=9, cl=10, v=100, extra=""):
    sql = f"EXEC dbo.usp_InsertDailyPrice @DatasetId=3,@StockId={s},@TradeDate='{d}',@OpenPrice={o},@HighPrice={h},@LowPrice={l},@ClosePrice={cl},@Volume={v}{extra}"
    return attempt(c, sql)[0]

def target_of(c, ds, origin, n=5):
    return str(scalar(c, "SELECT TradeDate FROM(SELECT TradeDate,ROW_NUMBER() OVER(ORDER BY TradeDate) rn FROM dbo.TradingDay WHERE DatasetId=? AND TradeDate>?) q WHERE rn=?", ds, origin, n))

def run_all(rec: Recorder, ctx: dict):
    db = ctx["db"]; before = snapshot(db)

    def t_new():
        with Tx(db) as c:
            n = ins(c)
            return (n, scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"),
                    tuple(rows(c, "SELECT SourceKind,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent FROM dbo.ImportBatch WHERE DatasetId=3")[0]))
    rec.check("PROC-01", G, "usp_InsertDailyPrice: new price lands in the standing MANUAL_ENTRY batch (created on first use, still OPEN)", (None, 1, ("MANUAL_ENTRY", "OPEN", 1, 1, 0)), t_new)
    def t_repeat():
        with Tx(db) as c:
            ins(c); n = ins(c)
            return (n, scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), tuple(rows(c, "SELECT RowsReceived,RowsAccepted,RowsAlreadyPresent FROM dbo.ImportBatch WHERE DatasetId=3")[0]),
                    scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3"))
    rec.check("PROC-02", G, "Identical repeat is an idempotent no-op counted as AlreadyPresent (1 row, 1 batch)", (None, 1, (2, 1, 1), 1), t_repeat)
    def t_conflict():
        with Tx(db) as c:
            ins(c); n = ins(c, cl=10.5)
            return (n, float(scalar(c, "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=1")), scalar(c, "SELECT COUNT(*) FROM dbo.PriceCorrectionLog"))
    rec.check("PROC-03", G, "Conflicting repeat without @AllowUpdate is rejected (51012); stored value and log untouched", (51012, 10.0, 0), t_conflict)
    def t_noreason():
        with Tx(db) as c:
            ins(c); n = ins(c, cl=10.5, extra=",@AllowUpdate=1"); n2 = ins(c, cl=10.5, extra=",@AllowUpdate=1,@Reason=N'   '")
            return (n, n2, float(scalar(c, "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=1")))
    rec.check("PROC-04", G, "A correction needs a non-blank @Reason (51055, also for whitespace)", (51055, 51055, 10.0), t_noreason)
    def t_correct():
        with Tx(db) as c:
            ins(c); n = ins(c, cl=10.5, extra=",@AllowUpdate=1,@Reason=N'Sua loi nhap tay'")
            return (n, float(scalar(c, "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=1")),
                    tuple(rows(c, "SELECT CAST(OldClose AS float),CAST(NewClose AS float),Reason FROM dbo.PriceCorrectionLog")[0]))
    rec.check("PROC-05", G, "Authorised correction updates the price AND writes old/new/reason to PriceCorrectionLog", (None, 10.5, (10.0, 10.5, "Sua loi nhap tay")), t_correct)
    def log_locked(stmt):
        def fn():
            with Tx(db) as c:
                ins(c); ins(c, cl=10.5, extra=",@AllowUpdate=1,@Reason=N'x'")
                return attempt(c, stmt)[0]
        return fn
    rec.check("PROC-06a", G, "PriceCorrectionLog is append-only: UPDATE rejected (51047)", 51047, log_locked("UPDATE dbo.PriceCorrectionLog SET Reason=N'doi'"))
    rec.check("PROC-06b", G, "PriceCorrectionLog is append-only: DELETE rejected (51047)", 51047, log_locked("DELETE dbo.PriceCorrectionLog"))
    bad = {"high<low": dict(h=8), "zero open": dict(o=0), "negative close": dict(cl=-1), "low>open": dict(l=10.5, h=11), "negative volume": dict(v=-1), "high<close": dict(h=9.5, cl=10, l=9, o=9.2)}
    def t_invalid():
        out = {}
        with Tx(db) as c:
            for k, kw in bad.items():
                out[k] = (ins(c, **kw), scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3"))
            out["null"] = (attempt(c, "EXEC dbo.usp_InsertDailyPrice 3,1,'2025-01-02',NULL,11,9,10,100")[0],)
        return out
    rec.check("PROC-07", G, "Invalid OHLCV (6 shapes + NULL) rejected with 51010; no price and no batch created", {**{k: (51010, 0, 0) for k in bad}, "null": (51010,)}, t_invalid)
    def t_dates():
        with Tx(db) as c:
            return (ins(c, d="2025-01-04"), ins(c, d="2025-02-20"), ins(c, s=99999), attempt(c, "EXEC dbo.usp_InsertDailyPrice 99,1,'2025-01-02',10,11,9,10,1")[0])
    rec.check("PROC-08", G, "Weekend (not in calendar) 51011; beyond ObservedThrough 51001; unknown stock/dataset 51014", (51011, 51001, 51014, 51014), t_dates)
    def t_market():
        with Tx(db) as c:
            run(c, "INSERT dbo.Market VALUES(90001,'T90001',N'Test market','VND');INSERT dbo.Stock(StockId,MarketId,Ticker,IsSynthetic) VALUES(90001,90001,'ZZ01',1);")
            return (ins(c, s=90001), XACT_STATE(c))
    def XACT_STATE(c): return scalar(c, "SELECT XACT_STATE()")
    rec.check("PROC-09", G, "A stock of another market is rejected 51001 as a RECOVERABLE error (transaction still usable)", (51001, 1), t_market)
    def t_batch():
        with Tx(db) as c:
            ins(c)
            other = scalar(c, "SELECT MIN(BatchId) FROM dbo.ImportBatch WHERE DatasetId=1")
            a = ins(c, s=2, extra=f",@BatchId={other}")
            run(c, "UPDATE dbo.ImportBatch SET Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE DatasetId=3")
            b = ins(c, s=3, extra=f",@BatchId={scalar(c, 'SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3')}")
            return (a, b)
    rec.check("PROC-10", G, "Citing a batch of another dataset, or a CLOSED batch, is rejected 51044", (51044, 51044), t_batch)
    def t_new_batch_after_close():
        with Tx(db) as c:
            ins(c); run(c, "UPDATE dbo.ImportBatch SET Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE DatasetId=3")
            n = ins(c, s=2)
            return (n, scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3"), scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3 AND Status='OPEN'"))
    rec.check("PROC-11", G, "After the standing batch is closed the next manual insert opens a NEW batch (never writes into a sealed one)", (None, 2, 1), t_new_batch_after_close)
    # ---- transaction contract
    def t_savepoint_insert():
        with Tx(db) as c:
            ins(c, s=1)                      # caller work A
            n = ins(c, s=1, cl=10.5)         # conflict raised INSIDE the procedure's savepoint scope (after the savepoint)
            st = XACT_STATE(c); a_there = scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=1")
            ins(c, s=2)                      # transaction still usable: caller continues
            both = scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")
        return (n, st, a_there, both)
    rec.check("PROC-12", G, "Caller transaction + procedure failure: only the procedure's work is undone, caller work A survives, XACT_STATE()=1, caller continues", (51012, 1, 1, 2), t_savepoint_insert)
    def t_caller_rollback():
        with Tx(db) as c:
            ins(c)
        return scalar(connect(db), "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")
    rec.check("PROC-13", G, "A caller ROLLBACK removes the procedure's committed-looking work (nested tran semantics: inner COMMIT is not durable)", 0, t_caller_rollback)
    def t_own_tx_failure():
        c = connect(db)   # autocommit: @@TRANCOUNT=0 -> the procedure owns its transaction
        try:
            n = attempt(c, "EXEC dbo.usp_AddPrediction 3,1,'2025-01-03',?,0.9", target_of(c, 2, "2025-01-03"))[0]   # row exists with another probability
            return (n, scalar(c, "SELECT @@TRANCOUNT"), snapshot(db) == before)
        finally:
            c.close()
    rec.check("PROC-14", G, "Own-transaction path: a failing usp_AddPrediction leaves NO residue (no orphan ForecastOrigin), @@TRANCOUNT=0", (51015, 0, True), t_own_tx_failure)
    def new_run(c): run(c, RUN)
    def t_add():
        with Tx(db) as c:
            new_run(c); tg = target_of(c, 3, "2025-01-02")
            n1 = attempt(c, "EXEC dbo.usp_AddPrediction 90001,1,'2025-01-02',?,0.62", tg)[0]
            n2 = attempt(c, "EXEC dbo.usp_AddPrediction 90001,1,'2025-01-02',?,0.62", tg)[0]       # identical repeat
            return (n1, n2, scalar(c, "SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=90001"), scalar(c, "SELECT COUNT(*) FROM dbo.ForecastOrigin WHERE RunId=90001"), tg)
    rec.check("PROC-15", G, "usp_AddPrediction: creates origin+prediction; identical repeat is a no-op (1 prediction, 1 origin); target is the 5th session", (None, None, 1, 1, "2025-01-09"), t_add)
    def t_add_errors():
        with Tx(db) as c:
            new_run(c); tg = target_of(c, 3, "2025-01-02")
            attempt(c, "EXEC dbo.usp_AddPrediction 90001,1,'2025-01-02',?,0.62", tg)
            r = {"different probability": attempt(c, "EXEC dbo.usp_AddPrediction 90001,1,'2025-01-02',?,0.70", tg)[0],
                 "wrong target": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2025-01-02','2025-01-08',0.5")[0],
                 "target<=origin": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2025-01-02','2025-01-02',0.5")[0],
                 "p>1": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2025-01-02',?,1.0000001", tg)[0],
                 "p<0": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2025-01-02',?,-0.1", tg)[0],
                 "p NULL": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2025-01-02',?,NULL", tg)[0],
                 "origin in training period": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2024-12-31','2025-01-08',0.5")[0],
                 "origin not a session": attempt(c, "EXEC dbo.usp_AddPrediction 90001,2,'2025-01-04','2025-01-10',0.5")[0],
                 "unknown run": attempt(c, "EXEC dbo.usp_AddPrediction 777,2,'2025-01-02',?,0.5", tg)[0],
                 "unknown stock": attempt(c, "EXEC dbo.usp_AddPrediction 90001,777,'2025-01-02',?,0.5", tg)[0]}
            r["state"] = XACT_STATE(c); r["origins"] = scalar(c, "SELECT COUNT(*) FROM dbo.ForecastOrigin WHERE RunId=90001"); r["preds"] = scalar(c, "SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=90001")
            return r
    rec.check("PROC-16", G, "usp_AddPrediction rejects 10 invalid shapes with the right code; transaction stays usable and only the first valid forecast exists",
        {"different probability": 51015, "wrong target": 51002, "target<=origin": 51013, "p>1": 51013, "p<0": 51013, "p NULL": 51013, "origin in training period": 51002,
         "origin not a session": 51002, "unknown run": 51014, "unknown stock": 51014, "state": 1, "origins": 1, "preds": 1}, t_add_errors)
    def t_pit_recoverable():
        with Tx(db) as c:
            tg = target_of(c, 2, "2025-01-20")
            n = attempt(c, "EXEC dbo.usp_AddPrediction 3,5,'2025-01-20',?,0.4", tg)[0]       # stock 5 is outside DEMOPIT on 01-18..02-02
            return (n, XACT_STATE(c), scalar(c, "SELECT COUNT(*) FROM dbo.ForecastOrigin WHERE RunId=3 AND OriginDate='2025-01-20'"))
    rec.check("PROC-17", G, "Point-in-time rule via the procedure: non-member stock rejected 51041 RECOVERABLY (state 1), no orphan origin", (51041, 1, 1), t_pit_recoverable)
    def probe(setup, body):
        """ONE batch: caller opens a transaction, does prior work, runs `body` inside TRY...CATCH and reports the transaction state seen in the CATCH."""
        sql = f"""SET NOCOUNT ON; {setup} DECLARE @err int,@st int,@vis int;
        BEGIN TRAN; INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'MANUAL_ENTRY',N'prior work');
        BEGIN TRY {body} END TRY
        BEGIN CATCH SET @err=ERROR_NUMBER(); SET @st=XACT_STATE(); IF @st=1 SET @vis=(SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3); END CATCH
        IF @@TRANCOUNT>0 ROLLBACK; SELECT @err,@st,@vis;"""
        c = connect(db)
        try:
            r = rows(c, sql)[0]; return (r[0], r[1], r[2])
        finally:
            c.close()
    rec.check("PROC-17b", G, "Caller TRY/CATCH, procedure-raised error (XACT_ABORT OFF): state 1 and the caller's earlier work is still visible", (51010, 1, 1),
        lambda: probe("", "EXEC dbo.usp_InsertDailyPrice 3,1,'2025-01-02',0,1,1,1,1;"))
    rec.check("PROC-18", G, "Contrast: the SAME business rule enforced by the TRIGGER (raw INSERT) leaves the caller transaction DOOMED (XACT_STATE -1, nothing readable)", (51041, -1, None),
        lambda: probe("", "INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(3,5,'2025-01-20',0.4);"))
    rec.check("PROC-18b", G, "Without TRY/CATCH a trigger error rolls back the WHOLE caller transaction (prior work gone, @@TRANCOUNT 0)", (51045, 0, 0),
        lambda: (lambda c: (lambda out: (out, scalar(c, "SELECT @@TRANCOUNT"), scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3")))(
            (run(c, "BEGIN TRAN; INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'MANUAL_ENTRY',N'prior');"), attempt(c, "UPDATE dbo.ImportBatch SET SourceLabel=N'q' WHERE DatasetId=1")[0])[1]))(connect(db)))
    PROC = lambda ab: f"""EXEC(N'CREATE OR ALTER PROCEDURE dbo.zz_tmp AS BEGIN SET XACT_ABORT {ab}; SAVE TRANSACTION sp;
        BEGIN TRY INSERT dbo.Market VALUES(90009,''T90009'',N''x'',''VND''); INSERT dbo.Market VALUES(90009,''T90009'',N''x'',''VND''); END TRY
        BEGIN CATCH IF XACT_STATE()=1 ROLLBACK TRANSACTION sp; THROW; END CATCH END'); """
    def abort_case(ab):
        def fn():
            c = connect(db)
            try:
                run(c, PROC(ab).rstrip("; ")); r = probe_on(c, "EXEC dbo.zz_tmp;")
                return r
            finally:
                try: run(c, "IF @@TRANCOUNT>0 ROLLBACK; DROP PROCEDURE IF EXISTS dbo.zz_tmp")
                finally: c.close()
        return fn
    def probe_on(c, body):
        sql = f"""SET NOCOUNT ON; DECLARE @err int,@st int,@vis int;
        BEGIN TRAN; INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'MANUAL_ENTRY',N'prior work');
        BEGIN TRY {body} END TRY
        BEGIN CATCH SET @err=ERROR_NUMBER(); SET @st=XACT_STATE(); IF @st=1 SET @vis=(SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3)+(SELECT COUNT(*) FROM dbo.Market WHERE MarketId=90009)*100; END CATCH
        IF @@TRANCOUNT>0 ROLLBACK; SELECT @err,@st,@vis;"""
        r = rows(c, sql)[0]; return (r[0], r[1], r[2])
    rec.check("PROC-19", G, "Experiment: a procedure with XACT_ABORT ON, called inside a caller transaction: duplicate-key error leaves the caller DOOMED (-1); the savepoint rollback never ran",
        (2627, -1, None), abort_case("ON"))
    rec.check("PROC-20", G, "Counterpart XACT_ABORT OFF: error 2627, state 1; the procedure's own insert was rolled back to its savepoint, caller's prior work (1 batch) kept",
        (2627, 1, 1), abort_case("OFF"))
    def t_perm_params():
        c = connect(db)
        return (attempt(c, "EXEC dbo.usp_GetModelPerformance 'demo_baseline',1,5,'20250301','20250101','20250219'")[0],
                attempt(c, "EXEC dbo.usp_GetModelPerformance 'demo_baseline',1,5,'20250101','20250301',NULL")[0],
                attempt(c, "EXEC dbo.usp_GetModelPerformance 'demo_baseline',1,0,'20250101','20250301','20250219'")[0])
    rec.check("PROC-21", G, "usp_GetModelPerformance rejects inverted range, NULL AsOf and horizon 0 with 51016", (51016, 51016, 51016), t_perm_params)
    rec.check("PROC-99", G, "Procedure tests left the database unchanged", True, lambda: snapshot(db) == before)
