"""Demo-script tests: every SSMS demo file runs end to end on a fresh scratch database and prints exactly the outcome the presenter will say out loud.
The outputs are saved (identity redacted) as evidence for the demo handbook."""
from __future__ import annotations
import re, threading, time
from common import *

G = "DEMO"
DEMO = ROOT / "v2" / "demo"

def _redact(text: str, who: str) -> str:
    host = who.split("\\")[0] if "\\" in who else None
    text = text.replace(who, "<windows-login>")
    if host: text = text.replace(host, "<host>")
    return text

def run_all(rec: Recorder, ctx: dict):
    name, rc, out = deploy_v2("demo")
    outdir = ctx["outdir"] / "demo_outputs"; outdir.mkdir(parents=True, exist_ok=True)
    c = connect(name); who = scalar(c, "SELECT SUSER_SNAME()"); c.close()
    outputs: dict[str, str] = {}

    def run_demo(fn: str, text: str | None = None, label: str | None = None):
        t = (text if text is not None else (DEMO / fn).read_text(encoding="utf-8-sig")).replace("MarketLabV2_Demo", name)
        r, o = sqlcmd(None, text=t)
        outputs[label or fn] = o
        (outdir / ((label or fn).replace(".sql", "") + ".txt")).write_text(_redact(o.replace(name, "MarketLabV2_Demo"), who), encoding="utf-8")
        return r, o
    try:
        r, o = run_demo("00_preflight.sql")
        rec.check("DEMO-00", G, "Preflight: schema 2.0/COMPLETE, 17 tables, 6 views, 5 procedures, 6 functions, 15 enabled triggers, 3 synthetic datasets, 482 forecasts",
                  (0, True, True, True, True, True), lambda: (r, "MarketLabSchema|2.0" in o and "MarketLabDeployState|COMPLETE" in o, "17|6|5|6|15" in o, o.count("SYNTHETIC_OWN") == 3, "Prediction|482" in o, "UNEXPECTED" not in o), "demo_outputs/00_preflight.txt")
        r, o = run_demo("01_integrity.sql")
        errs = re.findall(r"\n\s+error (\d+)", o)
        rec.check("DEMO-01", G, "Integrity demo: eight attempts fail with 51010, 51011, 51041, 51040, 51004, 51043, 2627, 547 in that order; nothing is changed (482 forecasts, 0 sandbox prices)",
                  (0, ["51010", "51011", "51041", "51040", "51004", "51043", "2627", "547"], False, True), lambda: (r, errs, "UNEXPECTED" in o, "482|0" in o), "demo_outputs/01_integrity.txt")
        r, o = run_demo("02_pit_evaluation.sql")
        rec.check("DEMO-02", G, "PIT/evaluation demo: PIT vs terminal roster (7/7/1 on 01-03, 6/7/2 on 01-20), maturity 16/113 then 128/1, NULL metrics at 01-01, common support 106 vs 100, empty token 51018",
                  (0, True, True, True, True, True, True), lambda: (r, "2025-01-03|7|7|1" in o and "2025-01-20|6|7|2" in o, "2025-01-10|ELIGIBLE|16" in o and "2025-01-10|IMMATURE|113" in o and "2025-01-31|ELIGIBLE|128" in o,
                  "DEMO_MODEL1_H5|129|0|.000000|NULL|NULL" in o, "3|DEMO_MODEL1_H5_ALT|demo_baseline|106|100|" in o and "4|DEMO_MODEL2_H5_ALT|demo_model_b|100|100|" in o,
                  "error 51018" in o, "DEMO_MODEL1_H5_ALT|115|106|7|0|1|1|.921739" in o), "demo_outputs/02_pit_evaluation.txt")
        r, o = run_demo("06_sql_complexity.sql")
        lines = o.replace("\r", "").split("\n")
        secA = o.split("--- A2.")[0]
        rec.check("DEMO-06", G, "SQL-complexity demo: HAVING keeps 3 of 4 (dataset, industry) groups (the 116-row group is dropped); correlated subquery lists DEMO01 17400 vs 14400.00; UNION 16 / UNION ALL 32; NOT IN 0 / NOT EXISTS 1",
                  (0, True, True, True, True, True, False),
                  lambda: (r, secA.count("SYNTHETIC_DEMO") == 3 and "SYNTHETIC_DEMO_V2_ALT|Ngành mô phỏng 1|4|138|15886.956521" in secA, "Ngành mô phỏng 2|4|116" not in secA and "SYNTHETIC_DEMO_V2_ALT|Ngành mô phỏng 2|116" in o,
                           "SYNTHETIC_DEMO_V1|DEMO01|2025-02-17|17400|14400.00" in o and "SYNTHETIC_DEMO_V1|DEMO03|2025-02-19|19800|16400.00" in o,
                           "UNION|16" in lines and "UNION ALL|32" in lines, "NOT IN|0" in lines and "NOT EXISTS|1" in lines, "UNEXPECTED" in o), "demo_outputs/06_sql_complexity.txt")
        r, o = run_demo("03_import_ledger.sql")
        rec.check("DEMO-03a", G, "Import demo (first run): ABORT refuses with 51053 and records a FAILED batch with 4 rejects, no price stored; SKIP stores 2 and rejects 4 (BAD_NUMBER, UNKNOWN_TICKER, NOT_TRADING_DAY, OHLC_INVALID); the same SHA is refused 51052; the ledger reconciles",
                  (0, True, True, True, True, True, False), lambda: (r, "error 51053" in o and re.search(r"\|FAILED\|6\|0\|4\|", o) is not None and "\n0\n" in o,
                  re.search(r"\|CLOSED\|6\|2\|0\|4", o) is not None, all(x in o for x in ("BAD_NUMBER", "UNKNOWN_TICKER", "NOT_TRADING_DAY", "OHLC_INVALID")), "error 51052" in o,
                  not re.search(r"\|0\s*$", o.split("--- D.")[1].split("--- E.")[0], re.M), "UNEXPECTED" in o), "demo_outputs/03_import_ledger.txt")
        r2, o2 = run_demo("03_import_ledger.sql", label="03_import_ledger_rerun.sql")
        rec.check("DEMO-03b", G, "Import demo is RE-RUNNABLE: second run exits 0; the SKIP import now reports the 2 good rows as already present (0 accepted, 2 present, 4 rejected)",
                  (0, True), lambda: (r2, re.search(r"\|CLOSED\|6\|0\|2\|4", o2) is not None), "demo_outputs/03_import_ledger_rerun.txt")
        from t_queries import QUERIES, run_sets
        def after_import():
            db = connect(name)
            try:
                snapshot = lambda: (rows(db, "SELECT * FROM dbo.DailyPrice WHERE DatasetId=3 ORDER BY StockId,TradeDate"),
                                    scalar(db, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3"))
                before = snapshot()
                result = run_sets(db, next(q["sql"] for q in QUERIES if q["id"] == "Q17"))
                return (len(before[0]) > 0, [r[0] for r in result[0]["rows"]],
                        tuple(result[1]["rows"][0]) == (129, 0, 129, before[1], len(before[0])),
                        before == snapshot(), scalar(db, "SELECT @@TRANCOUNT"))
            finally:
                db.close()
        rec.check("DEMO-03c", G, "Q17 preserves imported prices after demo 03", (True, [1,2,3,4], True, True, 0), after_import)
        r, o = run_demo("04_transactions.sql")
        rec.check("DEMO-04a", G, "Transaction demo: procedure error leaves state 1 and work 1 survives; trigger error dooms (-1) then ROLLBACK; procedure pre-check keeps state 1; nothing persists",
                  (0, ["51012; XACT_STATE=1", "51041; XACT_STATE=-1", "51041; XACT_STATE=1"], True, True), lambda: (r, re.findall(r"error (\d+; XACT_STATE=-?\d)", o), "Work1StillThere|Close_\n---------------|------\n1|20.500000" in o.replace("\r", ""), "AfterRollback\n-------------\n0" in o.replace("\r", "")), "demo_outputs/04_transactions.txt")
        # --- two-window experiment executed as two real sqlcmd sessions
        a_text = (DEMO / "04b_session_A.sql").read_text(encoding="utf-8-sig").replace("--@@PAUSE@@", "WAITFOR DELAY '00:00:06';\nGO")
        b_text = (DEMO / "04c_session_B.sql").read_text(encoding="utf-8-sig")
        res = {}
        def ra(): res["a"] = run_demo("04b_session_A.sql", a_text, "04b_session_A.sql")
        def rb():
            time.sleep(2.0); t0 = time.time(); res["b"] = run_demo("04c_session_B.sql", b_text, "04c_session_B.sql"); res["b_secs"] = time.time() - t0
        mon = connect(name); base = (scalar(mon, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), scalar(mon, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3 AND SourceKind='MANUAL_ENTRY'")); mon.close()
        ta, tb = threading.Thread(target=ra), threading.Thread(target=rb); ta.start(); tb.start()
        seen_blocked = False; mon = connect(name); t_end = time.time() + 6.0
        while time.time() < t_end and (ta.is_alive() or tb.is_alive()):          # a third session proves the blocking through the DMV, not only through elapsed time
            if scalar(mon, "SELECT COUNT(*) FROM sys.dm_exec_requests WHERE blocking_session_id>0 AND session_id<>@@SPID") > 0: seen_blocked = True; break
            time.sleep(0.15)
        mon.close(); ta.join(); tb.join()
        mon = connect(name); left = (scalar(mon, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), scalar(mon, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=3 AND SourceKind='MANUAL_ENTRY'")); mon.close()
        rec.check("DEMO-04b", G, "Two-window demo (real sessions): B starts while A holds the uncommitted key; sys.dm_exec_requests shows B blocked; B WAITS (>= 3 s); after A rolls back B finishes with its own close 31.5; nothing is left behind (sandbox price count and manual-batch count unchanged)",
                  (0, 0, True, True, True, True, True, 0),
                  lambda: (res["a"][0], res["b"][0], seen_blocked, "B waited for A, then wrote its own row" in res["b"][1], "31.500000" in res["b"][1], res["b_secs"] >= 3.0, left == base, left[1]), "demo_outputs/04c_session_B.txt")
        r, o = run_demo("05_security.sql")
        rec.check("DEMO-05", G, "Security demo: operator 229/229/OK/1088; analyst reads the view (4 rows) but 229/229; examiner sees 482 rows but cannot write (229/229); back to dbo; no UNEXPECTED",
                  (0, True, True, True, True, False), lambda: (r, o.count("error 229") == 6 and "error 1088" in o, "usp_InsertDailyPrice -> OK" in o, "ModelPerformanceRows\n--------------------\n4" in o.replace("\r", ""),
                  "PredictionRowsVisible\n---------------------\n482" in o.replace("\r", "") and re.search(r"\|dbo\s*$", o, re.M) is not None, "UNEXPECTED" in o), "demo_outputs/05_security.txt")
        def snap():
            cc = connect(name)
            try: return (scalar(cc, "SELECT COUNT(*) FROM dbo.Prediction"), scalar(cc, "SELECT COUNT(*) FROM dbo.DailyPrice"), scalar(cc, "SELECT COUNT(*) FROM sys.database_principals WHERE name LIKE 'demo[_]%'"))
            finally: cc.close()
        before = snap()
        r, o = run_demo("MASTER_DEMO.sql")
        after = snap()
        errs = re.findall(r"\n\s+error (\d+)", o)
        rec.check("DEMO-07", G, "MASTER_DEMO.sql runs in ONE session: exit 0, all six sections present, the eight refusals and the transaction/security outcomes appear, nothing UNEXPECTED, and no data or user is left behind",
                  (0, [f"==================== {k}." for k in range(6)], False, True, True, True, True),
                  lambda: (r, [f"==================== {k}." for k in range(6) if f"==================== {k}." in o], "UNEXPECTED" in o,
                           ["51010", "51011", "51041", "51040", "51004", "51043", "2627", "547"] == errs[:8], "51012; XACT_STATE=1" in o and "51041; XACT_STATE=-1" in o,
                           "UNION|16" in o and "NOT EXISTS|1" in o and "error 1088" in o, before == after and before[2] == 0), "demo_outputs/MASTER_DEMO.txt")
        import subprocess, sys as _sys
        sync = subprocess.run([_sys.executable, str(ROOT / "v2" / "scripts" / "build_master_demo.py"), "--check"], capture_output=True, text=True)
        rec.check("DEMO-08", G, "MASTER_DEMO.sql equals the concatenation of its parts (generated file in sync)", 0, lambda: sync.returncode)
        rec.check("DEMO-99", G, "Demo outputs hold no Windows login or host name", True, lambda: not any(who in (outdir / f).read_text(encoding="utf-8") or who.split("\\")[0] in (outdir / f).read_text(encoding="utf-8") for f in [p.name for p in outdir.glob("*.txt")]))
    finally:
        drop_db(name)
