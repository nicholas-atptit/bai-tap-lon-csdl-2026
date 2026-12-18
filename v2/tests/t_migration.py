"""V1 (schema 1.0) -> V2 (schema 2.0) migration: losslessness, convergence with a fresh install, idempotency, resumability, refusals."""
from __future__ import annotations
import hashlib, re
from common import *
from common import SQL_AIO

G = "MIG"
MIG = ROOT / "v2" / "migrations" / "V1_to_V2.sql"
V1TABLES = ["Market", "Industry", "Stock", "Dataset", "TradingDay", "DailyPrice", "StockIndex", "IndexMembership", "ForecastModel", "TargetDefinition", "ModelRun", "ForecastOrigin", "Prediction"]

def deploy_v1(tag):
    name = new_db_name(tag)
    text = V1_AIO.read_text(encoding="utf-8-sig").replace("MarketLabVN30_Demo", name)
    rc, out = sqlcmd(None, text=text)
    return name, rc, out

def migrate(name, text=None):
    t = (text or MIG.read_text(encoding="utf-8-sig")).replace("CHANGE_ME_V1_DATABASE", name)
    return sqlcmd(None, text=t)

def v1_columns(c):
    return {t: [r[0] for r in rows(c, "SELECT c.name FROM sys.columns c WHERE c.object_id=OBJECT_ID(?) ORDER BY c.column_id", f"dbo.{t}")] for t in V1TABLES}

def table_hashes(c, cols):
    out = {}
    for t, cl in cols.items():
        data = rows(c, f"SELECT {','.join(f'[{x}]' for x in cl)} FROM dbo.[{t}]")
        out[t] = (len(data), hashlib.sha256("\n".join(sorted(repr(tuple(str(v) for v in r)) for r in data)).encode()).hexdigest())
    return out

def signature(c) -> dict:
    S = {}
    S["columns"] = {"|".join(str(x) for x in r) for r in rows(c, """SELECT SCHEMA_NAME(t.schema_id)+'.'+t.name+'.'+c.name,ty.name,c.max_length,c.precision,c.scale,CAST(c.is_nullable AS int)
        FROM sys.tables t JOIN sys.columns c ON c.object_id=t.object_id JOIN sys.types ty ON ty.user_type_id=c.user_type_id WHERE t.is_ms_shipped=0""")}
    S["checks"] = {f"{r[0]}|{r[1]}|{re.sub(chr(32),'',r[2])}" for r in rows(c, "SELECT OBJECT_NAME(parent_object_id),name,definition FROM sys.check_constraints")}
    S["defaults"] = {f"{r[0]}|{r[1]}|{r[2]}|{r[3]}" for r in rows(c, "SELECT OBJECT_NAME(d.parent_object_id),COL_NAME(d.parent_object_id,d.parent_column_id),d.name,d.definition FROM sys.default_constraints d")}
    S["keys"] = {f"{r[0]}|{r[1]}|{r[2]}|{r[3]}" for r in rows(c, """SELECT OBJECT_NAME(k.parent_object_id),k.name,k.type,(SELECT STRING_AGG(COL_NAME(ic.object_id,ic.column_id),',') WITHIN GROUP(ORDER BY ic.key_ordinal)
        FROM sys.index_columns ic WHERE ic.object_id=k.parent_object_id AND ic.index_id=k.unique_index_id) FROM sys.key_constraints k""")}
    S["fks"] = {f"{r[0]}|{r[1]}|{r[2]}|{r[3]}|{r[4]}" for r in rows(c, """SELECT OBJECT_NAME(f.parent_object_id),f.name,OBJECT_NAME(f.referenced_object_id),f.delete_referential_action,
        (SELECT STRING_AGG(COL_NAME(fc.parent_object_id,fc.parent_column_id)+'>'+COL_NAME(fc.referenced_object_id,fc.referenced_column_id),',') WITHIN GROUP(ORDER BY fc.constraint_column_id)
         FROM sys.foreign_key_columns fc WHERE fc.constraint_object_id=f.object_id) FROM sys.foreign_keys f""")}
    S["indexes"] = {f"{r[0]}|{r[1]}|{r[2]}|{r[3]}|{r[4]}" for r in rows(c, """SELECT OBJECT_NAME(i.object_id),i.name,i.is_unique,ISNULL(i.filter_definition,''),
        (SELECT STRING_AGG(COL_NAME(ic.object_id,ic.column_id)+CASE WHEN ic.is_included_column=1 THEN '+' ELSE '' END,',') WITHIN GROUP(ORDER BY ic.is_included_column,ic.key_ordinal,ic.column_id)
         FROM sys.index_columns ic WHERE ic.object_id=i.object_id AND ic.index_id=i.index_id) FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id WHERE i.name IS NOT NULL AND t.is_ms_shipped=0""")}
    S["triggers"] = {f"{r[0]}|{r[1]}|{r[2]}" for r in rows(c, "SELECT name,OBJECT_NAME(parent_id),is_disabled FROM sys.triggers WHERE is_ms_shipped=0")}
    S["modules"] = {f"{r[0]}|{r[1]}|{hashlib.sha256(re.sub(r'\\s+', ' ', r[2]).strip().encode()).hexdigest()[:16]}" for r in rows(c,
        "SELECT o.name,o.type,m.definition FROM sys.sql_modules m JOIN sys.objects o ON o.object_id=m.object_id WHERE o.is_ms_shipped=0")}
    S["roles"] = {r[0] for r in rows(c, "SELECT name FROM sys.database_principals WHERE type='R' AND name LIKE 'ml[_]%'")}
    S["perms"] = {f"{r[0]}|{r[1]}|{r[2]}|{r[3]}" for r in rows(c, """SELECT USER_NAME(p.grantee_principal_id),p.permission_name,p.state_desc,ISNULL(OBJECT_NAME(p.major_id),CAST(p.class_desc AS varchar(30))) FROM sys.database_permissions p
        WHERE USER_NAME(p.grantee_principal_id) LIKE 'ml[_]%'""")}
    return S

