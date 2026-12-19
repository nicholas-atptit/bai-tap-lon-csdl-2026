"""Build the ERD set FROM SQL SERVER METADATA (deploys a throw-away scratch database, reads sys.*, drops it).
Outputs in v2/docs/erd/:  metadata.json, logical.mmd (Mermaid, generated), conceptual.mmd (hand-written, checked against metadata),
physical.md, and figures conceptual/physical as .png .svg .pdf (matplotlib).
  uv run --with pyodbc --with matplotlib python v2/scripts/build_erd.py"""
from __future__ import annotations
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from common import *
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).resolve().parents[1] / "docs" / "erd"

Q_COLS = """SELECT s.name,t.name,c.column_id,c.name,ty.name,c.max_length,c.precision,c.scale,c.is_nullable,c.is_identity
 FROM sys.tables t JOIN sys.schemas s ON s.schema_id=t.schema_id JOIN sys.columns c ON c.object_id=t.object_id JOIN sys.types ty ON ty.user_type_id=c.user_type_id
 WHERE t.is_ms_shipped=0 ORDER BY s.name,t.name,c.column_id"""
Q_PK = """SELECT s.name,t.name,ic.key_ordinal,c.name FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
 JOIN sys.index_columns ic ON ic.object_id=i.object_id AND ic.index_id=i.index_id JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
 WHERE i.is_primary_key=1 ORDER BY s.name,t.name,ic.key_ordinal"""
Q_UQ = """SELECT s.name,t.name,i.name,ic.key_ordinal,c.name,i.has_filter FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
 JOIN sys.index_columns ic ON ic.object_id=i.object_id AND ic.index_id=i.index_id AND ic.is_included_column=0 JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
 WHERE i.is_unique=1 AND i.is_primary_key=0 ORDER BY s.name,t.name,i.name,ic.key_ordinal"""
Q_IX = """SELECT s.name,t.name,i.name,i.is_unique,i.has_filter,i.filter_definition,STRING_AGG(CASE WHEN ic.is_included_column=0 THEN c.name END,',') WITHIN GROUP(ORDER BY ic.key_ordinal),
 STRING_AGG(CASE WHEN ic.is_included_column=1 THEN c.name END,',')
 FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id JOIN sys.schemas s ON s.schema_id=t.schema_id
 JOIN sys.index_columns ic ON ic.object_id=i.object_id AND ic.index_id=i.index_id JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
 WHERE i.is_primary_key=0 AND i.is_unique_constraint=0 AND i.type>0 GROUP BY s.name,t.name,i.name,i.is_unique,i.has_filter,i.filter_definition ORDER BY s.name,t.name,i.name"""
Q_FK = """SELECT fk.name,ps.name,pt.name,rs.name,rt.name,fkc.constraint_column_id,pc.name,rc.name,pc.is_nullable
 FROM sys.foreign_keys fk JOIN sys.tables pt ON pt.object_id=fk.parent_object_id JOIN sys.schemas ps ON ps.schema_id=pt.schema_id
 JOIN sys.tables rt ON rt.object_id=fk.referenced_object_id JOIN sys.schemas rs ON rs.schema_id=rt.schema_id
 JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id=fk.object_id JOIN sys.columns pc ON pc.object_id=fkc.parent_object_id AND pc.column_id=fkc.parent_column_id
 JOIN sys.columns rc ON rc.object_id=fkc.referenced_object_id AND rc.column_id=fkc.referenced_column_id ORDER BY fk.name,fkc.constraint_column_id"""
Q_CK = "SELECT s.name,t.name,cc.name,cc.definition FROM sys.check_constraints cc JOIN sys.tables t ON t.object_id=cc.parent_object_id JOIN sys.schemas s ON s.schema_id=t.schema_id ORDER BY s.name,t.name,cc.name"
Q_TR = "SELECT s.name,t.name,tr.name FROM sys.triggers tr JOIN sys.tables t ON t.object_id=tr.parent_id JOIN sys.schemas s ON s.schema_id=t.schema_id ORDER BY s.name,t.name,tr.name"

