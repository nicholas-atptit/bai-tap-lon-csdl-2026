"""Two-session concurrency experiments (real parallel connections, own scratch database).
Deterministic tests hold Session A's transaction open, start Session B in a thread, PROVE B is blocked by A through
sys.dm_exec_requests.blocking_session_id, then release A.  Natural-race tests fire both sessions through a barrier and assert INVARIANTS
(never a specific interleaving) and report the outcome distribution."""
from __future__ import annotations
import hashlib, threading, time, uuid
from collections import Counter
from common import *

G = "CONC"

class Sess:
    def __init__(self, db, lock_timeout=30000):
        # Connections may come from the ODBC pool with the previous user's isolation level still set (seen once: a SNAPSHOT leftover gave error 3952
        # to an innocent writer in CONC-16). Every session therefore starts from the documented default explicitly.
        self.c = connect(db); run(self.c, "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"); run(self.c, f"SET LOCK_TIMEOUT {lock_timeout}"); self.spid = scalar(self.c, "SELECT @@SPID")
    def x(self, sql, *a): return attempt(self.c, sql, *a)
    def q(self, sql, *a): return scalar(self.c, sql, *a)
    def close(self):
        try: run(self.c, "IF @@TRANCOUNT>0 ROLLBACK")
        except Exception: pass
        self.c.close()

def bg(fn):
    box = {}
    def w():
        try: box["r"] = fn()
        except Exception as e: box["e"] = repr(e)
    t = threading.Thread(target=w, daemon=True); t.start(); return t, box

