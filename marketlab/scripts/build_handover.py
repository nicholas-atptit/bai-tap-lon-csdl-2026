"""Builds the two beginner handover documents (DOCX; PDF via export_pdf.ps1).

Every SSMS command printed in chapter 5 is executed against the operational database while the document is built;
commands that write are wrapped in a transaction that is rolled back. Run from marketlab/backend:
  uv run --with python-docx --with pillow python ../scripts/build_handover.py <folder with rendered slide PNGs>
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import shutil
import sys
from pathlib import Path

import pyodbc
from docx.shared import Cm, Pt
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
from marketlab.config import Settings  # noqa: E402

import content_vi as talk  # noqa: E402
from docxkit import Doc  # noqa: E402
from handover_text import CONCEPTS, EMERGENCY, LECTURER_QA, OVERVIEW, PRODUCT_QA  # noqa: E402

OUT = ROOT / "deliverables" / "handover"
IMAGES = OUT / "images"
SHOTS = ROOT / "deliverables" / "screenshots"
MARKS = json.loads((SHOTS / "marks.json").read_text(encoding="utf-8"))
DATA = json.loads((ROOT / "deliverables" / "presentation" / "deck_data.json").read_text(encoding="utf-8"))
DEMO_CSV = r"marketlab\deliverables\demo\import_demo.csv"   # displayed to the reader, never an absolute path

FACTS = [("Mã cổ phiếu", "63"), ("Quan sát giá theo ngày", "60.583"), ("Giá trị chỉ số", "3.937"),
         ("Phiên giao dịch", "986 (03/01/2023 – 18/12/2026)"), ("Độ phủ lịch", "99,70% (183 phiên thiếu)"),
         ("Bảng", "22, trong đó 11 bảng nghiệp vụ"), ("Khóa ngoại / CHECK / DEFAULT", "24 / 35 / 30"),
         ("View / thủ tục / hàm / trigger", "9 / 11 / 5 / 1"), ("Truy vấn nghiệp vụ", "16 (W01–W16)"),
         ("Kiểm thử tự động", "157/157; 24/24 kiểm tra trên dữ liệu thật"), ("Chỉ mục", "631 → 2 và 631 → 9 trang đọc"),
         ("Địa chỉ web", "http://127.0.0.1:8010"), ("Phiên bản", "SQL Server 2025 Developer (17.0)")]

# title, kind, course requirement, tables, explanation, SQL
SSMS = [
    ("Cấu trúc bảng giá", "Chỉ đọc", "Tạo bảng, kiểu dữ liệu, NOT NULL", "dbo.DailyPrice",
     "Đọc danh mục hệ thống để thấy từng cột, kiểu và có cho phép rỗng không.",
     """SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'DailyPrice'
ORDER BY ORDINAL_POSITION;"""),
    ("Bản ghi thật", "Chỉ đọc", "Dữ liệu trong bảng", "dbo.DailyPrice, dbo.Instrument",
     "Năm phiên gần nhất của FPT. Giá tính bằng nghìn đồng mỗi cổ phiếu.",
     """SELECT TOP (5) i.Ticker, p.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume
FROM dbo.DailyPrice AS p
JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE i.Ticker = 'FPT' AND p.DatasetId = 1
ORDER BY p.TradeDate DESC;"""),
    ("INNER JOIN và LEFT JOIN", "Chỉ đọc", "Phép nối", "dbo.Instrument, dbo.Exchange, dbo.Industry",
     "INNER JOIN vì mã nào cũng có sàn; LEFT JOIN vì ngành có thể chưa biết, mã đó vẫn phải hiện.",
     """SELECT TOP (5) i.Ticker, e.ExchangeCode, n.NameVi AS Nganh
FROM dbo.Instrument AS i
INNER JOIN dbo.Exchange AS e ON e.ExchangeId = i.ExchangeId
LEFT JOIN dbo.Industry AS n ON n.IndustryId = i.IndustryId
ORDER BY i.Ticker;"""),
    ("FULL OUTER JOIN: thay đổi rổ VN30", "Chỉ đọc", "Truy vấn nâng cao", "hàm dbo.fn_IndexMembers",
     "So hai đợt công bố. Dòng chỉ có ở một phía là mã mới vào hoặc bị loại.",
     """SELECT COALESCE(l.Ticker, e.Ticker) AS Ticker,
       CASE WHEN e.InstrumentId IS NULL THEN N'Mới vào'
            WHEN l.InstrumentId IS NULL THEN N'Bị loại' ELSE N'Giữ nguyên' END AS ThayDoi
FROM dbo.fn_IndexMembers('VN30', '2026-01-31') AS e
FULL OUTER JOIN dbo.fn_IndexMembers('VN30', '2026-12-31') AS l ON l.InstrumentId = e.InstrumentId
WHERE e.InstrumentId IS NULL OR l.InstrumentId IS NULL
ORDER BY ThayDoi, Ticker;"""),
    ("GROUP BY và HAVING", "Chỉ đọc", "Gom nhóm và lọc nhóm", "dbo.DailyPrice, dbo.Instrument",
     "Mỗi mã một nhóm; chỉ giữ nhóm đủ 500 phiên và khối lượng trung bình từ 5 triệu.",
     """SELECT TOP (5) i.Ticker, COUNT(*) AS SoPhien, AVG(p.Volume) AS KhoiLuongTB
