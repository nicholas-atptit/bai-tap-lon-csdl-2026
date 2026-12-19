"""Builds the ERDs from the live database and scripts/erd_layout.json.

Outputs: docs/erd/model.json (geometry and columns, also used to draw the slides as editable shapes),
docs/erd/<name>.svg and .png, and frontend/public/erd-<name>.svg for Database Explorer.
Run from marketlab/backend:  uv run python ../scripts/build_erd.py
"""
from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from marketlab.config import Settings  # noqa: E402
from marketlab.db import Db  # noqa: E402

BOX_W, HEAD_H, ROW_H, ENTITY_H = 215, 26, 20, 55
NAVY, INK, MUTED, LINE, BLUE = "#0f2438", "#14202e", "#5d6b7c", "#8aa0b8", "#1b5fb8"

COLUMNS_SQL = """
SELECT CONCAT(SCHEMA_NAME(t.schema_id), '.', t.name) AS TableName, c.name AS ColumnName, c.is_nullable AS IsNullable,
  CASE WHEN y.name IN ('varchar','char','nvarchar','nchar') THEN CONCAT(y.name, '(', CASE WHEN c.max_length = -1 THEN 'max' WHEN y.name LIKE 'n%' THEN CONVERT(varchar, c.max_length / 2) ELSE CONVERT(varchar, c.max_length) END, ')')
       WHEN y.name = 'decimal' THEN CONCAT('decimal(', c.precision, ',', c.scale, ')') ELSE y.name END AS DataType,
  (SELECT COUNT(*) FROM sys.index_columns ic JOIN sys.indexes i ON i.object_id = ic.object_id AND i.index_id = ic.index_id
    WHERE ic.object_id = c.object_id AND ic.column_id = c.column_id AND i.is_primary_key = 1) AS IsPk,
  (SELECT COUNT(*) FROM sys.foreign_key_columns f WHERE f.parent_object_id = c.object_id AND f.parent_column_id = c.column_id) AS IsFk,
  (SELECT COUNT(*) FROM sys.index_columns ic JOIN sys.indexes i ON i.object_id = ic.object_id AND i.index_id = ic.index_id
    WHERE ic.object_id = c.object_id AND ic.column_id = c.column_id AND i.is_unique = 1 AND i.is_primary_key = 0 AND ic.is_included_column = 0) AS IsUnique
FROM sys.tables t JOIN sys.columns c ON c.object_id = t.object_id JOIN sys.types y ON y.user_type_id = c.user_type_id
ORDER BY TableName, c.column_id
"""


def columns_of(rows: list[dict], table: str, keys_only: bool) -> list[dict]:
    out = [{"name": r["ColumnName"], "type": r["DataType"], "nullable": bool(r["IsNullable"]),
            "keys": [k for k, on in (("PK", r["IsPk"]), ("FK", r["IsFk"]), ("UQ", r["IsUnique"])) if on]}
           for r in rows if r["TableName"] == table]
    if not out:
        raise SystemExit(f"table {table} not found")
    if keys_only:
        return [c for c in out if "PK" in c["keys"]]
    # Snapshot columns are shown as one line each so that the diagram stays readable.
    for prefix in ("Old", "New"):
        group = [c for c in out if c["name"].startswith(prefix)]
        if len(group) > 3:
            at = out.index(group[0])
            out = [c for c in out if c not in group]
            out.insert(at, {"name": f"{prefix}Open … {prefix}Volume", "type": "snapshot", "nullable": False, "keys": []})
    return out


def anchor(box: dict, side: str, offset: float = 0.5) -> tuple[float, float]:
    x, y, w, h = box["x"], box["y"], box["w"], box["h"]
    return {"L": (x, y + h * offset), "R": (x + w, y + h * offset), "T": (x + w * offset, y), "B": (x + w * offset, y + h)}[side]


