"""Backup / restore demonstration on THROW-AWAY databases only (no user database is read, backed up or restored over).
Steps: deploy scratch DB -> record fingerprint -> BACKUP WITH CHECKSUM (+RESTORE VERIFYONLY) -> corrupt the source (simulate a bad update)
-> RESTORE into a NEW isolated database name (WITH MOVE) -> verify fingerprint equals the pre-corruption fingerprint and the V2 test-critical
objects work -> drop both databases and delete the backup file. Writes v2/evidence/backup_restore/result.json.
  uv run --no-project --with pyodbc python v2/scripts/backup_restore_demo.py"""
from __future__ import annotations
import datetime as dt, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from common import *

OUT = Path(__file__).resolve().parents[1] / "evidence" / "backup_restore"
TABLES = ["Market", "Industry", "Stock", "StockIndex", "IndexMembership", "Dataset", "TradingDay", "ImportBatch", "ImportReject", "DailyPrice", "PriceCorrectionLog",
          "ForecastModel", "TargetDefinition", "ModelRun", "ForecastOrigin", "Prediction"]

def fingerprint(c):
    fp = {}
    for t in TABLES:
        n, h = rows(c, f"SELECT COUNT_BIG(*), CHECKSUM_AGG(CHECKSUM(*)) FROM dbo.{t}")[0]
        fp[t] = [int(n), None if h is None else int(h)]
    return fp

def main():
    res = dict(engine=engine_info(), steps=[], status="NOT RUN")
    name, rc, out = deploy_v2("bkp")
    restored = name + "r"   # still matches the scratch-name pattern so drop_db accepts it
    bak = None
    try:
        c = connect("master", autocommit=True)
        d = rows(c, "SELECT CONVERT(nvarchar(400),SERVERPROPERTY('InstanceDefaultBackupPath'))")[0][0]
        if not d:
            res.update(status="BLOCKED", error="InstanceDefaultBackupPath is NULL: no writable backup directory is known to the instance"); return res
        bak = os.path.join(d, name + ".bak")
        fp0 = fingerprint(connect(name))
        res["steps"].append(dict(step="fingerprint before backup", rows={k: v[0] for k, v in fp0.items()}))
        run(c, f"BACKUP DATABASE [{name}] TO DISK=N'{bak}' WITH CHECKSUM, INIT, COPY_ONLY, FORMAT")
        res["steps"].append(dict(step="BACKUP WITH CHECKSUM", ok=True))
        run(c, f"RESTORE VERIFYONLY FROM DISK=N'{bak}' WITH CHECKSUM")
        res["steps"].append(dict(step="RESTORE VERIFYONLY WITH CHECKSUM", ok=True))
        # simulate damage in the SOURCE database
        cs = connect(name)
        run(cs, "ALTER TABLE dbo.DailyPrice DISABLE TRIGGER ALL; UPDATE dbo.DailyPrice SET ClosePrice=ClosePrice WHERE DatasetId=1 AND 1=0; "
                "DELETE dbo.Prediction WHERE RunId=1; ALTER TABLE dbo.DailyPrice ENABLE TRIGGER ALL")
        damaged = fingerprint(cs)["Prediction"][0]
        res["steps"].append(dict(step="simulated damage in source: deleted run 1 forecasts", prediction_rows_after=damaged, before=fp0["Prediction"][0]))
        files = rows(c, f"RESTORE FILELISTONLY FROM DISK=N'{bak}'")
        dd = rows(c, "SELECT CONVERT(nvarchar(400),SERVERPROPERTY('InstanceDefaultDataPath')), CONVERT(nvarchar(400),SERVERPROPERTY('InstanceDefaultLogPath'))")[0]
        moves = []
        for f in files:
            logical, ftype = f[0], f[2]
            tgt = os.path.join(dd[1] if ftype == "L" else dd[0], f"{restored}_{logical}.{'ldf' if ftype == 'L' else 'mdf'}")
            moves.append(f"MOVE N'{logical}' TO N'{tgt}'")
        run(c, f"RESTORE DATABASE [{restored}] FROM DISK=N'{bak}' WITH CHECKSUM, RECOVERY, " + ", ".join(moves))
        res["steps"].append(dict(step="RESTORE into NEW database (WITH MOVE)", ok=True, new_name=restored))
        cr = connect(restored); fp1 = fingerprint(cr)
        same = fp0 == fp1
        res["steps"].append(dict(step="fingerprint restored == fingerprint before damage", equal=same, mismatches=[k for k in fp0 if fp0[k] != fp1[k]]))
        # restored DB must behave like a V2 database
        ok_marker = rows(cr, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name IN('MarketLabSchema','MarketLabDeployState') ORDER BY name")
        trig = scalar(cr, "SELECT COUNT(*) FROM sys.triggers WHERE parent_class=1 AND is_disabled=0")
        ev = rows(cr, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation('20250219') WHERE EvalStatus='ELIGIBLE'")[0][0]
        res["steps"].append(dict(step="restored DB works", markers=[r[0] for r in ok_marker], enabled_triggers=int(trig), eligible_at_20250219=int(ev)))
        good = same and int(trig) == 15 and [r[0] for r in ok_marker] == ["COMPLETE", "2.0"]
        res["status"] = "PASS" if good else "FAIL"
        res["restore_point_in_time"] = "NOT VERIFIED (full-recovery log backups / STOPAT not exercised)"
        cr.close(); cs.close(); c.close()
    except Exception as e:                                                                # noqa: BLE001
        res.update(status="FAIL", error=str(e)[:500])
    finally:
        for n in (restored, name): drop_db(n)
        if bak:
            try: os.remove(bak); res["backup_file_deleted"] = True
            except OSError as e: res["backup_file_deleted"] = f"NO ({type(e).__name__}); file left in the instance backup directory"
    res["timestamp"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"); res["commit"] = git_sha()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    return res

if __name__ == "__main__":
    r = main(); print(json.dumps(r, indent=1, default=str)); sys.exit(0 if r["status"] == "PASS" else 1)
