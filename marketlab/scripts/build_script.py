"""Builds the timed 15-minute speaking script and the optional live demo guide from the same source as the slides.

Run from marketlab/backend:  uv run --with python-docx --with pillow python ../scripts/build_script.py
"""
from __future__ import annotations

from docx.shared import Pt

import build_handover as handover
import content_vi as talk
from docxkit import Doc, field

OUT = handover.ROOT / "deliverables" / "presentation"


def footer(d: Doc, text: str) -> None:
    paragraph = d.doc.sections[0].footer.paragraphs[0]
    paragraph.alignment = 2
    paragraph.add_run(f"{text} · trang ").font.size = Pt(9)
    field(paragraph, "PAGE", "1")


def script() -> None:
    d = Doc(size=12)
    d.center("KỊCH BẢN THUYẾT TRÌNH 15 PHÚT", 18, True, 4)
    d.center(f"MarketLab · {talk.TITLE}", 12, False, 10)
    share = {who: sum(s["seconds"] for s in talk.SLIDES if s["presenter"] == who) for who in (talk.QUAN, talk.NAM)}
    d.p(f"**{len(talk.SLIDES)} slide, {talk.clock(talk.TOTAL)}**, còn dư {talk.clock(15 * 60 - talk.TOTAL)} trước mốc 15 phút. "
        + "; ".join(f"{who}: {talk.clock(seconds)} ({seconds * 100 // talk.TOTAL}%)" for who, seconds in share.items())
        + ". Lời nói cũng nằm trong ghi chú của từng slide.", indent=False)
    handover_at = next(n for n, s in enumerate(talk.SLIDES, 1) if s["presenter"] == talk.NAM)
    d.table(["Mốc kiểm tra", "Phải đang ở"], [
        ["3:20", "bắt đầu slide 7 (mô hình khái niệm)"], ["6:05", "slide 13 (thư viện truy vấn)"],
        [talk.timeline()[handover_at - 1][0], f"slide {handover_at}: Quân chuyển cho Nam"], ["12:30", "slide 25 (kiểm thử)"],
    ], [3.0, 13.0], size=11)
    d.p("**Nếu chậm:** rút ngắn slide 9, 10 và 13 (chỉ nói câu đầu). Không bỏ slide 17 (giao dịch) và 23 (nhập tệp).", indent=False)
    for number, (s, (start, end)) in enumerate(zip(talk.SLIDES, talk.timeline()), 1):
        d.h2(f"Slide {number} · {start}–{end} · {s['presenter']}")
        d.p(f"**{s['title']}**", indent=False, keep=True)
        d.p(s["say"], indent=False, keep=True)
        d.p(f"**Chỉ vào:** {s['point']}  **Chuyển tiếp:** {s['next']}", indent=False)
    footer(d, "MarketLab · Kịch bản thuyết trình")
    d.doc.core_properties.title = "MarketLab – Kịch bản thuyết trình"
    d.doc.save(OUT / "KichBan_ThuyetTrinh.docx")


def demo() -> None:
    d = Doc(size=12)
    d.center("HƯỚNG DẪN DEMO TRỰC TIẾP (TÙY CHỌN)", 18, True, 4)
    d.center("Đường chính 3 phút, đường mở rộng và phương án dự phòng", 12, False, 10)
    d.h1 = lambda text, numbered=True: d.h2(text)          # a guide, not a numbered chapter
    handover.chapter_demo(d)
    handover.chapter_emergency(d)
    footer(d, "MarketLab · Hướng dẫn demo")
    d.doc.core_properties.title = "MarketLab – Hướng dẫn demo"
    d.doc.save(OUT / "HuongDan_Demo.docx")


if __name__ == "__main__":
    script()
    demo()
    print("script and demo guide written")