FROM dbo.DailyPrice AS p
JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = 1
GROUP BY i.Ticker
HAVING COUNT(*) >= 500 AND AVG(p.Volume) >= 5000000
ORDER BY KhoiLuongTB DESC;"""),
    ("Truy vấn lồng", "Chỉ đọc", "Subquery", "dbo.DailyPrice, dbo.Instrument",
     "Các mã có khối lượng phiên 18/12/2026 cao hơn trung bình toàn thị trường cùng phiên.",
     """SELECT TOP (5) i.Ticker, p.Volume
FROM dbo.DailyPrice AS p
JOIN dbo.Instrument AS i ON i.InstrumentId = p.InstrumentId
WHERE p.DatasetId = 1 AND p.TradeDate = '2026-12-18'
  AND p.Volume > (SELECT AVG(Volume) FROM dbo.DailyPrice WHERE DatasetId = 1 AND TradeDate = '2026-12-18')
ORDER BY p.Volume DESC;"""),
    ("View giá mới nhất", "Chỉ đọc", "View", "dbo.vw_LatestPrice",
     "View ẩn việc tìm phiên mới nhất và tính tỷ suất; dùng như một bảng.",
     """SELECT TOP (5) Ticker, TradeDate, ClosePrice, ReturnPct, Volume
FROM dbo.vw_LatestPrice
WHERE DatasetId = 1
ORDER BY ReturnPct DESC;"""),
    ("Thủ tục hồ sơ mã", "Chỉ đọc", "Stored procedure", "dbo.usp_GetInstrumentSummary",
     "Một lần gọi trả ba tập kết quả: hồ sơ, thống kê theo kỳ, chỉ số mà mã thuộc về.",
     """EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'FPT';"""),
    ("Thủ tục so sánh", "Chỉ đọc", "Stored procedure có tham số", "dbo.usp_CompareInstruments",
     "Danh sách mã truyền bằng chuỗi phân tách dấu phẩy, thủ tục tự tách bằng STRING_SPLIT.",
     """EXEC dbo.usp_CompareInstruments @DatasetId = 1, @Tickers = 'FPT,VCB,HPG',
     @FromDate = '2025-12-18', @ToDate = NULL;"""),
    ("Hàm người dùng", "Chỉ đọc", "User-defined function", "dbo.fn_ReturnPct, dbo.fn_PriceHistory",
     "Hàm vô hướng tính tỷ suất; hàm bảng trả lịch sử giá kèm thay đổi và trung bình 20 phiên.",
     """SELECT dbo.fn_ReturnPct(100, 112.5) AS TySuat;
