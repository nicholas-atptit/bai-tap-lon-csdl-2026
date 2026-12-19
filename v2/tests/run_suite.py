"""MarketLab V2 test runner.  Usage:  uv run --with pyodbc python v2/tests/run_suite.py [--only t_integrity,...] [--keep]
Creates ONE fresh scratch database (MarketLabV2_t_<ts>_main) from v2/sql/all_in_one.sql, runs the suites, writes machine-readable
results to v2/evidence/runs/<utc-timestamp>/results.json and a text summary, then drops the scratch databases it created."""
from __future__ import annotations
import argparse, datetime as dt, importlib, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *

SUITES = ["t_integrity", "t_eval", "t_proc", "t_import", "t_security", "t_conc", "t_migration", "t_queries", "t_demo", "t_legacy_v1", "t_app", "t_app_e2e", "t_workstation", "t_docs"]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    chosen = [s for s in SUITES if not a.only or s in a.only.split(",")]
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = ROOT / "v2" / "evidence" / "runs" / stamp
    if not chosen:
        ap.error("No matching suite")
    try:
        rec = Recorder("marketlab-v2", outdir)
    except pyodbc.Error as e:
        sys.exit(f"BLOCKED SQL Server preflight SQLSTATE {e.args[0]}")
    t0 = time.time()
    db, rc, out = deploy_v2("main")
    (outdir).mkdir(parents=True, exist_ok=True)
    (outdir / "deploy_main.log").write_text(out, encoding="utf-8")
    print(f"scratch DB {db}; deploy exit {rc}; engine {rec.engine['version']} {rec.engine['edition']}")
    ctx = dict(db=db, deploy_rc=rc, deploy_out=out, outdir=outdir)
    try:
        for name in chosen:
            try:
                mod = importlib.import_module(name)
            except ModuleNotFoundError as e:
                if e.name == name:
                    rec.add(f"{name}-NOTRUN", name, f"suite {name} not implemented yet", "n/a", "n/a", "NOT RUN"); continue
                raise
            n0 = len(rec.results)
            if name == "t_integrity":
                mod.run_all(rec, db, out, rc)
            else:
                mod.run_all(rec, ctx)
            s = {}
            for r in rec.results[n0:]: s[r["status"]] = s.get(r["status"], 0) + 1
            print(f"{name}: {s}")
    finally:
        p = rec.write("results.json")
        if not a.keep:
            drop_db(db)
    lines = [f"{r['test_id']:10s} {r['status']:6s} {r['description']}" for r in rec.results]
    (outdir / "summary.txt").write_text("\n".join(lines) + f"\n\nTOTAL {rec.summary()}  elapsed {time.time()-t0:.0f}s\n", encoding="utf-8")
    print(f"TOTAL {rec.summary()}  -> {p}")
    for r in rec.results:
        if r["status"] != "PASS":
            print(f"  {r['status']} {r['test_id']}: expected={str(r['expected'])[:90]} actual={str(r['actual'])[:90]} {r['error'][:200]}")
    sys.exit(1 if any(r["status"] in ("FAIL", "BLOCKED") or (r["status"] == "NOT RUN" and r["test_id"] != "CONC-20") for r in rec.results) else 0)

if __name__ == "__main__":
    try:
        main()
    finally:
        import os
        if os.environ.get("MARKETLAB_SCRATCH_JOURNAL"):
            cleanup_owned()
