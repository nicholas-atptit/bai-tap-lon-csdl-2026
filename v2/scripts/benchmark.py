"""MarketLab V2 benchmark. Builds SEPARATE throw-away databases (MarketLabV2_t_<ts>_b<scale>) from the V2 schema, loads deterministic synthetic data
(set-based, no randomness) and measures, with the same workload, every non-PK index ON versus DISABLED.
  usage:  uv run --with pyodbc python v2/scripts/benchmark.py --scales 10k,100k,1m [--reps 5]
Reports (JSON + Markdown) go to v2/evidence/benchmark/. Metrics: logical reads (deterministic), elapsed ms (median of N warm runs).
Honesty rules: WARM CACHE only (DBCC DROPCLEANBUFFERS is instance-wide and is never executed); one machine; one run per configuration;
no percentage is printed unless it is computed from numbers in the same table."""
from __future__ import annotations
import argparse, datetime as dt, json, re, statistics, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from common import *

SCALES = {"10k": (100, 100), "100k": (500, 200), "1m": (1000, 1000)}   # (stocks, sessions) -> prices = S*D
INDEXES = [("IX_DailyPrice_Date", "dbo.DailyPrice"), ("IX_DailyPrice_Batch", "dbo.DailyPrice"), ("IX_IndexMembership_Stock", "dbo.IndexMembership"),
           ("IX_ModelRun_Model", "dbo.ModelRun"), ("IX_Prediction_Date", "dbo.Prediction")]

