"""Before/after object inventory, MEASURED from sys.* on freshly deployed scratch databases (V1 from the untouched V1 script, V2 from v2/sql/all_in_one.sql).
  uv run --no-project --with pyodbc python v2/scripts/object_inventory.py        -> v2/evidence/final/object_inventory.json (+ prints a table)"""
from __future__ import annotations
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from common import *   # noqa

V1_AIO = ROOT / "sql" / "all_in_one.sql"
Q = {
 "tables (user)": "SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0",
 "columns": "SELECT COUNT(*) FROM sys.columns c JOIN sys.tables t ON t.object_id=c.object_id WHERE t.is_ms_shipped=0",
 "primary keys": "SELECT COUNT(*) FROM sys.key_constraints WHERE type='PK'",
 "unique constraints": "SELECT COUNT(*) FROM sys.key_constraints WHERE type='UQ'",
 "foreign keys": "SELECT COUNT(*) FROM sys.foreign_keys",
 "check constraints": "SELECT COUNT(*) FROM sys.check_constraints",
 "default constraints": "SELECT COUNT(*) FROM sys.default_constraints",
 "triggers": "SELECT COUNT(*) FROM sys.triggers WHERE parent_class=1",
 "views": "SELECT COUNT(*) FROM sys.views WHERE is_ms_shipped=0",
 "stored procedures": "SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped=0",
 "functions": "SELECT COUNT(*) FROM sys.objects WHERE type IN ('FN','IF','TF') AND is_ms_shipped=0",
 "indexes (non-PK/UQ, user tables)": "SELECT COUNT(*) FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id WHERE t.is_ms_shipped=0 AND i.type>0 AND i.is_primary_key=0 AND i.is_unique_constraint=0",
 "database roles (custom)": "SELECT COUNT(*) FROM sys.database_principals WHERE type='R' AND is_fixed_role=0 AND principal_id>0 AND name<>'public'",
}

def measure(name):
    c = connect(name); out = {k: int(scalar(c, q)) for k, q in Q.items()}; c.close(); return out

def main():
    res = {}
    v1 = new_db_name("inv1"); v2 = None
    import os
    if os.environ.get("MARKETLAB_SCRATCH_JOURNAL"):
        create_scratch(v1)
    try:
        text = V1_AIO.read_text(encoding="utf-8-sig").replace("MarketLabVN30_Demo", v1)
        rc, _ = sqlcmd(None, text=text); assert rc == 0, "V1 deploy failed"
        res["V1"] = measure(v1)
        v2, rc, _ = deploy_v2("inv2"); assert rc == 0, "V2 deploy failed"
        res["V2"] = measure(v2)
    finally:
        drop_db(v1)
        if v2: drop_db(v2)
    out = ROOT / "v2" / "evidence" / "final" / "object_inventory.json"; out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"engine": engine_info()["version"], **res}, indent=1), encoding="utf-8")
    print(f"{'object':38}{'V1':>6}{'V2':>6}")
    for k in Q: print(f"{k:38}{res['V1'][k]:>6}{res['V2'][k]:>6}")

if __name__ == "__main__":
    try:
        main()
    finally:
        import os
        if os.environ.get("MARKETLAB_SCRATCH_JOURNAL"):
            cleanup_owned()