def typestr(ty, ml, pr, sc):
    if ty in ("varchar", "char", "varbinary", "binary"): return f"{ty}({'max' if ml == -1 else ml})"
    if ty in ("nvarchar", "nchar"): return f"{ty}({'max' if ml == -1 else ml // 2})"
    if ty in ("decimal", "numeric"): return f"{ty}({pr},{sc})"
    if ty in ("datetime2", "time", "datetimeoffset"): return f"{ty}({sc})"
    return ty

def read_meta(name):
    c = connect(name); M = {"tables": {}, "fks": []}
    for s, t, cid, cn, ty, ml, pr, sc, nul, ident in rows(c, Q_COLS):
        M["tables"].setdefault(f"{s}.{t}", dict(columns=[], pk=[], unique=[], indexes=[], checks=[], triggers=[]))["columns"].append(
            dict(name=cn, type=typestr(ty, ml, pr, sc), nullable=bool(nul), identity=bool(ident)))
    for s, t, ordn, cn in rows(c, Q_PK): M["tables"][f"{s}.{t}"]["pk"].append(cn)
    uq = {}
    for s, t, i, ordn, cn, hf in rows(c, Q_UQ): uq.setdefault((f"{s}.{t}", i, bool(hf)), []).append(cn)
    for (tb, i, hf), cols in uq.items(): M["tables"][tb]["unique"].append(dict(name=i, columns=cols, filtered=hf))
    for s, t, i, uniq, hf, fd, keys, inc in rows(c, Q_IX):
        M["tables"][f"{s}.{t}"]["indexes"].append(dict(name=i, unique=bool(uniq), keys=keys.split(","), include=(inc.split(",") if inc else []), filter=fd))
    fk = {}
    for n, ps, pt, rs, rt, o, pc, rc, nul in rows(c, Q_FK):
        e = fk.setdefault(n, dict(name=n, child=f"{ps}.{pt}", parent=f"{rs}.{rt}", cols=[], ref=[], nullable=False))
        e["cols"].append(pc); e["ref"].append(rc); e["nullable"] = e["nullable"] or bool(nul)
    M["fks"] = sorted(fk.values(), key=lambda x: x["name"])
    for s, t, n, d in rows(c, Q_CK): M["tables"][f"{s}.{t}"]["checks"].append(dict(name=n, definition=d))
    for s, t, n in rows(c, Q_TR): M["tables"][f"{s}.{t}"]["triggers"].append(n)
    c.close(); return M

def mm_type(t): return re.sub(r"[^A-Za-z0-9_()\[\]-]", "_", t.replace(",", "_"))

def logical_mmd(M):
    fkcols = {(f["child"], c): f for f in M["fks"] for c in f["cols"]}
    L = ["erDiagram"]
    for f in M["fks"]:
        card = "|o--o{" if f["nullable"] else "||--o{"
        L.append(f'  {f["parent"].split(".")[-1]} {card} {f["child"].split(".")[-1]} : "{f["name"]}"')
    for tb, t in M["tables"].items():
        L.append(f'  {tb.split(".")[-1]} {{')
        for col in t["columns"]:
            flags = []
            if col["name"] in t["pk"]: flags.append("PK")
            if (tb, col["name"]) in fkcols: flags.append("FK")
            if any(len(u["columns"]) == 1 and u["columns"][0] == col["name"] for u in t["unique"]): flags.append("UK")
            L.append(f'    {mm_type(col["type"])} {col["name"]}' + (" " + ",".join(flags) if flags else "") + (' "NULL"' if col["nullable"] else ""))
        L.append("  }")
    return "\n".join(L) + "\n"

