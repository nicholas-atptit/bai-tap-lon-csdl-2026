"""Builds the 15-minute Vietnamese presentation.

Text comes from content_vi.py, figures and SQL from deliverables/presentation/deck_data.json, diagrams from
docs/erd/model.json (drawn as editable shapes), screenshots and their element boxes from deliverables/screenshots.
Run:  uv run --with python-pptx --with pillow python scripts/build_deck_vi.py
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

import content_vi as talk
from build_erd import route
from deckkit import ACCENT, ACCENT_SOFT, BLUE, DOWN, INK, LINE, MUTED, NAVY, SOFT, UP, WARN, WHITE, Deck

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "presentation"
SHOTS = ROOT / "deliverables" / "screenshots"
ASSETS = ROOT / "deliverables" / "assets"
CROPS = OUT / "crops"

DATA = json.loads((OUT / "deck_data.json").read_text(encoding="utf-8"))
MARKS = json.loads((SHOTS / "marks.json").read_text(encoding="utf-8"))
ERD = json.loads((ROOT / "docs" / "erd" / "model.json").read_text(encoding="utf-8"))
F = DATA["facts"]
NOTES = {s["key"]: s for s in talk.SLIDES}

GREEN_SOFT = RGBColor(0xE9, 0xF6, 0xF0)
RED_SOFT = RGBColor(0xFC, 0xEB, 0xEC)
HEAD_GREY = RGBColor(0x5D, 0x6B, 0x7C)


def n(value) -> str:
    """1234567 -> 1.234.567"""
    return f"{int(value):,}".replace(",", ".")


class Builder(Deck):
    def page(self, key: str, subtitle: str | None = None):
        s = NOTES[key]
        slide = self.slide(s["section"], s["title"], s["presenter"], subtitle)
        start, end = talk.timeline()[self.number - 1]
        slide.notes_slide.notes_text_frame.text = (
            f"[{start} – {end}] {s['presenter']}\n\n{s['say']}\n\nChỉ vào: {s['point']}\nChuyển tiếp: {s['next']}")
        return slide

    # ------------------------------------------------------------ helpers
    def banner(self, slide, text, y=6.5, h=0.46, size=13.5):
        box = self.rect(slide, 0.55, y, 12.23, h, fill=ACCENT_SOFT, radius=0.18)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = text
        run.font.size, run.font.bold, run.font.color.rgb, run.font.name = Pt(size), True, ACCENT, "Calibri"

    def card(self, slide, x, y, w, h, title, lines, color=ACCENT, size=13, fill=WHITE):
        self.rect(slide, x, y, w, h, fill=fill, line=LINE)
        self.text(slide, x + 0.18, y + 0.14, w - 0.36, 0.34, title, size=size + 2, bold=True, color=color)
        self.bullets(slide, x + 0.18, y + 0.6, w - 0.34, h - 0.7, lines, size=size, marker_color=color)

    def arrow(self, slide, x, y, w, h=0.3, color=ACCENT, down=False):
        shp = self.rect(slide, x, y, w, h, fill=color, shape=MSO_SHAPE.DOWN_ARROW if down else MSO_SHAPE.RIGHT_ARROW)
        return shp

    def screenshot(self, slide, name, x, y, w=None, h=None, crop=(0.155, 0.0, 1.0, 1.0), marks=()):
        """Crops a screenshot, places it, and frames recorded elements with numbered markers (native shapes)."""
        CROPS.mkdir(parents=True, exist_ok=True)
        image = Image.open(SHOTS / f"{name}.png").convert("RGB")
        iw, ih = image.size
        left, top, right, bottom = crop
        piece = image.crop((round(left * iw), round(top * ih), round(right * iw), round(bottom * ih)))
        path = CROPS / f"{name}_{round(left * 100)}_{round(top * 100)}_{round(right * 100)}_{round(bottom * 100)}.png"
        piece.save(path, optimize=True)
        pw, ph = piece.size
        if w is not None and h is not None:                     # fit inside the box, centred
            scale = min(w / pw, h / ph)
            x, w, h = x + (w - pw * scale) / 2, pw * scale, ph * scale
        elif w is not None:
            h = w * ph / pw
        else:
            w = h * pw / ph
        pic = self.picture(slide, path, x, y, w=w, h=h)
        pic.name = f"Ảnh chụp {name}"
        pic._element.nvPicPr.cNvPr.set("descr", f"Ảnh chụp màn hình MarketLab: {name}")
        for element, number in marks:
            mx, my, mw, mh = MARKS[name][element]
            a, b = max(mx, left), max(my, top)
            c, d = min(mx + mw, right), min(my + mh, bottom)
            if c <= a or d <= b:
                raise SystemExit(f"{name}: mark {element} is outside the crop")
            bx, by = x + (a - left) / (right - left) * w, y + (b - top) / (bottom - top) * h
            bw, bh = (c - a) / (right - left) * w, (d - b) / (bottom - top) * h
            self.rect(slide, bx - 0.02, by - 0.02, bw + 0.04, bh + 0.04, line=ACCENT, line_width=2.0,
                      shape=MSO_SHAPE.RECTANGLE)
            if number is not None:
                corner = bx + bw - 0.14 if bw < 2.2 else max(x - 0.14, bx - 0.17)    # small boxes: keep their text visible
                self.badge(slide, corner, max(y - 0.14, by - 0.2), number)
        return x, y, w, h

    def legend(self, slide, x, y, w, items, size=12.5, gap=0.12, h=0.92):
        for i, (title, body) in enumerate(items, 1):
            top = y + (i - 1) * (h + gap)
            self.callout(slide, x, top, w, h, i, title, body, size=size)

    def sql(self, slide, x, y, w, h, code, size=11, title=None):
        self.code(slide, x, y, w, h, code, size=size, title=title)

    # ------------------------------------------------------------ editable ERD
    def erd(self, slide, model, x, y, w, h):
        scale = min(w / model["width"], h / model["height"])
        ox, oy = x + (w - model["width"] * scale) / 2, y + (h - model["height"] * scale) / 2
        px = lambda v: ox + v * scale                             # noqa: E731
        py = lambda v: oy + v * scale                             # noqa: E731
        font = lambda units: max(6.0, round(units * scale * 72 * 2) / 2)  # noqa: E731
        for edge in model["edges"]:
            points = [(px(a), py(b)) for a, b in edge["points"]]
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(ax), Inches(ay), Inches(bx), Inches(by))
                line.line.color.rgb = RGBColor(0x8A, 0xA0, 0xB8)
                line.line.width = Pt(1.25)
            self._end(slide, points[0], points[1], "N", scale)
            self._end(slide, points[-1], points[-2], "N" if edge["manyBoth"] else ("0..1" if edge["optional"] else "1"), scale)
        for box in model["boxes"]:
            bx, by, bw, bh = px(box["x"]), py(box["y"]), box["w"] * scale, box["h"] * scale
            if not model["attributes"]:
                shp = self.rect(slide, bx, by, bw, bh, fill=ACCENT_SOFT, line=ACCENT, radius=0.1, line_width=1.25)
                self._fill(shp, [(box["label"], font(19), True, NAVY), (box["sub"], font(14), False, HEAD_GREY)])
                continue
            head = HEAD_GREY if box["keysOnly"] else NAVY
            self.rect(slide, bx, by, bw, bh, fill=WHITE, line=head, shape=MSO_SHAPE.RECTANGLE, line_width=1.0)
            top = self.rect(slide, bx, by, bw, 26 * scale, fill=head, shape=MSO_SHAPE.RECTANGLE)
            self._fill(top, [(box["label"], font(14), True, WHITE)], align=PP_ALIGN.LEFT, inset=8 * scale)
            for i, column in enumerate(box["columns"]):
                cy = by + (26 + 20 * i) * scale
                keys = " ".join(column["keys"][:2])
                pk = "PK" in column["keys"]
                label = column["name"] + (" ?" if column["nullable"] else "")
                if keys:
                    self.text(slide, bx + 5 * scale, cy + 2 * scale, 44 * scale, 18 * scale, keys,
                              size=font(9.5), bold=True, color=BLUE, anchor=MSO_ANCHOR.MIDDLE)
                self.text(slide, bx + 46 * scale, cy + 1 * scale, bw - 50 * scale, 20 * scale, label,
                          size=font(12), bold=pk, anchor=MSO_ANCHOR.MIDDLE)
                if len(column["name"]) <= 15:
                    kind = column["type"].replace("decimal", "dec").replace("datetime2", "datetime")
                    self.text(slide, bx + bw - 100 * scale, cy + 2 * scale, 95 * scale, 18 * scale, kind,
                              size=font(9.5), color=MUTED, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        for edge in model["edges"]:
            if not edge["label"]:
                continue
            if edge["labelAt"]:
                lx, ly = edge["labelAt"]
                box = self.text(slide, px(lx) - 0.5, py(ly) - 0.1, 1.0, 0.2, edge["label"], size=font(12), color=MUTED,
                                align=PP_ALIGN.CENTER)
                box.rotation = 270
                continue
            segments = list(zip(edge["points"], edge["points"][1:]))
            (ax, ay), (bx, by) = max(segments, key=lambda s: abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            vertical = abs(bx - ax) < 1
            if vertical:
                right = cx + 7 * len(edge["label"]) + 6 < model["width"]
                self.text(slide, px(cx) + 0.05 if right else px(cx) - 1.25, py(cy) - 0.1, 1.2, 0.2, edge["label"],
                          size=font(12), color=MUTED, align=PP_ALIGN.LEFT if right else PP_ALIGN.RIGHT)
            else:
                self.text(slide, px(cx) - 0.7, py(cy) - 0.22, 1.4, 0.2, edge["label"], size=font(12), color=MUTED,
                          align=PP_ALIGN.CENTER)

    def _end(self, slide, end, before, mark, scale):
        dx, dy = end[0] - before[0], end[1] - before[1]
        length = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / length, dy / length
        cx, cy = end[0] - ux * 20 * scale, end[1] - uy * 20 * scale
        if abs(uy) > abs(ux):
            cx += 0.13
        else:
            cy -= 0.11
        self.text(slide, cx - 0.2, cy - 0.09, 0.4, 0.18, mark, size=max(7.5, round(13 * scale * 72 * 2) / 2), bold=True,
                  color=ACCENT, align=PP_ALIGN.CENTER)

    def _fill(self, shape, lines, align=PP_ALIGN.CENTER, inset=0.02):
        tf = shape.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = Inches(inset)
        tf.margin_top = tf.margin_bottom = 0
        for i, (value, size, bold, color) in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            run = p.add_run()
            run.text = value
            run.font.size, run.font.bold, run.font.color.rgb, run.font.name = Pt(size), bold, color, "Calibri"


# ================================================================ slides
def diagram(source: str, places: dict, edges: list, only: dict | None = None) -> dict:
    """A slide-sized ERD: columns come from the database model, positions are chosen for legibility."""
    boxes = {}
    for box in ERD[source]["boxes"] + ERD["physical-market"]["boxes"] + ERD["physical-reference"]["boxes"]:
        name = box["id"]
        if name not in places or name in boxes:
            continue
        columns = [c for c in box["columns"] if not only or name not in only or c["name"] in only[name]]
        x, y = places[name]
        boxes[name] = dict(box, x=x, y=y, columns=columns, h=26 + 20 * len(columns) + 6)
    routed = []
    for child, parent, spec in edges:
        edge = dict(spec)
        routed.append({"points": route(boxes[child], boxes[parent], edge), "label": "", "labelAt": None,
                       "optional": edge.get("optional", False), "manyBoth": False, "child": child, "parent": parent})
    width = max(b["x"] + b["w"] for b in boxes.values())
    height = max(b["y"] + b["h"] for b in boxes.values())
    return {"width": width, "height": height, "attributes": True, "boxes": list(boxes.values()), "edges": routed}


def title_slide(d: Builder):
    d.number += 1
    slide = d.prs.slides.add_slide(d.prs.slide_layouts[5])
    s = NOTES["title"]
    slide.shapes.add_picture(str(ASSETS / "ptit_title.png"), 0, 0, d.prs.slide_width, d.prs.slide_height)
    d.text(slide, 1.5, 0.3, 7.2, 0.6, ["HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG",
                                       "Báo cáo bài tập lớn – Hệ quản trị cơ sở dữ liệu (INT14167)"],
           size=14, bold=True, color=NAVY)
    holder = slide.shapes.title
    holder.left, holder.top, holder.width, holder.height = Inches(0.55), Inches(1.45), Inches(6.6), Inches(0.9)
    holder.text_frame.text = "MarketLab"
    holder.text_frame.margin_left = holder.text_frame.margin_right = 0
    p = holder.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    p.runs[0].font.size, p.runs[0].font.bold, p.runs[0].font.color.rgb, p.runs[0].font.name = Pt(54), True, ACCENT, "Calibri"
    d.text(slide, 0.55, 2.45, 6.4, 1.3, talk.TITLE, size=24, bold=True, color=NAVY, spacing=0.95)
    d.text(slide, 0.55, 4.15, 7.5, 1.2,
           [f"{talk.QUAN} – D24DCKD070", f"{talk.NAM} – D24DCKD059", "Giảng viên: Vũ Tiến Tài"], size=17, color=INK, after=4)
    start, end = talk.timeline()[0]
    slide.notes_slide.notes_text_frame.text = (
        f"[{start} – {end}] {s['presenter']}\n\n{s['say']}\n\nChuyển tiếp: {s['next']}")


def problem_slide(d: Builder):
    slide = d.page("problem", "Bốn dòng dưới đây đều “nhập được” vào một bảng tính; cơ sở dữ liệu thì phải chặn lại")
    d.table(slide, 0.55, 1.75, 7.9, [4.3, 3.6], ["Dòng dữ liệu (Mã, Ngày, Mở, Cao, Thấp, Đóng, KL)", "Sai ở đâu"], [
        ["FPTX,2026-12-16,48.7,49,47.75,47.75,7788700", "Mã không tồn tại"],
        ["FPT,16/12/2026,48.7,49,47.75,47.75,7788700", "Ngày sai định dạng"],
        ["FPT,2026-12-19,48.7,49,47.75,47.75,7788700", "Thứ Bảy, sàn không mở cửa"],
        ["FPT,2026-12-17,47.8,47.65,48.4,47.75,6980300", "Giá cao nhất thấp hơn giá thấp nhất"],
    ], size=12, row_h=0.56, mono=(0,))
    d.text(slide, 0.55, 4.72, 7.9, 0.3, "Dòng ví dụ được nhóm cố ý làm hỏng từ giá thật của FPT.", size=11, color=MUTED)
    d.card(slide, 8.75, 1.75, 4.03, 3.3, "Người dùng hướng tới", [
        ("Người học ", "cơ sở dữ liệu cần dữ liệu thật để thực hành"),
        ("Giảng viên ", "cần ví dụ kiểm chứng được"),
        ("Người tự nghiên cứu ", "muốn giữ kho giá của riêng mình"),
        ("Nhóm nhỏ ", "cần kiểm soát chất lượng tệp dữ liệu"),
    ], size=13.5)
    d.text(slide, 0.55, 5.35, 12.2, 0.34, "Cần giải quyết", size=15, bold=True, color=NAVY)
    for i, (head, body) in enumerate([("Một nơi lưu", "nhiều mã, nhiều năm, liên kết với nhau"),
                                      ("Dữ liệu đúng", "sai thì bị từ chối ngay khi ghi"),
                                      ("Truy được nguồn", "mỗi dòng đến từ lần nạp nào"),
                                      ("Khai thác được", "tìm, lọc, so sánh, xuất, viết SQL")]):
        x = 0.55 + i * 3.09
        d.rect(slide, x, 5.78, 2.96, 0.95, fill=ACCENT_SOFT)
        d.text(slide, x + 0.14, 5.86, 2.7, 0.3, head, size=15, bold=True, color=ACCENT)
        d.text(slide, x + 0.14, 6.2, 2.7, 0.45, body, size=12)


def value_slide(d: Builder):
    slide = d.page("value")
    for i, (head, body) in enumerate([("Sở hữu", "Dữ liệu nằm trong kho của chính bạn, dùng lại không phụ thuộc trang khác."),
                                      ("Kiểm soát", "Quy tắc chặn dữ liệu sai; mỗi dòng giá gắn với một lô nạp."),
                                      ("Truy vấn", "Đặt câu hỏi bất kỳ bằng SQL, xuất CSV, XLSX, JSON.")]):
        x = 0.55 + i * 4.11
        d.rect(slide, x, 1.42, 3.98, 1.22, fill=ACCENT_SOFT)
        d.text(slide, x + 0.18, 1.52, 3.6, 0.36, head, size=18, bold=True, color=ACCENT)
        d.text(slide, x + 0.18, 1.94, 3.64, 0.66, body, size=12.5)
    d.table(slide, 0.55, 2.92, 12.23, [3.0, 3.0, 3.1, 3.3], ["Nhu cầu", "Tệp bảng tính rời", "Trang xem giá cổ phiếu", "MarketLab (hiện tại)"], [
        ["Giá trong phiên, tin tức, phân tích", "Không", "Thường là thế mạnh", "Không có"],
        ["Lưu kho dữ liệu của riêng mình", "Có, dễ lệch giữa các tệp", "Phụ thuộc trang cung cấp", "Có, một cơ sở dữ liệu"],
        ["Tự chặn dữ liệu sai khi nhập", "Phải tự đặt ở từng tệp", "Người dùng không can thiệp", "Ràng buộc và kiểm tra khi nạp"],
        ["Ghép tệp riêng của mình", "Thủ công", "Tùy nền tảng, thường hạn chế", "Nhập CSV/XLSX có xem trước"],
        ["Viết truy vấn SQL tùy ý", "Không", "Thường không", "Có, qua SSMS; web có 16 truy vấn"],
    ], size=12.5, row_h=0.5, bold_first=True)
    d.banner(slide, "MarketLab không thay thế nền tảng tài chính: nó phục vụ việc quản trị và kiểm soát dữ liệu cuối ngày", y=6.3, h=0.55)


def sqlserver_slide(d: Builder):
    slide = d.page("sqlserver")
    d.table(slide, 0.55, 1.45, 12.23, [3.1, 3.9, 5.2], ["Nhu cầu", "Excel / CSV", "SQL Server trong MarketLab"], [
        ["Nhiều loại thông tin liên quan", "Nhiều sheet, nối bằng công thức", "11 bảng nghiệp vụ liên kết bằng khóa ngoại"],
        ["Không cho dữ liệu sai", "Kiểm tra theo từng tệp, dễ bỏ qua", "PK, UNIQUE, CHECK, trigger áp cho mọi đường ghi"],
        ["Nạp trọn vẹn hoặc không", "Dán dở dang vẫn lưu", "Transaction: COMMIT hoặc ROLLBACK"],
        ["Nhiều tiến trình cùng ghi", "Dễ ghi đè lẫn nhau", "Khóa ứng dụng và khóa chính chặn trùng"],
        ["Phân quyền", "Chủ yếu theo tệp", "Vai trò chỉ đọc và vai trò vận hành"],
        [f"Tra cứu trên {n(F['observations'])} dòng", "Lọc và công thức", "Chỉ mục, view, hàm và thủ tục"],
    ], size=13.5, row_h=0.6, bold_first=True)
    d.banner(slide, "Excel vẫn hữu ích để xem nhanh: MarketLab xuất XLSX, còn việc giữ dữ liệu đúng giao cho SQL Server", y=6.0, h=0.62)


def operation_slide(d: Builder):
    slide = d.page("operation", "Một lệnh PowerShell khởi động toàn bộ; web chạy tại http://127.0.0.1:8010")
    steps = [("Nguồn dữ liệu", "DNSE: giá, chỉ số\nVNDIRECT: mã, ngành\nTệp CSV/XLSX"),
             ("Nạp", "Đồng bộ (Python)\nTải tệp lên\n→ bảng tạm stg"),
             ("Kiểm tra", "fn_ClassifyImport\nusp_ImportDailyPrices\ntrong transaction"),
             ("Lưu trữ", "11 bảng nghiệp vụ\nnhật ký lô nạp\nchỉ mục"),
             ("Khai thác", "9 view\n5 hàm\n11 thủ tục"),
             ("Người dùng", "FastAPI\n→ React (trình duyệt)\nXuất CSV/XLSX/JSON")]
    for i, (head, body) in enumerate(steps):
        x = 0.55 + i * 2.09
        db = 2 <= i <= 4
        d.rect(slide, x, 1.95, 1.8, 2.1, fill=ACCENT_SOFT if db else SOFT, line=ACCENT if db else LINE)
        d.text(slide, x + 0.06, 2.08, 1.68, 0.3, head, size=14, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)
        d.text(slide, x + 0.06, 2.55, 1.68, 1.4, body.split("\n"), size=11.5, align=PP_ALIGN.CENTER, after=4)
        if i < 5:
            d.arrow(slide, x + 1.83, 2.86, 0.23, 0.24)
    d.rect(slide, 0.55 + 2 * 2.09, 4.17, 1.8 + 2 * 2.09, 0.34, fill=ACCENT, shape=MSO_SHAPE.RECTANGLE)
    d.text(slide, 0.55 + 2 * 2.09, 4.2, 1.8 + 2 * 2.09, 0.28, "Microsoft SQL Server", size=13, bold=True, color=WHITE,
           align=PP_ALIGN.CENTER)
    d.text(slide, 0.55, 4.8, 12.2, 0.34, "Năm phân hệ người dùng nhìn thấy", size=15, bold=True, color=NAVY)
    for i, (head, body) in enumerate([("Tổng quan", "chỉ tiêu, chỉ số, ngành"), ("Dữ liệu thị trường", "mã, lịch sử, so sánh, lịch"),
                                      ("Quản lý dữ liệu", "nhập, xuất, đồng bộ, chất lượng"),
                                      ("Khám phá CSDL", "bảng, khóa, ràng buộc, ERD"), ("Thực hành SQL", "truy vấn, view, thủ tục, giao dịch")]):
        x = 0.55 + i * 2.47
        d.rect(slide, x, 5.22, 2.35, 0.9, fill=WHITE, line=LINE)
        d.text(slide, x + 0.1, 5.3, 2.15, 0.3, head, size=13.5, bold=True, color=ACCENT, align=PP_ALIGN.CENTER)
        d.text(slide, x + 0.1, 5.66, 2.15, 0.4, body, size=11, align=PP_ALIGN.CENTER)
    d.banner(slide, "Trình duyệt không gửi câu SQL: chỉ gửi mã định danh và giá trị tham số đến API", y=6.42, h=0.48)


def data_slide(d: Builder):
    slide = d.page("data", "Đã tải lại toàn bộ từ nhà cung cấp để đối chiếu (20/12/2026): không thiếu, không thừa, không lệch giá hay khối lượng")
    stats = [(n(F["instruments"]), "mã cổ phiếu", "HOSE và HNX"), (n(F["observations"]), "quan sát giá theo ngày", "OHLCV"),
             (n(F["index_values"]), "giá trị chỉ số", "4 chỉ số"), (n(F["sessions"]), "phiên giao dịch", "03/01/2023 – 18/12/2026")]
    for i, (value, label, hint) in enumerate(stats):
        d.stat(slide, 0.55 + i * 3.09, 1.74, 2.96, 1.14, value, label, hint, color=ACCENT)
    d.text(slide, 0.55, 3.1, 7.2, 0.3, "Ba dòng thật trong dbo.DailyPrice (FPT, nghìn đồng/cổ phiếu)", size=13, bold=True, color=NAVY)
    d.table(slide, 0.55, 3.45, 7.2, [1.5, 0.9, 0.9, 0.9, 0.9, 1.4], ["TradeDate", "Open", "High", "Low", "Close", "Volume"], [
        ["2026-12-18", "48,00", "48,35", "47,05", "47,05", "8.062.600"],
        ["2026-12-17", "47,80", "48,40", "47,65", "47,75", "6.980.300"],
        ["2026-12-16", "48,70", "49,00", "47,75", "47,75", "7.788.700"],
    ], size=12, row_h=0.4)
    d.table(slide, 8.05, 3.45, 4.73, [2.2, 2.53], ["Dữ liệu", "Nguồn"], [
        ["Giá cổ phiếu, chỉ số", "API công khai DNSE"], ["Doanh nghiệp, ngành ICB", "API công khai VNDIRECT"],
        ["VN30 tháng 1/2026", "Công bố của HOSE"], ["Tệp người dùng", "Ghi nhãn riêng"],
    ], size=12, row_h=0.4)
    d.bullets(slide, 0.55, 5.55, 12.2, 0.85, [
        ("Giá đã điều chỉnh ", "do nhà cung cấp tính; chỉ dùng cục bộ cho học tập, quyền phân phối lại chưa được xác lập."),
        ("Thiếu thì ghi nhận là thiếu: ", f"{n(F['missing_sessions'])} phiên chưa có quan sát, không nội suy, không tạo dữ liệu giả."),
    ], size=13)
    d.banner(slide, "Không có dữ liệu giả lập trong cơ sở dữ liệu đang vận hành")


def erd_concept_slide(d: Builder):
    slide = d.page("erd_concept", "Mức khái niệm: thực thể và quan hệ (1, N, 0..1), chưa gắn kiểu dữ liệu")
    d.erd(slide, ERD["conceptual"], 0.55, 1.66, 12.23, 5.3)


def erd_market_slide(d: Builder):
    slide = d.page("erd_market", "PK = khóa chính, FK = khóa ngoại, UQ = duy nhất, ? = cho phép NULL")
    model = diagram("physical-market",
                    {"Dataset": (0, 0), "DailyPrice": (300, 0), "Instrument": (600, 0), "ImportBatch": (300, 290), "Exchange": (600, 330)},
                    [("DailyPrice", "Dataset", {"from": "L", "to": "R"}), ("DailyPrice", "Instrument", {"from": "R", "to": "L"}),
                     ("DailyPrice", "ImportBatch", {"from": "B", "to": "T"}), ("Instrument", "Exchange", {"from": "B", "to": "T"})])
    d.erd(slide, model, 0.55, 1.7, 12.23, 5.25)


def erd_reference_slide(d: Builder):
    slide = d.page("erd_reference", "Ngành, lịch phiên, chỉ số và đợt công bố. Khóa ngoại SourceId tới dbo.DataSource không vẽ đường để dễ đọc")
    model = diagram("physical-reference",
                    {"Industry": (0, 0), "Instrument": (310, 0), "Exchange": (620, 0), "TradingSession": (930, 0),
                     "IndexSnapshotMember": (310, 190), "MarketIndex": (620, 200), "IndexPrice": (930, 200), "IndexSnapshot": (310, 330)},
                    [("Instrument", "Industry", {"from": "L", "to": "R", "optional": True}),
                     ("Instrument", "Exchange", {"from": "R", "to": "L"}), ("TradingSession", "Exchange", {"from": "L", "to": "R"}),
                     ("IndexSnapshotMember", "Instrument", {"from": "T", "to": "B"}),
                     ("IndexSnapshotMember", "IndexSnapshot", {"from": "B", "to": "T"}),
                     ("IndexSnapshot", "MarketIndex", {"from": "R", "to": "B"}), ("MarketIndex", "Exchange", {"from": "T", "to": "B"}),
                     ("IndexPrice", "MarketIndex", {"from": "L", "to": "R"}),
                     ("Industry", "Industry", {"points": [[60, 132], [60, 162], [160, 162], [160, 132]], "optional": True})],
                    only={"Instrument": ["InstrumentId", "ExchangeId", "IndustryId"]})
    d.erd(slide, model, 0.55, 1.68, 12.23, 5.3)


def tables_slide(d: Builder):
    slide = d.page("tables")
    rows = F["table_rows"]
    spec = [("Exchange", "ExchangeId", "Sàn HOSE, HNX và biên độ giá"), ("Industry", "IndustryId", "Lĩnh vực và phân ngành ICB"),
            ("Instrument", "InstrumentId", "Cổ phiếu niêm yết"), ("DataSource", "SourceId", "Nguồn dữ liệu"),
            ("Dataset", "DatasetId", "Tập dữ liệu: đơn vị, cơ sở giá"), ("MarketIndex", "IndexId", "Chỉ số thị trường"),
            ("IndexSnapshot", "SnapshotId", "Một đợt công bố thành phần"),
            ("IndexSnapshotMember", "SnapshotId, InstrumentId", "Mã thuộc đợt công bố (M–N)"),
            ("TradingSession", "ExchangeId, TradeDate", "Lịch phiên của sàn"), ("IndexPrice", "IndexId, TradeDate", "Giá trị chỉ số theo ngày"),
            ("DailyPrice", "DatasetId, InstrumentId, TradeDate", "Giá và khối lượng theo ngày")]
    d.table(slide, 0.55, 1.38, 12.23, [2.8, 3.6, 4.4, 1.2], ["Bảng (schema dbo)", "Khóa chính", "Lưu gì", "Số dòng"],
            [[t, k, m, n(rows[f"dbo.{t}"])] for t, k, m in spec], size=12, row_h=0.405, bold_first=True,
            col_align=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.RIGHT])
    d.banner(slide, "22 bảng = 11 bảng nghiệp vụ + 8 bảng vận hành (ops) + 3 bảng tạm và ứng dụng", y=6.42, h=0.48)


def normal_forms_slide(d: Builder):
    slide = d.page("normal_forms", "Nếu chỉ có một bảng phẳng:")
    d.table(slide, 0.55, 1.62, 12.23, [1.1, 2.6, 1.6, 1.8, 1.4, 1.1, 2.6],
            ["Ticker", "Tên doanh nghiệp", "Ngành", "Lĩnh vực", "Ngày", "Đóng cửa", "Danh sách chỉ số"], [
                ["FPT", "Công ty Cổ phần FPT", "Công nghệ", "Công nghệ", "17/12/2026", "47,75", "VN30 (01/2026), VN30 (12/2026)"],
                ["FPT", "Công ty Cổ phần FPT", "Công nghệ", "Công nghệ", "18/12/2026", "47,05", "VN30 (01/2026), VN30 (12/2026)"]],
            size=11.5, row_h=0.34)
    d.text(slide, 0.55, 2.74, 12.2, 0.3, "Dị thường: sửa tên phải sửa ~1.000 dòng · chưa có giá thì không thêm được doanh nghiệp · xóa giá là mất doanh nghiệp",
           size=12.5, color=DOWN, bold=True)
    for i, (head, rule, fd, result) in enumerate([
        ("1NF", "Mỗi ô một giá trị", "Danh sách chỉ số → mỗi đợt, mỗi mã một dòng", "IndexSnapshot\nIndexSnapshotMember"),
        ("2NF", "Không phụ thuộc một phần khóa", "Ticker → Tên, Ngành\n(khóa là Ticker + Ngày)", "Instrument\nDailyPrice"),
        ("3NF", "Không phụ thuộc bắc cầu", "Ticker → Ngành → Lĩnh vực", "Industry\n(tự tham chiếu)")]):
        x = 0.55 + i * 4.11
        d.rect(slide, x, 3.2, 3.98, 2.55, fill=WHITE, line=LINE)
        d.text(slide, x + 0.18, 3.3, 3.6, 0.4, head, size=22, bold=True, color=ACCENT)
        d.text(slide, x + 0.18, 3.78, 3.64, 0.3, rule, size=13, bold=True, color=NAVY)
        d.text(slide, x + 0.18, 4.18, 3.64, 0.6, fd.split("\n"), size=12)
        d.text(slide, x + 0.18, 4.98, 3.64, 0.22, "Tách thành", size=10.5, color=MUTED)
        d.text(slide, x + 0.18, 5.22, 3.64, 0.5, result.split("\n"), size=12.5, bold=True, color=BLUE)
    d.rect(slide, 0.55, 5.94, 12.23, 0.98, fill=SOFT)
    d.text(slide, 0.75, 6.02, 11.9, 0.86, [
        "Phụ thuộc hàm của DailyPrice: (DatasetId, InstrumentId, TradeDate) → Open, High, Low, Close, Volume, BatchId",
        "BatchId → DatasetId: bảng đạt 3NF vì DatasetId là thuộc tính khóa, nhưng chưa đạt BCNF (nhóm nêu rõ, giữ để khóa ngoại ghép kiểm soát lô nạp)."],
        size=12.5, after=5)


def create_slide(d: Builder):
    slide = d.page("create", "Trích nguyên văn database/versioned/V001__tables.sql")
    d.sql(slide, 0.55, 1.65, 12.23, 3.3, DATA["sql"]["daily_price"], size=12.5)
    for i, (title, body) in enumerate([
        ("Khóa chính", "Ba cột: mỗi tập, mỗi mã, mỗi ngày chỉ một dòng."),
        ("Khóa ngoại", "Lô nạp phải thuộc đúng tập dữ liệu (khóa ghép)."),
        ("CHECK", "Giá dương; Cao ≥ Mở, Đóng, Thấp; khối lượng ≥ 0."),
        ("NOT NULL", "Không cho quan sát thiếu giá trị ở bất kỳ cột nào."),
    ]):
        d.callout(slide, 0.55 + i * 3.09, 5.15, 2.96, 1.16, i + 1, title, body, size=12.5)
    d.banner(slide, "UNIQUE (ExchangeId, Ticker) và DEFAULT IsTracked = 1 ở dbo.Instrument · toàn CSDL: 35 CHECK, 30 DEFAULT, 24 FK", y=6.48, h=0.46, size=12.5)


def query_lib_slide(d: Builder):
    slide = d.page("query_lib")
    queries = [("W01", "Danh mục mã theo mẫu", "LIKE, LEFT JOIN"), ("W02", "Phiên gần nhất của từng mã", "INNER JOIN"),
               ("W03", "Phiên khối lượng bất thường", "BETWEEN, TOP"), ("W04", "Thay đổi rổ VN30", "FULL OUTER JOIN, CTE"),
               ("W05", "Mã đủ lịch sử, thanh khoản", "GROUP BY, HAVING"), ("W06", "Phiên chưa có quan sát", "RIGHT JOIN"),
               ("W07", "Biến động giá mạnh nhất", "Truy vấn lồng (bảng), LAG"), ("W08", "10% mã giá trị giao dịch đầu", "TOP PERCENT"),
               ("W09", "VN30 ở cả hai đợt", "INTERSECT"), ("W10", "Mã rời khỏi VN30", "EXCEPT"),
               ("W11", "Gộp hai tập chỉ số", "UNION, UNION ALL"), ("W12", "Giá trong khoảng cho trước", "BETWEEN"),
               ("W13", "Hiệu suất ngành theo kỳ", "GROUP BY, HAVING"), ("W14", "Giá trị giao dịch trên trung bình", "Truy vấn lồng vô hướng"),
               ("W15", "Tỷ suất so với chỉ số sàn", "Nhiều CTE, JOIN"), ("W16", "Gộp ngày thành tháng", "Window function, GROUP BY")]
    for side, chunk in enumerate((queries[:8], queries[8:])):
        d.table(slide, 0.55 + side * 6.18, 1.45, 6.05, [0.62, 2.85, 2.35, 0.7], ["Mã", "Câu hỏi nghiệp vụ", "Kỹ thuật SQL", "Dòng"],
                [[code, title, how, n(len(DATA["queries"][code]["rows"]))] for code, title, how in chunk], size=11.5, row_h=0.52,
                col_align=[PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.RIGHT])
    d.banner(slide, "Câu lệnh lưu trong app.QueryCatalog là câu đang chạy trên web; số dòng là kết quả thật ngày 20/12/2026", y=6.4)


def reflow(code: str, text: str) -> str:
    """Slide layout of a catalogue query: only line breaks may differ from the statement that actually runs."""
    source = DATA["queries"][code]["sql"]
    if "".join(source.split()) != "".join(text.split()):
        raise SystemExit(f"{code}: the slide text no longer matches app.QueryCatalog")
    return text


W04 = """WITH Earlier AS (SELECT InstrumentId, Ticker
       FROM dbo.fn_IndexMembers('VN30', @EarlierDate)),
     Later AS (SELECT InstrumentId, Ticker
       FROM dbo.fn_IndexMembers('VN30', @LaterDate))
