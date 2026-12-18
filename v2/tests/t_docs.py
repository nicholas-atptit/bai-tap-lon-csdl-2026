"""Documentation consistency: required deliverables exist, every test ID quoted in a document exists in THIS run, the ERD metadata equals the live schema,
error codes quoted anywhere are documented, and no document claims a gate/number that the evidence contradicts."""
from __future__ import annotations
import json, re
from common import *

G = "DOCS"
DOCS = ROOT / "v2" / "docs"
REQUIRED = ["BASELINE_AUDIT.md", "RESEARCH_INTEGRATION_MATRIX.md", "NORMALIZATION_DESIGN.md", "ERROR_CODES.md", "TRANSACTIONS_CONCURRENCY.md", "SECURITY_GUIDE.md",
            "INDEXING_PERFORMANCE.md", "BACKUP_RESTORE.md", "EVALUATION_DEFINITION.md", "QUERY_HANDBOOK.md", "DEMO_GUIDE.md", "DEFENSE_HANDBOOK.md", "DATA_DICTIONARY.md",
            "V1_COMPATIBILITY.md", "MIGRATION_GUIDE.md", "TESTING.md", "LIMITATIONS.md", "GATES.md", "erd/logical.mmd", "erd/conceptual.mmd", "erd/physical_erd.png", "erd/physical_erd.svg",
            "erd/physical_erd.pdf", "erd/conceptual_erd.png", "erd/PHYSICAL_SCHEMA.md"]
TOP = ["README.md", "START_HERE.md", "CHANGELOG.md"]
ID_RE = re.compile(r"\b((?:DEP|INT|EVAL|PROC|IMP|SEC|CONC|MIG|COMPAT|QRY|DEMO|DOCS)-[A-Za-z0-9]*\d[A-Za-z0-9]*)\b")

def run_all(rec: Recorder, ctx: dict):
    db = ctx["db"]
    rec.check("DOCS-01", G, "Every required document and figure exists (v2/docs)", [], lambda: [f for f in REQUIRED if not (DOCS / f).exists()])
    rec.check("DOCS-02", G, "README.md, START_HERE.md, CHANGELOG.md exist at v2/", [], lambda: [f for f in TOP if not (ROOT / "v2" / f).exists()])