CONCEPTUAL = """erDiagram
  MARKET ||--o{ STOCK : lists
  MARKET ||--o{ STOCK_INDEX : "is benchmarked by"
  INDUSTRY |o--o{ STOCK : classifies
  STOCK_INDEX ||--o{ INDEX_MEMBERSHIP : "has members over intervals"
  STOCK ||--o{ INDEX_MEMBERSHIP : "belongs during"
  MARKET ||--o{ DATASET : "is observed in"
  STOCK_INDEX |o--o{ DATASET : "defines expected universe of"
  DATASET ||--o{ TRADING_DAY : "has a calendar of"
  DATASET ||--o{ IMPORT_BATCH : "is loaded by"
  IMPORT_BATCH ||--o{ IMPORT_REJECT : "records refused rows of"
  IMPORT_BATCH ||--o{ DAILY_PRICE : "is provenance of"
  STOCK ||--o{ DAILY_PRICE : "is priced by"
  TRADING_DAY ||--o{ DAILY_PRICE : "dates"
  DAILY_PRICE ||--o{ PRICE_CORRECTION_LOG : "is corrected in"
  FORECAST_MODEL ||--o{ MODEL_RUN : "is run as"
  DATASET ||--o{ MODEL_RUN : "is used by"
  TARGET_DEFINITION ||--o{ MODEL_RUN : "labels"
  MODEL_RUN ||--o{ FORECAST_ORIGIN : "forecasts on"
  FORECAST_ORIGIN ||--o{ PREDICTION : "holds"
  STOCK ||--o{ PREDICTION : "is forecast by"
"""

# conceptual entity -> physical table (used to check the hand-written conceptual diagram against metadata)
CONCEPT_MAP = {"MARKET": "Market", "STOCK": "Stock", "STOCK_INDEX": "StockIndex", "INDUSTRY": "Industry", "INDEX_MEMBERSHIP": "IndexMembership", "DATASET": "Dataset",
               "TRADING_DAY": "TradingDay", "IMPORT_BATCH": "ImportBatch", "IMPORT_REJECT": "ImportReject", "DAILY_PRICE": "DailyPrice", "PRICE_CORRECTION_LOG": "PriceCorrectionLog",
               "FORECAST_MODEL": "ForecastModel", "MODEL_RUN": "ModelRun", "TARGET_DEFINITION": "TargetDefinition", "FORECAST_ORIGIN": "ForecastOrigin", "PREDICTION": "Prediction"}

def check_conceptual(M):
    """Every conceptual relationship must correspond to at least one physical FK between the mapped tables, and vice versa for entity tables."""
    fkpairs = {(f["parent"].split(".")[-1], f["child"].split(".")[-1]) for f in M["fks"]}
    problems = []
    for l in CONCEPTUAL.splitlines()[1:]:
        m = re.match(r"\s+(\w+) \S+ (\w+) :", l)
        if m and (CONCEPT_MAP[m.group(1)], CONCEPT_MAP[m.group(2)]) not in fkpairs: problems.append(l.strip())
    covered = {pair for pair in fkpairs}
    conc = {(CONCEPT_MAP[m.group(1)], CONCEPT_MAP[m.group(2)]) for l in CONCEPTUAL.splitlines()[1:] if (m := re.match(r"\s+(\w+) \S+ (\w+) :", l))}
    missing = sorted(covered - conc)
    return problems, missing

