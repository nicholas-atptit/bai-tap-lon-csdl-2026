"""Small layout helpers over python-docx for the report and the printed script."""
from __future__ import annotations

import re

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

NAVY = RGBColor(0x10, 0x24, 0x3A)
BODY_FONT, CODE_FONT = "Times New Roman", "Consolas"
PAGE_W, PAGE_H = Cm(21), Cm(29.7)
MARGINS = dict(top=Cm(2.3), bottom=Cm(2.1), left=Cm(2.7), right=Cm(2.0))


def _el(tag: str, **attrs):
    element = OxmlElement(tag)
    for key, value in attrs.items():
        element.set(qn(f"w:{key}"), str(value))
    return element


def shade(cell_or_paragraph_props, fill: str) -> None:
    cell_or_paragraph_props.append(_el("w:shd", val="clear", color="auto", fill=fill))


def field(paragraph, instruction: str, placeholder: str = "") -> None:
    def char(kind):
        run = paragraph.add_run()
        run._r.append(_el("w:fldChar", fldCharType=kind))
    char("begin")
    text = OxmlElement("w:instrText")
    text.set(qn("xml:space"), "preserve")
    text.text = f" {instruction} "
    paragraph.add_run()._r.append(text)
    char("separate")
    paragraph.add_run(placeholder)
    char("end")