'    deliver = ["report/BAO_CAO_MarketLab_V2.docx", "report/BAO_CAO_MarketLab_V2.pdf", "report/BAO_CAO.md", "slides/TRINH_BAY_MarketLab_V2.pptx", "slides/TRINH_BAY_MarketLab_V2.pdf",
               "RELEASE_MANIFEST.md", "demo/MASTER_DEMO.sql", "evidence/final/SUMMARY.md", "evidence/final/results.json"]
    rec.check("DOCS-08", G, "Report (DOCX+PDF), slides (PPTX+PDF), release manifest, master demo and curated evidence exist and are non-empty", [],
              lambda: [f for f in deliver if not (ROOT / "v2" / f).exists() or (ROOT / "v2" / f).stat().st_size < 1000])
    # ---- ERD metadata == live schema'
    meta = json.loads((DOCS / "erd" / "metadata.json").read_text(encoding="utf-8")) if (DOCS / "erd" / "metadata.json").exists() else None
    def erd_vs_live():
        c = connect(db)
        live_cols = {}
        for s, t, cn, ty in rows(c, "SELECT s.name,t.name,c.name,ty.name FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id JOIN sys.columns c ON c.object_id=t.object_id JOIN sys.types ty ON ty.user_type_id=c.user_type_id WHERE t.is_ms_shipped=0"):
            live_cols.setdefault(f"{s}.{t}", set()).add(cn)
        live_fk = {r[0] for r in rows(c, "SELECT name FROM sys.foreign_keys")}
        doc_cols = {t: {c_["name"] for c_ in v["columns"]} for t, v in meta["tables"].items()}
        doc_fk = {f["name"] for f in meta["fks"]}
        logical = (DOCS / "erd" / "logical.mmd").read_text(encoding="utf-8")
        c.close()
        return (sorted(set(live_cols) ^ set(doc_cols)), sorted(k for k in doc_cols if k in live_cols and doc_cols[k] != live_cols[k]), sorted(live_fk ^ doc_fk),
                [f for f in doc_fk if f'"{f}"' not in logical])
    rec.check("DOCS-04", G, "ERD metadata equals the live schema: same tables, same columns per table, same foreign keys; every FK appears in logical.mmd", ([], [], [], []), erd_vs_live)
    # ---- error codes documented
    def undocumented_codes():
        doc = (DOCS / "ERROR_CODES.md").read_text(encoding="utf-8")
        sql = "\n".join((ROOT / "v2" / "sql" / f).read_text(encoding="utf-8-sig") for f in ("02_constraints_indexes.sql", "04_functions.sql", "05_views.sql", "06_stored_procedures.sql"))
        used = set(re.findall(r"\b(5[01]\d{3})\b", sql))
        return sorted(c for c in used if f"| {c} |" not in doc)
    rec.check("DOCS-05", G, "Every 5xxxx error code used in the programmable SQL is documented in ERROR_CODES.md", [], undocumented_codes)
    # ---- counts claimed in prose match the live database
    def counts():
        c = connect(db)
        r = rows(c, "SELECT (SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0),(SELECT COUNT(*) FROM sys.foreign_keys),(SELECT COUNT(*) FROM sys.triggers WHERE parent_class=1),(SELECT COUNT(*) FROM sys.views WHERE is_ms_shipped=0),(SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped=0)")[0]
        c.close(); return tuple(int(x) for x in r)
    rec.check("DOCS-06", G, "Object counts quoted in the docs (17 tables, 21 FKs, 15 triggers, 6 views, 5 procedures) equal the live database", (17, 21, 15, 6, 5), counts)
    def no_unsafe_claims():
        bad = []
        for p in list(DOCS.rglob("*.md")) + [ROOT / "v2" / f for f in TOP if (ROOT / "v2" / f).exists()]:
            t = p.read_text(encoding="utf-8")
            for pat, why in [(r"(?i)\ball gates? pass(ed)?\b(?!.*not)", "unqualified 'all gates pass'"), (r"(?i)guarantee[sd]? (profit|return)", "investment claim"), (r"(?i)\bBCNF\b.*\b(all|every) tables?\b", "blanket BCNF claim")]:
                if p.name == "GATES.md": continue
                if re.search(pat, t): bad.append(f"{p.name}: {why}")
        return bad
    rec.check("DOCS-07", G, "No document makes a blanket BCNF claim, an investment claim, or an unqualified 'all gates pass'", [], no_unsafe_claims)
    # ---- cross-reference check last (it must see every other test of this run, including DOCS-04..07)
    ran = {r["test_id"] for r in rec.results} | {"DOCS-03"}  # evaluated LAST so that DOCS-04..07 are part of the run it checks against
    groups = {r["group"] for r in rec.results}
    complete = {"DEP", "INT", "EVAL", "PROC", "IMP", "SEC", "CONC", "MIG", "COMPAT", "QRY", "DEMO"} <= groups
    def missing_ids():
        miss = {}
        for p in list(DOCS.rglob("*.md")) + [ROOT / "v2" / f for f in TOP + ["report/BAO_CAO.md"] if (ROOT / "v2" / f).exists()]:
            if p.name in ("RESULTS.md",): continue
            for m in ID_RE.findall(p.read_text(encoding="utf-8")):
                if m not in ran: miss.setdefault(m, set()).add(p.name)
        return {k: sorted(v) for k, v in sorted(miss.items())}
    if complete:
        rec.check("DOCS-03", G, "Every test ID quoted in a document exists in this run's results (no doc cites a test that does not exist)", {}, missing_ids)
    else:
        rec.add("DOCS-03", G, "Every test ID quoted in a document exists in this run", "full run", "partial run (--only)", "NOT RUN", error="run the complete suite to evaluate")
