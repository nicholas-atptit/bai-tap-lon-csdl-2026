"""CSV-staging import pipeline: acceptance, every rejection reason, duplicates, conflicts, checksum guard, durable ledger.
Runs in its OWN scratch database because usp_ImportDailyPrices commits (a durable ledger is its contract)."""
from __future__ import annotations
import hashlib, uuid
from common import *

G = "IMP"
H = lambda s: hashlib.sha256(s.encode()).hexdigest()

def stage(c, rowsl):
    """rowsl: list of 7-tuples (ticker,date,o,h,l,c,v) as TEXT exactly as a CSV reader would hand them over."""
    k = str(uuid.uuid4())
    for i, r in enumerate(rowsl, 1):
        run(c, "INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES(?,?,?,?,?,?,?,?,?)", k, i, *r)
    return k

def imp(c, rowsl, label="t.csv", sha=None, on_reject="ABORT", ds=3):
    k = stage(c, rowsl); sha = sha or H(label + str(uuid.uuid4()))
    n, msg = attempt(c, "EXEC dbo.usp_ImportDailyPrices ?,?,?,?,?", ds, k, label, sha, on_reject)
    bid = scalar(c, "SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=?", ds)
    return n, bid, sha, k

GOOD = [("DEMO01", "2025-01-02", "10", "11", "9", "10.5", "1000"), ("DEMO02", "2025-01-02", "20", "21", "19", "20.5", "2000"),
        ("DEMO01", "2025-01-03", "10.5", "12", "10", "11", "1500"), ("DEMO02", "2025-01-03", "20.5", "22", "20", "21", "2500")]