def run_all(rec: Recorder, ctx: dict):
    v1, rc1, out1 = deploy_v1("mig")
    fresh = None
    c = None
    try:
        c = connect(v1)
        rec.check("MIG-01", G, "Baseline: the V1 deployment script builds a schema-1.0 database with 13 tables", (0, "1.0", 13),
            lambda: (rc1, scalar(c, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabSchema'"), scalar(c, "SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0")))
        import importlib.util as _u; _spec = _u.spec_from_file_location("build_v2", ROOT / "v2" / "scripts" / "build_v2.py"); _bm = _u.module_from_spec(_spec); _spec.loader.exec_module(_bm)
        rec.check("MIG-01b", G, "The 53 V1 constraint names pinned in the migration precondition equal those of a fresh V1 deployment (guards against drift)", sorted(_bm.V1_CONSTRAINTS),
            lambda: sorted(r[0] for r in rows(c, "SELECT name FROM sys.objects WHERE type IN('PK','UQ','F','C')")))
        cols = v1_columns(c); before = table_hashes(c, cols)
        expected_counts = {"Market": 1, "Industry": 2, "Stock": 8, "Dataset": 1, "TradingDay": 42, "DailyPrice": 280, "StockIndex": 1, "IndexMembership": 8, "ForecastModel": 2, "TargetDefinition": 1, "ModelRun": 2, "ForecastOrigin": 34, "Prediction": 258}
        rec.check("MIG-02", G, "Baseline row counts of the V1 sample database", expected_counts, lambda: {t: n for t, (n, h) in before.items()})
        # ------------------------------------------------------------ run the migration
        c.close(); c = None
        rc, o = migrate(v1)
        (ctx["outdir"] / "migration_v1_to_v2.log").write_text(o, encoding="utf-8")
        c = connect(v1)
        rec.check("MIG-03", G, "Migration exits 0 and reports MIGRATION_COMPLETE; schema marker is 2.0 / COMPLETE", (0, True, "2.0", "COMPLETE"),
            lambda: (rc, "MIGRATION_COMPLETE" in o, scalar(c, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabSchema'"),
                     scalar(c, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabDeployState'")), "migration_v1_to_v2.log")
        rec.check("MIG-04", G, "LOSSLESS: SHA-256 of every row of every V1 table (V1 columns only, incl. LoadedAt) is identical before and after migration", before, lambda: table_hashes(c, cols))
        rec.check("MIG-05", G, "Every price row now cites exactly one LEGACY_MIGRATION batch of ITS dataset; the batch ledger reconciles (280 = received = accepted)", (280, 1, 280, 280, "CLOSED", 0),
            lambda: (scalar(c, "SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.ImportBatch b ON b.BatchId=p.BatchId AND b.DatasetId=p.DatasetId WHERE b.SourceKind='LEGACY_MIGRATION'"),
                     scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch"), scalar(c, "SELECT RowsReceived FROM dbo.ImportBatch"), scalar(c, "SELECT RowsAccepted FROM dbo.ImportBatch"),
                     scalar(c, "SELECT Status FROM dbo.ImportBatch"), scalar(c, "SELECT COUNT(*) FROM dbo.vw_ImportBatchSummary WHERE LedgerMatchesData=0")))
        rec.check("MIG-06", G, "Unknown stays unknown: AdjustmentBasis=UNKNOWN, UniverseIndexId=NULL (no invented universe), synthetic dataset rights=SYNTHETIC_OWN", ("UNKNOWN", None, "SYNTHETIC_OWN"),
            lambda: tuple(rows(c, "SELECT AdjustmentBasis,UniverseIndexId,RightsStatus FROM dbo.Dataset")[0]))
        # ------------------------------------------------------------ convergence with a fresh install
        fresh, rcf, outf = deploy_v2("migfresh")
        cf = connect(fresh)
        sm, sf = signature(c), signature(cf)
        diffs = {k: {"only_migrated": sorted(sm[k] - sf[k]), "only_fresh": sorted(sf[k] - sm[k])} for k in sm if sm[k] != sf[k]}
        (ctx["outdir"] / "migration_schema_diff.json").write_text(__import__("json").dumps({"differences": diffs, "compared": {k: len(v) for k, v in sf.items()}}, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        rec.check("MIG-07", G, "CONVERGENCE: a migrated database has the same columns, keys, FKs, checks, defaults, indexes, triggers, routines (definition hash) and permissions as a fresh V2 install", {}, lambda: diffs, "migration_schema_diff.json")
        cf.close()
        # ------------------------------------------------------------ the V2 rules work on migrated data
        rec.check("MIG-08", G, "V1 evaluation results are reproduced on the migrated database (run 1: 128 evaluated, Brier 0.25; run 2: Brier 0.411433)", [(1, 128, 0.25), (2, 128, 0.411433)],
            lambda: [(int(r[0]), int(r[1]), round(float(r[2]), 6)) for r in rows(c, "SELECT RunId,EvaluatedRows,BrierScore FROM dbo.vw_ModelPerformance ORDER BY RunId")])
        def neg(sql, setup=""):
            cc = connect(v1, autocommit=False)
            try:
                if setup: run(cc, setup)
                return attempt(cc, sql)[0]
            finally:
                cc.rollback(); cc.close()
        rec.check("MIG-09", G, "V2 triggers are live on the migrated database: prediction UPDATE 51040; sealed ledger row 51045; price without batch 515", (51040, 51045, 515),
            lambda: (neg("UPDATE dbo.Prediction SET ProbabilityPositive=0.5 WHERE RunId=1 AND StockId=1 AND OriginDate=(SELECT MIN(OriginDate) FROM dbo.ForecastOrigin)"),
                     neg("UPDATE dbo.ImportBatch SET SourceLabel=N'x'"),
                     neg("INSERT dbo.DailyPrice(DatasetId,StockId,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES(1,1,'2025-02-20',1,1,1,1,1)")))
        # ------------------------------------------------------------ idempotency and resumability
        h1 = table_hashes(c, cols); sig1 = signature(c)
        c.close(); c = None
        rc2, o2 = migrate(v1); (ctx["outdir"] / "migration_rerun.log").write_text(o2, encoding="utf-8")
        c = connect(v1)
        rec.check("MIG-10", G, "IDEMPOTENT: running the migration again exits 0, says nothing to do, and changes neither data nor schema", (0, True, True, True),
            lambda: (rc2, "khong co gi can lam" in o2, table_hashes(c, cols) == h1, signature(c) == sig1), "migration_rerun.log")
        run(c, "EXEC sys.sp_updateextendedproperty @name=N'MarketLabSchema',@value=N'1.0'; EXEC sys.sp_updateextendedproperty @name=N'MarketLabDeployState',@value=N'MIGRATING'")
        c.close(); c = None
        rc3, o3 = migrate(v1); (ctx["outdir"] / "migration_resume.log").write_text(o3, encoding="utf-8")
        c = connect(v1)
        rec.check("MIG-11", G, "RESUMABLE: with the version flipped back to 1.0 (as after a crash before the last step) the migration completes again without duplicating the legacy batch", (0, True, 1, True, "2.0"),
            lambda: (rc3, "MIGRATION_COMPLETE" in o3, scalar(c, "SELECT COUNT(*) FROM dbo.ImportBatch"), table_hashes(c, cols) == h1,
                     scalar(c, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabSchema'")), "migration_resume.log")
        # ------------------------------------------------------------ refusals
        def refuse_unrelated():
            n = new_db_name("migunrel"); cm = connect("master")
            try:
                run(cm, f"CREATE DATABASE [{n}]"); cu = connect(n); run(cu, "CREATE TABLE dbo.Mine(x int); INSERT dbo.Mine VALUES(7)"); cu.close()
                rc, o = migrate(n); cu = connect(n); r = (rc != 0, scalar(cu, "SELECT COUNT(*) FROM sys.tables"), scalar(cu, "SELECT x FROM dbo.Mine"), "Khong phai database MarketLab 1.0" in o); cu.close(); return r
            finally:
                run(cm, f"IF DB_ID(N'{n}') IS NOT NULL BEGIN ALTER DATABASE [{n}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{n}]; END"); cm.close()
        rec.check("MIG-12", G, "REFUSES an unrelated database and leaves it untouched", (True, 1, 7, True), refuse_unrelated)
        def refuse_disabled_trigger():
            v1b, rcb, _ = deploy_v1("migtrg")
            try:
                cb = connect(v1b); run(cb, "DISABLE TRIGGER dbo.tr_Prediction_Eligibility ON dbo.Prediction"); cb.close()
                rc, o = migrate(v1b); cb = connect(v1b)
                r = (rc != 0, scalar(cb, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabSchema'"), scalar(cb, "SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0"))
                cb.close(); return r
            finally:
                drop_db(v1b)
        rec.check("MIG-13", G, "REFUSES a V1 database with a disabled business trigger (data may already violate the rules); stays 1.0 with 13 tables", (True, "1.0", 13), refuse_disabled_trigger)
        def refuse_v1_tamper():
            v1b, rcb, _ = deploy_v1("migtam")
            try:
                cb = connect(v1b); fk = scalar(cb, "SELECT TOP 1 name FROM sys.foreign_keys WHERE parent_object_id=OBJECT_ID('dbo.Prediction') ORDER BY name")
                run(cb, f"ALTER TABLE dbo.Prediction DROP CONSTRAINT [{fk}]"); cb.close()
                rc, o = migrate(v1b); cb = connect(v1b)
                r = (rc != 0, fk in o, scalar(cb, "SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name='MarketLabSchema'"), scalar(cb, "SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0"))
                cb.close(); return r
            finally:
                drop_db(v1b)
        rec.check("MIG-14", G, "REFUSES a tampered V1 schema (a dropped foreign key): names the missing constraint, stays 1.0 with 13 tables", (True, True, "1.0", 13), refuse_v1_tamper)
    finally:
        if c:
            c.close()
        drop_db(v1)
        if fresh: drop_db(fresh)
