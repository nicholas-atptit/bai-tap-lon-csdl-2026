"""V1 -> V2 compatibility matrix: the UNMODIFIED V1 44-test file (byte-identical to base commit c8f7c39) is executed against a fresh V2 database.
A V1 test that fails is only tolerated if (a) it is listed below with the exact error number we expect and a stated reason, AND (b) it fails with that very error.
Tolerated tests are reported NOT APPLICABLE (superseded by a V2 contract change) and point to their V2 replacement; anything else is FAIL."""
from __future__ import annotations
import hashlib, re, subprocess
from common import *

G = "COMPAT"
BASE = "c8f7c39"
SUPERSEDED = {
    "FK rejects date outside calendar": (515, "V2 DailyPrice.BatchId is NOT NULL (provenance): a price with no import batch is refused earlier (515) than the calendar FK (547).", "INT-12, INT-17"),
    "Schema thirteen tables": (51900, "V2 has 16 entity tables + 1 staging table (ImportBatch, ImportReject, PriceCorrectionLog added): the V1 literal 13 is obsolete.", "DEP-02"),
    "SP comparison uses common observations": (213, "usp_CompareModels result set widened (RunCode, EvaluableOwn, CommonObservations, NaturalLogLoss): V1 INSERT..EXEC into a 6-column table no longer matches.", "EVAL-21, EVAL-22"),
    "SP performance returns evaluated rows": (213, "usp_GetModelPerformance result set widened (coverage and exclusion accounting): V1 INSERT..EXEC into a narrow table no longer matches.", "EVAL-01..EVAL-05, EVAL-28"),
    "SP prediction insert then replay": (51041, "V2 enforces the point-in-time universe: a brand-new stock outside the dataset's universe index cannot be forecast (51041).", "PROC-15, PROC-17"),
    "SP price explicit update": (51055, "V2 requires a written @Reason for any price correction and logs old/new values (51055).", "PROC-04, PROC-05"),
}

def run_all(rec: Recorder, ctx: dict):
    base = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:sql/08_validation_tests.sql"], capture_output=True).stdout
    cur = (ROOT / "sql" / "08_validation_tests.sql").read_bytes()
    rec.check("COMPAT-00", G, f"V1 test file is byte-identical to base commit {BASE} (SHA-256 {hashlib.sha256(base).hexdigest()[:16]}...)", True, lambda: hashlib.sha256(base).digest() == hashlib.sha256(cur).digest())
    name, rc, out = deploy_v2("v1c")
    try:
        text = cur.decode("utf-8-sig").replace("MarketLabVN30_Demo", name)
        rc, o = sqlcmd(None, text=text)
        (ctx["outdir"] / "v1_tests_on_v2.log").write_text(o, encoding="utf-8")
        res = [m.groups() for m in (re.match(r"^(.*?)\|(PASS|FAIL)\|(.*)$", ln) for ln in o.splitlines()) if m]
        rec.check("COMPAT-01", G, "All 44 V1 tests were executed and reported by the unmodified harness", 44, lambda: len(res))
        k = 1
        for tname, status, ev in res:
            k += 1; tid = f"COMPAT-{k:02d}"
            if status == "PASS":
                rec.add(tid, G, f"V1 test '{tname}' passes unchanged on V2", "PASS", "PASS", "PASS", "v1_tests_on_v2.log")
            elif tname in SUPERSEDED and ev.startswith(f"{SUPERSEDED[tname][0]}:"):
                n, why, repl = SUPERSEDED[tname]
                rec.add(tid, G, f"V1 test '{tname}': assertion superseded by V2 - {why} Replacement: {repl}", f"fails with {n}", ev[:160], "NOT APPLICABLE", "v1_tests_on_v2.log")
            else:
                rec.add(tid, G, f"V1 test '{tname}' FAILS on V2 and is not an accepted contract change", "PASS", ev[:300], "FAIL", "v1_tests_on_v2.log", ev[:300])
        npass = sum(1 for r in res if r[1] == "PASS"); nsup = sum(1 for r in res if r[1] == "FAIL" and r[0] in SUPERSEDED)
        rec.check("COMPAT-99", G, "Matrix totals: 38 V1 tests pass unchanged, 6 superseded by documented contract changes, 0 unexplained", (38, 6, 44), lambda: (npass, nsup, len(res)))
        # V1 read-only query pack against V2 (read layer compatibility)
        q = (ROOT / "sql" / "07_business_queries.sql").read_text(encoding="utf-8-sig").replace("MarketLabVN30_Demo", name)
        rc, qo = sqlcmd(None, text=q)
        (ctx["outdir"] / "v1_queries_on_v2.log").write_text(qo, encoding="utf-8")
        rec.check("COMPAT-98", G, "The V1 business-query pack (Q01-Q16) still executes against V2 without error", 0, lambda: rc, "v1_queries_on_v2.log")
    finally:
        drop_db(name)