def route(child: dict, parent: dict, edge: dict) -> list[list[float]]:
    """Orthogonal path from the child (many) box to the parent (one) box."""
    if "points" in edge:
        return edge["points"]
    a, b = edge["from"], edge["to"]
    sx, sy = anchor(child, a, edge.get("childOffset", 0.5))
    tx, ty = anchor(parent, b, edge.get("offset", 0.5))
    horizontal_a, horizontal_b = a in "LR", b in "LR"
    if horizontal_a and horizontal_b:
        # keep one straight line when the two sides overlap vertically
        low, high = max(child["y"], parent["y"]) + 14, min(child["y"] + child["h"], parent["y"] + parent["h"]) - 14
        if low <= high:
            y = min(max((sy + ty) / 2, low), high)
            return [[sx, y], [tx, y]]
        mid = edge.get("mid", (sx + tx) / 2)
        return [[sx, sy], [mid, sy], [mid, ty], [tx, ty]]
    if not horizontal_a and not horizontal_b:
        low, high = max(child["x"], parent["x"]) + 14, min(child["x"] + child["w"], parent["x"] + parent["w"]) - 14
        if low <= high:
            x = min(max((sx + tx) / 2, low), high)
            return [[x, sy], [x, ty]]
        mid = edge.get("mid", (sy + ty) / 2)
        return [[sx, sy], [sx, mid], [tx, mid], [tx, ty]]
    return [[sx, sy], [tx, sy], [tx, ty]] if horizontal_a else [[sx, sy], [sx, ty], [tx, ty]]


def build_model(rows: list[dict]) -> dict:
    layout = json.loads((ROOT / "scripts" / "erd_layout.json").read_text(encoding="utf-8"))
    model = {}
    for name, diagram in layout.items():
        boxes = {}
        for spec in diagram["boxes"]:
            box = {"id": spec["id"], "x": spec["x"], "y": spec["y"], "w": diagram.get("boxWidth", BOX_W), "keysOnly": spec.get("keysOnly", False)}
            if diagram["attributes"]:
                box["label"] = spec["table"].replace("dbo.", "")
                box["columns"] = columns_of(rows, spec["table"], box["keysOnly"])
                box["h"] = HEAD_H + ROW_H * len(box["columns"]) + 6
            else:
                box.update(label=spec["label"], sub=spec["sub"], h=ENTITY_H)
            boxes[spec["id"]] = box
        edges = [{"points": route(boxes[e["child"]], boxes[e["parent"]], e), "label": e.get("label", ""),
                  "optional": e.get("optional", False), "manyBoth": e.get("manyBoth", False),
                  "child": e["child"], "parent": e["parent"], "labelAt": e.get("labelAt")} for e in diagram["edges"]]
        model[name] = {"title": diagram["title"], "width": diagram["width"], "height": diagram["height"],
                       "attributes": diagram["attributes"], "boxes": list(boxes.values()), "edges": edges}
    return model


def marker(end: list[float], before: list[float], many: bool, optional: bool) -> str:
    """Crow's foot (many) or double bar (one) drawn at `end`, oriented along the last segment."""
    dx, dy = end[0] - before[0], end[1] - before[1]
    length = (dx * dx + dy * dy) ** 0.5 or 1
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    def at(back: float, side: float = 0) -> str:
        return f"{end[0] - ux * back + px * side:.1f},{end[1] - uy * back + py * side:.1f}"
    def line(p: str, q: str) -> str:
        return f'<path d="M{p} L{q}" stroke="{NAVY}" stroke-width="1.4" fill="none"/>'
    def circle(back: float) -> str:
        cx, cy = at(back).split(",")
        return f'<circle cx="{cx}" cy="{cy}" r="3.6" fill="white" stroke="{NAVY}" stroke-width="1.3"/>'
    if many:
        out = line(at(12), at(0, 6)) + line(at(12), at(0, -6)) + line(at(12), at(0))
        return out + (circle(17) if optional else line(at(15, 6), at(15, -6)))
    out = line(at(6, 6), at(6, -6))
    return out + (circle(14) if optional else line(at(11, 6), at(11, -6)))