DECLARE @id int = (SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT');
SELECT TOP (3) TradeDate, ClosePrice, ReturnPct
FROM dbo.fn_PriceHistory(1, @id, '2026-12-01', NULL)
ORDER BY TradeDate DESC;"""),
    ("CHECK từ chối giá sai", "Thử an toàn: thủ tục luôn ROLLBACK", "Ràng buộc CHECK", "dbo.DailyPrice",
     "Thử đặt giá cao nhất thấp hơn giá thấp nhất. SQL Server báo lỗi 547 và dữ liệu không đổi.",
     """EXEC app.usp_IntegrityDemo @Case = 'CHECK';"""),
    ("Khóa chính từ chối dòng trùng", "Thử an toàn: thủ tục luôn ROLLBACK", "Ràng buộc PRIMARY KEY", "dbo.DailyPrice",
     "Thử chèn lại một quan sát đã có. Khóa chính chặn.",
     """EXEC app.usp_IntegrityDemo @Case = 'PK';"""),
    ("ROLLBACK", "Thử an toàn: chỉ dùng bảng minh họa", "Transaction, ROLLBACK", "app.TransactionDemo",
     "Số dòng tăng bên trong transaction rồi trở lại như cũ sau ROLLBACK.",
     """BEGIN TRANSACTION;
INSERT app.TransactionDemo(Note) VALUES (N'dòng thử');
SELECT COUNT(*) AS TrongGiaoDich FROM app.TransactionDemo;
ROLLBACK TRANSACTION;
SELECT COUNT(*) AS SauRollback FROM app.TransactionDemo;"""),
    ("COMMIT", "Ghi thật 2 dòng vào bảng minh họa (không đụng dữ liệu thị trường)", "Transaction, COMMIT", "app.TransactionDemo",
     "Sau COMMIT hai dòng được giữ lại: RowsAfter = RowsBefore + 2.",
     """EXEC app.usp_RunTransactionDemo @Scenario = 'COMMIT';"""),
    ("Lỗi giữa giao dịch", "Thử an toàn: tự ROLLBACK", "TRY…CATCH", "app.TransactionDemo",
     "Dòng thứ hai vi phạm NOT NULL; khối CATCH hoàn tác cả dòng thứ nhất.",
     """EXEC app.usp_RunTransactionDemo @Scenario = 'ERROR';"""),
]


# ---------------------------------------------------------------- helpers
def show(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, decimal.Decimal):
        text = f"{value:f}"
        return text.rstrip("0").rstrip(".") if "." in text else text
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()[:10]
    return str(value)


def run_sql(conn, sql: str) -> list[tuple[list[str], list[list[str]]]]:
    """Runs one demo batch on an autocommit connection. Every writing demo rolls itself back, except the COMMIT
    demonstration, which is wrapped in an outer transaction here so that building the document changes nothing."""
    cursor = conn.cursor()
    wrap = "@Scenario = 'COMMIT'" in sql
    results = []
    if wrap:
        cursor.execute("BEGIN TRANSACTION;")
    try:
        cursor.execute("SET NOCOUNT ON;\n" + sql)
        while True:
            if cursor.description:
                results.append(([c[0] for c in cursor.description], [[show(v) for v in row] for row in cursor.fetchall()]))
            if not cursor.nextset():
                break
    finally:
        if wrap:
            cursor.execute("IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;")
    if not results:
        raise SystemExit(f"demo statement returned nothing:\n{sql}")
    return results


def annotate(name: str, elements: list[str], crop=(0.155, 0.0, 1.0, 1.0)) -> Path:
    IMAGES.mkdir(parents=True, exist_ok=True)
    image = Image.open(SHOTS / f"{name}.png").convert("RGB")
    W, H = image.size
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", round(H * 0.026))
    for i, element in enumerate(elements, 1):
        x, y, w, h = MARKS[name][element]
        box = [x * W - 4, y * H - 4, (x + w) * W + 4, (y + h) * H + 4]
        draw.rectangle(box, outline=(190, 30, 45), width=5)
        r = H * 0.022
        cx = box[2] - r if (w * W) < W * 0.3 else max(box[0], crop[0] * W + r)
        cy = max(box[1], r)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(190, 30, 45))
        draw.text((cx, cy), str(i), fill="white", font=font, anchor="mm")
    left, top, right, bottom = crop
    out = IMAGES / f"{name}.png"
    image.crop((round(left * W), round(top * H), round(right * W), round(bottom * H))).resize(
        (1400, round(1400 * (bottom - top) * H / ((right - left) * W))), Image.LANCZOS).save(out, optimize=True)
    return out


def labelled(d: Doc, pairs: list[tuple[str, str]], widths=(3.4, 12.6), size: float = 11):
    table = d.table([pairs[0][0], pairs[0][1]], [list(p) for p in pairs[1:]], list(widths), size=size)
    header = table.rows[0]
    for cell in header.cells:
        for run in cell.paragraphs[0].runs:
            run.bold = run.text == pairs[0][0]
    return table


def image_block(d: Doc, path: Path, caption: str, width: float = 15.5):
    paragraph = d.doc.add_paragraph()
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.line_spacing = 1.0
    paragraph.add_run().add_picture(str(path), width=Cm(width))
    note = d.doc.add_paragraph(caption, style="Hinh")
    note.paragraph_format.space_after = Pt(8)


# ---------------------------------------------------------------- chapters
def cover(d: Doc, who: str, mine: list[tuple[int, dict]]):
    d.center("HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG", 14, True, 4)
    d.center("Hệ quản trị cơ sở dữ liệu (INT14167) · Giảng viên: Vũ Tiến Tài", 12, False, 70)
    d.center("TÀI LIỆU BÀN GIAO VÀ ÔN TẬP", 22, True, 10)
    d.center("MarketLab", 30, True, 6)
    d.center(talk.TITLE, 13, False, 40)
    d.center(f"Dành cho: {who}", 18, True, 8)
    seconds = sum(s["seconds"] for _, s in mine)
    role = "Trình bày chính phần kỹ thuật" if who == talk.QUAN else "Trình bày sản phẩm, demo và kiểm chứng"
    d.center(f"{role} · slide {mine[0][0]}–{mine[-1][0]} · {talk.clock(seconds)} phút", 13, False, 60)
    d.p("**Cách đọc:** đọc trang tổng quan một trang trước; sau đó Chương 2 (khái niệm), Chương 3 (phần nói của bạn); "
           "tập demo theo Chương 4; học Chương 6; in riêng trang cuối (Chương 8) mang theo.", indent=False)
    d.p("**Hai việc cần xác nhận trước buổi bảo vệ:** (1) tên đề tài đăng ký ban đầu có phần dự báo, hệ thống hiện không dự báo — "
           "cần giảng viên đồng ý đổi tên; (2) mã sinh viên của Lương Minh Quân: tài liệu này ghi D24DCKD070, một số tài liệu cũ ghi B24DCKD070.",
           indent=False)


def chapter_project(d: Doc):
    d.h1("Hiểu dự án")
    d.h2("Tổng quan một trang")
    d.table(["Câu hỏi", "Trả lời ngắn"], [list(row) for row in OVERVIEW], [3.6, 12.4], size=10.5)
    d.h2("Vận hành từ đầu đến cuối")
    d.bullets(["**Lấy dữ liệu:** đồng bộ từ DNSE/VNDIRECT, hoặc người dùng tải tệp CSV/XLSX.",
               "**Kiểm tra:** dòng dữ liệu vào bảng tạm `stg.PriceImport`; hàm `dbo.fn_ClassifyImport` gắn nhãn thêm mới, trùng, hay từ chối.",
               "**Ghi:** thủ tục `dbo.usp_ImportDailyPrices` ghi sổ lô và dòng giá trong một transaction.",
               "**Khai thác:** view, hàm, thủ tục → API FastAPI → giao diện React gồm năm phân hệ.",
               "**Bảo vệ:** mỗi yêu cầu chạy dưới người dùng quyền tối thiểu `ml_reader` hoặc `ml_operator`."], "List Number")
    d.h2("Giá trị sản phẩm và các câu hỏi thực tế")
    d.p("Thầy có thể hỏi về ứng dụng thực tế, không chỉ về SQL. Học thuộc câu trả lời ngắn; chỉ nói phần chi tiết khi được hỏi thêm.", indent=False)
    for question, short, detail in PRODUCT_QA:
        d.h3(question)
        d.p(f"**Trả lời ngắn:** {short}", indent=False, keep=True)
        d.p(f"**Nếu hỏi thêm:** {detail}", indent=False)
    d.h2("Đã có thật và mới chỉ là tiềm năng")
    d.table(["Đã kiểm chứng hôm nay", "Tiềm năng, chưa làm", "Bắt buộc trước khi triển khai"], [
        ["Lưu và đối soát dữ liệu thật", "Công cụ quản trị dữ liệu nội bộ cho nhóm phân tích", "Đăng nhập, phân quyền người dùng"],
        ["Kiểm tra và từ chối dữ liệu sai", "Bộ thực hành CSDL cho đào tạo", "Máy chủ, sao lưu, giám sát, bản quyền SQL Server"],
        ["Truy vấn, so sánh, xuất dữ liệu", "Lớp kiểm tra dữ liệu trước hệ thống khác", "Giấy phép lưu và phân phối dữ liệu"],
    ], [5.2, 5.4, 5.4], size=10.5)


def chapter_concepts(d: Doc):
    d.h1("Kiến thức cơ sở dữ liệu cần nắm")
    d.p("Mỗi khái niệm có bốn dòng: hiểu đơn giản, ví dụ thật trong MarketLab, vì sao quan trọng, câu trả lời ngắn cho thầy.", indent=False)
    for name, simple, example, why, answer in CONCEPTS:
        d.h3(name)
        for i, (label, text) in enumerate([("Hiểu đơn giản", simple), ("Trong MarketLab", example),
                                           ("Vì sao quan trọng", why), ("Trả lời thầy", f"“{answer}”")]):
            paragraph = d.p(f"**{label}:** {text}", indent=False, keep=i < 3)
            paragraph.paragraph_format.space_after = Pt(1 if i < 3 else 6)


def chapter_talk(d: Doc, who: str, mine, slides: Path):
    d.h1("Phần trình bày của bạn")
    seconds = sum(s["seconds"] for _, s in mine)
    d.p(f"Bạn nói {len(mine)} slide, tổng {talk.clock(seconds)} phút (cả bài {talk.clock(talk.TOTAL)}). "
           "Không đọc lại chữ trên slide: nói theo lời gợi ý, vừa nói vừa chỉ vào chỗ được ghi. Lời nói cũng nằm trong phần ghi chú của từng slide.", indent=False)
    times = talk.timeline()
    IMAGES.mkdir(parents=True, exist_ok=True)
    for number, s in mine:
        start, end = times[number - 1]
        d.h2(f"Slide {number}. {s['title']}  ({start}–{end}, {s['seconds']} giây)")
        picture = IMAGES / f"slide-{number:02d}.png"
        shutil.copyfile(slides / f"slide-{number:02d}.png", picture)
        image_block(d, picture, f"Slide {number}", width=13.5)
        d.p(f"**Trên slide có:** {s['see']}", indent=False)
        d.p(f"**Cần hiểu:** {s['know']}", indent=False)
        d.p("**Lời nói:**", indent=False, keep=True)
        speech = d.p(f"“{s['say']}”", indent=False)
        speech.paragraph_format.left_indent = Cm(0.6)
        d.p(f"**Chỉ vào:** {s['point']}", indent=False)
        if s["terms"]:
            d.p("**Thuật ngữ:** " + " ".join(f"**{term}** – {meaning}" for term, meaning in s["terms"]), indent=False)
        if s["qa"]:
            d.p("**Thầy có thể hỏi:**", indent=False, keep=True)
            d.bullets([f"**{question}** {answer}" for question, answer in s["qa"]])
        d.p(f"**Chuyển tiếp:** “{s['next']}”", indent=False)
    other = talk.NAM if who == talk.QUAN else talk.QUAN
    d.h2(f"Phần của {other}: bạn cũng cần nắm ý chính")
    d.p("Cả hai phải hiểu toàn bộ hệ thống; việc chia slide không có nghĩa là ai làm phần nào.", indent=False)
    d.table(["Slide", "Tiêu đề", "Ý chính"], [[str(n), s["title"], s["know"]] for n, s in enumerate(talk.SLIDES, 1) if s["presenter"] == other],
            [1.3, 4.6, 10.1], size=10)
    handover = next(n for n, s in enumerate(talk.SLIDES, 1) if s["presenter"] == talk.NAM)
    d.p(f"**Điểm chuyển người:** cuối slide {handover - 1}, Quân nói “Sau đây bạn Nam trình bày sản phẩm”; Nam bắt đầu slide {handover} bằng “Cảm ơn Quân”.", indent=False)


def demo_step(d: Doc, number: int, title: str, action: str, expected: str, explain: str, recover: str, picture=None, caption=""):
    d.h3(f"Bước {number}. {title}")
    table = d.table(["Thao tác", action], [["Kết quả mong đợi", expected], ["Nói với thầy", explain], ["Nếu lỗi", recover]], [3.4, 12.6], size=10.5)
    for row in table.rows[:-1]:                              # keep one step's rows on the same page
        for cell in row.cells:
            cell.paragraphs[0].paragraph_format.keep_with_next = True
    if picture:
        image_block(d, picture, caption, width=14.5)


def chapter_demo(d: Doc):
    d.h1("Demo trực tiếp từng bước")
    d.h2("Kế hoạch thời gian")
    d.p(f"Bài thuyết trình dài {talk.clock(talk.TOTAL)} và **tự đủ để trình bày sản phẩm** mà không cần mở web. Demo trực tiếp là tùy chọn:", indent=False)
    d.table(["Tình huống", "Cách làm"], [
        ["Thầy cho thêm giờ sau 15 phút", "Demo đường chính (3 phút) sau slide 27. Nam thao tác, Quân trả lời câu hỏi SQL."],
        ["Thầy muốn thấy demo trong 15 phút", "Thay slide 19–24 (3 phút 30) bằng đường chính; giữ slide 25–27."],
        ["Thầy hỏi sâu khi vấn đáp", "Dùng đường mở rộng, chỉ mở đúng phần được hỏi."],
    ], [5.2, 10.8], size=10.5)
    d.table(["Thời gian", "Bước (đường chính 3 phút)", "Người"], [
        ["0:00–0:20", "Tổng quan (bước 2)", "Nam"], ["0:20–0:50", "Bảng DailyPrice: cột, khóa, bản ghi (bước 5)", "Nam"],
        ["0:50–1:25", "Truy vấn W04 (bước 6)", "Nam thao tác, Quân giải thích"], ["1:25–1:45", "Thủ tục hồ sơ FPT (bước 7)", "Quân"],
        ["1:45–2:35", "Nhập tệp: xem trước, Hủy (bước 9)", "Nam"], ["2:35–3:00", "Xuất và đồng bộ (bước 10, chỉ giới thiệu nút)", "Nam"],
    ], [3.0, 9.0, 4.0], size=10.5)

    d.h2("Chuẩn bị trước buổi demo")
    d.bullets(["Máy đã cài SQL Server (dịch vụ `MSSQLSERVER` đang chạy), PowerShell 7, uv, Node.js, ODBC Driver 18.",
               "Chạy thử một lần trước buổi bảo vệ (lần đầu cần dựng giao diện, lâu hơn).",
               f"Có sẵn tệp demo: `{DEMO_CSV}`.",
               "Dùng `-NoWorker` khi chấm: tiến trình tự đồng bộ không chạy nên số liệu giữ đúng như trên slide. Nút **Đồng bộ ngay** vẫn dùng được khi có mạng."])

    demo_step(d, 1, "Khởi động từ đầu",
              "Mở PowerShell 7 tại thư mục đã clone, gõ lần lượt:\ncd marketlab\npwsh -ExecutionPolicy Bypass -File .\\Start-MarketLab.ps1 -NoWorker",
              "Các dòng ==> Checking dependencies, Checking SQL Server, Applying database scripts, Starting the application; cuối cùng “MarketLab is running at http://127.0.0.1:8010”. Trình duyệt tự mở.",
              "Một lệnh kiểm tra máy chủ, áp các script theo đúng thứ tự (script đã áp thì bỏ qua) rồi mới chạy web. Đóng bằng Ctrl+C.",
              "Xem phần “Phương án khi có sự cố”. “already running” nghĩa là đã chạy sẵn: mở địa chỉ trên.")
    demo_step(d, 2, "Tổng quan", "Menu trái: Tổng quan.",
              "63 mã, 60.583 quan sát, 986 phiên, độ phủ 99,70%, phiên mới nhất 18/12/2026; góc phải ghi SQL Server: MarketLab.",
              "Mọi số được SQL Server tính khi mở trang (view vw_DatasetSummary, vw_LatestPrice, vw_IndustryPerformance).",
              "Trang trắng: bấm Ctrl+F5.", annotate("overview", ["kpis", "chart", "header"]), "Tổng quan: 1 chỉ tiêu, 2 biểu đồ chỉ số, 3 trạng thái dữ liệu")
    demo_step(d, 3, "Tìm một mã và xem lịch sử", "Menu Dữ liệu thị trường → Danh mục chứng khoán. Gõ FPT vào ô tìm, bấm mã FPT.",
              "Hồ sơ Công ty Cổ phần FPT, sàn HOSE; biểu đồ nến; bảng OHLCV, dòng đầu 18/12/2026 giá đóng cửa 47,05.",
              "Hồ sơ đọc từ Instrument, Exchange, Industry; bảng giá do hàm fn_PriceHistory trả về, kèm trung bình 20 phiên.",
              "Gõ sai mã: xóa ô tìm rồi gõ lại FPT.", annotate("instrument-fpt-chart", ["chart", "history"]), "Chi tiết mã: 1 biểu đồ, 2 bảng giá từng phiên")
    demo_step(d, 4, "So sánh ba mã (đường mở rộng)", "Thẻ So sánh; giữ FPT,VCB,HPG; bấm So sánh.",
              "Ba đường bắt đầu từ 100; bảng ghi 248 phiên chung, FPT −43,14%, HPG −15,99%, VCB −17,10% kể từ 18/12/2025.",
              "Thủ tục usp_CompareInstruments chỉ dùng phiên mà cả ba mã đều có giao dịch.", "Không có kết quả: kiểm tra các mã cách nhau bằng dấu phẩy.")
    demo_step(d, 5, "Cấu trúc bảng và bản ghi", "Menu Khám phá cơ sở dữ liệu → Bảng dữ liệu → dbo.DailyPrice. Cuộn xuống xem ràng buộc, chỉ mục, nội dung bảng.",
              "9 cột; PK gồm DatasetId, InstrumentId, TradeDate; FK tới Dataset, Instrument, ImportBatch; 60.583 dòng.",
              "Thông tin đọc trực tiếp từ sys.tables, sys.columns, sys.foreign_keys nên đúng với CSDL đang chạy.",
              "Bảng không hiện: tải lại trang.", annotate("explorer-dailyprice", ["columns", "keys"]), "1 cột và khóa; 2 khóa dự tuyển, phụ thuộc hàm, lý do 3NF")
    demo_step(d, 6, "Chạy truy vấn", "Menu Thực hành SQL → Truy vấn nghiệp vụ → W04 → Chạy (ngày 31/01/2026 và 31/12/2026 điền sẵn). Thêm W05 nếu còn giờ.",
              "W04: 33 dòng (3 Bị loại: DGC, PLX, TPB; 27 Giữ nguyên; 3 Mới vào: BSR, MCH, TCX). W05: 20 dòng, đầu tiên là SHB.",
              "Câu lệnh trên màn hình chính là câu đang chạy. FULL OUTER JOIN giữ cả mã chỉ có ở một đợt.",
              "Không có dòng: bấm lại W04 để về tham số mặc định.", annotate("lab-query", ["library", "run", "result"]), "1 thư viện truy vấn, 2 nút Chạy, 3 kết quả")
    demo_step(d, 7, "Thủ tục, hàm, view", "Thẻ Thủ tục lưu trữ → dbo.usp_GetInstrumentSummary → Mã FPT → Thực thi. Đường mở rộng: thẻ Hàm (fn_PriceHistory → Gọi hàm), thẻ View (vw_LatestPrice).",
              "Ba tập kết quả: hồ sơ FPT, thống kê 1 tháng/3 tháng/1 năm/Toàn bộ, các đợt chỉ số có FPT.",
              "Một thủ tục gom ba truy vấn; ứng dụng gọi đúng thủ tục này ở trang chi tiết mã.",
              "Báo mã không tồn tại: nhập lại FPT.", annotate("lab-procedure", ["run", "result"]), "1 nút Thực thi, 2 kết quả")
    demo_step(d, 8, "Giao dịch và ràng buộc (đường mở rộng)", "Thẻ Giao dịch và toàn vẹn → ROLLBACK hai dòng; sau đó bấm CHECK.",
              "RowsInsideTransaction = RowsBefore + 2 còn RowsAfter = RowsBefore. CHECK: “Cơ sở dữ liệu đã chặn”, lỗi 547 CK_DailyPrice_OHLC.",
              "ROLLBACK hoàn tác toàn bộ; ràng buộc nằm trong SQL Server nên không đường ghi nào vượt qua được.",
              "Không bấm nhầm COMMIT: nút đó thêm 2 dòng vào bảng minh họa (vô hại nhưng làm RowsBefore khác 0).",
              annotate("lab-transactions", ["transaction", "integrity"]), "1 kết quả ROLLBACK, 2 CHECK chặn giá sai")
    demo_step(d, 9, "Nhập tệp an toàn", f"Quản lý dữ liệu → Nhập tệp → Chọn tệp… → {DEMO_CSV} → Xem trước. Giữ “Hủy: không nạp dòng nào” → Xác nhận nạp.",
              "Xem trước: 13 dòng, 9 mới, 0 trùng, 4 bị từ chối (UNKNOWN_TICKER, BAD_DATE, NOT_TRADING_DAY, OHLC_INVALID). Sau xác nhận: “Lô N: 4 dòng bị từ chối; không nạp dòng nào (ABORT).”",
              "Xem trước không ghi gì. Chế độ Hủy chỉ ghi nhật ký lô thất bại và lý do, không có giá nào vào bảng. Ở slide 23 còn có chế độ Bỏ qua nạp 9 dòng (chụp trên bản sao).",
              "Không chọn “Bỏ qua” trên CSDL chính khi demo: nó ghi 9 dòng vào tập USER_UPLOADS. Không thấy tệp: tạo từ nút Tải tệp mẫu CSV.",
              annotate("import-preview", ["counts", "rows", "confirm"]), "1 số dòng, 2 lý do từng dòng, 3 nút Xác nhận nạp")
    demo_step(d, 10, "Lịch sử, xuất và đồng bộ", "Lịch sử nhập (thấy lô vừa thất bại). Xuất dữ liệu: mã FPT → CSV. Đồng bộ: chỉ vào nút Đồng bộ ngay.",
              "Tệp CSV tải về chứa đúng dòng FPT. Màn Đồng bộ ghi phiên mới nhất 18/12/2026 và lịch sử các lần chạy.",
              "Đồng bộ tay tải phần còn thiếu từ DNSE; nếu không có gì mới thì 0 dòng mới. Nếu DNSE đã có phiên mới hơn, số liệu sẽ tăng — đó là bình thường.",
              "Không có mạng: không bấm; dùng ảnh trước–sau ở slide 24.", annotate("data-sync", ["stats", "run", "jobs"]), "1 trạng thái, 2 nút Đồng bộ ngay, 3 nhật ký")


def chapter_ssms(d: Doc, results: dict):
    d.h1("Chuẩn bị demo SQL trong SSMS")
    d.p("Mở SQL Server Management Studio 22 → Server name: `localhost` → Authentication: Windows Authentication → tích Trust server certificate → Connect. "
           "Chọn CSDL `MarketLab` ở ô danh sách (hoặc gõ `USE MarketLab;`). Bôi đen đúng một khối lệnh rồi bấm F5.", indent=False)
    d.p("Mọi lệnh dưới đây đã được chạy thử khi tạo tài liệu (ngày 20/12/2026). Không chạy lệnh DROP, TRUNCATE, DELETE hay UPDATE nào ngoài các khối này. "
           "Bộ script đầy đủ nằm ở thư mục deliverables\\sql (01–05).", indent=False)
    for i, (title, kind, requirement, tables, explanation, sql) in enumerate(SSMS, 1):
        d.h3(f"{i}. {title}")
        d.p(f"**Loại:** {kind} · **Yêu cầu học phần:** {requirement} · **Đối tượng:** {tables}", indent=False, keep=True)
        d.code(sql, size=8.5)
        d.p(explanation, indent=False, keep=True)
        shown = results[title]
        for j, (columns, rows) in enumerate(shown[:3]):
            keep = columns[:7]
            widths = [16.0 / len(keep)] * len(keep)
            for wanted, sizes in ((["Outcome", "ErrorNumber", "ErrorMessage"], [2.6, 2.6, 10.8]),
                                  (["Scenario", "RowsBefore", "RowsInsideTransaction", "RowsAfter", "Outcome"], [2.2, 2.3, 2.7, 2.0, 6.8])):
                if set(wanted) <= set(columns):
                    keep, widths = wanted, sizes
            label = "Kết quả thật" + (f" (tập {j + 1}/{len(shown)})" if len(shown) > 1 else "") + (f": {len(rows)} dòng, hiển thị 5 dòng đầu" if len(rows) > 5 else "")
            d.p(f"**{label}:**", indent=False, keep=True)
            d.table(keep, [[row[columns.index(name)][:260] for name in keep] for row in rows[:5]], widths, size=8.5)


def chapter_qa(d: Doc):
    d.h1("Câu hỏi của giảng viên")
    d.p("Trả lời ngắn trước, chỉ thêm chi tiết khi thầy hỏi tiếp. Câu hỏi về sản phẩm và thực tế ở Chương 1.", indent=False)
    for question, short, detail in LECTURER_QA:
        d.h3(question)
        d.p(f"**Ngắn:** {short}", indent=False, keep=True)
        d.p(f"**Thêm:** {detail}", indent=False)


def chapter_emergency(d: Doc):
    d.h1("Phương án khi có sự cố")
    d.p("Giữ bình tĩnh, nói đúng điều đang xảy ra, rồi chuyển sang phương án dưới đây.", indent=False)
    for title, steps in EMERGENCY:
        d.h3(title)
        d.bullets(steps)


def chapter_sheet(d: Doc, who: str, mine):
    d.h1("Tờ ghi nhớ một trang")
    d.table(["Số liệu", "Giá trị"], [list(f) for f in FACTS], [6.0, 10.0], size=9)
    d.table(["Khái niệm", "Nhớ một câu"], [
        ["PK / FK / UNIQUE / CHECK", "định danh dòng / trỏ bảng khác / không trùng / điều kiện mỗi dòng"],
        ["1NF / 2NF / 3NF", "ô nguyên tố / không phụ thuộc một phần khóa / không bắc cầu"],
        ["WHERE / HAVING", "lọc dòng / lọc nhóm"],
        ["View / Hàm / Thủ tục", "bảng ảo / trả giá trị, dùng trong SELECT / EXEC, được ghi"],
        ["COMMIT / ROLLBACK", "giữ vĩnh viễn / hủy hết"],
    ], [4.6, 11.4], size=9)
    d.code("""cd marketlab
pwsh -ExecutionPolicy Bypass -File .\\Start-MarketLab.ps1 -NoWorker
EXEC dbo.usp_GetInstrumentSummary 1, 'FPT';
EXEC app.usp_IntegrityDemo 'CHECK';
EXEC app.usp_RunTransactionDemo 'ROLLBACK';""", size=8)
    numbers = f"slide {mine[0][0]}–{mine[-1][0]} ({talk.clock(sum(s['seconds'] for _, s in mine))})"
    other = "Nam: slide 19–27" if who == talk.QUAN else "Quân: slide 1–18"
    d.table(["Việc", "Nội dung"], [
        ["Phần của bạn", f"{numbers}; phần còn lại: {other}"],
        ["Thứ tự demo", "Tổng quan → DailyPrice → W04 → thủ tục FPT → nhập tệp (Hủy) → xuất, đồng bộ"],
        ["Vì sao SQL Server", "ràng buộc, transaction, khóa, phân quyền áp cho mọi đường ghi"],
        ["Dữ liệu thật?", "DNSE + VNDIRECT, đối soát 20/12/2026, không giả lập"],
        ["Thương mại?", "có tiềm năng; chưa triển khai được: thiếu đăng nhập, hạ tầng, giấy phép dữ liệu"],
        ["Hơn trang khác?", "không khẳng định; khác mục đích: tự lưu, tự kiểm soát, tự truy vấn"],
    ], [3.6, 12.4], size=9)


def build(who: str, filename: str, slides: Path, results: dict) -> Path:
    mine = [(n, s) for n, s in enumerate(talk.SLIDES, 1) if s["presenter"] == who]
    d = Doc(size=12)
    for name in ("Heading 1", "Heading 2", "Heading 3"):
        d.doc.styles[name].paragraph_format.keep_with_next = True
    cover(d, who, mine)
    chapter_project(d)
    chapter_concepts(d)
    chapter_talk(d, who, mine, slides)
    chapter_demo(d)
    chapter_ssms(d, results)
    chapter_qa(d)
    chapter_emergency(d)
    chapter_sheet(d, who, mine)
    footer = d.doc.sections[0].footer.paragraphs[0]
    footer.alignment = 2
    footer.add_run(f"MarketLab · Tài liệu của {who} · trang ").font.size = Pt(9)
    from docxkit import field
    field(footer, "PAGE", "1")
    d.doc.core_properties.title = f"MarketLab – Tài liệu bàn giao – {who}"
    d.doc.core_properties.author = who
    out = OUT / filename
    d.doc.save(out)
    print(out)
    return out


def main():
    slides = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    conn = pyodbc.connect(Settings.from_env().connection_string(), autocommit=True)
    state = "SELECT (SELECT COUNT(*) FROM app.TransactionDemo), (SELECT COUNT_BIG(*) FROM dbo.DailyPrice), " \
            "(SELECT CHECKSUM_AGG(BINARY_CHECKSUM(*)) FROM dbo.DailyPrice)"
    before = tuple(conn.execute(state).fetchone())
    results = {row[0]: run_sql(conn, row[5]) for row in SSMS}
    after = tuple(conn.execute(state).fetchone())
    conn.close()
    if before != after:
        raise SystemExit(f"a demonstration changed stored data: {before} -> {after}")
    (OUT / "ssms_verified.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"verified {len(results)} SSMS demonstrations")
    build(talk.QUAN, "Handoff_Luong_Minh_Quan.docx", slides, results)
    build(talk.NAM, "Handoff_Phung_Quoc_Khanh_Nam.docx", slides, results)


if __name__ == "__main__":
    main()