def gen_sql(S, D):
    return f"""
SET NOCOUNT ON;
DECLARE @S int={S},@D int={D},@Start date='20200101';
DECLARE @End date=DATEADD(day,@D-1,@Start);
;WITH N AS(SELECT TOP(@S) ROW_NUMBER() OVER(ORDER BY (SELECT NULL)) AS n FROM sys.all_objects a CROSS JOIN sys.all_objects b)
INSERT dbo.Stock(StockId,MarketId,Ticker,CompanyName,IndustryId,IsSynthetic) SELECT 1000+n,1,CONCAT('BN',RIGHT(CONCAT('00000',n),5)),NULL,NULL,1 FROM N;
INSERT dbo.Dataset(DatasetId,DatasetCode,MarketId,DataKind,PriceBasis,PriceUnit,ObservedThrough,ManifestPath,ProvenanceNote,AdjustmentBasis,RightsStatus,UniverseIndexId)
 VALUES(100,'SYNTHETIC_BENCH',1,'SYNTHETIC','SOURCE_CLOSE',N'don vi mo phong',@End,'benchmark',N'Du lieu mo phong cho benchmark','UNADJUSTED','SYNTHETIC_OWN',NULL);
;WITH N AS(SELECT TOP(@D) ROW_NUMBER() OVER(ORDER BY (SELECT NULL))-1 AS n FROM sys.all_objects a CROSS JOIN sys.all_objects b)
INSERT dbo.TradingDay(DatasetId,TradeDate) SELECT 100,DATEADD(day,n,@Start) FROM N;
INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel,SourceSha256) VALUES(100,'SYNTHETIC_GENERATOR',N'benchmark generator',LOWER(CONVERT(char(64),HASHBYTES('SHA2_256','benchmark-{S}-{D}'),2)));
DECLARE @B int=SCOPE_IDENTITY();
;WITH St AS(SELECT TOP(@S) ROW_NUMBER() OVER(ORDER BY (SELECT NULL)) AS s FROM sys.all_objects a CROSS JOIN sys.all_objects b),
Dy AS(SELECT TOP(@D) ROW_NUMBER() OVER(ORDER BY (SELECT NULL))-1 AS d FROM sys.all_objects a CROSS JOIN sys.all_objects b),
Px AS(SELECT St.s,Dy.d,CONVERT(decimal(19,6),ROUND((20+(St.s%50)*0.5)*(1+0.001*((St.s*7+Dy.d*13)%21-10)),4)) AS c FROM St CROSS JOIN Dy)
INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId)
 SELECT 100,1000+s,DATEADD(day,d,@Start),ROUND(c*0.999,4),ROUND(c*1.01,4),ROUND(c*0.99,4),c,10000+((s*31+d*17)%5000),@B FROM Px;
UPDATE dbo.ImportBatch SET RowsReceived=(SELECT COUNT_BIG(*) FROM dbo.DailyPrice WHERE DatasetId=100),RowsAccepted=(SELECT COUNT_BIG(*) FROM dbo.DailyPrice WHERE DatasetId=100),Status='CLOSED',FinishedAt=SYSUTCDATETIME() WHERE BatchId=@B;
INSERT dbo.ModelRun VALUES(900,'BENCH_A',1,100,1,'20190101','20191231','20200121',NULL,0.5,'SYNTHETIC_TEST',N'benchmark',NULL),(901,'BENCH_B',2,100,1,'20190101','20191231','20200121',NULL,0.5,'SYNTHETIC_TEST',N'benchmark',NULL);
;WITH O AS(SELECT TOP((@D-30)/5+1) 25+5*(ROW_NUMBER() OVER(ORDER BY (SELECT NULL))-1) AS k FROM sys.all_objects a CROSS JOIN sys.all_objects b WHERE 1=1)
INSERT dbo.ForecastOrigin(RunId,OriginDate,TargetDate) SELECT r.RunId,DATEADD(day,O.k,@Start),DATEADD(day,O.k+5,@Start) FROM O CROSS JOIN (VALUES(900),(901)) r(RunId) WHERE O.k+5<=@D-1;
;WITH St AS(SELECT TOP(@S) ROW_NUMBER() OVER(ORDER BY (SELECT NULL)) AS s FROM sys.all_objects a CROSS JOIN sys.all_objects b)
INSERT dbo.Prediction(RunId,StockId,OriginDate,ProbabilityPositive)
 SELECT f.RunId,1000+St.s,f.OriginDate,CONVERT(decimal(19,16),0.05+((St.s*13+DATEDIFF(day,@Start,f.OriginDate)*7+f.RunId)%90)/100.0) FROM dbo.ForecastOrigin f CROSS JOIN St WHERE f.RunId IN(900,901);
INSERT dbo.StockIndex(IndexId,MarketId,IndexCode,IndexName) VALUES(100,1,'BENCHIDX',N'Chi so benchmark');
;WITH St AS(SELECT TOP(@S) ROW_NUMBER() OVER(ORDER BY (SELECT NULL)) AS s FROM sys.all_objects a CROSS JOIN sys.all_objects b),
Iv AS(SELECT 0 AS i UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4)
INSERT dbo.IndexMembership(IndexId,StockId,ValidFrom,ValidTo,EvidenceNote)
 SELECT 100,1000+St.s,DATEADD(day,Iv.i*200,@Start),DATEADD(day,Iv.i*200+198,@Start),N'benchmark' FROM St CROSS JOIN Iv;
"""

