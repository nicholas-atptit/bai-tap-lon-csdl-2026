"""Forecast-evaluation correctness: SQL vs an independent Python implementation, plus hand-computed boundary scenarios."""
from __future__ import annotations
import math
from decimal import Decimal
from common import *
from t_integrity import Tx, snapshot
import independent_eval as ie

G = "EVAL"
ASOFS = ["2025-01-15", "2025-01-31", "2025-02-10", "2025-02-19", "2025-12-31"]
EPS = 1e-12

def sql_perf(c, asof):
    r = rows(c, "SELECT RunId,StoredRows,EvaluatedRows,ImmatureRows,BeyondObservedRows,MissingOriginPriceRows,MissingTargetPriceRows,Accuracy,BrierScore,NaturalLogLoss,EvaluationCoverage "
                "FROM dbo.fn_ModelPerformance(?,NULL,NULL) ORDER BY RunId", asof)
    return {x[0]: x[1:] for x in r}

def scenario_sql(h_origin="2025-01-02"):
    """Dataset 3 (empty sandbox) gets 8 stocks with hand-picked prices on origin 2025-01-02 and target 2025-01-09 (5 sessions later)."""
    return """
INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES(3,'MANUAL_ENTRY',N'scenario');
DECLARE @b int=(SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=3);
-- stock: (origin close, target close)  NULL = row missing
DECLARE @p TABLE(s int,o decimal(19,6),t decimal(19,6));
INSERT @p VALUES(1,10,11),(2,10,9),(3,10,10),(4,10,9),(5,10,12),(6,10,9),(7,NULL,12),(8,10,NULL);
INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
 SELECT 3,s,'2025-01-02',o,o,o,o,100,@b FROM @p WHERE o IS NOT NULL;
INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
 SELECT 3,s,'2025-01-09',t,t,t,t,100,@b FROM @p WHERE t IS NOT NULL;
INSERT dbo.ModelRun VALUES(90001,'SCN_A',1,3,1,'2022-01-01','2023-12-31','2024-12-31',NULL,0.5,'SYNTHETIC_TEST',N'scenario',NULL);
INSERT dbo.ForecastOrigin VALUES(90001,'2025-01-02','2025-01-09');
-- probabilities: s1 =threshold(0.5) y=1 | s2 =threshold y=0 | s3 tie y=0 p=0.2 | s4 p=0 y=0 | s5 p=0 y=1 | s6 p=1 y=0 | s7 missing origin | s8 missing target
INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(90001,1,'2025-01-02',0.5),(90001,2,'2025-01-02',0.5),(90001,3,'2025-01-02',0.2),
 (90001,4,'2025-01-02',0),(90001,5,'2025-01-02',0),(90001,6,'2025-01-02',1),(90001,7,'2025-01-02',0.7),(90001,8,'2025-01-02',0.7);
-- an origin whose target (2025-02-24) lies beyond ObservedThrough
INSERT dbo.ForecastOrigin VALUES(90001,'2025-02-17','2025-02-24');
INSERT dbo.Prediction VALUES(90001,1,'2025-02-17',0.9,SYSUTCDATETIME());
"""