SELECT COALESCE(l.Ticker, e.Ticker) AS Ticker,
  CASE WHEN e.InstrumentId IS NULL THEN N'Mới vào'
       WHEN l.InstrumentId IS NULL THEN N'Bị loại'
       ELSE N'Giữ nguyên' END AS Change
FROM Earlier AS e
FULL OUTER JOIN Later AS l
     ON l.InstrumentId = e.InstrumentId
ORDER BY Change, Ticker;"""

W05 = """SELECT i.Ticker, COUNT(*) AS Sessions,
  MIN(p.TradeDate) AS FirstSession,
  MAX(p.TradeDate) AS LastSession,
  CONVERT(bigint, AVG(CONVERT(decimal(25,2), p.Volume)))
      AS AverageVolume
FROM dbo.DailyPrice AS p
INNER JOIN dbo.Instrument AS i
      ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = @DatasetId
GROUP BY i.Ticker
HAVING COUNT(*) >= @MinSessions
   AND AVG(CONVERT(decimal(25,2), p.Volume)) >= @MinAverageVolume
ORDER BY AverageVolume DESC;"""


def join_slide(d: Builder):
    slide = d.page("join", "Yêu cầu: mã nào được thêm, bị loại hay vẫn thuộc VN30 giữa hai đợt công bố?")
    d.sql(slide, 0.55, 1.72, 6.25, 3.3, reflow("W04", W04), size=12.5)
    d.screenshot(slide, "lab-query", 7.0, 1.72, w=5.78, h=4.4, crop=(0.405, 0.49, 1.0, 0.93), marks=[("run", 1), ("result", 2)])
    for i, (value, label, color) in enumerate([("27", "Giữ nguyên", NAVY), ("3", "Mới vào (BSR, MCH, TCX)", UP), ("3", "Bị loại (DGC, PLX, TPB)", DOWN)]):
        d.stat(slide, 0.55 + i * 2.11, 5.18, 2.03, 0.86, value, label, color=color)
    d.banner(slide, "FULL OUTER JOIN giữ cả mã chỉ có ở một phía; INNER JOIN sẽ làm mất đúng 6 mã cần tìm", y=6.3, h=0.55)


def having_slide(d: Builder):
    slide = d.page("having", "Yêu cầu: mã nào có ít nhất 500 phiên và khối lượng trung bình từ 5.000.000 cổ phiếu?")
    d.sql(slide, 0.55, 1.65, 6.25, 3.25, reflow("W05", W05), size=12.5)
    d.sql(slide, 0.55, 5.28, 6.25, 1.06, "SELECT ... FROM Value AS v\nWHERE v.TradedValue >\n      (SELECT AVG(TradedValue) FROM Value)", size=11.5,
          title="Truy vấn lồng (trích W14): so với trung bình thị trường")
    d.screenshot(slide, "lab-query-having", 7.0, 1.72, w=5.78, h=4.6, crop=(0.405, 0.46, 1.0, 1.0), marks=[("run", 1), ("result", 2)])
    d.banner(slide, "WHERE lọc dòng trước khi gom nhóm · HAVING lọc nhóm sau khi tính COUNT, AVG · kết quả: 20 mã", y=6.48, h=0.45)


def objects_slide(d: Builder):
    slide = d.page("objects", "Ứng dụng web gọi đúng các đối tượng này, không tính lại ở trình duyệt")
    d.card(slide, 0.55, 1.72, 3.9, 3.05, "9 view", [("vw_LatestPrice ", "giá phiên mới nhất"), ("vw_InstrumentProfile ", "hồ sơ mã"),
                                                     ("vw_IndustryPerformance ", "theo ngành"), ("vw_DataQuality ", "phép kiểm tra"),
                                                     ("vw_ImportLedger ", "sổ lô nạp"), ("và 4 view khác", "")], size=12.5)
    d.card(slide, 4.62, 1.72, 4.0, 3.05, "11 thủ tục", [("usp_ImportDailyPrices ", "nạp giá"), ("usp_GetInstrumentSummary ", "3 tập kết quả"),
                                                         ("usp_CompareInstruments ", "so sánh"), ("usp_StartSyncJob ", "mở lượt đồng bộ"),
                                                         ("usp_ResolvePriceRevision ", "duyệt giá sửa"), ("và 6 thủ tục khác", "")], size=12.5)
    d.card(slide, 8.79, 1.72, 3.99, 3.05, "5 hàm", [("fn_ReturnPct ", "tỷ suất % (vô hướng)"), ("fn_PriceHistory ", "lịch sử và TB 20 phiên"),
                                                     ("fn_PeriodStatistics ", "thống kê kỳ"), ("fn_IndexMembers ", "thành phần chỉ số"),
                                                     ("fn_ClassifyImport ", "phân loại dòng nhập")], size=12.5)
    d.sql(slide, 0.55, 5.18, 6.6, 1.3, "EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'FPT';\nDECLARE @id int = (SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT');\nSELECT TOP (3) * FROM dbo.fn_PriceHistory(1, @id, '2026-12-01', NULL)\nORDER BY TradeDate DESC;",
          size=11.5, title="Ví dụ gọi")
    d.table(slide, 7.35, 5.18, 5.43, [1.5, 0.9, 1.1, 1.0, 1.0], ["Kỳ (FPT)", "Phiên", "Tỷ suất", "Cao nhất", "Thấp nhất"], [
        ["1 tháng", "22", "+2,53%", "49,30", "43,06"], ["1 năm", "248", "-43,14%", "95,28", "43,06"], ["Toàn bộ", "986", "+7,91%", "116,68", "41,86"],
    ], size=11.5, row_h=0.33)
    d.banner(slide, "Trigger trg_DailyPrice_TradingSession chặn giá ghi vào ngày không phải phiên của sàn", y=6.58, h=0.4, size=12.5)


def txn_slide(d: Builder):
    slide = d.page("txn", "Trích rút gọn dbo.usp_ImportDailyPrices: khóa → phân loại → ghi sổ lô → ghi giá → COMMIT; lỗi thì ROLLBACK")
    d.sql(slide, 0.55, 1.7, 6.0, 4.35, """BEGIN TRY
  BEGIN TRANSACTION;
    EXEC sys.sp_getapplock @Resource = @Lock,
         @LockMode = 'Exclusive', @LockOwner = 'Transaction';
    SELECT * INTO #c
    FROM dbo.fn_ClassifyImport(@DatasetId, @StageKey);
    INSERT ops.ImportBatch(...);      -- sổ lô nạp
    INSERT ops.ImportReject(...);     -- dòng bị từ chối
    IF @OnReject = 'SKIP' OR @Rejected = 0
      INSERT dbo.DailyPrice(...)
      SELECT ... FROM #c WHERE Disposition = 'INSERT';
  COMMIT TRANSACTION;
