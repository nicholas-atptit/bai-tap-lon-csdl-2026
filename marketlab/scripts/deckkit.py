"""Small layout toolkit over python-pptx for the Vietnamese MarketLab deck."""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

NAVY = RGBColor(0x0F, 0x24, 0x38)
INK = RGBColor(0x14, 0x20, 0x2E)
MUTED = RGBColor(0x5D, 0x6B, 0x7C)
LINE = RGBColor(0xDD, 0xE4, 0xEC)
SOFT = RGBColor(0xF4, 0xF6, 0xF8)
ACCENT = RGBColor(0xBE, 0x1E, 0x2D)          # PTIT red
ACCENT_SOFT = RGBColor(0xFC, 0xEB, 0xEC)
BLUE = RGBColor(0x1B, 0x5F, 0xB8)            # SQL keywords and keys in diagrams
UP = RGBColor(0x0B, 0x7A, 0x53)
DOWN = RGBColor(0xC0, 0x36, 0x2C)
WARN = RGBColor(0x9A, 0x62, 0x00)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CODE_BG = RGBColor(0xF6, 0xF8, 0xFB)
CODE_INK = RGBColor(0x1F, 0x29, 0x37)

BODY = "Calibri"
MONO = "Consolas"

KW = set("""SELECT FROM WHERE JOIN INNER LEFT RIGHT FULL OUTER CROSS APPLY ON AS AND OR NOT NULL IS IN EXISTS
BETWEEN LIKE GROUP BY HAVING ORDER TOP PERCENT UNION ALL INTERSECT EXCEPT INSERT INTO VALUES UPDATE SET DELETE
CREATE TABLE VIEW PROCEDURE FUNCTION ALTER DATABASE USE GO BEGIN END IF ELSE THROW RETURN DECLARE EXEC EXECUTE
COMMIT ROLLBACK TRANSACTION TRY CATCH WITH CASE WHEN THEN OVER PARTITION ROW_NUMBER RANK LAG LEAD SUM COUNT AVG
MIN MAX CONVERT CAST COALESCE ISNULL CONSTRAINT PRIMARY KEY FOREIGN REFERENCES UNIQUE CHECK DEFAULT IDENTITY ASC
DESC DISTINCT FORCESEEK FORCESCAN NOCOUNT XACT_ABORT QUOTED_IDENTIFIER ANSI_NULLS STATISTICS XML ON OFF VARCHAR
NVARCHAR INT BIGINT DECIMAL DATE DATETIME2 BIT OUTPUT PRINT WHILE BREAK CONTINUE ROWCOUNT""".split())

TOKEN = re.compile(r"(--.*$)|(N?'(?:[^']|'')*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_@#][A-Za-z0-9_@#]*)|(\s+)|(.)")


def rgb(hexstr: str) -> RGBColor:
    return RGBColor.from_string(hexstr)