class Doc:
    def __init__(self, size: int = 13):
        self.doc = Document()
        self.chapter, self.figures, self.tables = 0, 0, 0
        self.landscape = False
        section = self.doc.sections[0]
        section.page_width, section.page_height = PAGE_W, PAGE_H
        for key, value in MARGINS.items():
            setattr(section, f"{key}_margin", value)
        styles = self.doc.styles
        self._style(styles["Normal"], size=size, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=6, spacing=1.25)
        self._style(styles["Heading 1"], size=16, bold=True, color=NAVY, after=12, before=0, align=WD_ALIGN_PARAGRAPH.CENTER)
        self._style(styles["Heading 2"], size=14, bold=True, color=NAVY, after=6, before=12, align=WD_ALIGN_PARAGRAPH.LEFT)
        self._style(styles["Heading 3"], size=13, bold=True, italic=True, color=NAVY, after=4, before=8, align=WD_ALIGN_PARAGRAPH.LEFT)
        for name in ("List Bullet", "List Number"):
            self._style(styles[name], size=size, after=3, spacing=1.2)
        for name, align in (("Hinh", WD_ALIGN_PARAGRAPH.CENTER), ("Bang", WD_ALIGN_PARAGRAPH.LEFT)):
            style = styles.add_style(name, 1)
            style.base_style = styles["Normal"]
            self._style(style, size=11, italic=True, after=8 if name == "Hinh" else 3, align=align)
        styles["Bang"].paragraph_format.keep_with_next = True
        code = styles.add_style("Code", 1)
        self._style(code, size=8.5, font=CODE_FONT, after=0, spacing=1.0, align=WD_ALIGN_PARAGRAPH.LEFT)
        for name in ("toc 1", "toc 2", "toc 3", "table of figures"):
            try:
                style = styles[name]
            except KeyError:
                style = styles.add_style(name, 1)
            self._style(style, size=12, bold=name == "toc 1", after=2, spacing=1.1, align=WD_ALIGN_PARAGRAPH.LEFT)
            style.paragraph_format.tab_stops.add_tab_stop(Cm(16.2), alignment=2, leader=1)

    def _style(self, style, size=None, bold=None, italic=None, color=None, after=None, before=None, spacing=None,
               align=None, font: str = BODY_FONT):
        style.font.name = font
        rpr = style.element.get_or_add_rPr()
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            rpr.insert(0, fonts)
        for attribute in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn(f"w:{attribute}"), font)
        for theme in ("asciiTheme", "hAnsiTheme", "cstheme", "eastAsiaTheme"):
            fonts.attrib.pop(qn(f"w:{theme}"), None)
        if size:
            style.font.size = Pt(size)
        if bold is not None:
            style.font.bold = bold
        if italic is not None:
            style.font.italic = italic
        if color is not None:
            style.font.color.rgb = color
        fmt = style.paragraph_format
        if after is not None:
            fmt.space_after = Pt(after)
        if before is not None:
            fmt.space_before = Pt(before)
        if spacing:
            fmt.line_spacing = spacing
        if align is not None:
            fmt.alignment = align

    # ------------------------------------------------------------ text
    def rich(self, paragraph, text: str):
        """**bold** and `code` inside a sentence."""
        for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
            if part.startswith("**"):
                paragraph.add_run(part[2:-2]).bold = True
            elif part.startswith("`"):
                run = paragraph.add_run(part[1:-1])
                run.font.name, run.font.size = CODE_FONT, Pt(10.5)
            elif part:
                paragraph.add_run(part)
        return paragraph

    def p(self, text: str, align=None, indent: bool = True, keep: bool = False):
        paragraph = self.rich(self.doc.add_paragraph(), text)
        if indent:
            paragraph.paragraph_format.first_line_indent = Cm(0.75)
        if align is not None:
            paragraph.alignment = align
        if keep:
            paragraph.paragraph_format.keep_with_next = True
        return paragraph

    def center(self, text: str, size: float = 13, bold: bool = False, after: float = 6, before: float = 0):
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after, paragraph.paragraph_format.space_before = Pt(after), Pt(before)
        run = paragraph.add_run(text)
        run.font.size, run.bold = Pt(size), bold
        return paragraph

    def bullets(self, items: list[str], style: str = "List Bullet"):
        number = self._new_number() if style == "List Number" else None
        for item in items:
            paragraph = self.rich(self.doc.add_paragraph(style=style), item)
            if number:
                properties = paragraph._p.get_or_add_pPr().get_or_add_numPr()
                properties.get_or_add_ilvl().val = 0
                properties.get_or_add_numId().val = number

    def _new_number(self) -> int:
        numbering = self.doc.part.numbering_part.element
        base = numbering.num_having_numId(self.doc.styles["List Number"].element.pPr.numPr.numId.val)
        number = numbering.add_num(base.abstractNumId.val)
        number.add_lvlOverride(ilvl=0).add_startOverride(1)
        return number.numId

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def h1(self, text: str, numbered: bool = True):
        if numbered:
            self.chapter += 1
            self.figures = self.tables = 0
            text = f"CHƯƠNG {self.chapter}: {text.upper()}"
        heading = self.doc.add_heading(text, 1)
        heading.paragraph_format.page_break_before = True
        return heading

    def front_title(self, text: str, break_before: bool = True):
        """A centred front-matter title that does not appear in the table of contents."""
        paragraph = self.center(text, 16, True, 12)
        paragraph.paragraph_format.page_break_before = break_before

    def h2(self, text: str):
        return self.doc.add_heading(text, 2)

    def h3(self, text: str):
        return self.doc.add_heading(text, 3)

    def code(self, text: str, size: float = 8.5):
        lines = text.replace("\t", "    ").strip("\n").split("\n")
        for i, line in enumerate(lines):
            paragraph = self.doc.add_paragraph(style="Code")
            paragraph.add_run(line or " ").font.size = Pt(size)
            fmt = paragraph.paragraph_format
            fmt.left_indent = fmt.right_indent = Cm(0.15)
            fmt.space_before = Pt(5 if i == 0 else 0)
            fmt.space_after = Pt(8 if i == len(lines) - 1 else 0)
            fmt.keep_with_next = i < len(lines) - 1 and len(lines) <= 30
            shade(paragraph._p.get_or_add_pPr(), "F3F5F8")

    # ------------------------------------------------------------ tables and figures
    def table(self, header: list[str], rows: list[list], widths: list[float], caption: str | None = None,
              size: float = 10.5, mono: tuple = ()):
        if caption:
            self.tables += 1
            self.doc.add_paragraph(f"Bảng {self.chapter}.{self.tables}. {caption}", style="Bang")
        table = self.doc.add_table(rows=1, cols=len(header))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for i, row in enumerate([header, *rows]):
            cells = table.rows[0].cells if i == 0 else table.add_row().cells
            for j, value in enumerate(row):
                cell = cells[j]
                cell.width = Cm(widths[j])
                paragraph = cell.paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.05
                paragraph.paragraph_format.keep_with_next = i == 0 or (bool(caption) and len(rows) <= 14 and i < len(rows))
                run = paragraph.add_run("" if value is None else str(value))
                run.font.size = Pt(size)
                if j in mono and i:
                    run.font.name, run.font.size = CODE_FONT, Pt(size - 1.5)
                if i == 0:
                    run.bold = True
                    shade(cell._tc.get_or_add_tcPr(), "DCE6F5")
            properties = table.rows[i]._tr.get_or_add_trPr()
            properties.append(_el("w:cantSplit"))
            if i == 0:
                properties.append(_el("w:tblHeader"))
        grid = table._tbl.tblGrid.findall(qn("w:gridCol"))
        for column, width in zip(grid, widths):
            column.set(qn("w:w"), str(int(width * 567)))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(0)
        return table

    def figure(self, path, caption: str, width: float = 16.0, height: float | None = None):
        self.figures += 1
        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.line_spacing = 1.0
        kwargs = {"height": Cm(height)} if height else {"width": Cm(width)}
        paragraph.add_run().add_picture(str(path), **kwargs)
        self.doc.add_paragraph(f"Hình {self.chapter}.{self.figures}. {caption}", style="Hinh")

    # ------------------------------------------------------------ sections
    def section(self, landscape: bool):
        # a table that fills its page would push the spacer paragraph and the section break onto a blank page
        body = self.doc.element.body
        last = body[-2]
        if last.tag == qn("w:p") and body[-3].tag == qn("w:tbl") and not last.findall(qn("w:r")):
            body.remove(last)
        section = self.doc.add_section()
        mark = self.doc.paragraphs[-1]
        mark.paragraph_format.space_after = mark.paragraph_format.space_before = Pt(0)
        mark.paragraph_format.line_spacing = Pt(1)
        section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = (PAGE_H, PAGE_W) if landscape else (PAGE_W, PAGE_H)
        for key, value in MARGINS.items():
            setattr(section, f"{key}_margin", Cm(1.3) if landscape else value)
        borders = section._sectPr.find(qn("w:pgBorders"))
        if borders is not None:
            section._sectPr.remove(borders)
        self.landscape = landscape
        section.different_first_page_header_footer = False
        return section

    def footer_page_numbers(self):
        section = self.doc.sections[0]
        section.different_first_page_header_footer = True
        paragraph = section.footer.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        field(paragraph, "PAGE", "1")

    def cover_border(self):
        borders = _el("w:pgBorders", offsetFrom="page", display="firstPage")
        for side in ("top", "left", "bottom", "right"):
            borders.append(_el(f"w:{side}", val="thinThickSmallGap", sz=24, space=24, color="10243A"))
        sect = self.doc.sections[0]._sectPr
        margins = sect.find(qn("w:pgMar"))
        margins.addnext(borders)

    def save(self, path):
        self.doc.save(str(path))