# (id, label, hypothesis/index it targets, SQL)  - @s stock, @d date, @d1/@d2 range, @b batch
QUERIES = [
 ("B1", "Point lookup (dataset, stock, date)", "PK_DailyPrice", "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=100 AND StockId=1000+@S/2 AND TradeDate=DATEADD(day,@D/2,'20200101')"),
 ("B2", "One stock's 30-session history", "PK_DailyPrice", "SELECT TradeDate,ClosePrice FROM dbo.DailyPrice WHERE DatasetId=100 AND StockId=1000+@S/3 AND TradeDate BETWEEN DATEADD(day,@D/3,'20200101') AND DATEADD(day,@D/3+29,'20200101')"),
 ("B3", "Cross-section: every stock on one date", "IX_DailyPrice_Date", "SELECT StockId,ClosePrice,Volume FROM dbo.DailyPrice WHERE DatasetId=100 AND TradeDate=DATEADD(day,@D/2,'20200101')"),
 ("B4", "10-session window, per-stock average close", "IX_DailyPrice_Date", "SELECT StockId,AVG(ClosePrice) FROM dbo.DailyPrice WHERE DatasetId=100 AND TradeDate BETWEEN DATEADD(day,@D/2,'20200101') AND DATEADD(day,@D/2+9,'20200101') GROUP BY StockId"),
 ("B5", "Ledger check: rows of one batch", "IX_DailyPrice_Batch", "SELECT COUNT_BIG(*) FROM dbo.DailyPrice WHERE DatasetId=100 AND BatchId=(SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=100)"),
 ("B6", "Membership of one stock (all its intervals)", "IX_IndexMembership_Stock", "SELECT IndexId,ValidFrom,ValidTo FROM dbo.IndexMembership WHERE StockId=1000+@S/2 ORDER BY ValidFrom"),
 ("B7", "Runs of one model", "IX_ModelRun_Model", "SELECT RunId,RunCode FROM dbo.ModelRun WHERE ModelId=1 AND DatasetId=100 AND TargetId=1"),
 ("B8", "Forecasts of one origin date (all runs, all stocks)", "IX_Prediction_Date", "SELECT RunId,StockId,ProbabilityPositive FROM dbo.Prediction WHERE OriginDate=DATEADD(day,25+5*((@D-30)/10),'20200101')"),
 ("B9", "Run scorecard with exclusion accounting (fn_ModelPerformance)", "ALL (join workload)", "SELECT RunId,StoredRows,EvaluatedRows,Accuracy,BrierScore FROM dbo.fn_ModelPerformance('99991231',NULL,NULL) WHERE RunId IN(900,901)"),
 ("B10", "Pairwise comparison inputs (fn_EligiblePredictions, both runs)", "ALL (join workload)", "SELECT COUNT_BIG(*),AVG(BrierContribution) FROM dbo.fn_EligiblePredictions('99991231') WHERE RunId IN(900,901)"),
]

def stats_script(reps, S, D):
    out = [f"SET NOCOUNT ON; DECLARE @S int={S},@D int={D}; SET STATISTICS IO ON; SET STATISTICS TIME ON;"]
    for qid, label, tgt, sql in QUERIES:
        for r in range(reps + 1):                      # run 0 = warm-up
            out.append(f"PRINT '##Q {qid} {r}';\n{sql};")
    return "\n".join(out)

def parse(text, reps):
    res, cur = {}, None
    for ln in text.splitlines():
        m = re.match(r"^##Q (\S+) (\d+)", ln)
        if m:
            cur = (m.group(1), int(m.group(2))); res[cur] = dict(reads=0, el=None); state = None; continue
        if cur is None: continue
        m = re.search(r"logical reads (\d+)", ln)
        if m and ln.startswith("Table") and "Worktable" not in ln: res[cur]["reads"] += int(m.group(1))
        if ln.strip().startswith("SQL Server Execution Times"): state = "exec"; continue
        if ln.strip().startswith("SQL Server parse and compile"): state = "parse"; continue
        m = re.search(r"CPU time = (\d+) ms,\s+elapsed time = (\d+) ms", ln)
        if m and state == "exec": res[cur]["el"] = int(m.group(2)); res[cur]["cpu"] = int(m.group(1)); state = None   # last block wins: the first belongs to the PRINT marker
    out = {}
    for qid, *_ in QUERIES:
        runs = [res[(qid, r)] for r in range(1, reps + 1) if (qid, r) in res]
        out[qid] = dict(reads=[x["reads"] for x in runs], elapsed_ms=[x["el"] for x in runs],
                        reads_median=statistics.median([x["reads"] for x in runs]) if runs else None,
                        elapsed_median_ms=statistics.median([x["el"] for x in runs if x["el"] is not None]) if runs else None)
    return out

def plan_ops(c, S, D):
    ops = {}
    for qid, label, tgt, sql in QUERIES:
        cur = c.cursor()
        try:
            cur.execute("SET SHOWPLAN_XML ON")
            cur.execute(f"DECLARE @S int={S},@D int={D}; {sql}")
            xml = cur.fetchall()[0][0]
        finally:
            c.cursor().execute("SET SHOWPLAN_XML OFF")
        phys = re.findall(r'PhysicalOp="([^"]+)"', xml); idx = re.findall(r'<Object [^>]*Index="\[([^\]]+)\]"', xml)
        ops[qid] = dict(physical_ops=sorted(set(phys)), indexes_used=sorted(set(idx)))
    return ops