def wait_blocked(mon, spid, th, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end and th.is_alive():
        r = rows(mon, "SELECT blocking_session_id FROM sys.dm_exec_requests WHERE session_id=?", spid)
        if r and r[0][0] and r[0][0] > 0: return True, r[0][0]
        time.sleep(0.05)
    return False, None

def block_test(db, a_sql, b_sql, a_end="COMMIT", b_sql_args=()):
    A, B, mon = Sess(db), Sess(db), connect(db)
    try:
        A.x("BEGIN TRAN"); a_err = A.x(a_sql)[0]
        th, box = bg(lambda: B.x(b_sql, *b_sql_args)[0])
        blocked, blocker = wait_blocked(mon, B.spid, th)
        A.x(a_end); th.join(40)
        return dict(a_err=a_err, blocked=blocked, blocker_is_A=(blocker == A.spid), b_err=box.get("r", "THREAD_ERROR:" + box.get("e", "?")))
    finally:
        A.close(); B.close(); mon.close()

def race(db, fa, fb):
    """Run fa(session) and fb(session) at the same instant. Returns (result_a, result_b)."""
    A, B = Sess(db), Sess(db); bar = threading.Barrier(2)
    def wrap(f, s):
        def g():
            bar.wait(10); return f(s)
        return g
    ta, ba = bg(wrap(fa, A)); tb, bb = bg(wrap(fb, B)); ta.join(60); tb.join(60)
    A.close(); B.close()
    return ba.get("r", "ERR:" + ba.get("e", "?")), bb.get("r", "ERR:" + bb.get("e", "?"))

H = lambda s: hashlib.sha256(s.encode()).hexdigest()

def import_one(s, ticker, date, o, h, l, c, v, sha, on_reject="SKIP"):
    k = str(uuid.uuid4())
    s.x("INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES(?,1,?,?,?,?,?,?,?)", k, ticker, date, o, h, l, c, v)
    n = s.x("EXEC dbo.usp_ImportDailyPrices 3,?,'race.csv',?,?", k, sha, on_reject)[0]
    return n

def run_all(rec: Recorder, ctx: dict):
    name, rc, out = deploy_v2("conc")
    c = connect(name)
    try:
        # ---------------------------------------------------------------- deterministic blocking experiments
        INS = lambda stock, close, d="2025-01-02": f"EXEC dbo.usp_InsertDailyPrice 3,{stock},'{d}',10,11,9,{close},100"
        def t1():
            r = block_test(name, INS(1, 10), INS(1, 10))
            return (r["a_err"], r["blocked"], r["blocker_is_A"], r["b_err"], scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"),
                    tuple(rows(c, "SELECT RowsReceived,RowsAccepted,RowsAlreadyPresent FROM dbo.ImportBatch WHERE DatasetId=3 AND SourceKind='MANUAL_ENTRY'")[0]))
        rec.check("CONC-01", G, "Same price inserted by two sessions: B is BLOCKED by A (range lock), then sees A's row and counts it AlreadyPresent - one row, no error", (None, True, True, None, 1, (2, 1, 1)), t1)
        def t2():
            r = block_test(name, INS(2, 10, "2025-01-03"), INS(2, 11, "2025-01-03"))
            return (r["a_err"], r["blocked"], r["b_err"], float(scalar(c, "SELECT ClosePrice FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=2 AND TradeDate='2025-01-03'")))
        rec.check("CONC-02", G, "Same key, DIFFERENT value: B blocks, then fails 51012; A's value (10) is what is stored (no lost update)", (None, True, 51012, 10.0), t2)
        def t3():
            r = block_test(name, f"EXEC dbo.usp_InsertDailyPrice 2,2,'2025-01-22',20000,21000,19000,20500,100", f"EXEC dbo.usp_InsertDailyPrice 2,4,'2025-02-05',20000,21000,19000,20500,100")
            return (r["a_err"], r["blocked"], r["b_err"], scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch WHERE DatasetId=2 AND SourceKind='MANUAL_ENTRY'"),
                    scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=2 AND BatchId=(SELECT BatchId FROM dbo.ImportBatch WHERE DatasetId=2 AND SourceKind='MANUAL_ENTRY')"))
        rec.check("CONC-03", G, "Two clerks fill two DIFFERENT gaps while no manual batch exists: exactly ONE standing batch is created, both rows attach to it (no unique-index violation)", (None, True, None, 1, 2), t3)
        # ---------------------------------------------------------------- natural races on import
        def race_same_sha():
            dist = Counter(); bad = []
            days = ["2025-01-0%d" % d for d in (6, 7, 8, 9)] + ["2025-01-10", "2025-01-13", "2025-01-14", "2025-01-15"]
            for i, d in enumerate(days):
                sha = H(f"racesha{i}")
                ra, rb = race(name, lambda s: import_one(s, "DEMO03", d, 10, 11, 9, 10, 100, sha), lambda s: import_one(s, "DEMO03", d, 10, 11, 9, 10, 100, sha))
                st = sorted(r[0] for r in rows(c, "SELECT Status FROM dbo.ImportBatch WHERE SourceSha256=?", sha))
                n = scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=3 AND TradeDate=?", d)
                dist[(tuple(sorted(str(x) for x in (ra, rb))), tuple(st))] += 1
                if st.count("CLOSED") != 1 or len(st) != 2 or n != 1: bad.append((d, ra, rb, st, n))
            return bad, {f"{k[0]}|{k[1]}": v for k, v in dist.items()}
        r = race_same_sha()
        rec.add("CONC-04", G, "RACE x8 - same file (same SHA-256) imported by two sessions at once: exactly one CLOSED, the other FAILED (51052 or 51054), exactly one price row", [], r[0],
                "PASS" if not r[0] else "FAIL", error="" if not r[0] else str(r[0])); rec.results[-1]["observed_outcomes"] = r[1]
        def race_overlap(same_values, ticker, stock):
            dist = Counter(); bad = []
            days = ["2025-01-20", "2025-01-21", "2025-01-22", "2025-01-23", "2025-01-24", "2025-01-27", "2025-01-28", "2025-01-29"]
            for i, d in enumerate(days):
                pre = "ov" if same_values else "cf"
                sa, sb = H(f"{pre}a{i}"), H(f"{pre}b{i}")
                ra, rb = race(name, lambda s: import_one(s, ticker, d, 10, 11, 9, 10, 100, sa), lambda s: import_one(s, ticker, d, 10, 11, 9, 10 if same_values else 10.5, 100, sb))
                a = rows(c, "SELECT Status,RowsAccepted,RowsAlreadyPresent,RowsRejected FROM dbo.ImportBatch WHERE SourceSha256 IN(?,?) ORDER BY SourceSha256", sa, sb)
                n = scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=? AND TradeDate=?", stock, d)
                closed = [x for x in a if x[0] == "CLOSED"]
                accepted = sum(x[1] for x in closed)
                dist[(tuple(sorted(str(x) for x in (ra, rb))), tuple(sorted(x[0] for x in a)))] += 1
                if n != 1 or accepted != 1 or len(a) != 2: bad.append((d, ra, rb, [tuple(x) for x in a], n))
                if same_values and any(x[0] == "CLOSED" and x[1] + x[2] != 1 for x in a): bad.append(("ledger", d, [tuple(x) for x in a]))
            return bad, {f"{k[0]}|{k[1]}": v for k, v in dist.items()}
        r = race_overlap(True, "DEMO04", 4)
        rec.add("CONC-05", G, "RACE x8 - two different files (different SHA) carrying the SAME key and SAME values: one price row, exactly one batch reports it accepted, every attempt has a ledger row",
                [], r[0], "PASS" if not r[0] else "FAIL", error="" if not r[0] else str(r[0])); rec.results[-1]["observed_outcomes"] = r[1]
        r = race_overlap(False, "DEMO05", 5)
        rec.add("CONC-06", G, "RACE x8 - two files with the SAME key and DIFFERENT values: one price row, one winner, values never mixed; every attempt has a ledger row",
                [], r[0], "PASS" if not r[0] else "FAIL", error="" if not r[0] else str(r[0])); rec.results[-1]["observed_outcomes"] = r[1]
        rec.check("CONC-07", G, "After all import races the ledger reconciles with the data (no batch claims rows it does not own)", 0,
            lambda: scalar(c, "SELECT COUNT(*) FROM dbo.vw_ImportBatchSummary WHERE LedgerMatchesData=0"))
        # ---------------------------------------------------------------- membership / prediction interplay
        def overlap_race():
            dist = Counter(); bad = []
            for i in range(8):
                yr = 2030 + i
                ra, rb = race(name, lambda s: s.x(f"INSERT dbo.IndexMembership VALUES(2,7,'{yr}-03-01','{yr}-03-10',N'a')")[0], lambda s: s.x(f"INSERT dbo.IndexMembership VALUES(2,7,'{yr}-03-05','{yr}-03-20',N'b')")[0])
                dist[tuple(sorted(str(x) for x in (ra, rb)))] += 1
                n = scalar(c, f"SELECT COUNT(*) FROM dbo.IndexMembership WHERE IndexId=2 AND StockId=7 AND ValidFrom>='{yr}-01-01'")
                if n > 1 and (ra is None and rb is None): bad.append((yr, "BOTH COMMITTED", n))
                if n == 0: bad.append((yr, "NONE"))
            return bad, {"|".join(k): v for k, v in dist.items()}
        r = overlap_race()
        rec.add("CONC-08", G, "RACE x8 - two sessions insert OVERLAPPING membership intervals at once: never both persist (outcome: one 51004 or one deadlock victim 1205)", [], r[0],
                "PASS" if not r[0] else "FAIL", error="" if not r[0] else str(r[0])); rec.results[-1]["observed_outcomes"] = r[1]
        TG = str(scalar(c, "SELECT TradeDate FROM(SELECT TradeDate,ROW_NUMBER() OVER(ORDER BY TradeDate) rn FROM dbo.TradingDay WHERE DatasetId=2 AND TradeDate>'2025-01-27') q WHERE rn=5"))
        orphans = lambda: scalar(c, """SELECT COUNT(*) FROM dbo.Prediction p JOIN dbo.ModelRun r ON r.RunId=p.RunId JOIN dbo.Dataset d ON d.DatasetId=r.DatasetId
            WHERE d.UniverseIndexId IS NOT NULL AND NOT EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND m.StockId=p.StockId AND p.OriginDate BETWEEN m.ValidFrom AND m.ValidTo)""")
        def t9():
            r = block_test(name, f"EXEC dbo.usp_AddPrediction 3,7,'2025-01-27','{TG}',0.4", "UPDATE dbo.IndexMembership SET ValidTo='2025-01-24' WHERE IndexId=2 AND StockId=7 AND ValidFrom='2025-01-02'")
            return (r["a_err"], r["blocked"], r["b_err"], orphans(), str(scalar(c, "SELECT ValidTo FROM dbo.IndexMembership WHERE IndexId=2 AND StockId=7 AND ValidFrom='2025-01-02'")))
        rec.check("CONC-09", G, "Forecast insert (A, uncommitted) vs membership shrink (B): B is BLOCKED, then rejected 51043 - no forecast is left outside its universe", (None, True, 51043, 0, "2025-01-31"), t9)
        TG2 = str(scalar(c, "SELECT TradeDate FROM(SELECT TradeDate,ROW_NUMBER() OVER(ORDER BY TradeDate) rn FROM dbo.TradingDay WHERE DatasetId=2 AND TradeDate>'2025-01-28') q WHERE rn=5"))
        def t10():
            # shrink to 01-27 (the forecast stored by CONC-09 stays covered); a forecast dated 01-28 must then be refused
            r = block_test(name, "UPDATE dbo.IndexMembership SET ValidTo='2025-01-27' WHERE IndexId=2 AND StockId=7 AND ValidFrom='2025-01-02'", f"EXEC dbo.usp_AddPrediction 3,7,'2025-01-28','{TG2}',0.4")
            return (r["a_err"], r["blocked"], r["b_err"], orphans(), scalar(c, "SELECT COUNT(*) FROM dbo.Prediction WHERE RunId=3 AND StockId=7 AND OriginDate='2025-01-28'"))
        rec.check("CONC-10", G, "Reverse order: membership shrink (A, uncommitted) vs forecast insert (B): B is BLOCKED, then rejected 51041 - no orphan, no forecast stored", (None, True, 51041, 0, 0), t10)
        # ---------------------------------------------------------------- isolation levels
        PK = "DatasetId=1 AND StockId=1 AND TradeDate='2025-01-02'"
        base = float(scalar(c, f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
        def restore(): run(c, f"UPDATE dbo.DailyPrice SET ClosePrice={base} WHERE {PK}")
        def iso_rc_blocks():
            W, R = Sess(name), Sess(name, 600)
            try:
                W.x("BEGIN TRAN"); W.x(f"UPDATE dbo.DailyPrice SET ClosePrice={base}+0.5 WHERE {PK}")   # still within H>=C range
                n = R.x(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}")[0]
                return n
            finally:
                W.x("ROLLBACK"); W.close(); R.close()
        rec.check("CONC-11", G, "READ COMMITTED (default): a reader cannot see an uncommitted update - it waits (lock timeout 1222 after 0.6 s)", 1222, iso_rc_blocks)
        def iso_dirty():
            W, R = Sess(name), Sess(name)
            try:
                W.x("BEGIN TRAN"); W.x(f"UPDATE dbo.DailyPrice SET ClosePrice={base}+0.5 WHERE {PK}")
                R.x("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
                dirty = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                W.x("ROLLBACK")
                after = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                return (dirty - base, after - base)
            finally:
                W.close(); R.close()
        rec.check("CONC-12", G, "READ UNCOMMITTED: dirty read DOES happen (+0.5 seen), and the value later vanishes after the writer rolls back", (0.5, 0.0), iso_dirty)
        def iso_nonrepeatable(level):
            R, W = Sess(name), Sess(name, 600)
            try:
                R.x(f"SET TRANSACTION ISOLATION LEVEL {level}"); R.x("BEGIN TRAN")
                v1 = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                w_err = W.x(f"UPDATE dbo.DailyPrice SET ClosePrice={base}+0.25 WHERE {PK}")[0]
                v2 = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                R.x("COMMIT")
                return (round(v1 - base, 6), w_err, round(v2 - base, 6))
            finally:
                R.close(); W.close(); restore()
        rec.check("CONC-13", G, "READ COMMITTED: NON-REPEATABLE read - the same SELECT returns 0 then +0.25 inside one transaction", (0.0, None, 0.25), lambda: iso_nonrepeatable("READ COMMITTED"))
        rec.check("CONC-14", G, "REPEATABLE READ: the writer is blocked (1222) and the reader's two reads agree", (0.0, 1222, 0.0), lambda: iso_nonrepeatable("REPEATABLE READ"))
        run(c, f"ALTER DATABASE [{name}] SET ALLOW_SNAPSHOT_ISOLATION ON")
        def iso_snapshot():
            R, W = Sess(name), Sess(name)
            try:
                R.x("SET TRANSACTION ISOLATION LEVEL SNAPSHOT"); R.x("BEGIN TRAN")
                v1 = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                W.x("BEGIN TRAN"); W.x(f"UPDATE dbo.DailyPrice SET ClosePrice={base}+0.25 WHERE {PK}")
                t0 = time.time(); v_while_locked = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}")); fast = time.time() - t0 < 1.0
                W.x("COMMIT")
                v2 = float(R.q(f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                R.x("COMMIT")
                v3 = float(scalar(c, f"SELECT ClosePrice FROM dbo.DailyPrice WHERE {PK}"))
                return (round(v1 - base, 6), round(v_while_locked - base, 6), fast, round(v2 - base, 6), round(v3 - base, 6))
            finally:
                R.close(); W.close(); restore()
        rec.check("CONC-15", G, "SNAPSHOT isolation: reader never blocks, keeps seeing its snapshot (0) even after the writer commits; a new transaction sees +0.25", (0.0, 0.0, True, 0.0, 0.25), iso_snapshot)
        run(c, f"ALTER DATABASE [{name}] SET ALLOW_SNAPSHOT_ISOLATION OFF")
        OPEN = scalar(c, "SELECT BatchId FROM dbo.ImportBatch WHERE DatasetId=3 AND SourceKind='MANUAL_ENTRY' AND Status='OPEN'")
        def iso_phantom(level):
            R, W = Sess(name), Sess(name, 600)
            try:
                R.x(f"SET TRANSACTION ISOLATION LEVEL {level}"); R.x("BEGIN TRAN")
                n1 = R.q("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=8 AND TradeDate BETWEEN '2025-02-10' AND '2025-02-14'")
                w = W.x(f"INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,BatchId) VALUES(3,8,'2025-02-11',10,11,9,10,1,{OPEN})")[0]
                n2 = R.q("SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=8 AND TradeDate BETWEEN '2025-02-10' AND '2025-02-14'")
                R.x("COMMIT")
                return (n1, w, n2)
            finally:
                R.close(); W.close(); run(c, "DELETE dbo.DailyPrice WHERE DatasetId=3 AND StockId=8 AND TradeDate='2025-02-11'")
        rec.check("CONC-16", G, "READ COMMITTED: PHANTOM row - the same range count goes 0 -> 1 inside one transaction", (0, None, 1), lambda: iso_phantom("READ COMMITTED"))
        rec.check("CONC-17", G, "SERIALIZABLE: the range is locked; the inserting writer is blocked (1222) and the reader's counts agree (0, 0)", (0, 1222, 0), lambda: iso_phantom("SERIALIZABLE"))
        # ---------------------------------------------------------------- deadlock
        P1 = "DatasetId=1 AND StockId=1 AND TradeDate='2025-01-02'"; P2 = "DatasetId=1 AND StockId=2 AND TradeDate='2025-01-02'"
        def deadlock():
            A, B = Sess(name, 20000), Sess(name, 20000); res = {}
            try:
                A.x("BEGIN TRAN"); B.x("BEGIN TRAN")
                A.x(f"UPDATE dbo.DailyPrice SET Volume=Volume+1 WHERE {P1}"); B.x(f"UPDATE dbo.DailyPrice SET Volume=Volume+1 WHERE {P2}")
                ta, ba = bg(lambda: A.x(f"UPDATE dbo.DailyPrice SET Volume=Volume+1 WHERE {P2}")[0])
                time.sleep(1.0)
                tb, bb = bg(lambda: B.x(f"UPDATE dbo.DailyPrice SET Volume=Volume+1 WHERE {P1}")[0])
                ta.join(30); tb.join(30)
                ea, eb = ba.get("r"), bb.get("r")
                survivor = A if eb == 1205 else B
                victim = B if eb == 1205 else A
                tc = scalar(victim.c, "SELECT @@TRANCOUNT")                           # a deadlock victim has been rolled back by the engine
                survivor.x("ROLLBACK")
                # retry contract: the victim simply re-runs its whole transaction
                victim.x("BEGIN TRAN"); r1 = victim.x(f"UPDATE dbo.DailyPrice SET Volume=Volume+1 WHERE {P1 if victim is A else P2}")[0]; r2 = victim.x(f"UPDATE dbo.DailyPrice SET Volume=Volume+1 WHERE {P2 if victim is A else P1}")[0]; victim.x("ROLLBACK")
                return (sorted(str(x) for x in (ea, eb)), tc, (r1, r2))
            finally:
                A.close(); B.close()
        rec.check("CONC-18", G, "DEADLOCK (opposite update order): the engine kills exactly ONE session with 1205 and rolls it back; the other proceeds; the victim's retry then succeeds", (["1205", "None"], 0, (None, None)), deadlock)
        rec.check("CONC-19", G, "The concurrency experiments left the seed data intact (prices of dataset 1 unchanged: 280 rows, volume checksum equals the fixture)", (280, True),
            lambda: (scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=1"), scalar(c, "SELECT SUM(CAST(Volume AS bigint)) FROM dbo.DailyPrice WHERE DatasetId=1") == sum(int(p["Volume"]) for p in __import__("independent_eval").load()["DailyPrice"] if p["DatasetId"] == 1)))
        rec.add("CONC-20", G, "Lock escalation under load, Availability-Group / replica behaviour, sustained multi-user throughput", "n/a", "n/a", "NOT RUN",
                error="NOT VERIFIED: only two-session experiments on one instance were executed.")
    finally:
        c.close(); drop_db(name)