def run_all(rec: Recorder, ctx: dict):
    name, rc, out = deploy_v2("imp")
    c = connect(name)
    try:
        n_prices = lambda: scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")
        n_batches = lambda: scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3")
        # ---------------------------------------------------------------- happy path
        def happy():
            n, bid, sha, k = imp(c, GOOD, "good.csv")
            b = rows(c, "SELECT Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected,SourceKind,CASE WHEN FinishedAt IS NOT NULL THEN 1 ELSE 0 END FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]
            return (n, tuple(b), n_prices(), scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE BatchId=?", bid), scalar(c, "SELECT COUNT(*) FROM stg.DailyPriceImport WHERE StageKey=?", k))
        rec.check("IMP-01", G, "Valid file: batch CLOSED with counters 4/4/0/0, 4 prices stamped with that BatchId, staging rows consumed", (None, ("CLOSED", 4, 4, 0, 0, "CSV_STAGING", 1), 4, 4, 0), happy)
        rec.check("IMP-02", G, "Ledger reconciles with the data for every batch (vw_ImportBatchSummary.LedgerMatchesData)", 0,
            lambda: scalar(c, "SELECT COUNT(*) FROM dbo.vw_ImportBatchSummary WHERE LedgerMatchesData=0"))
        # ---------------------------------------------------------------- idempotency / duplicates
        def same_content_new_sha():
            b0 = n_batches(); n, bid, _, _ = imp(c, GOOD, "again.csv")      # identical rows, different file checksum
            return (n, tuple(rows(c, "SELECT Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]), n_prices(), n_batches() - b0)
        rec.check("IMP-03", G, "Re-importing identical rows from a differently-checksummed file is idempotent: all 4 AlreadyPresent, 0 new rows", (None, ("CLOSED", 4, 0, 4, 0), 4, 1), same_content_new_sha)
        def same_sha():
            sha = H("fixed-source"); imp(c, [("DEMO03", "2025-01-02", "5", "6", "4", "5", "1")], "f1.csv", sha=sha)
            b0, p0 = n_batches(), n_prices()
            n, bid, _, _ = imp(c, [("DEMO03", "2025-01-03", "5", "6", "4", "5", "1")], "f2.csv", sha=sha)
            b = rows(c, "SELECT Status,CASE WHEN FailureReason IS NOT NULL THEN 1 ELSE 0 END FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]
            return (n, tuple(b), n_prices() - p0, n_batches() - b0)
        rec.check("IMP-04", G, "The same SHA-256 cannot be imported twice into one dataset: error 51052, nothing loaded, the refused attempt is itself recorded as FAILED", (51052, ("FAILED", 1), 0, 1), same_sha)
        def failed_does_not_block():
            sha = H("retry-source")
            n1, b1, _, _ = imp(c, [("NOPE", "2025-01-06", "5", "6", "4", "5", "1")], "r1.csv", sha=sha)                 # fails: unknown ticker
            n2, b2, _, _ = imp(c, [("DEMO04", "2025-01-06", "5", "6", "4", "5", "1")], "r1_fixed.csv", sha=sha)         # same checksum string, fixed content
            return (n1, n2, scalar(c, "SELECT Status FROM dbo.ImportBatch WHERE BatchId=?", b1), scalar(c, "SELECT Status FROM dbo.ImportBatch WHERE BatchId=?", b2))
        rec.check("IMP-05", G, "A FAILED attempt does not block a later successful import of the same checksum", (51053, None, "FAILED", "CLOSED"), failed_does_not_block)
        # ---------------------------------------------------------------- every rejection reason
        BAD = [("DEMO01", "2025-01-06", "10", "11", "9", "10", "100"),        # 1 valid
               ("ZZZZ99", "2025-01-06", "10", "11", "9", "10", "100"),        # 2 UNKNOWN_TICKER
               ("DEMO01", "06/01/2025", "10", "11", "9", "10", "100"),        # 3 BAD_DATE
               ("DEMO02", "2025-01-06", "abc", "11", "9", "10", "100"),       # 4 BAD_NUMBER (text)
               ("DEMO03", "2025-01-06", "10.1234567", "11", "9", "10", "100"),# 5 BAD_NUMBER (>6 decimals, would be silently rounded)
               ("DEMO04", "2025-01-06", "10", "11", "9", "10", "-5"),         # 6 NEGATIVE_VOLUME
               ("DEMO05", "2025-01-06", "10", "9", "11", "10", "100"),        # 7 OHLC_INVALID (high<low)
               ("DEMO06", "2025-01-04", "10", "11", "9", "10", "100"),        # 8 NOT_TRADING_DAY (Saturday)
               ("DEMO07", "2025-02-20", "10", "11", "9", "10", "100"),        # 9 BEYOND_OBSERVED
               ("DEMO08", "2025-01-06", "0", "11", "9", "10", "100"),         # 10 OHLC_INVALID (zero price)
               ("DEMO08", "2025-01-06", "1,5", "11", "9", "10", "100"),       # 11 BAD_NUMBER (decimal comma)
               ("DEMO08", "2025-01-06", "10", "11", "9", "10", "100.5")]      # 12 BAD_NUMBER (fractional volume)
        EXP = {2: "UNKNOWN_TICKER", 3: "BAD_DATE", 4: "BAD_NUMBER", 5: "BAD_NUMBER", 6: "NEGATIVE_VOLUME", 7: "OHLC_INVALID", 8: "NOT_TRADING_DAY", 9: "BEYOND_OBSERVED",
               10: "OHLC_INVALID", 11: "BAD_NUMBER", 12: "BAD_NUMBER"}
        def abort_mode():
            p0, b0 = n_prices(), n_batches(); n, bid, _, _ = imp(c, BAD, "bad_abort.csv")
            rej = {r[0]: r[1] for r in rows(c, "SELECT RowNumber,ReasonCode FROM dbo.ImportReject WHERE BatchId=?", bid)}
            b = rows(c, "SELECT Status,RowsReceived,RowsAccepted,RowsRejected FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]
            return (n, rej, tuple(b), n_prices() - p0, n_batches() - b0)
        rec.check("IMP-06", G, "ABORT mode: 11 bad rows each get their own reason code; the VALID row is NOT loaded (all-or-nothing); a FAILED ledger row with 11 rejects is committed",
                  (51053, EXP, ("FAILED", 12, 0, 11), 0, 1), abort_mode)
        def skip_mode():
            p0 = n_prices(); n, bid, _, _ = imp(c, BAD, "bad_skip.csv", on_reject="SKIP")
            b = rows(c, "SELECT Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]
            return (n, tuple(b), n_prices() - p0, scalar(c, "SELECT COUNT(*) FROM dbo.ImportReject WHERE BatchId=?", bid), float(scalar(c, "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=1 AND TradeDate='2025-01-06'")))
        rec.check("IMP-07", G, "SKIP mode: only the 1 valid row is loaded, 11 rejects recorded, counters reconcile 12 = 1 + 0 + 11", (None, ("CLOSED", 12, 1, 0, 11), 1, 11, 10.0), skip_mode)
        rec.check("IMP-08", G, "Raw rejected record is kept verbatim for audit", "ZZZZ99|2025-01-06|10|11|9|10|100",
            lambda: scalar(c, "SELECT TOP 1 RawRecord FROM dbo.ImportReject WHERE ReasonCode='UNKNOWN_TICKER' ORDER BY BatchId DESC"))
        # ---------------------------------------------------------------- duplicates and conflicts
        def dup_in_file():
            p0 = n_prices()
            rowsl = [("DEMO05", "2025-01-07", "10", "11", "9", "10", "100"), ("DEMO05", "2025-01-07", "10", "11", "9", "10", "100"),            # exact copy
                     ("DEMO06", "2025-01-07", "10", "11", "9", "10", "100"), ("DEMO06", "2025-01-07", "10", "11", "9", "10.5", "100")]            # conflicting copy
            n, bid, _, _ = imp(c, rowsl, "dups.csv", on_reject="SKIP")
            return (tuple(rows(c, "SELECT RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]), n_prices() - p0,
                    sorted(r[0] for r in rows(c, "SELECT ReasonCode FROM dbo.ImportReject WHERE BatchId=?", bid)), scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=6 AND TradeDate='2025-01-07'"))
        rec.check("IMP-09", G, "In-file duplicates: an exact copy counts AlreadyPresent (1 row stored); a same-key different-value pair rejects BOTH rows (CONFLICT_IN_FILE) and stores neither",
                  ((4, 1, 1, 2), 1, ["CONFLICT_IN_FILE", "CONFLICT_IN_FILE"], 0), dup_in_file)
        def conflict_existing():
            n, bid, _, _ = imp(c, [("DEMO01", "2025-01-02", "10", "11", "9", "10.8", "1000")], "conflict.csv", on_reject="SKIP")       # stored close is 10.5
            return (tuple(rows(c, "SELECT RowsAccepted,RowsAlreadyPresent,RowsRejected FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]),
                    rows(c, "SELECT ReasonCode FROM dbo.ImportReject WHERE BatchId=?", bid)[0][0], float(scalar(c, "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=1 AND TradeDate='2025-01-02'")))
        rec.check("IMP-10", G, "A different value for an existing key is CONFLICT_EXISTING and never overwrites (stored close stays 10.5)", ((0, 0, 1), "CONFLICT_EXISTING", 10.5), conflict_existing)
        def whitespace_and_case():
            n, bid, _, _ = imp(c, [("  DEMO07 ", " 2025-01-08 ", " 10 ", "11 ", " 9", "10", " 100 ")], "ws.csv")
            return (n, tuple(rows(c, "SELECT RowsAccepted FROM dbo.ImportBatch WHERE BatchId=?", bid)[0]))
        rec.check("IMP-11", G, "Leading/trailing blanks around every field are tolerated", (None, (1,)), whitespace_and_case)
        def six_decimals_ok():
            n, bid, _, _ = imp(c, [("DEMO07", "2025-01-09", "10.123456", "11", "9", "10", "100")], "dec6.csv")
            return (n, float(scalar(c, "SELECT OpenPrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=7 AND TradeDate='2025-01-09'")))
        rec.check("IMP-12", G, "Exactly 6 decimals are accepted and stored exactly", (None, 10.123456), six_decimals_ok)
        # ---------------------------------------------------------------- contract / parameter errors
        def in_tx():
            k = stage(c, GOOD[:1]); run(c, "BEGIN TRAN")
            try:
                n = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,?,?", k, "tx.csv", H("tx"))[0]
            finally:
                run(c, "IF @@TRANCOUNT>0 ROLLBACK")
            return (n, scalar(c, "SELECT COUNT(*) FROM stg.DailyPriceImport WHERE StageKey=?", k))
        rec.check("IMP-13", G, "Calling inside a caller transaction is refused (51050) - the durable-ledger contract cannot be honoured there", (51050, 1), in_tx)
        def params():
            k = stage(c, GOOD[:1]); r = {}
            r["short sha"] = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,'x','abc'", k)[0]
            r["non-hex sha"] = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,'x',?", k, "g" * 64)[0]
            r["bad OnReject"] = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,'x',?,'MAYBE'", k, H("p1"))[0]
            r["blank label"] = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,'  ',?", k, H("p2"))[0]
            r["empty stage"] = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,'x',?", str(uuid.uuid4()), H("p3"))[0]
            r["unknown dataset"] = attempt(c, "EXEC dbo.usp_ImportDailyPrices 999,?,'x',?", k, H("p4"))[0]
            return r
        rec.check("IMP-14", G, "Parameter errors: bad/short/non-hex checksum, bad @OnReject, blank label, empty stage -> 51051; unknown dataset 51014",
                  {"short sha": 51051, "non-hex sha": 51051, "bad OnReject": 51051, "blank label": 51051, "empty stage": 51051, "unknown dataset": 51014}, params)
        def upper_sha():
            k = stage(c, [("DEMO08", "2025-01-10", "10", "11", "9", "10", "100")]); sha = H("UPPER")
            n = attempt(c, "EXEC dbo.usp_ImportDailyPrices 3,?,'u.csv',?", k, sha.upper())[0]
            return (n, scalar(c, "SELECT SourceSha256 FROM dbo.ImportBatch WHERE SourceSha256=?", sha))
        rec.check("IMP-15", G, "An UPPER-case checksum is normalised to lower case (so case cannot defeat duplicate detection)", (None, H("UPPER")), upper_sha)
        rec.check("IMP-16", G, "A ledger row is never missing: every CSV attempt so far (success or failure) produced exactly one batch row; ledger reconciles with data", (0, True),
            lambda: (scalar(c, "SELECT COUNT(*) FROM dbo.vw_ImportBatchSummary WHERE LedgerMatchesData=0"),
                     scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE SourceKind='CSV_STAGING' AND DatasetId=3") == 13))
        rec.check("IMP-17", G, "Every stored price points to a batch of ITS OWN dataset (orphan/cross-dataset check)", 0,
            lambda: scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice p LEFT JOIN dbo.ImportBatch b ON b.BatchId=p.BatchId AND b.DatasetId=p.DatasetId WHERE b.BatchId IS NULL"))
    finally:
        c.close()
        drop_db(name)