def run_scale(tag, reps):
    S, D = SCALES[tag]; t0 = time.time()
    name, rc, out = deploy_v2(f"b{tag}")
    if rc != 0: raise RuntimeError("deploy failed: " + out[-400:])
    try:
        c = connect(name, timeout=600)
        c.timeout = 0
        rcg, og = sqlcmd(None, text=f"USE [{name}];\nGO\n" + gen_sql(S, D), timeout=3600)
        if rcg != 0: raise RuntimeError("generation failed: " + og[-600:])
        gen_s = time.time() - t0
        run(c, "UPDATE STATISTICS dbo.DailyPrice WITH FULLSCAN; UPDATE STATISTICS dbo.Prediction WITH FULLSCAN; UPDATE STATISTICS dbo.IndexMembership WITH FULLSCAN")
        info = dict(scale=tag, stocks=S, sessions=D, price_rows=scalar(c, "SELECT COUNT_BIG(*) FROM dbo.DailyPrice WHERE DatasetId=100"), prediction_rows=scalar(c, "SELECT COUNT_BIG(*) FROM dbo.Prediction WHERE RunId IN(900,901)"),
                    membership_rows=scalar(c, "SELECT COUNT_BIG(*) FROM dbo.IndexMembership WHERE IndexId=100"), generate_load_seconds=round(gen_s, 1))
        info["index_sizes_mb"] = {r[0] + "." + r[1]: round(r[2] * 8 / 1024, 2) for r in rows(c, """SELECT OBJECT_NAME(i.object_id),i.name,SUM(s.used_page_count) FROM sys.indexes i JOIN sys.dm_db_partition_stats s ON s.object_id=i.object_id AND s.index_id=i.index_id
            WHERE i.object_id IN(OBJECT_ID('dbo.DailyPrice'),OBJECT_ID('dbo.Prediction'),OBJECT_ID('dbo.IndexMembership'),OBJECT_ID('dbo.ModelRun')) AND i.name IS NOT NULL GROUP BY i.object_id,i.name""")}
        info["constraints_trusted"] = scalar(c, "SELECT COUNT(*) FROM sys.foreign_keys WHERE is_not_trusted=1 OR is_disabled=1") == 0
        res = dict(info=info, configs={})
        configs = [("ALL_INDEXES", None)] + [(f"WITHOUT_{n}", (n, t)) for n, t in INDEXES]
        for cname, dis in configs:
            if dis: run(c, f"ALTER INDEX [{dis[0]}] ON {dis[1]} DISABLE")
            run(c, "SET NOCOUNT ON")
            rcm, om = sqlcmd(None, db=name, text=stats_script(reps, S, D), timeout=3600)
            if rcm != 0: raise RuntimeError(f"measure failed {cname}: " + om[-400:])
            res["configs"][cname] = dict(metrics=parse(om, reps), plans=plan_ops(c, S, D))
            if dis: run(c, f"ALTER INDEX [{dis[0]}] ON {dis[1]} REBUILD")
        # write-side cost: load 10k price rows into a fresh dataset with all indexes vs with the two DailyPrice indexes disabled
        def write_cost(disable):
            for n in ("IX_DailyPrice_Date", "IX_DailyPrice_Batch"):
                run(c, f"ALTER INDEX [{n}] ON dbo.DailyPrice {'DISABLE' if disable else 'REBUILD'}")
            did = 200 + (1 if disable else 0)
            run(c, f"""INSERT dbo.Dataset(DatasetId,DatasetCode,MarketId,DataKind,PriceBasis,PriceUnit,ObservedThrough,ManifestPath,ProvenanceNote,AdjustmentBasis,RightsStatus,UniverseIndexId)
               VALUES({did},'SYN_W{did}',1,'SYNTHETIC','SOURCE_CLOSE',N'u','20200410','b',N'p','UNADJUSTED','SYNTHETIC_OWN',NULL);
               INSERT dbo.TradingDay SELECT {did},TradeDate FROM dbo.TradingDay WHERE DatasetId=100 AND TradeDate<='20200410';
               INSERT dbo.ImportBatch(DatasetId,SourceKind,SourceLabel) VALUES({did},'MANUAL_ENTRY',N'write cost');""")
            bid = scalar(c, "SELECT MAX(BatchId) FROM dbo.ImportBatch WHERE DatasetId=?", did)
            t = time.time()
            run(c, f"INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) SELECT {did},StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,{bid} FROM dbo.DailyPrice WHERE DatasetId=100 AND TradeDate<='20200410' AND StockId<=1000+{min(S,100)}")
            el = time.time() - t; n = scalar(c, "SELECT COUNT_BIG(*) FROM dbo.DailyPrice WHERE DatasetId=?", did)
            return dict(rows=n, seconds=round(el, 3))
        res["write_cost"] = dict(indexes_enabled=write_cost(False), two_dailyprice_indexes_disabled=write_cost(True))
        run(c, "ALTER INDEX IX_DailyPrice_Date ON dbo.DailyPrice REBUILD; ALTER INDEX IX_DailyPrice_Batch ON dbo.DailyPrice REBUILD")
        c.close()
        return res
    finally:
        drop_db(name)