class Deck:
    def __init__(self, prs, total: int):
        self.prs, self.total = prs, total
        self.number = 0
        self.mark: Path | None = None

    # ---------------------------------------------------------------- primitives
    def text(self, slide, x, y, w, h, runs, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, spacing=1.0, after=0, margin=0.0, font=BODY):
        """runs: str, or list of paragraphs; each paragraph is str or list of (text, dict) runs."""
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(margin)
        tf.margin_top = tf.margin_bottom = Inches(0)
        paragraphs = runs if isinstance(runs, list) else [runs]
        for i, para in enumerate(paragraphs):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            p.line_spacing = spacing
            p.space_after = Pt(after)
            parts = para if isinstance(para, list) else [(para, {})]
            for value, style in parts:
                run = p.add_run()
                run.text = value
                run.font.name = style.get("font", font)
                run.font.size = Pt(style.get("size", size))
                run.font.bold = style.get("bold", bold)
                run.font.italic = style.get("italic", False)
                run.font.color.rgb = style.get("color", color)
        return box

    def rect(self, slide, x, y, w, h, fill=None, line=None, radius=0.06, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
             line_width=0.75):
        shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        if fill is None:
            shp.fill.background()
        else:
            shp.fill.solid()
            shp.fill.fore_color.rgb = fill
        if line is None:
            shp.line.fill.background()
        else:
            shp.line.color.rgb = line
            shp.line.width = Pt(line_width)
        shp.shadow.inherit = False
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            try:
                shp.adjustments[0] = radius
            except Exception:  # noqa: BLE001
                pass
        shp.text_frame.text = ""
        return shp

    def rule(self, slide, x, y, w, color=LINE, width=0.75):
        shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.012))
        shp.fill.solid()
        shp.fill.fore_color.rgb = color
        shp.line.fill.background()
        shp.shadow.inherit = False
        return shp

    # ---------------------------------------------------------------- slide frame
    def slide(self, section: str, title: str, presenter: str, subtitle: str | None = None):
        self.number += 1
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[5])          # "Title Only": titles stay real titles
        if self.mark:
            slide.shapes.add_picture(str(self.mark), Inches(12.36), Inches(0.14), height=Inches(0.72))
        holder = slide.shapes.title
        holder.left, holder.top, holder.width, holder.height = Inches(0.55), Inches(0.44), Inches(11.6), Inches(0.66)
        tf = holder.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.text = title
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        font = p.runs[0].font
        font.name, font.size, font.bold, font.color.rgb = BODY, Pt(24), True, ACCENT
        self.text(slide, 0.55, 0.18, 9.0, 0.26, section.upper(), size=10.5, bold=True, color=MUTED)
        self.rule(slide, 0.55, 1.18, 12.23)
        if subtitle:
            self.text(slide, 0.55, 1.26, 12.2, 0.32, subtitle, size=13, color=INK)
        self.text(slide, 0.55, 7.13, 8.0, 0.24, presenter, size=9.5, color=MUTED)
        box = self.rect(slide, 12.3, 7.04, 0.62, 0.34, fill=ACCENT, shape=MSO_SHAPE.RECTANGLE)
        tf = box.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = str(self.number)
        run.font.name, run.font.size, run.font.bold, run.font.color.rgb = BODY, Pt(11), True, WHITE
        return slide

    # ---------------------------------------------------------------- components
    def badge(self, slide, x, y, number, color=ACCENT, d=0.32):
        shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
        shp.fill.solid()
        shp.fill.fore_color.rgb = color
        shp.line.color.rgb = WHITE
        shp.line.width = Pt(1.5)
        shp.shadow.inherit = False
        tf = shp.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = str(number)
        run.font.size = Pt(11)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.name = BODY
        return shp

    def chip(self, slide, x, y, w, text, fill=ACCENT_SOFT, color=ACCENT, size=10.5, h=0.3):
        shp = self.rect(slide, x, y, w, h, fill=fill, radius=0.3)
        tf = shp.text_frame
        tf.margin_left = tf.margin_right = Inches(0.06)
        tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = text
        run.font.size = Pt(size)
        run.font.bold = True
        run.font.color.rgb = color
        run.font.name = BODY
        return shp

    def stat(self, slide, x, y, w, h, value, label, hint=None, color=NAVY):
        self.rect(slide, x, y, w, h, fill=WHITE, line=LINE)
        self.text(slide, x + 0.14, y + 0.1, w - 0.28, 0.26, label, size=9.5, color=MUTED)
        self.text(slide, x + 0.14, y + 0.32, w - 0.28, 0.46, value, size=22, bold=True, color=color)
        if hint:
            self.text(slide, x + 0.14, y + 0.78, w - 0.28, 0.3, hint, size=8.5, color=MUTED)

    def bullets(self, slide, x, y, w, h, items, size=13.5, color=INK, marker="•", gap=5, spacing=1.05,
                marker_color=ACCENT):
        paragraphs = []
        for item in items:
            if isinstance(item, tuple):
                lead, rest = item
                paragraphs.append([(marker + "  ", {"color": marker_color, "bold": True}),
                                   (lead, {"bold": True}), (rest, {})])
            else:
                paragraphs.append([(marker + "  ", {"color": marker_color, "bold": True}), (item, {})])
        return self.text(slide, x, y, w, h, paragraphs, size=size, color=color, spacing=spacing, after=gap)

    def picture(self, slide, path, x, y, w=None, h=None, border=True):
        path = Path(path)
        iw, ih = Image.open(path).size
        if w is not None and h is None:
            h = w * ih / iw
        elif h is not None and w is None:
            w = h * iw / ih
        pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
        if border:
            pic.line.color.rgb = LINE
            pic.line.width = Pt(0.75)
        return pic

    def code(self, slide, x, y, w, h, code: str, size=10.5, title=None, pad=0.12):
        if title:
            self.text(slide, x, y - 0.26, w, 0.24, title, size=10, bold=True, color=MUTED)
        self.rect(slide, x, y, w, h, fill=CODE_BG, line=LINE, radius=0.03)
        lines = code.replace("\t", "    ").rstrip("\n").split("\n")
        longest = max((len(line) for line in lines), default=0)
        # shrink the font when a line would not fit the box
        while size > 7.0 and longest * size * 0.0092 > w - 2 * pad - 0.05:
            size -= 0.5
        box = slide.shapes.add_textbox(Inches(x + pad), Inches(y + 0.08), Inches(w - 2 * pad), Inches(h - 0.12))
        tf = box.text_frame
        tf.word_wrap = False
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, line in enumerate(lines[: int((h - 0.16) / (size * 1.28 / 72)) + 1]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(0)
            p.line_spacing = 1.0
            for kind, token in self._tokens(line):
                run = p.add_run()
                run.text = token
                run.font.name = MONO
                run.font.size = Pt(size)
                if kind == "kw":
                    run.font.color.rgb = BLUE
                    run.font.bold = True
                elif kind == "str":
                    run.font.color.rgb = RGBColor(0xA3, 0x15, 0x15)
                elif kind == "num":
                    run.font.color.rgb = RGBColor(0x09, 0x86, 0x58)
                elif kind == "com":
                    run.font.color.rgb = RGBColor(0x6A, 0x73, 0x7D)
                    run.font.italic = True
                elif kind == "fn":
                    run.font.color.rgb = RGBColor(0x6F, 0x42, 0xC1)
                else:
                    run.font.color.rgb = CODE_INK
        return box

    @staticmethod
    def _tokens(line: str):
        for match in TOKEN.finditer(line):
            comment, string, number, ident, space, other = match.groups()
            if comment:
                yield "com", comment
            elif string:
                yield "str", string
            elif number:
                yield "num", number
            elif ident:
                if ident.upper() in KW:
                    yield "kw", ident
                elif ident.startswith("@"):
                    yield "other", ident
                else:
                    yield "id", ident
            elif space:
                yield "space", space
            else:
                yield "other", other

    def table(self, slide, x, y, w, cols, header, rows, size=10.5, header_size=None, row_h=0.32,
              header_fill=ACCENT, header_color=WHITE, zebra=True, align=None, mono=(), bold_first=False,
              col_align=None):
        n_rows = len(rows) + 1
        height = row_h * n_rows
        shape = slide.shapes.add_table(n_rows, len(cols), Inches(x), Inches(y), Inches(w), Inches(height))
        table = shape.table
        table.first_row = True
        table.horz_banding = False
        total = sum(cols)
        for i, value in enumerate(cols):
            table.columns[i].width = Inches(w * value / total)
        table.rows[0].height = Inches(row_h)
        for r in range(1, n_rows):
            table.rows[r].height = Inches(row_h)
        for r in range(n_rows):
            values = header if r == 0 else rows[r - 1]
            for c in range(len(cols)):
                cell = table.cell(r, c)
                cell.margin_left = cell.margin_right = Inches(0.07)
                cell.margin_top = cell.margin_bottom = Inches(0.02)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                if r == 0:
                    cell.fill.fore_color.rgb = header_fill
                else:
                    cell.fill.fore_color.rgb = WHITE if (not zebra or r % 2 == 1) else SOFT
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                p.space_after = Pt(0)
                p.line_spacing = 0.95
                if col_align:
                    p.alignment = col_align[c]
                elif align:
                    p.alignment = align[c]
                else:
                    p.alignment = PP_ALIGN.LEFT
                run = p.add_run()
                run.text = str(values[c])
                run.font.name = MONO if (c in mono and r > 0) else BODY
                run.font.size = Pt(header_size or size if r == 0 else size)
                run.font.bold = r == 0 or (bold_first and c == 0)
                run.font.color.rgb = header_color if r == 0 else INK
        return table

    def callout(self, slide, x, y, w, h, number, title, body, color=ACCENT, size=11):
        self.rect(slide, x, y, w, h, fill=WHITE, line=LINE)
        self.badge(slide, x + 0.12, y + 0.12, number, color=color, d=0.28)
        self.text(slide, x + 0.5, y + 0.09, w - 0.6, 0.28, title, size=size + 0.5, bold=True, color=NAVY)
        self.text(slide, x + 0.14, y + 0.4, w - 0.28, h - 0.44, body, size=size - 0.5, color=INK, spacing=1.0)