def run_all(rec: Recorder, ctx: dict):
    db = ctx["db"]; before = snapshot(db)
    t = ie.load()
    c = connect(db)
    # ---- SQL vs independent Python at several AsOf dates
    for k, asof in enumerate(ASOFS, 1):
        def fn(asof=asof):
            per, _ = ie.evaluate(t, asof); sqlr = sql_perf(c, asof); bad = []
            for rid, s in per.items():
                x = sqlr[rid]; st = s["statuses"]
                exp = (s["stored"], s["eligible"], st.get("IMMATURE", 0), st.get("BEYOND_OBSERVED", 0), st.get("MISSING_ORIGIN_PRICE", 0), st.get("MISSING_TARGET_PRICE", 0))
                if tuple(int(v) for v in x[:6]) != exp: bad.append((rid, "counts", exp, tuple(x[:6])))
                for name, a, b in (("acc", s["acc"], x[6]), ("brier", s["brier_mean"], x[7]), ("ll", s["ll_mean"], x[8]), ("cov", s["coverage"], x[9])):
                    if a is None or b is None:
                        if not (a is None and b is None): bad.append((rid, name, a, b))
                    elif abs(a - float(b)) > (1e-6 if name == "cov" else 1e-10 if name == "acc" else 1e-12): bad.append((rid, name, a, float(b)))
            return bad
        rec.check(f"EVAL-0{k}", G, f"SQL fn_ModelPerformance equals the independent Python evaluation for all 4 runs at AsOf {asof}", [], fn)
    rec.check("EVAL-06", G, "vw_ModelPerformance (no clock) equals the independent evaluation bounded only by ObservedThrough", [],
        lambda: [(rid, "x") for rid, s in ie.evaluate(t, "9999-12-31")[0].items()
                 if int(scalar(c, "SELECT EvaluatedRows FROM dbo.vw_ModelPerformance WHERE RunId=?", rid)) != s["eligible"]
                 or abs(float(scalar(c, "SELECT BrierScore FROM dbo.vw_ModelPerformance WHERE RunId=?", rid)) - s["brier_mean"]) > 1e-12])
    rec.check("EVAL-07", G, "Every stored prediction has exactly ONE status at every AsOf (partition of 482 rows)", [482] * len(ASOFS),
        lambda: [scalar(c, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation(?)", a) for a in ASOFS])
    rec.check("EVAL-08", G, "AsOf NULL: nothing is ELIGIBLE, every row is ASOF_MISSING (no silent evaluation)", (0, 482),
        lambda: (scalar(c, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation(NULL) WHERE EvalStatus='ELIGIBLE'"), scalar(c, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation(NULL) WHERE EvalStatus='ASOF_MISSING'")))
    rec.check("EVAL-09", G, "Zero evaluable rows => metrics are NULL (never 0), coverage 0, ActualLabel NULL (never 0)", (0, None, None, None, 0.0, 482),
        lambda: tuple(rows(c, "SELECT SUM(EvaluatedRows),MAX(CAST(Accuracy AS float)),MAX(BrierScore),MAX(NaturalLogLoss),MAX(CAST(EvaluationCoverage AS float)),SUM(StoredRows) FROM dbo.fn_ModelPerformance('2025-01-01',NULL,NULL)")[0]))
    rec.check("EVAL-10", G, "ActualLabel is NULL for every non-ELIGIBLE prediction and 0/1 for every ELIGIBLE one", (0, 0),
        lambda: (scalar(c, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation('2025-12-31') WHERE EvalStatus<>'ELIGIBLE' AND ActualLabel IS NOT NULL"),
                 scalar(c, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation('2025-12-31') WHERE EvalStatus='ELIGIBLE' AND ActualLabel IS NULL")))
    rec.check("EVAL-11", G, "fn_EligiblePredictions is exactly the ELIGIBLE subset of fn_PredictionEvaluation", (0, 0),
        lambda: (scalar(c, "SELECT COUNT(*) FROM (SELECT RunId,StockId,OriginDate FROM dbo.fn_EligiblePredictions('2025-12-31') EXCEPT SELECT RunId,StockId,OriginDate FROM dbo.fn_PredictionEvaluation('2025-12-31') WHERE EvalStatus='ELIGIBLE') q"),
                 scalar(c, "SELECT COUNT(*) FROM (SELECT RunId,StockId,OriginDate FROM dbo.fn_PredictionEvaluation('2025-12-31') WHERE EvalStatus='ELIGIBLE' EXCEPT SELECT RunId,StockId,OriginDate FROM dbo.fn_EligiblePredictions('2025-12-31')) q")))
    # ---- hand-computed boundary scenario
    def scenario():
        with Tx(db) as cx:
            run(cx, scenario_sql())
            r = {row[0]: row[1:] for row in rows(cx, "SELECT StockId,OriginDate,EvalStatus,ActualLabel,PredictedLabel,BrierContribution,LogLossContribution FROM dbo.fn_PredictionEvaluation('2025-12-31') WHERE RunId=90001 AND OriginDate='2025-01-02'")}
            out = {}
            for s, (od, st, y, pr, br, ll) in r.items():
                out[s] = (st, None if y is None else int(y), None if pr is None else int(pr), None if br is None else round(br, 12), None if ll is None else round(ll, 9))
            return out
    big = round(-math.log(EPS), 9)
    exp = {1: ("ELIGIBLE", 1, 1, 0.25, round(-math.log(0.5), 9)),          # p == threshold counts as predicted 1; correct
           2: ("ELIGIBLE", 0, 1, 0.25, round(-math.log(0.5), 9)),          # p == threshold, price fell -> wrong
           3: ("ELIGIBLE", 0, 0, 0.04, round(-math.log(0.8), 9)),          # zero return (tie) -> label 0, NOT missing
           4: ("ELIGIBLE", 0, 0, 0.0, 0.0),                                 # p=0 & y=0 -> perfect, loss 0
           5: ("ELIGIBLE", 1, 0, 1.0, big),                                 # p=0 & y=1 -> loss clipped at -ln(1e-12), finite
           6: ("ELIGIBLE", 0, 1, 1.0, big),                                 # p=1 & y=0 -> clipped, finite
           7: ("MISSING_ORIGIN_PRICE", None, None, None, None),
           8: ("MISSING_TARGET_PRICE", None, None, None, None)}
    rec.check("EVAL-12", G, "Boundary scenario: p=0, p=1, p=threshold, zero return, missing origin, missing target (hand-computed)", exp, scenario)
    def scenario_status():
        with Tx(db) as cx:
            run(cx, scenario_sql())
            return {a: rows(cx, "SELECT EvalStatus FROM dbo.fn_PredictionEvaluation(?) WHERE RunId=90001 AND StockId=1 AND OriginDate=? ", a, o)[0][0]
                    for a, o in (("2025-01-08", "2025-01-02"), ("2025-01-09", "2025-01-02"), ("2025-12-31", "2025-02-17"), ("2025-02-24", "2025-02-17"))}
    rec.check("EVAL-13", G, "Maturity: target 01-09 is IMMATURE at AsOf 01-08 and ELIGIBLE at 01-09 (inclusive); target beyond ObservedThrough is never evaluated",
        {"2025-01-08": "IMMATURE", "2025-01-09": "ELIGIBLE", "2025-12-31": "BEYOND_OBSERVED", "2025-02-24": "BEYOND_OBSERVED"}, scenario_status)
    def scenario_metrics():
        with Tx(db) as cx:
            run(cx, scenario_sql())
            r = rows(cx, "SELECT EvaluatedRows,StoredRows,ExcludedRows,MissingOriginPriceRows,MissingTargetPriceRows,BeyondObservedRows,CAST(Accuracy AS float),BrierScore,NaturalLogLoss FROM dbo.fn_ModelPerformance('2025-12-31',NULL,NULL) WHERE RunId=90001")[0]
            return tuple(round(float(v), 9) if isinstance(v, float) else (float(v) if not isinstance(v, int) else v) for v in r)
    hits = 4 / 6   # s1 hit, s2 miss, s3 hit, s4 hit, s5 miss, s6 miss  -> 3/6 ; recomputed below
    hits = 3 / 6
    brier = (0.25 + 0.25 + 0.04 + 0 + 1 + 1) / 6
    ll = (-math.log(0.5) * 2 - math.log(0.8) + 0 + 2 * -math.log(EPS)) / 6
    rec.check("EVAL-14", G, "Scenario aggregate: 6 evaluated of 9 stored, 1 missing origin, 1 missing target, 1 beyond observed; accuracy/Brier/log-loss exact",
        (6, 9, 3, 1, 1, 1, round(hits, 9), round(brier, 9), round(ll, 9)), scenario_metrics)
    # ---- fn_CalculateReturn
    ret_sql = ("SELECT dbo.fn_CalculateReturn(100,110),dbo.fn_CalculateReturn(0,10),dbo.fn_CalculateReturn(NULL,10),dbo.fn_CalculateReturn(10,NULL),dbo.fn_CalculateReturn(10,0),"
               "dbo.fn_CalculateReturn(0.000001,9999999999999.999999),dbo.fn_CalculateReturn(1000000,0.01)")
    rec.check("EVAL-15", G, "fn_CalculateReturn: exact on the full price domain (no overflow), NULL on missing/zero/negative price",
        (10, None, None, None, None, Decimal("999999999999999999800.00000000"), Decimal("-99.99999900")),
        lambda: (lambda r: (int(r[0]), r[1], r[2], r[3], r[4], r[5], r[6]))(rows(c, ret_sql)[0]))
    rec.check("EVAL-16", G, "fn_CheckPredictionDirection: three-state sign match; NULL in -> NULL out", (1, 1, 0, 0, None),
        lambda: tuple(rows(c, "SELECT CAST(dbo.fn_CheckPredictionDirection(1.5,2.0) AS int),CAST(dbo.fn_CheckPredictionDirection(0,0) AS int),CAST(dbo.fn_CheckPredictionDirection(0,1) AS int),CAST(dbo.fn_CheckPredictionDirection(-1,1) AS int),dbo.fn_CheckPredictionDirection(NULL,1)")[0]))
    # ---- point-in-time membership
    rec.check("EVAL-17", G, "fn_IndexMembersAsOf: DEMOPIT membership differs by date (stock 5 absent in its gap, 7 leaves, 8 joins)",
        {"2025-01-10": [1, 2, 3, 4, 5, 6, 7], "2025-01-25": [1, 2, 3, 4, 6, 7], "2025-02-05": [1, 2, 3, 4, 5, 6, 8], "2024-12-01": []},
        lambda: {d: [r[0] for r in rows(c, "SELECT StockId FROM dbo.fn_IndexMembersAsOf(2,?) ORDER BY StockId", d)] for d in ("2025-01-10", "2025-01-25", "2025-02-05", "2024-12-01")})
    rec.check("EVAL-18", G, "June-2026 VN30 snapshot view returns ZERO rows on the synthetic database (expected, no VN30 index exists)", 0,
        lambda: scalar(c, "SELECT COUNT(*) FROM dbo.vw_VN30SnapshotJune2026"))
    # ---- coverage view versus independent calculation
    def coverage():
        cal = [r["TradeDate"] for r in t["TradingDay"] if r["DatasetId"] == 2 and r["TradeDate"] <= "2025-02-19"]
        have = {(r["StockId"], r["TradeDate"]) for r in t["DailyPrice"] if r["DatasetId"] == 2}
        mem = [(m["StockId"], m["ValidFrom"], m["ValidTo"]) for m in t["IndexMembership"] if m["IndexId"] == 2]
        out = {}
        for s in range(1, 9):
            exp_days = [d for d in cal if any(s == ms and a <= d <= b for ms, a, b in mem)]
            obs = [d for (ss, d) in have if ss == s]
            out[s] = (len(exp_days), sum(1 for d in exp_days if (s, d) in have), sum(1 for d in exp_days if (s, d) not in have), sum(1 for d in obs if d not in exp_days))
        return out
    rec.check("EVAL-19", G, "vw_DatasetCoverage (dataset 2) equals the independent calendar x membership calculation: gaps vs out-of-window rows", coverage(),
        lambda: {r[0]: tuple(int(v) for v in r[1:]) for r in rows(c, "SELECT StockId,ExpectedSessions,ObservedExpected,MissingSessions,ObservedOutsideWindow FROM dbo.vw_DatasetCoverage WHERE DatasetId=2")})
    rec.check("EVAL-20", G, "Dataset-1 coverage is complete (35/35, no gaps) while dataset-2 has exactly 4 genuine missing sessions", (0, 4),
        lambda: (int(scalar(c, "SELECT SUM(MissingSessions) FROM dbo.vw_DatasetCoverage WHERE DatasetId=1")), int(scalar(c, "SELECT SUM(MissingSessions) FROM dbo.vw_DatasetCoverage WHERE DatasetId=2"))))
    # ---- model comparison
    def compare_vs_python():
        per, detail = ie.evaluate(t, "2025-02-19")
        sup = ie.common_support(detail, [3, 4])
        exp = {rid: ie.paired_scores(detail, t, rid, sup) for rid in (3, 4)}
        got = {r[0]: r for r in rows(c, "EXEC dbo.usp_CompareModels '3,4','20250101','20260101','20250219'")}
        bad = []
        for rid in (3, 4):
            g = got[rid]
            if int(g[4]) != len(sup) or int(g[3]) != per[rid]["eligible"]: bad.append((rid, "n", int(g[3]), int(g[4]), len(sup)))
            if abs(float(g[6]) - exp[rid]["acc"]) > 1e-10 or abs(g[7] - exp[rid]["brier"]) > 1e-12 or abs(g[8] - exp[rid]["ll"]) > 1e-12: bad.append((rid, "metrics"))
        return (bad, len(sup))
    rec.check("EVAL-21", G, "usp_CompareModels scores runs 3 and 4 only on the common support (100 observations) and matches the independent calculation", ([], 100), compare_vs_python)
    rec.check("EVAL-22", G, "Unequal own supports (106 vs 100) are reported next to the common count (100) - no silent unequal comparison", (106, 100, 100),
        lambda: (lambda r: (int(r[0][3]), int(r[0][4]), int(r[1][4])))(rows(c, "EXEC dbo.usp_CompareModels '3,4','20250101','20260101','20250219'")))
    cases = [("3,4", None), (" 3 , 4 ", None), ("03,4", None), ("3,,4", 51018), ("3,4,", 51018), (",3,4", 51018), ("3,3,4", 51018), ("3;4", 51018), ("+3,4", 51018), ("3,4.0", 51018),
             ("3e0,4", 51018), ("0x3,4", 51018), ("-3,4", 51018), ("3", 51019), ("3,4,999", 51019), ("", 51018), (None, 51018), ("3, 4 x", 51018), ("1,3", 51020)]
    def parse_cases():
        out = {}
        for s, _ in cases:
            n, _m = attempt(c, "EXEC dbo.usp_CompareModels ?,'20250101','20260101','20250219'", s)
            out[str(s)] = n
        return out
    rec.check("EVAL-23", G, "usp_CompareModels run-list parsing: blanks ok; empty tokens, duplicates, signs, decimals, hex, exponent, <2 runs, unknown run, mixed datasets all rejected with the right code",
        {str(s): e for s, e in cases}, parse_cases)
    rec.check("EVAL-24", G, "usp_CompareModels rejects an inverted date range and a NULL AsOf", (51018, 51018),
        lambda: (attempt(c, "EXEC dbo.usp_CompareModels '3,4','20260101','20250101','20250219'")[0], attempt(c, "EXEC dbo.usp_CompareModels '3,4','20250101','20260101',NULL")[0]))
    rec.check("EVAL-25", G, "usp_CompareModels with no common mature observation is an ERROR (51021), not an empty result", 51021,
        lambda: attempt(c, "EXEC dbo.usp_CompareModels '3,4','20250101','20260101','20250101'")[0])
    def disjoint_support():
        with Tx(db) as cx:
            run(cx, scenario_sql())
            run(cx, "INSERT dbo.ModelRun VALUES(90002,'SCN_B',2,3,1,'2022-01-01','2023-12-31','2024-12-31',NULL,0.5,'SYNTHETIC_TEST',N'scenario',NULL);INSERT dbo.ForecastOrigin VALUES(90002,'2025-01-02','2025-01-09');"
                    "INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive) VALUES(90002,7,'2025-01-02',0.4)")   # only the missing-origin stock
            return attempt(cx, "EXEC dbo.usp_CompareModels '90001,90002','20250101','20260101','20251231'")[0]
    rec.check("EVAL-26", G, "Two runs whose evaluable observations do not intersect raise 51021 (nothing is compared)", 51021, disjoint_support)
    rec.check("EVAL-27", G, "usp_GetModelPerformance: no run for that horizon is an ERROR (51017); unknown model likewise", (51017, 51017),
        lambda: (attempt(c, "EXEC dbo.usp_GetModelPerformance 'demo_baseline',2,20,'20250101','20260101','20250219'")[0], attempt(c, "EXEC dbo.usp_GetModelPerformance 'nope',2,5,'20250101','20260101','20250219'")[0]))
    rec.check("EVAL-28", G, "usp_GetModelPerformance returns a row (NULL metrics, 0 evaluated) when nothing is mature - not an empty set", (1, 0, 115, None),
        lambda: (lambda r: (len(r), int(r[0][7]), int(r[0][6]), r[0][14]))(rows(c, "EXEC dbo.usp_GetModelPerformance 'demo_baseline',2,5,'20250101','20260101','20250101'")))
    c.close()
    rec.check("EVAL-99", G, "Evaluation tests left the database unchanged", True, lambda: snapshot(db) == before)