def svg(diagram: dict) -> str:
    w, h = diagram["width"], diagram["height"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
             'font-family="Segoe UI, Arial, sans-serif">', f'<rect width="{w}" height="{h}" fill="white"/>']
    for edge in diagram["edges"]:
        points = edge["points"]
        parts.append('<polyline fill="none" stroke="{}" stroke-width="1.4" points="{}"/>'.format(
            LINE, " ".join(f"{x:.1f},{y:.1f}" for x, y in points)))
        # child end: many; parent end: one (optional parent when the foreign key is nullable)
        parts.append(marker(points[0], points[1], True, True))
        parts.append(marker(points[-1], points[-2], edge["manyBoth"], edge["optional"]))
    for box in diagram["boxes"]:
        x, y, bw, bh = box["x"], box["y"], box["w"], box["h"]
        if not diagram["attributes"]:
            parts.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="5" fill="#eef4fc" stroke="{BLUE}" stroke-width="1.4"/>')
            parts.append(f'<text x="{x + bw / 2}" y="{y + 23}" text-anchor="middle" font-size="16" font-weight="700" fill="{NAVY}">{escape(box["label"])}</text>')
            parts.append(f'<text x="{x + bw / 2}" y="{y + 42}" text-anchor="middle" font-size="12" fill="{MUTED}">{escape(box["sub"])}</text>')
            continue
        head = "#5d6b7c" if box["keysOnly"] else NAVY
        parts.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="white" stroke="{head}" stroke-width="1.3"/>')
        parts.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{HEAD_H}" fill="{head}"/>')
        parts.append(f'<text x="{x + 8}" y="{y + 18}" font-size="14" font-weight="700" fill="white">{escape(box["label"])}</text>')
        for i, column in enumerate(box["columns"]):
            cy = y + HEAD_H + ROW_H * i + 15
            keys = " ".join(column["keys"][:2])
            weight = ' font-weight="700"' if "PK" in column["keys"] else ""
            parts.append(f'<text x="{x + 7}" y="{cy}" font-size="10" font-weight="700" fill="{BLUE}">{keys}</text>')
            parts.append(f'<text x="{x + 46}" y="{cy}" font-size="12.5"{weight} fill="{INK}">{escape(column["name"])}{"" if not column["nullable"] else " ?"}</text>')
            if len(column["name"]) <= 18:
                short = column["type"].replace("decimal", "dec").replace("datetime2", "datetime")
                parts.append(f'<text x="{x + bw - 6}" y="{cy}" text-anchor="end" font-size="10.5" fill="{MUTED}">{escape(short)}</text>')
    for edge in diagram["edges"]:
        if not edge["label"]:
            continue
        if edge["labelAt"]:  # rotated label for a connector that runs down the margin
            x, y = edge["labelAt"]
            parts.append(f'<text transform="translate({x},{y}) rotate(-90)" text-anchor="middle" font-size="12" fill="{MUTED}">{escape(edge["label"])}</text>')
            continue
        segments = list(zip(edge["points"], edge["points"][1:]))
        (ax, ay), (bx, by) = max(segments, key=lambda s: abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))
        x, y = (ax + bx) / 2, (ay + by) / 2
        vertical = abs(bx - ax) < 1
        anchor_, tx, ty = ("start", x + 5, y + 4) if vertical else ("middle", x, y - 5)
        if vertical and tx + 7 * len(edge["label"]) > w:
            anchor_, tx = "end", x - 5
        parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor_}" font-size="12" fill="{MUTED}" '
                     f'stroke="white" stroke-width="3" paint-order="stroke">{escape(edge["label"])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def main() -> None:
    rows = Db(Settings.from_env()).query("reader", COLUMNS_SQL)
    model = build_model(rows)
    out = ROOT / "docs" / "erd"
    out.mkdir(parents=True, exist_ok=True)
    public = ROOT / "frontend" / "public"
    public.mkdir(parents=True, exist_ok=True)
    (out / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1), encoding="utf-8")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        for name, diagram in model.items():
            text = svg(diagram)
            (out / f"{name}.svg").write_text(text, encoding="utf-8")
            (public / f"erd-{name}.svg").write_text(text, encoding="utf-8")
            page = browser.new_page(viewport={"width": diagram["width"], "height": diagram["height"]}, device_scale_factor=2)
            page.set_content(f"<body style='margin:0'>{text}</body>")
            page.screenshot(path=str(out / f"{name}.png"))
            page.close()
            print(name, diagram["width"], "x", diagram["height"], len(diagram["boxes"]), "boxes", len(diagram["edges"]), "relationships")
        browser.close()


if __name__ == "__main__":
    main()