def markdown(allres, env, reps):
    L = [f"# Benchmark results (generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})", "",
         f"Engine: SQL Server {env['version']} {env['edition']}; WARM cache; median of {reps} runs after 1 warm-up; one machine, one execution per configuration.",
         "Logical reads are deterministic page counts; elapsed ms is wall-clock and noisy for small values.", ""]
    for tag, r in allres.items():
        i = r["info"]
        L += [f"## Scale {tag}: {i['price_rows']:,} price rows, {i['prediction_rows']:,} predictions, {i['membership_rows']:,} membership rows (load {i['generate_load_seconds']} s)", "",
              "| Query | What | Target index | " + " | ".join(r["configs"].keys()) + " |", "|---|---|---|" + "---|" * len(r["configs"])]
        for qid, label, tgt, _ in QUERIES:
            cells = []
            for cn, cv in r["configs"].items():
                m = cv["metrics"][qid]; cells.append(f"{int(m['reads_median'])} reads / {m['elapsed_median_ms']:g} ms")
            L.append(f"| {qid} | {label} | {tgt} | " + " | ".join(cells) + " |")
        L += ["", "Plans (physical operators / indexes) under ALL_INDEXES: " + "; ".join(f"{q}: {','.join(v['indexes_used']) or '-'}" for q, v in r["configs"]["ALL_INDEXES"]["plans"].items()), "",
              f"Write cost, {r['write_cost']['indexes_enabled']['rows']:,} price rows inserted: all indexes {r['write_cost']['indexes_enabled']['seconds']} s; the two DailyPrice indexes disabled {r['write_cost']['two_dailyprice_indexes_disabled']['seconds']} s.", "",
              "Index sizes (MB): " + ", ".join(f"{k}={v}" for k, v in sorted(i["index_sizes_mb"].items())), ""]
    return "\n".join(L)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--scales", default="10k,100k"); ap.add_argument("--reps", type=int, default=5); a = ap.parse_args()
    env = engine_info(); allres = {}
    outdir = Path(__file__).resolve().parents[1] / "evidence" / "benchmark"; outdir.mkdir(parents=True, exist_ok=True)
    for tag in a.scales.split(","):
        print("scale", tag, flush=True); allres[tag] = run_scale(tag, a.reps)
        print("  done:", allres[tag]["info"]["price_rows"], "rows in", allres[tag]["info"]["generate_load_seconds"], "s", flush=True)
    (outdir / "results.json").write_text(json.dumps(dict(engine=env, reps=a.reps, commit=git_sha(), results=allres), indent=1, default=str), encoding="utf-8")
    (outdir / "RESULTS.md").write_text(markdown(allres, env, a.reps), encoding="utf-8")
    print("wrote", outdir)

if __name__ == "__main__":
    try:
        main()
    finally:
        import os
        if os.environ.get("MARKETLAB_SCRATCH_JOURNAL"):
            cleanup_owned()