END TRY
BEGIN CATCH
  IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
  THROW;
END CATCH;""", size=12)
    d.screenshot(slide, "lab-transactions", 6.75, 1.7, w=6.03, h=2.6, crop=(0.17, 0.225, 0.86, 0.66), marks=[("transaction", 1), ("integrity", 2)])
    d.legend(slide, 6.75, 4.4, 6.03, [
        ("ROLLBACK hai dòng thử", "Trước: 0 · trong transaction: 2 · sau ROLLBACK: 0."),
        ("CHECK chặn giá sai", "Lỗi 547 CK_DailyPrice_OHLC, dữ liệu không đổi."),
    ], size=12.5, h=0.76, gap=0.1)
    d.banner(slide, "Không bao giờ có lô nạp dở dang: sổ lô và giá cùng được ghi hoặc cùng bị hủy", y=6.32, h=0.55)


def index_security_slide(d: Builder):
    slide = d.page("index_security")
    one, two = DATA["perf"]
    for i, block in enumerate((one, two)):
        before, after = block["variants"]
        x = 0.55 + i * 3.6
        d.rect(slide, x, 1.45, 3.45, 2.55, fill=WHITE, line=LINE)
        d.text(slide, x + 0.16, 1.55, 3.15, 0.32, block["title"], size=14, bold=True, color=NAVY)
        d.text(slide, x + 0.16, 2.0, 1.3, 0.62, n(before["reads"]), size=34, bold=True, color=MUTED)
        d.arrow(slide, x + 1.52, 2.24, 0.42, 0.24)
        d.text(slide, x + 2.1, 2.0, 1.2, 0.62, n(after["reads"]), size=34, bold=True, color=UP)
        d.text(slide, x + 0.16, 2.7, 1.4, 0.3, before["label"], size=10.5, color=MUTED)
        d.text(slide, x + 2.1, 2.7, 1.25, 0.5, after["label"], size=10.5, color=UP)
        d.text(slide, x + 0.16, 3.3, 3.15, 0.55, f"Số trang 8 KB phải đọc; cùng trả {n(after['rows'])} dòng.", size=11.5, color=INK)
    d.sql(slide, 7.85, 1.72, 4.93, 2.28, "CREATE INDEX IX_DailyPrice_Date\n  ON dbo.DailyPrice(DatasetId, TradeDate)\n  INCLUDE (ClosePrice, Volume);\n\nCREATE INDEX IX_DailyPrice_Instrument\n  ON dbo.DailyPrice(InstrumentId, DatasetId, TradeDate)\n  INCLUDE (ClosePrice, Volume);",
          size=11.5)
    d.table(slide, 0.55, 4.3, 12.23, [2.6, 3.2, 3.2, 3.2], ["Người dùng CSDL", "Được làm", "Không được làm", "Dùng khi"], [
        ["ml_reader", "SELECT, gọi hàm và thủ tục đọc", "Ghi, sửa, xóa, đổi cấu trúc", "Mọi màn hình xem"],
        ["ml_operator", "Ghi bảng tạm, gọi thủ tục ghi", "Sửa trực tiếp bảng nghiệp vụ, DDL", "Nhập tệp, đồng bộ, theo dõi mã"],
    ], size=13, row_h=0.48, bold_first=True)
    d.banner(slide, "Ứng dụng không chạy nghiệp vụ bằng quyền sysadmin: mỗi yêu cầu chuyển sang người dùng quyền tối thiểu (EXECUTE AS)", y=6.1, h=0.62)


def app_overview_slide(d: Builder):
    slide = d.page("app_overview")
    d.screenshot(slide, "overview", 0.55, 1.4, h=5.6, crop=(0.155, 0.0, 1.0, 1.0),
                 marks=[("kpis", 1), ("chart", 2), ("header", 3)])
    d.legend(slide, 9.85, 1.4, 2.93, [
        ("Chỉ tiêu dữ liệu", "63 mã, 60.583 quan sát, 986 phiên, độ phủ 99,70%."),
        ("Biểu đồ chỉ số", "VN-Index, VN30, HNX-Index, HNX30 từ dbo.IndexPrice."),
        ("Dữ liệu đến đâu", "Phiên cuối, lần đồng bộ cuối, đang nối SQL Server nào."),
    ], size=12, h=1.45, gap=0.18)
    d.text(slide, 9.85, 6.4, 2.93, 0.5, "Đọc: vw_DatasetSummary, vw_LatestPrice, vw_IndustryPerformance", size=10.5, color=MUTED)


def app_history_slide(d: Builder):
    slide = d.page("app_history", "Tìm mã → mở hồ sơ → xem biểu đồ và bảng giá từng phiên → xuất đúng tập đang lọc")
    d.screenshot(slide, "market-instruments", 0.55, 1.72, w=6.05, crop=(0.17, 0.085, 0.99, 0.86), marks=[("search", 1), ("export", 2)])
    d.screenshot(slide, "instrument-fpt-chart", 6.73, 1.72, w=6.05, crop=(0.163, 0.065, 0.99, 1.0), marks=[("chart", 3), ("history", 4)])
    for i, (head, body) in enumerate([("1  Tìm và lọc", "mã, tên, sàn, ngành, chỉ số"), ("2  Xuất", "CSV, XLSX, JSON đúng bộ lọc"),
                                      ("3  Biểu đồ nến", "giá và khối lượng 6 tháng"), ("4  OHLCV", "fn_PriceHistory, TB 20 phiên")]):
        x = 0.55 + i * 3.09
        d.rect(slide, x, 6.22, 2.96, 0.74, fill=ACCENT_SOFT)
        d.text(slide, x + 0.12, 6.28, 2.75, 0.28, head, size=13, bold=True, color=ACCENT)
        d.text(slide, x + 0.12, 6.62, 2.75, 0.28, body, size=11.5)


def app_compare_slide(d: Builder):
    slide = d.page("app_compare", "So sánh tăng giảm giữa các mã giá chênh nhau, và biết ngày nào sàn có phiên")
    d.screenshot(slide, "market-compare", 0.55, 1.75, w=6.6, crop=(0.17, 0.115, 0.99, 0.87), marks=[("chart", 1), ("table", 2)])
    d.screenshot(slide, "market-calendar", 7.35, 1.75, w=5.43, crop=(0.17, 0.115, 0.875, 0.72), marks=[("calendar", 3)])
    d.legend(slide, 7.35, 5.0, 5.43, [("Quy về 100", "Ba đường bắt đầu cùng mốc; chỉ dùng phiên chung."),
                                      ("Bảng kết quả", "Tỷ suất, độ biến động, khối lượng trung bình.")], size=11.5, h=0.68, gap=0.08)
    d.banner(slide, "usp_CompareInstruments tính trên phiên mà mọi mã đều giao dịch · lịch lấy từ dbo.TradingSession", y=6.52, h=0.44, size=12.5)


def app_explorer_slide(d: Builder):
    slide = d.page("app_explorer", "Đọc trực tiếp từ danh mục hệ thống của SQL Server, chỉ đọc")
    d.screenshot(slide, "explorer-dailyprice", 0.55, 1.7, w=6.9, crop=(0.17, 0.115, 0.99, 0.895), marks=[("columns", 1), ("keys", 2)])
    d.screenshot(slide, "explorer-constraints", 7.65, 1.7, w=5.13, crop=(0.405, 0.11, 0.995, 0.66), marks=[("constraints", 3), ("indexes", 4)])
    d.legend(slide, 7.65, 5.0, 5.13, [("Cột, PK, FK", "Kiểu dữ liệu, NULL, mặc định, bảng tham chiếu."),
                                      ("Khóa và chuẩn hóa", "Khóa dự tuyển, phụ thuộc hàm, lý do đạt 3NF.")], size=11.5, h=0.62, gap=0.08)
    d.text(slide, 7.65, 6.46, 5.13, 0.5, "3 · 4: định nghĩa ràng buộc và chỉ mục thật; còn có ERD và nội dung bảng.", size=11.5, color=MUTED)


def app_import_slide(d: Builder):
    slide = d.page("app_import", "Tệp demo: 13 dòng = 9 dòng giá thật + 4 dòng cố ý làm hỏng (chụp trên bản sao tạm của CSDL)")
    d.screenshot(slide, "import-preview", 0.55, 1.66, w=8.75, crop=(0.175, 0.185, 0.985, 0.455), marks=[("counts", None)])
    d.screenshot(slide, "import-abort", 0.55, 3.82, w=8.75, crop=(0.175, 0.755, 0.985, 0.845), marks=[("result", None)])
    d.screenshot(slide, "import-result", 0.55, 4.6, w=8.75, crop=(0.175, 0.755, 0.985, 0.845), marks=[("result", None)])
    for y, head, body, color in [(1.9, "1  Xem trước", "9 mới, 4 bị từ chối, chưa ghi gì", ACCENT),
                                 (3.82, "2  Chọn “Hủy”", "lô FAILED, 0 dòng vào bảng giá", DOWN),
                                 (4.6, "3  Chọn “Bỏ qua”", "nạp đúng 9 dòng, lưu lý do 4 dòng", UP)]:
        d.text(slide, 9.55, y + 0.02, 3.25, 0.32, head, size=16, bold=True, color=color)
        d.text(slide, 9.55, y + 0.36, 3.25, 0.3, body, size=12.5, color=INK)
    d.table(slide, 0.55, 5.36, 8.75, [2.4, 6.35], ["Mã lý do", "Dòng bị từ chối"], [
        ["UNKNOWN_TICKER", "FPTX không có trong danh mục"], ["BAD_DATE", "16/12/2026 không đúng YYYY-MM-DD"],
        ["NOT_TRADING_DAY", "19/12/2026 là thứ Bảy"], ["OHLC_INVALID", "Cao 47,65 thấp hơn Thấp 48,4"]], size=11.5, row_h=0.31)
    d.card(slide, 9.55, 5.36, 3.23, 1.56, "Chống nạp trùng", ["Trùng khóa bị bỏ qua", "Cùng tệp (SHA-256) không nạp lại"], size=11.5)


def app_sync_slide(d: Builder):
    slide = d.page("app_sync", "Minh họa trên bản sao tạm: bỏ phiên 18/12 rồi bấm “Đồng bộ ngay” để lấy lại từ DNSE")
    d.screenshot(slide, "sync-before", 1.0, 1.66, h=1.75, crop=(0.163, 0.13, 0.6, 0.41), marks=[("last", 1), ("run", 2)])
    d.arrow(slide, 5.45, 2.38, 0.42, 0.34)
    d.screenshot(slide, "sync-after", 6.05, 1.66, h=1.75, crop=(0.163, 0.13, 0.79, 0.41), marks=[("last", 3), ("status", 4)])
    d.text(slide, 1.0, 3.46, 4.3, 0.3, "Trước: phiên mới nhất 17/12/2026", size=13, bold=True, color=MUTED)
    d.text(slide, 6.05, 3.46, 6.2, 0.3, "Sau: 18/12/2026, Thành công, chạy lại không tạo trùng", size=13, bold=True, color=UP)
    d.screenshot(slide, "sync-after", 1.0, 3.86, w=11.3, h=1.0, crop=(0.175, 0.625, 0.985, 0.745), marks=[("jobs", 5)])
    d.screenshot(slide, "data-export", 0.55, 5.06, w=6.0, h=1.9, crop=(0.163, 0.14, 0.99, 0.42), marks=[("buttons", 6)])
    d.card(slide, 6.75, 5.06, 6.03, 1.9, "Lịch sử, chất lượng, xuất", [
        ("Lịch sử nhập: ", "mỗi lô ghi số nhận, nạp, trùng, từ chối"), ("Giá bị nhà cung cấp sửa: ", "chờ duyệt, không ghi đè"),
        ("Tự động: ", "tiến trình nền theo chu kỳ; có nút chạy tay")], size=12)


def verification_slide(d: Builder):
    slide = d.page("verification", "Chạy ngày 20/12/2026 trên SQL Server 2025 Developer (17.0); kiểm thử dùng CSDL tạm")
    t = DATA["tests"]
    total = sum(v[0] for v in t.values())
    d.table(slide, 0.55, 1.74, 5.4, [3.9, 1.5], ["Nhóm kiểm thử", "Đạt"], [
        ["CSDL và đơn vị: ràng buộc, truy vấn, giao dịch", f"{t['database'][0]}/{t['database'][1]}"],
        ["Nạp và API: nhập tệp, đồng bộ, đồng thời", f"{t['ingestion'][0]}/{t['ingestion'][1]}"],
        ["Trình duyệt: thao tác trên web", f"{t['browser'][0]}/{t['browser'][1]}"],
        ["Giao diện (thành phần)", f"{t['ui'][0]}/{t['ui'][1]}"],
        ["Tổng kiểm thử tự động", f"{total}/{sum(v[1] for v in t.values())}"],
        ["Kiểm tra trực tiếp trên dữ liệu thật", "24/24"],
    ], size=12, row_h=0.5, col_align=[PP_ALIGN.LEFT, PP_ALIGN.RIGHT])
    d.table(slide, 6.2, 1.74, 6.58, [2.55, 1.0, 3.03], ["Yêu cầu học phần", "Tối thiểu", "MarketLab"], [
        ["Bảng liên kết, 3NF", "6", "11 bảng nghiệp vụ, 24 FK"], ["Truy vấn nghiệp vụ", "10", "16"], ["View", "3", "9"],
        ["Thủ tục lưu trữ", "3", "11"], ["Hàm người dùng", "2", "5"], ["Ràng buộc", "đủ loại", "PK, FK, UNIQUE, CHECK, DEFAULT"],
        ["Giao dịch", "có", "COMMIT, ROLLBACK, TRY…CATCH"],
    ], size=12, row_h=0.437, bold_first=True)
    d.bullets(slide, 0.55, 5.5, 12.2, 0.9, [
        ("Đối soát dữ liệu: ", "tải lại từ DNSE, 60.583 giá cổ phiếu và 3.937 giá trị chỉ số khớp hoàn toàn."),
        ("Bộ script SQL nộp kèm: ", "tạo lại CSDL trên máy chủ sạch, dữ liệu giống hệt bản đang chạy."),
    ], size=13)
    d.banner(slide, "Kiểm thử chứng minh các trường hợp đã nêu chạy đúng, không khẳng định hệ thống hết lỗi")


def product_slide(d: Builder):
    slide = d.page("product", "Phân biệt rõ cái đã kiểm chứng với tiềm năng")
    d.card(slide, 0.55, 1.72, 3.95, 4.5, "Dùng được hôm nay", [
        ("Học tập: ", "dạy và học CSDL trên dữ liệu thật"),
        ("Nghiên cứu cá nhân: ", "kho giá cuối ngày của riêng mình, hỏi bằng SQL"),
        ("Kiểm soát chất lượng: ", "lọc lỗi tệp dữ liệu trước khi dùng"),
        ("Báo cáo nội bộ: ", "so sánh, thống kê, xuất CSV/XLSX"),
    ], color=UP, size=13.5, fill=GREEN_SOFT)
    d.card(slide, 4.69, 1.72, 3.95, 4.5, "Tiềm năng thương mại", [
        ("Công cụ quản trị dữ liệu ", "cho nhóm phân tích nhỏ đã có nguồn được cấp phép"),
        ("Bộ thực hành CSDL ", "cho lớp học, trung tâm đào tạo"),
        ("Lớp kiểm tra dữ liệu ", "đặt trước hệ thống khác"),
        ("Chưa có ", "khảo sát thị trường, khách hàng hay mô hình giá"),
    ], color=WARN, size=13.5)
    d.card(slide, 8.83, 1.72, 3.95, 4.5, "Bắt buộc trước khi triển khai", [
        ("Đăng nhập, phân quyền ", "người dùng (hiện chưa có)"),
        ("Máy chủ, sao lưu, giám sát, ", "bản quyền SQL Server phù hợp"),
        ("Giấy phép dữ liệu ", "để lưu, hiển thị, phân phối"),
        ("Sự kiện doanh nghiệp, ", "API cam kết, hợp đồng nguồn"),
    ], color=DOWN, size=13.5, fill=RED_SOFT)
    d.banner(slide, "Bản hiện tại là ứng dụng chạy cục bộ: CHƯA thể triển khai thương mại", y=6.42, h=0.52, size=15)


def conclusion_slide(d: Builder):
    d.number += 1
    s = NOTES["conclusion"]
    slide = d.prs.slides.add_slide(d.prs.slide_layouts[5])
    holder = slide.shapes.title
    holder.left, holder.top, holder.width, holder.height = Inches(0.55), Inches(0.5), Inches(11.5), Inches(0.66)
    holder.text_frame.text = s["title"]
    holder.text_frame.margin_left = 0
    p = holder.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    p.runs[0].font.size, p.runs[0].font.bold, p.runs[0].font.color.rgb, p.runs[0].font.name = Pt(28), True, ACCENT, "Calibri"
    slide.shapes.add_picture(str(d.mark), Inches(12.36), Inches(0.14), height=Inches(0.72))
    for i, (head, body) in enumerate([("Thiết kế", "11 bảng nghiệp vụ đạt 3NF, khóa và ràng buộc đầy đủ"),
                                      ("Toàn vẹn", "quy tắc nằm trong SQL Server; nạp dữ liệu theo transaction"),
                                      ("Dữ liệu", f"{n(F['observations'])} quan sát giá thật, đã đối soát với nguồn"),
                                      ("Ứng dụng", "web tiếng Việt dùng trực tiếp view, hàm, thủ tục")]):
        y = 1.42 + i * 0.86
        d.rect(slide, 0.55, y, 2.2, 0.72, fill=ACCENT)
        d.text(slide, 0.55, y + 0.2, 2.2, 0.32, head, size=17, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        d.text(slide, 2.95, y + 0.2, 9.6, 0.32, body, size=17, color=INK)
    d.text(slide, 0.55, 4.95, 12.2, 0.32, "Hạn chế: chạy cục bộ, chưa có đăng nhập, chỉ dữ liệu cuối ngày, phụ thuộc API công khai.",
           size=13.5, color=MUTED)
    slide.shapes.add_picture(str(ASSETS / "ptit_band.png"), 0, Inches(5.55), width=d.prs.slide_width)
    d.text(slide, 0.7, 5.95, 7.6, 0.6, "Cảm ơn thầy và các bạn – Mời đặt câu hỏi", size=26, bold=True, color=WHITE)
    start, end = talk.timeline()[d.number - 1]
    slide.notes_slide.notes_text_frame.text = f"[{start} – {end}] {s['presenter']}\n\n{s['say']}"


def build() -> Path:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    d = Builder(prs, len(talk.SLIDES))
    d.mark = ASSETS / "ptit_mark.png"
    makers = [title_slide, problem_slide, value_slide, sqlserver_slide, operation_slide, data_slide, erd_concept_slide,
              erd_market_slide, erd_reference_slide, tables_slide, normal_forms_slide, create_slide, query_lib_slide,
              join_slide, having_slide, objects_slide, txn_slide, index_security_slide, app_overview_slide,
              app_history_slide, app_compare_slide, app_explorer_slide, app_import_slide, app_sync_slide,
              verification_slide, product_slide, conclusion_slide]
    assert [m.__name__.removesuffix("_slide") for m in makers] == [s["key"] for s in talk.SLIDES]
    for maker in makers:
        maker(d)
    prs.core_properties.title = talk.TITLE
    prs.core_properties.author = f"{talk.QUAN}, {talk.NAM}"
    out = OUT / "MarketLab_ThuyetTrinh.pptx"
    prs.save(out)
    (OUT / "deck_outline.json").write_text(json.dumps(
        [{"number": i, "key": s["key"], "title": s["title"], "presenter": s["presenter"]} for i, s in enumerate(talk.SLIDES, 1)],
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{out} · {len(prs.slides._sldIdLst)} slides · {talk.clock(talk.TOTAL)}")
    return out


if __name__ == "__main__":
    build()