def physical_md(M):
    L = ["# PHYSICAL_SCHEMA (generated from SQL Server metadata — do not edit)", "",
         f"{len(M['tables'])} tables, {len(M['fks'])} foreign keys, {sum(len(t['checks']) for t in M['tables'].values())} CHECK constraints, "
         f"{sum(len(t['triggers']) for t in M['tables'].values())} triggers, {sum(len(t['indexes']) for t in M['tables'].values())} non-key indexes.", ""]
    for tb, t in M["tables"].items():
        L += [f"## {tb}", "", "| Column | Type | Null | Key |", "|---|---|---|---|"]
        for c in t["columns"]:
            k = ("PK " if c["name"] in t["pk"] else "") + ("IDENTITY" if c["identity"] else "")
            L.append(f"| {c['name']} | {c['type']} | {'NULL' if c['nullable'] else 'NOT NULL'} | {k.strip()} |")
        fks = [f for f in M["fks"] if f["child"] == tb]
        if fks: L += ["", "Foreign keys: " + "; ".join(f"`{f['name']}` ({', '.join(f['cols'])}) → {f['parent']}({', '.join(f['ref'])})" for f in fks)]
        if t["unique"]: L += ["", "Unique: " + "; ".join(f"`{u['name']}` ({', '.join(u['columns'])}){' filtered' if u['filtered'] else ''}" for u in t["unique"])]
        if t["indexes"]: L += ["", "Indexes: " + "; ".join(f"`{i['name']}` ({', '.join(i['keys'])})" + (f" INCLUDE ({', '.join(i['include'])})" if i["include"] else "") + (f" WHERE {i['filter']}" if i["filter"] else "") for i in t["indexes"])]
        if t["checks"]: L += ["", "CHECK: " + ", ".join(f"`{c['name']}`" for c in t["checks"])]
        if t["triggers"]: L += ["", "Triggers: " + ", ".join(f"`{x}`" for x in t["triggers"])]
        L.append("")
    return "\n".join(L)

# ---------------------------------------------------------------- figures
GRID = {"Industry": (0, 0), "Market": (1, 0), "StockIndex": (2, 0), "ForecastModel": (3, 0),
        "Stock": (0, 1), "IndexMembership": (1, 1), "Dataset": (2, 1), "TargetDefinition": (3, 1),
        "DailyPrice": (0, 2), "TradingDay": (1, 2), "ImportBatch": (2, 2), "ModelRun": (3, 2),
        "PriceCorrectionLog": (0, 3), "DailyPriceImport": (1, 3), "ImportReject": (2, 3), "ForecastOrigin": (3, 3),
        "Prediction": (3, 4)}
LAYER = {"Market": "#dbe9f6", "Industry": "#dbe9f6", "Stock": "#dbe9f6", "StockIndex": "#dbe9f6", "IndexMembership": "#dbe9f6",
         "Dataset": "#fde9c9", "TradingDay": "#fde9c9", "ImportBatch": "#e2f2d8", "ImportReject": "#e2f2d8", "DailyPrice": "#e2f2d8", "PriceCorrectionLog": "#e2f2d8", "DailyPriceImport": "#eeeeee",
         "ForecastModel": "#f3dbf0", "TargetDefinition": "#f3dbf0", "ModelRun": "#f3dbf0", "ForecastOrigin": "#f3dbf0", "Prediction": "#f3dbf0"}

def draw_physical(M, stem):
    LH, W, GX, GY = 0.30, 7.2, 3.2, 1.4
    boxes = {}
    rowh = {}
    for tb, t in M["tables"].items():
        short = tb.split(".")[-1]; c, r = GRID[short]; h = (len(t["columns"]) + 1.4) * LH
        rowh[r] = max(rowh.get(r, 0), h); boxes[short] = [c, r, h]
    ytop = {}; y = 0
    for r in sorted(rowh): ytop[r] = y; y += rowh[r] + GY
    fig, ax = plt.subplots(figsize=(34, 3 + y * 0.78)); ax.set_xlim(-1, 4 * (W + GX)); ax.set_ylim(-(y), 2); ax.axis("off")
    pos = {}
    for tb, t in M["tables"].items():
        short = tb.split(".")[-1]; c, r, h = boxes[short]; x0 = c * (W + GX); y0 = -ytop[r]
        pos[short] = (x0, y0, W, h)
        ax.add_patch(FancyBboxPatch((x0, y0 - h), W, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=LAYER[short], ec="#33475b", lw=1.6))
        ax.text(x0 + W / 2, y0 - 0.5 * LH, tb if "." in tb and not tb.startswith("dbo.") else short, ha="center", va="center", fontsize=15, fontweight="bold", color="#13293d")
        ax.plot([x0, x0 + W], [y0 - LH, y0 - LH], color="#33475b", lw=1)
        fkc = {c_ for f in M["fks"] if f["child"] == tb for c_ in f["cols"]}
        for i, col in enumerate(t["columns"]):
            yy = y0 - LH * (i + 1.45); tag = ("PK " if col["name"] in t["pk"] else "") + ("FK " if col["name"] in fkc else "")
            ax.text(x0 + 0.12, yy, tag + col["name"], ha="left", va="center", fontsize=10.5, family="monospace", fontweight="bold" if col["name"] in t["pk"] else "normal", color="#7a1f1f" if col["name"] in fkc else "#111")
            ax.text(x0 + W - 0.12, yy, col["type"] + ("" if not col["nullable"] else " ?"), ha="right", va="center", fontsize=9.5, family="monospace", color="#444")
    def anchor(a, b):
        ax_, ay, aw, ah = pos[a]; bx, by, bw, bh = pos[b]
        ca = (ax_ + aw / 2, ay - ah / 2); cb = (bx + bw / 2, by - bh / 2)
        def edge(p, box, q):
            x0, y0, w, h = box; cx, cy = p; dx, dy = q[0] - cx, q[1] - cy
            if dx == 0 and dy == 0: return p
            sx = (w / 2) / abs(dx) if dx else 1e9; sy = (h / 2) / abs(dy) if dy else 1e9; s = min(sx, sy)
            return (cx + dx * s, cy + dy * s)
        return edge(ca, pos[a], cb), edge(cb, pos[b], ca)
    palette = ["#1b6ca8", "#b5451b", "#2e7d32", "#6a1b9a", "#00838f", "#9e6b00", "#ad1457"]
    for i, f in enumerate(M["fks"]):
        ch, pa = f["child"].split(".")[-1], f["parent"].split(".")[-1]
        p1, p2 = anchor(ch, pa); col = palette[i % len(palette)]
        rad = 0.10 if (hash((ch, pa)) % 2) else -0.10
        ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=18, lw=1.7, color=col, connectionstyle=f"arc3,rad={rad}", alpha=0.9))
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        ax.text(mx, my, "N : 1" if not f["nullable"] else "N : 0..1", fontsize=8.5, color=col, ha="center", va="center", bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.5))
    ax.text(0, 1.2, "MarketLab VN30 V2 — physical ERD (generated from SQL Server metadata: PK, FK, type; ? = NULL allowed)", fontsize=20, fontweight="bold", color="#13293d")
    ax.text(0, 0.45, "blue = master data · orange = dataset/calendar · green = provenance + observations · purple = research/forecasts · grey = staging.  Arrow: child → referenced parent.", fontsize=12.5, color="#333")
    for ext in ("png", "svg", "pdf"): fig.savefig(OUT / f"{stem}.{ext}", dpi=110 if ext == "png" else None, bbox_inches="tight")
    plt.close(fig)

def draw_conceptual(stem):
    ents = {"MARKET": (1, 0), "INDUSTRY": (0, 0), "STOCK_INDEX": (2, 0), "STOCK": (0, 1), "INDEX_MEMBERSHIP": (1.5, 1), "DATASET": (3, 1),
            "TRADING_DAY": (4, 2), "IMPORT_BATCH": (3, 2), "DAILY_PRICE": (0.5, 2.3), "IMPORT_REJECT": (3, 3), "PRICE_CORRECTION_LOG": (0.5, 3.4),
            "FORECAST_MODEL": (5.2, 0), "TARGET_DEFINITION": (6.3, 1), "MODEL_RUN": (5.2, 2), "FORECAST_ORIGIN": (5.2, 3), "PREDICTION": (3.2, 4)}
    ents = {k: (x * 1.55, y) for k, (x, y) in ents.items()}
    fig, ax = plt.subplots(figsize=(30, 16)); ax.set_xlim(-1.0, 11.3); ax.set_ylim(-0.4, 4.9); ax.invert_yaxis(); ax.axis("off")
    col = {"MARKET": "#dbe9f6", "INDUSTRY": "#dbe9f6", "STOCK": "#dbe9f6", "STOCK_INDEX": "#dbe9f6", "INDEX_MEMBERSHIP": "#dbe9f6", "DATASET": "#fde9c9", "TRADING_DAY": "#fde9c9",
           "IMPORT_BATCH": "#e2f2d8", "IMPORT_REJECT": "#e2f2d8", "DAILY_PRICE": "#e2f2d8", "PRICE_CORRECTION_LOG": "#e2f2d8"}
    w, h = 1.15, 0.34
    for e, (x, y) in ents.items():
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc=col.get(e, "#f3dbf0"), ec="#33475b", lw=1.6))
        ax.text(x, y, e.replace("_", " "), ha="center", va="center", fontsize=13, fontweight="bold", color="#13293d")
    palette = ["#1b6ca8", "#b5451b", "#2e7d32", "#6a1b9a", "#00838f", "#9e6b00", "#ad1457"]
    for i, l in enumerate(CONCEPTUAL.splitlines()[1:]):
        m = re.match(r'\s+(\w+) (\S+) (\w+) : "?([^"]+)"?', l)
        if not m: continue
        a, card, b, lab = m.groups(); (x1, y1), (x2, y2) = ents[a], ents[b]
        dx, dy = x2 - x1, y2 - y1
        def edge(x, y, tx, ty):
            ddx, ddy = tx - x, ty - y; s = min((w / 2) / abs(ddx) if ddx else 1e9, (h / 2) / abs(ddy) if ddy else 1e9); return x + ddx * s, y + ddy * s
        p1, p2 = edge(x1, y1, x2, y2), edge(x2, y2, x1, y1); c = palette[i % len(palette)]
        ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=20, lw=1.8, color=c, connectionstyle=f"arc3,rad={0.08 if i % 2 else -0.08}"))
        opt = card.startswith("|o"); mx, my = (p1[0] * 0.7 + p2[0] * 0.3), (p1[1] * 0.7 + p2[1] * 0.3)
        ax.text(mx, my, "0..1" if opt else "1", fontsize=10, color=c, ha="center", va="center", bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.3))
        mx, my = (p1[0] * 0.3 + p2[0] * 0.7), (p1[1] * 0.3 + p2[1] * 0.7); ax.text(mx, my, "N", fontsize=10, color=c, ha="center", va="center", bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.3))
        ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 - 0.045, lab, fontsize=8.5, color="#333", ha="center", va="center", style="italic", bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.2))
    ax.text(-0.75, -0.3, "MarketLab VN30 V2 — conceptual ERD (entities and relationships; 1 = exactly one parent, 0..1 = optional parent, N = many)", fontsize=17, fontweight="bold", color="#13293d")
    for ext in ("png", "svg", "pdf"): fig.savefig(OUT / f"{stem}.{ext}", dpi=110 if ext == "png" else None, bbox_inches="tight")
    plt.close(fig)

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    name, rc, out = deploy_v2("erd")
    if rc != 0: sys.exit("deploy failed: " + out[-300:])
    try:
        M = read_meta(name)
    finally:
        drop_db(name)
    prob, missing = check_conceptual(M)
    if prob: sys.exit("conceptual diagram relationship without a physical FK: " + "; ".join(prob))
    if missing: print("note: physical FK pairs not drawn in the conceptual diagram:", missing)
    (OUT / "metadata.json").write_text(json.dumps(M, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "logical.mmd").write_text(logical_mmd(M), encoding="utf-8")
    (OUT / "conceptual.mmd").write_text(CONCEPTUAL, encoding="utf-8")
    (OUT / "PHYSICAL_SCHEMA.md").write_text(physical_md(M), encoding="utf-8")
    draw_physical(M, "physical_erd"); draw_conceptual("conceptual_erd")
    print(f"tables={len(M['tables'])} fks={len(M['fks'])}  wrote {OUT}")
