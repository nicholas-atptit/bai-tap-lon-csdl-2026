"""Build the Vietnamese report (DOCX) from the repository, the operational database and the verification evidence.

Usage (from marketlab/backend):
    uv run --with python-docx python ../scripts/build_report.py
    pwsh -File ../scripts/export_pdf.ps1 ../deliverables/report/BaoCao_MarketLab.docx      # update TOC and make the PDF
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import re
import xml.etree.ElementTree as ET

from docxkit import WD_ALIGN_PARAGRAPH, Cm, Doc, field
from facts import ROOT, TABLES, TRACE, Facts, trace_slides
from marketlab import lab
from marketlab.db import Db
from marketlab.lab import SQL_TYPES

OUT = ROOT / "deliverables" / "report"
SHOTS = ROOT / "deliverables" / "screenshots"
ERD = ROOT / "docs" / "erd"
PROJECT = "MarketLab - Hệ thống quản lý dữ liệu thị trường tài chính"

f = Facts()
db = Db(f.cfg)
d = Doc()


def vn(number) -> str:
    return f"{int(number):,}".replace(",", ".")


def show(value, limit: int = 46) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (decimal.Decimal, float)):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
        return text or "0"
    if isinstance(value, dt.datetime):
        return f"{value:%Y-%m-%d %H:%M}"
    text = str(value)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def sql_definition(name: str) -> str:
    return re.sub(r"\bCREATE\s+(?:OR\s+ALTER\s+)?(VIEW|PROCEDURE|FUNCTION|TRIGGER)", r"CREATE OR ALTER \1", f.definition(name))


def result_sets(sql: str, *params) -> list[tuple[list[str], list]]:
    cur = f.conn.execute("SET NOCOUNT ON;\n" + sql, *params)
    out = []
    while True:
        if cur.description:
            out.append(([c[0] for c in cur.description], cur.fetchall()))
        if not cur.nextset():
            return out


def fit_widths(names: list[str], rows: list[list[str]], total: float = 16.0) -> tuple[list[float], float]:
    """Column widths in which no word, number or date is broken; the font shrinks before anything wraps mid-token."""
    for size in (9, 8, 7.5):
        need = [max(len(t) for v in [n, *(r[i] for r in rows)] for t in (v.split() or [""])) * 0.0188 * size + 0.42
                for i, n in enumerate(names)]
        if sum(need) <= total:
            extra = [max(len(v) for v in [n, *(r[i] for r in rows)]) for i, n in enumerate(names)]
            spare = total - sum(need)
            return [w + spare * e / sum(extra) for w, e in zip(need, extra)], size
    raise ValueError(f"too many columns for the page: {names}")


def result_table(names: list[str], rows: list, caption: str, take: int = 5, pick: list[str] | None = None,
                 note: bool = True, limit: int = 46):
    index = [names.index(n) for n in pick] if pick else range(len(names))
    header = [names[i] for i in index]
    cut = [[show(r[i], limit) for i in index] for r in rows[:take]]
    widths, size = fit_widths(header, cut)
    suffix = f" (hiển thị {len(cut)}/{vn(len(rows))} dòng)" if note and len(rows) > len(cut) else f" ({vn(len(rows))} dòng)"
    d.table(header, cut, widths, caption + suffix, size=size)


def junit(name: str) -> tuple[int, int]:
    suite = ET.parse(ROOT / "evidence" / name).getroot().find("testsuite")
    total = int(suite.get("tests"))
    bad = int(suite.get("failures")) + int(suite.get("errors")) + int(suite.get("skipped"))
    return total - bad, total


live = f.live
facts = live["facts"]
inventory = facts["objects"]
business = [t for t, s in TABLES.items() if s[0] == "Business"]
vitest = json.loads((ROOT / "evidence" / "vitest.json").read_text(encoding="utf-8"))
TESTS = [("Đơn vị và cơ sở dữ liệu (test_units, test_database)", *junit("pytest_database.xml")),
         ("Đồng bộ, đồng thời và API (test_ingestion, test_api)", *junit("pytest_ingestion_api.xml")),
         ("Đầu cuối trên trình duyệt Edge (test_browser)", *junit("pytest_browser.xml")),
         ("Giao diện React (vitest)", vitest["numPassedTests"], vitest["numTotalTests"])]
COVERAGE = 100 * (1 - facts["missing_sessions"] / facts["expected_sessions"])

# ====================================================================== cover
d.cover_border()
d.footer_page_numbers()
d.center("HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG", 15, True, 4)
d.center("———❖———", 12, False, 22)
logo = d.doc.add_paragraph()
logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
logo.add_run().add_picture(str(ROOT / "deliverables" / "assets" / "ptit_logo.png"), width=Cm(4.6))
d.center("BÁO CÁO BÀI TẬP LỚN", 24, True, 8, 18)
d.center("HỌC PHẦN: HỆ QUẢN TRỊ CƠ SỞ DỮ LIỆU", 14, True, 22)
d.center("ĐỀ TÀI:", 13, True, 4)
d.center("MARKETLAB\nTHIẾT KẾ VÀ TRIỂN KHAI CƠ SỞ DỮ LIỆU QUAN HỆ\nQUẢN LÝ DỮ LIỆU THỊ TRƯỜNG TÀI CHÍNH", 16, True, 34)
info = [("Giảng viên:", "Vũ Tiến Tài"), ("Môn học:", "Hệ quản trị cơ sở dữ liệu"), ("Mã học phần:", "INT14167"),
        ("Sinh viên thực hiện:", ""), ("Lương Minh Quân", "Mã SV: D24DCKD070"), ("Phùng Quốc Khánh Nam", "Mã SV: D24DCKD059")]
table = d.doc.add_table(rows=len(info), cols=2)
table.alignment = 1
for row, (label, value) in zip(table.rows, info):
    for cell, text, width, bold in zip(row.cells, (label, value), (6.2, 6.4), (True, False)):
        cell.width = Cm(width)
        cell.paragraphs[0].paragraph_format.space_after = 0
        cell.paragraphs[0].add_run(text).bold = bold
d.center(f"HÀ NỘI — NĂM {dt.date.today().year}", 13, True, 0, 50)

# ====================================================================== front matter
d.front_title("LỜI NÓI ĐẦU")
d.p("Dữ liệu giá chứng khoán theo phiên tưởng như đơn giản nhưng rất dễ sai khi được lưu trong các tệp rời: cùng một mã xuất hiện "
    "hai lần trong một ngày, giá cao nhất thấp hơn giá thấp nhất, ngày nghỉ lễ bị ghi như một phiên giao dịch, hoặc không còn "
    "biết số liệu đến từ đâu. Đây là những vấn đề mà một hệ quản trị cơ sở dữ liệu quan hệ được thiết kế để ngăn chặn.")
d.p(f"Trong học phần Hệ quản trị cơ sở dữ liệu (INT14167), nhóm xây dựng **{PROJECT}** trên Microsoft SQL Server. Hệ thống lưu "
    f"{vn(facts['observations'])} quan sát giá cuối phiên thật của {facts['instruments']} mã cổ phiếu trên HOSE và HNX trong giai đoạn "
    f"{facts['first_date']} đến {facts['last_date']}, kèm ứng dụng web để tra cứu, nhập, xuất, đồng bộ và chạy trực tiếp các đối tượng SQL.")
d.p("Báo cáo trình bày yêu cầu, kiến trúc, thiết kế và chuẩn hóa cơ sở dữ liệu, cài đặt SQL, quản lý dữ liệu thật, ứng dụng, kiểm thử "
    "và triển khai. Mọi đoạn mã được trích từ kho mã nguồn và mọi con số được đo trên chính cơ sở dữ liệu mô tả ở đây. Nhóm xin cảm ơn "
    "thầy Vũ Tiến Tài đã hướng dẫn kiến thức về thiết kế và vận hành hệ quản trị cơ sở dữ liệu.")

d.front_title("MỤC LỤC")
field(d.doc.add_paragraph(), r'TOC \o "1-2" \h \z \u', "Cập nhật trường để tạo mục lục.")
d.front_title("DANH MỤC HÌNH")
field(d.doc.add_paragraph(), r'TOC \h \z \t "Hinh,1"', "Cập nhật trường để tạo danh mục hình.")
d.front_title("DANH MỤC BẢNG")
field(d.doc.add_paragraph(), r'TOC \h \z \t "Bang,1"', "Cập nhật trường để tạo danh mục bảng.")

# ====================================================================== 1. introduction
d.h1("Giới thiệu")
d.h2("1.1. Bối cảnh")
d.p("Sở Giao dịch Chứng khoán TP. Hồ Chí Minh (HOSE) và Hà Nội (HNX) sinh ra mỗi phiên một bản ghi giá mở cửa, cao nhất, thấp nhất, "
    "đóng cửa và khối lượng (OHLCV) cho từng mã. Sau vài năm, chỉ vài chục mã đã tạo ra hàng chục nghìn bản ghi, kèm theo danh mục "
    "doanh nghiệp, phân ngành, lịch giao dịch và thành phần các chỉ số. Đó là một tập dữ liệu nhỏ nhưng nhiều quan hệ, phù hợp để "
    "vận dụng đầy đủ kiến thức của học phần.")
d.h2("1.2. Động cơ và bài toán")
d.p("Khi dữ liệu nằm trong nhiều tệp CSV hoặc bảng tính, người dùng gặp bốn nhóm vấn đề:")
d.bullets(["**Trùng lặp và dư thừa**: tên doanh nghiệp, sàn, ngành được lặp lại trên mọi dòng giá; sửa một nơi, sót nơi khác.",
           "**Không có ràng buộc**: giá âm, giá cao nhất nhỏ hơn giá thấp nhất, hai dòng cho cùng một ngày vẫn được chấp nhận.",
           "**Không truy vết được nguồn**: không biết dòng nào lấy từ nhà cung cấp nào, lúc nào, đã bị sửa chưa.",
           "**Cập nhật thủ công, dễ dở dang**: nạp một nửa tệp rồi lỗi khiến dữ liệu rơi vào trạng thái không xác định."])
d.h2("1.3. Vì sao MarketLab")
d.p("MarketLab đặt các quy tắc nghiệp vụ vào chính cơ sở dữ liệu: khóa và ràng buộc khai báo, một trigger theo lịch giao dịch, thủ tục "
    "nạp dữ liệu trong transaction và phân quyền tối thiểu. Ứng dụng chỉ là giao diện; dữ liệu sai không thể được ghi dù đi bằng "
    "đường nào. Vì mỗi dòng giá gắn với một lô nạp, một tập dữ liệu và một nguồn, người dùng luôn biết số liệu đến từ đâu.")
d.h2("1.4. Mục tiêu")
d.bullets([f"Thiết kế lược đồ quan hệ đạt 3NF với {len(business)} bảng nghiệp vụ và {inventory['tables']} bảng tổng cộng.",
           "Cài đặt đầy đủ PK, FK, UNIQUE, NOT NULL, DEFAULT, CHECK, chỉ mục, view, thủ tục, hàm, trigger và transaction.",
           "Lưu dữ liệu thật, có nguồn gốc, được đối soát với nhà cung cấp; không sinh dữ liệu giả.",
           "Cung cấp ứng dụng web tiếng Việt để khai thác và minh họa trực tiếp các đối tượng cơ sở dữ liệu.",
           "Triển khai lại được từ đầu bằng script, có kiểm thử tự động và bằng chứng đo được."])
d.h2("1.5. Phạm vi")
d.p("Trong phạm vi: thu thập, lưu trữ và kiểm tra dữ liệu cuối phiên; quản lý danh mục mã; truy vấn, báo cáo; nhập và xuất tệp; đồng "
    "bộ thủ công và tự động. Ngoài phạm vi: dự báo giá, khuyến nghị đầu tư, giao dịch tự động, dữ liệu thời gian thực, nhiều người "
    "dùng qua mạng.")

# ====================================================================== 2. requirements
d.h1("Phân tích yêu cầu")
d.h2("2.1. Người dùng")
d.table(["Tác nhân", "Công việc chính"],
        [["Người tra cứu dữ liệu", "Tìm mã, xem lịch sử giá, biểu đồ, thống kê, so sánh, lịch giao dịch, xuất dữ liệu."],
         ["Người vận hành dữ liệu", "Thêm mã, đồng bộ, nhập tệp, duyệt giá bị điều chỉnh, theo dõi chất lượng dữ liệu."],
         ["Giảng viên / người kiểm tra CSDL", "Xem lược đồ, ràng buộc, chạy truy vấn, thủ tục, hàm và các phép thử toàn vẹn."],
         ["Tiến trình đồng bộ (worker)", "Chạy theo lịch, ghi trạng thái và phục hồi sau lỗi."]], [5.0, 11.0], "Tác nhân của hệ thống")
d.h2("2.2. Yêu cầu nghiệp vụ")
d.bullets(["Mỗi mã thuộc đúng một sàn; mã chứng khoán là duy nhất trong sàn.",
           "Mỗi tập dữ liệu, mỗi mã và mỗi ngày chỉ có một quan sát giá; giá phải dương và nhất quán (Low ≤ Open, Close ≤ High).",
           "Giá chỉ tồn tại cho ngày mà sàn của mã đó có phiên giao dịch.",
           "Dữ liệu người dùng tải lên không được trộn với dữ liệu nhà cung cấp.",
           "Lịch sử đã lưu không bị ghi đè âm thầm khi nhà cung cấp điều chỉnh giá.",
           "Mọi lần nạp đều được ghi sổ, kể cả lần bị từ chối, cùng lý do từng dòng."])
d.h2("2.3. Yêu cầu chức năng")
d.table(["Phân hệ", "Chức năng"],
        [["Tổng quan", "Số mã, quan sát, ngày giao dịch, độ phủ, phiên mới nhất, lần nạp và đồng bộ gần nhất, biểu đồ chỉ số."],
         ["Dữ liệu thị trường", "Danh mục, tìm kiếm, lọc, sắp xếp, phân trang; chi tiết mã; biểu đồ giá và khối lượng; so sánh; thống kê; lịch giao dịch; thêm/ngừng theo dõi mã."],
         ["Quản lý dữ liệu", "Tập dữ liệu; nhập CSV/XLSX có mẫu, xem trước, phát hiện trùng, từ chối dòng sai; sổ nhập; xuất CSV/XLSX/JSON; đồng bộ; chất lượng dữ liệu."],
         ["Khám phá cơ sở dữ liệu", "Danh sách bảng, số dòng, nội dung, cột, PK, FK, khóa dự tuyển, ràng buộc, chỉ mục, ERD, giải thích chuẩn hóa."],
         ["Thực hành SQL", "16 truy vấn nghiệp vụ, view, thủ tục, hàm, thử ràng buộc và transaction, so sánh chỉ mục."]],
        [3.6, 12.4], "Yêu cầu chức năng theo phân hệ")
d.h2("2.4. Yêu cầu đối với cơ sở dữ liệu")
d.p("Theo yêu cầu học phần: ít nhất sáu bảng nghiệp vụ ở 3NF; khóa và ràng buộc đầy đủ; dữ liệu đủ để kiểm thử; ít nhất mười truy "
    "vấn thể hiện SELECT, các phép JOIN, GROUP BY, HAVING, truy vấn con, phép toán tập hợp, LIKE, BETWEEN, TOP; ít nhất ba thủ tục, "
    "hai hàm và ba view; kiểm thử ràng buộc và transaction; chỉ mục và tối ưu cơ bản. Bảng đối chiếu đầy đủ ở mục 8.3.")
d.h2("2.5. Ca sử dụng chính")
d.table(["Mã", "Ca sử dụng", "Luồng chính", "Đối tượng SQL"],
        [["UC1", "Tra cứu một mã", "Chọn mã, xem hồ sơ, thống kê, biểu đồ, lịch sử.", "usp_GetInstrumentSummary, fn_PriceHistory"],
         ["UC2", "So sánh nhiều mã", "Chọn 2-5 mã và khoảng ngày.", "usp_CompareInstruments"],
         ["UC3", "Nhập tệp giá", "Tải tệp, xem trước, chọn Hủy (ABORT) hoặc Bỏ qua (SKIP), xác nhận.", "fn_ClassifyImport, usp_ImportDailyPrices"],
         ["UC4", "Đồng bộ dữ liệu", "Bấm đồng bộ hoặc theo lịch; ghi kết quả từng mã.", "usp_StartSyncJob, usp_FinishSyncJob"],
         ["UC5", "Duyệt giá điều chỉnh", "So sánh giá cũ và mới, áp dụng hoặc bỏ qua.", "usp_ResolvePriceRevision"],
         ["UC6", "Kiểm tra toàn vẹn", "Thử thao tác bị cấm, xem mã lỗi, dữ liệu không đổi.", "usp_IntegrityDemo"]],
        [1.3, 3.2, 6.0, 5.5], "Ca sử dụng chính")

# ====================================================================== 3. architecture
d.h1("Kiến trúc hệ thống")
d.h2("3.1. Lựa chọn công nghệ")
d.table(["Thành phần", "Công nghệ", "Lý do chọn"],
        [["Cơ sở dữ liệu", f"Microsoft SQL Server ({live['checks'][0]['detail'].split(' on ')[-1].split(',')[0]})",
          "Yêu cầu của học phần; T-SQL, ràng buộc, transaction, application lock, chỉ mục có lọc, phân quyền."],
         ["Dịch vụ", "Python, FastAPI, pyodbc", "Gọi thủ tục và truy vấn có tham số; mã gọn, dễ đọc."],
         ["Giao diện", "React, TypeScript, Vite", "Một ứng dụng một trang, kiểm tra kiểu khi biên dịch."],
         ["Đồng bộ", "Tiến trình Python riêng", "Chạy theo lịch mà không chặn giao diện."],
         ["Kiểm thử", "pytest, Playwright, Vitest", "Kiểm thử từ ràng buộc đến trình duyệt."]],
        [3.2, 4.3, 8.5], "Công nghệ sử dụng")
d.p("Quan hệ được chọn thay cho tệp hoặc CSDL tài liệu vì dữ liệu có cấu trúc ổn định, nhiều liên kết và nhiều quy tắc cần được "
    "bảo đảm tại một chỗ. Hệ thống không dùng microservice vì chỉ có một người dùng cục bộ.")
d.h2("3.2. Kiến trúc tổng thể")
d.code("""   Trình duyệt (React)
          |  HTTP/JSON, chỉ 127.0.0.1
          v
   FastAPI (kiểm tra đầu vào, lỗi thống nhất, log)
          |  pyodbc, tham số hóa;  EXECUTE AS ml_reader / ml_operator
          v
   SQL Server: dbo (nghiệp vụ) | ops (vận hành) | stg (staging) | app (ứng dụng)
          ^
          |  usp_StartSyncJob -> usp_ImportDailyPrices -> usp_FinishSyncJob
   Worker đồng bộ  <----  DNSE chart API, VNDIRECT API (HTTPS, công khai)""", 9)
d.h2("3.3. Luồng dữ liệu")
d.bullets(["Nhà cung cấp → tiến trình đồng bộ → `stg.PriceImport` → `fn_ClassifyImport` → `dbo.DailyPrice` và `ops.ImportBatch`.",
           "Tệp người dùng → kiểm tra định dạng → `stg.PriceImport` → xem trước → xác nhận → cùng thủ tục nạp.",
           "Đọc: giao diện → API → view, hàm, thủ tục → bảng gốc. Xuất: cùng điều kiện lọc, sinh CSV, XLSX hoặc JSON."], "List Number")
d.h2("3.4. Phân chia trách nhiệm")
d.table(["Tầng", "Chịu trách nhiệm", "Không làm"],
        [["SQL Server", "Toàn vẹn, khóa, quy tắc nạp, đồng thời, phân quyền, phép tính trên tập dữ liệu.", "Gọi mạng, định dạng hiển thị."],
         ["API", "Xác thực tham số, đọc tệp, gọi đối tượng SQL, dịch lỗi.", "Tự quyết định tính hợp lệ của giá."],
         ["Giao diện", "Trình bày, nhập liệu, trạng thái tải, lỗi, rỗng.", "Chứa thông tin đăng nhập hoặc SQL tùy ý."],
         ["Worker", "Lịch chạy, gọi nhà cung cấp, thử lại.", "Ghi đè lịch sử."]], [3.0, 8.5, 4.5], "Phân chia trách nhiệm")

# ====================================================================== 4. design
d.h1("Thiết kế cơ sở dữ liệu")
d.h2("4.1. Thực thể và ERD mức khái niệm")
d.p("Các thực thể: Sàn (Exchange), Ngành (Industry), Mã chứng khoán (Instrument), Nguồn (DataSource), Tập dữ liệu (Dataset), Phiên "
    "giao dịch (TradingSession), Giá ngày (DailyPrice), Chỉ số (MarketIndex), Giá chỉ số (IndexPrice), Ảnh chụp thành phần "
    "(IndexSnapshot), Lô nạp (ImportBatch) và Lần đồng bộ (SyncJob). Quan hệ nhiều-nhiều giữa ảnh chụp chỉ số và mã được tách thành "
    "bảng `IndexSnapshotMember`.")
d.figure(ERD / "conceptual.png", "ERD mức khái niệm (ký hiệu chân quạ)", 16.0)

d.h2("4.2. Lược đồ quan hệ logic")
d.p("Cột Khóa chính liệt kê thuộc tính của PK; cột Khóa ngoại ghi thuộc tính và bảng được tham chiếu.")
logical = []
for name, spec in TABLES.items():
    columns = f.columns(name)
    key = ", ".join(c["name"] for c in columns if c["is_pk"])
    refs = "; ".join(f"{x['columns']} → {x['parent'].split('.')[1]}" for x in f.foreign_keys if x["child"] == name) or "-"
    logical.append([name, key, refs])
d.table(["Quan hệ", "Khóa chính", "Khóa ngoại"], logical, [4.3, 4.2, 7.5], "Lược đồ quan hệ logic", size=9.5)

d.h2("4.3. Thiết kế vật lý")
d.p("Bốn schema tách dữ liệu theo vai trò: `dbo` cho nghiệp vụ, `ops` cho vận hành, `stg` cho dữ liệu tải lên chưa kiểm tra, `app` "
    "cho siêu dữ liệu ứng dụng. Ba sơ đồ vật lý sau được tách theo miền để đọc được.")
d.section(landscape=True)
d.figure(ERD / "physical-market.png", "ERD vật lý: dữ liệu thị trường", height=13.6)
d.page_break()
d.figure(ERD / "physical-reference.png", "ERD vật lý: danh mục và phân loại", height=14.6)
d.page_break()
d.figure(ERD / "physical-operations.png", "ERD vật lý: nạp dữ liệu và đồng bộ", height=14.6)
d.section(landscape=False)

d.h2("4.4. Quan hệ và lực lượng tham gia")
d.table(["Ràng buộc", "Phía nhiều", "Phía một", "Tham gia"],
        [[x["name"], f"{x['child']} ({x['columns']})", x["parent"], "tùy chọn" if x["optional"] else "bắt buộc"] for x in f.foreign_keys],
        [5.2, 5.6, 3.4, 1.8], f"{len(f.foreign_keys)} khóa ngoại trong cơ sở dữ liệu", size=8.5)
d.p("Không khóa ngoại nào khai báo CASCADE: xóa dữ liệu cha đang được tham chiếu bị từ chối, vì lịch sử giá không được mất theo một "
    "thao tác danh mục.")

d.h2("4.5. Khóa dự tuyển và phụ thuộc hàm")
for name in business:
    _, keys, fds, _ = TABLES[name]
    d.h3(name)
    d.p(f"Khóa dự tuyển: {'; '.join(keys)}.", indent=False, keep=True)
    d.code("\n".join(fds).replace("when present", "khi có giá trị"), 8.5)

d.h2("4.6. Chuẩn hóa đến dạng chuẩn 3")
fpt = f.value("SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId WHERE i.Ticker = 'FPT'")
d.p("Xuất phát từ một bảng phẳng như một bảng tính:")
d.code("PriceSheet(Ticker, TradeDate, CompanyName, ExchangeCode, Currency, PriceLimit, Industry, Sector,\n"
       "           Source, PriceUnit, Open, High, Low, Close, Volume, VN30Dates...)")
d.table(["Dị thường", "Ví dụ với dữ liệu đang lưu"],
        [["Cập nhật", f"Tên công ty FPT lặp lại trên {vn(fpt)} dòng; đổi tên phải sửa toàn bộ và đồng nhất."],
         ["Thêm", "Doanh nghiệp mới niêm yết chưa có phiên nào thì không thể ghi, vì TradeDate thuộc khóa."],
         ["Xóa", "Xóa các dòng giá cuối cùng của một mã làm mất luôn tên, sàn, ngành của mã đó."]], [3.0, 13.0], "Dị thường của bảng phẳng")
d.p("**1NF.** Mọi cột chỉ chứa một giá trị. Thuộc tính lặp `VN30Dates` trở thành các dòng của `IndexSnapshot` và `IndexSnapshotMember`.")
d.p("**2NF.** Khóa của bảng giá là (Dataset, Instrument, TradeDate). `CompanyName`, `ExchangeCode` chỉ phụ thuộc Instrument; `PriceUnit`, "
    "`Source` chỉ phụ thuộc Dataset. Chúng được chuyển sang `Instrument`, `Dataset`, `DataSource`.")
d.p("**3NF.** Loại phụ thuộc bắc cầu: `Ticker → Exchange → Currency, PriceLimit` sinh ra bảng `Exchange`; `Ticker → Industry → Sector` "
    "sinh ra bảng `Industry` có khóa ngoại tự tham chiếu. Phép tách không mất thông tin vì mỗi lần tách giữ lại khóa ngoại trỏ đến "
    "khóa của bảng được tách.")
d.p("**Một điểm cần nói rõ.** Trong `DailyPrice` có `BatchId → DatasetId` và BatchId không phải siêu khóa. DatasetId là thuộc tính khóa "
    "nên bảng đạt 3NF nhưng không đạt BCNF. Khóa ngoại kép `(DatasetId, BatchId)` bảo đảm hai giá trị không thể mâu thuẫn. Số đếm "
    "trong `ImportBatch` là ảnh chụp kiểm toán của một lần nạp, không phải giá trị suy ra từ dữ liệu hiện tại. Tỷ suất, trung bình "
    "động, độ phủ và tổng kết đồng bộ không được lưu mà tính bằng view và hàm.")

d.h2("4.7. Kiểu dữ liệu")
d.table(["Loại dữ liệu", "Kiểu", "Lý do"],
        [["Giá và chỉ số", "decimal(18,4)", "Chính xác thập phân, không sai số nhị phân; đơn vị nghìn đồng/cổ phiếu."],
         ["Khối lượng", "bigint", "Tổng khối lượng có thể vượt phạm vi int."],
         ["Ngày giao dịch", "date", "Dữ liệu cuối phiên không có giờ."],
         ["Thời điểm ghi nhận", "datetime2(0), UTC", "Một mốc thời gian thống nhất."],
         ["Mã, ISIN, tiền tệ", "varchar, char", "Chỉ gồm ký tự ASCII."],
         ["Tên tiếng Việt", "nvarchar", "Lưu đúng Unicode."],
         ["Trạng thái, chế độ", "varchar + CHECK", "Đọc được trực tiếp, miền giá trị được kiểm soát."]], [3.8, 3.4, 8.8], "Lựa chọn kiểu dữ liệu")
d.p("Đơn vị giá và cơ sở điều chỉnh là thuộc tính của `Dataset`; đơn vị tiền tệ là thuộc tính của `Exchange`. Cột NULL chỉ xuất hiện khi "
    "giá trị thực sự có thể chưa biết (ví dụ `Isin`, `ListedDate`, `FinishedAt`).")

d.h2("4.8. Ràng buộc")
d.table(["Loại", "Số lượng", "Ví dụ"],
        [["PRIMARY KEY", inventory["tables"], "PK_DailyPrice (DatasetId, InstrumentId, TradeDate)"],
         ["FOREIGN KEY", inventory["foreign_keys"], "FK_DailyPrice_Batch (DatasetId, BatchId)"],
         ["CHECK", inventory["check_constraints"], "CK_DailyPrice_OHLC, CK_TradingSession_Weekday"],
         ["UNIQUE (kể cả chỉ mục có lọc)", inventory["unique_indexes_not_pk"], "UQ_Instrument_Ticker, UX_SyncJob_Running"],
         ["DEFAULT", inventory["default_constraints"], "DF_Exchange_Currency = 'VND'"],
         ["Trigger", inventory["triggers"], "trg_DailyPrice_TradingSession"]], [5.0, 2.0, 9.0], "Thống kê ràng buộc")
d.p("Mọi ràng buộc được đặt tên, đang bật và được tin cậy (`is_not_trusted = 0`); `DBCC CHECKCONSTRAINTS` không tìm thấy dòng vi phạm.")

d.h2("4.9. Chỉ mục")
d.p("Khóa chính và UNIQUE đã tạo chỉ mục. Mỗi chỉ mục thêm phục vụ một đường truy cập cụ thể:")
d.code(f.script("versioned", "V002__indexes.sql").split("GO", 1)[1].strip().rstrip("GO").strip())

# ====================================================================== 5. SQL
d.h1("Cài đặt SQL")
d.p("Toàn bộ mã nằm trong `database/versioned` (chạy một lần, có checksum) và `database/repeatable` (chạy lại khi thay đổi). Tệp "
    "`01_deploy_all.sql` gộp chúng để chạy trong SSMS.")
d.h2("5.1. Tạo cơ sở dữ liệu và bảng")
d.code("CREATE DATABASE [MarketLab];\nGO\nALTER DATABASE [MarketLab] SET READ_COMMITTED_SNAPSHOT ON;\nGO")
d.p("`READ_COMMITTED_SNAPSHOT` cho phép trang đọc không bị chặn khi đang nạp dữ liệu. Hai bảng trung tâm:")
d.code(f.block("versioned", "V001__tables.sql", "CREATE TABLE dbo.Instrument("))
d.code(f.block("versioned", "V001__tables.sql", "CREATE TABLE dbo.DailyPrice("))
d.p("`PK_DailyPrice` cấm trùng quan sát; `CK_DailyPrice_OHLC` mô tả hình dạng một cây nến hợp lệ; khóa ngoại kép buộc lô nạp và dòng "
    "giá cùng tập dữ liệu. Lịch giao dịch dùng CHECK độc lập với thiết lập `DATEFIRST`:")
d.code(f.block("versioned", "V001__tables.sql", "CREATE TABLE dbo.TradingSession("))

d.h2("5.2. Nạp dữ liệu")
d.p("Dữ liệu tham chiếu cố định (sàn, nguồn, tập dữ liệu, chỉ số) được chèn bởi V003, phần chữ hiển thị được Việt hóa bởi V004; doanh nghiệp, ngành, phiên và giá được nạp qua "
    "thủ tục từ nhà cung cấp. Tệp `02_populate_genuine_data.sql` chứa lại toàn bộ dữ liệu dưới dạng INSERT để dựng cơ sở dữ liệu chỉ "
    "bằng SSMS.")
d.code(f.block("versioned", "V003__reference_data.sql", "INSERT dbo.Exchange"))
counts = facts["table_rows"]
d.table(["Bảng", "Số dòng"], [[t, vn(counts.get(t, 0))] for t in business], [8.0, 4.0], "Số dòng các bảng nghiệp vụ")

d.h2("5.3. Truy vấn nghiệp vụ")
d.p("Mười sáu truy vấn được lưu trong `app.QueryCatalog`; phân hệ Thực hành SQL thực thi đúng văn bản này bằng `sp_executesql` với tham số. Bảng sau "
    "cho biết cấu trúc SQL nào xuất hiện trong truy vấn nào.")
d.table(["Cấu trúc", "Truy vấn"], [[k, ", ".join(v)] for k, v in f.constructs.items()], [4.5, 11.5], "Phủ các cấu trúc SQL")
TITLES = {
    "W01": ("Tra cứu mã theo mẫu", "LIKE tìm mã; LEFT JOIN giữ cả mã chưa phân ngành."),
    "W02": ("Phiên mới nhất của mỗi mã", "ROW_NUMBER đánh số phiên từ mới đến cũ trong từng mã; lấy vị trí 1."),
    "W03": ("Phiên có khối lượng đột biến", "Truy vấn con tương quan tính khối lượng trung bình của chính mã đó; BETWEEN giới hạn ngày."),
    "W04": ("Thay đổi thành phần VN30", "FULL OUTER JOIN hai ảnh chụp: chỉ có bên mới là thêm, chỉ có bên cũ là loại."),
    "W05": ("Mã đủ lịch sử và thanh khoản", "GROUP BY theo mã, HAVING lọc theo số phiên và khối lượng trung bình."),
    "W06": ("Phiên thiếu dữ liệu", "RIGHT JOIN lịch giao dịch giữ mọi phiên; dòng giá NULL là phiên thiếu."),
    "W07": ("Biến động một phiên lớn nhất", "LAG lấy giá đóng cửa trước; truy vấn con ở FROM; TOP (n)."),
    "W08": ("10% mã có giá trị giao dịch cao nhất", "SUM theo mã rồi TOP 10 PERCENT."),
    "W09": ("Mã thuộc VN30 ở cả hai thời điểm", "INTERSECT hai tập thành viên."),
    "W10": ("Mã bị loại khỏi VN30", "EXCEPT: có ở trước, không còn ở sau."),
    "W11": ("So sánh UNION và UNION ALL", "UNION loại trùng, UNION ALL giữ trùng; đếm trên truy vấn con."),
    "W12": ("Mã có giá đóng cửa trong khoảng", "Đọc view vw_LatestPrice, lọc BETWEEN."),
    "W13": ("Hiệu suất theo ngành", "Truy vấn con dùng hàm fn_PeriodStatistics, sau đó GROUP BY và HAVING."),
    "W14": ("Mã giao dịch trên mức trung bình", "Truy vấn con vô hướng tính trung bình toàn thị trường; RANK xếp hạng."),
    "W15": ("Tỷ suất so với chỉ số", "Hai truy vấn con vô hướng TOP (1) lấy chỉ số đầu và cuối kỳ."),
    "W16": ("OHLCV theo tháng", "FIRST_VALUE lấy giá mở/đóng đầu cuối tháng, GROUP BY theo EOMONTH."),
}
for query in f.queries:
    qid = query["QueryId"]
    title, how = TITLES[qid]
    d.h3(f"{qid}. {title}")
    d.p(how, indent=False, keep=True)
    specs = json.loads(query["ParamsJson"])
    d.code(query["SqlText"], 8)
    declare = "".join(f"DECLARE @{s['name']} {SQL_TYPES[s['type']]} = ?;\n" for s in specs)
    names, rows = result_sets(declare + query["SqlText"], *[s["default"] for s in specs])[0]
    params = ", ".join(f"@{s['name']} = {s['default']}" for s in specs)
    if rows:
        result_table(names, rows, f"Kết quả {qid}" + (f", {params}" if params else ""), take=4)
    else:
        d.p(f"Kết quả {qid} với {params}: không có dòng nào.", indent=False)

d.h2("5.4. View")
view_rows = f.rows("SELECT v.name, CONVERT(nvarchar(400), e.value) AS purpose FROM sys.views v LEFT JOIN sys.extended_properties e "
                   "ON e.class = 1 AND e.major_id = v.object_id AND e.minor_id = 0 AND e.name = 'MS_Description' ORDER BY v.name")
purposes = {"vw_DataQuality": "Đếm các phát hiện chất lượng dữ liệu.", "vw_DatasetSummary": "Tổng hợp từng tập dữ liệu.",
            "vw_ImportLedger": "Sổ các lần nạp kèm nguồn.", "vw_IndexConstituents": "Thành viên chỉ số theo từng ảnh chụp.",
            "vw_IndustryPerformance": "Tỷ suất phiên mới nhất theo ngành.", "vw_InstrumentCoverage": "Số phiên có và thiếu của từng mã.",
            "vw_InstrumentProfile": "Hồ sơ mã kèm sàn, ngành.", "vw_LatestPrice": "Phiên mới nhất và thay đổi của từng mã.",
            "vw_SyncJobSummary": "Tổng kết từng lần đồng bộ."}
d.table(["View", "Mục đích"], [[r["name"], purposes.get(r["name"], r["purpose"])] for r in view_rows], [5.0, 11.0], f"{len(view_rows)} view")
for view in ("vw_LatestPrice", "vw_InstrumentCoverage"):
    d.code(sql_definition(f"dbo.{view}"), 8)
    names, rows = result_sets(f"SELECT TOP (5) * FROM dbo.{view} WHERE DatasetId = 1 ORDER BY Ticker")[0]
    result_table(names, rows, f"SELECT từ {view}", note=False, pick={
        "vw_LatestPrice": ["Ticker", "ExchangeCode", "TradeDate", "ClosePrice", "PreviousClose", "ReturnPct", "Volume"],
        "vw_InstrumentCoverage": ["Ticker", "ExchangeCode", "Observations", "FirstDate", "LastDate", "MissingSessions"]}[view])

d.h2("5.5. Thủ tục lưu trữ")
procs = [["dbo.usp_ImportDailyPrices", "Nạp dữ liệu staging trong một transaction, khóa theo tập dữ liệu."],
         ["dbo.usp_GetInstrumentSummary", "Hồ sơ, thống kê theo kỳ, tư cách thành viên chỉ số (ba tập kết quả)."],
         ["dbo.usp_CompareInstruments", "So sánh 2-5 mã trên các phiên chung."],
         ["ops.usp_StartSyncJob", "Đóng lần chạy bị gián đoạn rồi mở một lần chạy mới."],
         ["ops.usp_FinishSyncJob", "Suy ra trạng thái cuối từ kết quả từng mã."],
         ["ops.usp_ResolvePriceRevision", "Áp dụng hoặc bỏ qua giá điều chỉnh."],
         ["ops.usp_LoadReferenceData", "Nạp ngành, mã, ảnh chụp chỉ số từ JSON."],
         ["ops.usp_LoadMarketSeries", "Nạp phiên giao dịch và giá chỉ số."],
         ["ops.usp_SetInstrumentTracking", "Bật hoặc tắt đồng bộ một mã."],
         ["app.usp_RunTransactionDemo", "Minh họa COMMIT, ROLLBACK, xử lý lỗi."],
         ["app.usp_IntegrityDemo", "Thử thao tác bị cấm rồi ROLLBACK."]]
d.table(["Thủ tục", "Chức năng"], procs, [5.6, 10.4], f"{len(procs)} thủ tục lưu trữ")
d.h3("Thủ tục nạp giá")
d.p("Đây là đường ghi duy nhất vào `DailyPrice`. Đầu vào: tập dữ liệu, khóa staging, kênh, tên nguồn, băm SHA-256 của tệp và chế độ "
    "`ABORT` hoặc `SKIP`. Đầu ra: một dòng tổng kết lô. Lỗi nghiệp vụ dùng số 51001-51007 để giao diện hiển thị thông báo dễ hiểu.")
imp = sql_definition("dbo.usp_ImportDailyPrices")
d.code(imp[imp.index("  BEGIN TRY"):imp.index("    SELECT * INTO #c")].rstrip(), 8)
d.code(imp[imp.index("    IF @OnReject = 'SKIP' OR @Rejected = 0"):imp.index("      -- A provider restatement")].rstrip(), 8)
d.code(imp[imp.index("    DELETE FROM stg.PriceImport"):imp.index("  SELECT BatchId, Status")].rstrip(), 8)
d.p("`sp_getapplock` tuần tự hóa các lần nạp cùng tập dữ liệu nên hai phiên không thể cùng kết luận một dòng là mới. Với `XACT_ABORT ON` "
    "và khối CATCH, mọi lỗi đều dẫn đến ROLLBACK toàn bộ.")
d.h3("Thủ tục tra cứu và so sánh")
d.code(sql_definition("dbo.usp_CompareInstruments"), 7.5)
sets = result_sets("EXEC dbo.usp_CompareInstruments @DatasetId = 1, @Tickers = 'FPT,VCB,HPG', @FromDate = '2026-01-01'")
result_table(*sets[0], "EXEC usp_CompareInstruments 1, 'FPT,VCB,HPG', '2026-01-01'",
             pick=["Ticker", "CommonSessions", "FirstClose", "LastClose", "PeriodReturnPct", "DailyVolatilityPct", "AverageVolume"])
sets = result_sets("EXEC dbo.usp_GetInstrumentSummary @DatasetId = 1, @Ticker = 'FPT'")
result_table(*sets[1], "EXEC usp_GetInstrumentSummary 1, 'FPT' (tập kết quả thứ hai)", take=4,
             pick=["PeriodName", "Sessions", "FirstDate", "FirstClose", "LastClose", "PeriodReturnPct", "PeriodHigh"])

d.h2("5.6. Hàm người dùng")
d.table(["Hàm", "Kiểu", "Mục đích"],
        [["fn_ReturnPct(start, end)", "vô hướng", "Tỷ suất phần trăm; NULL khi không tính được."],
         ["fn_PriceHistory(dataset, instrument, from, to)", "bảng", "Lịch sử giá, thay đổi, tỷ suất, trung bình 20 phiên."],
         ["fn_PeriodStatistics(dataset, from, to, instrument)", "bảng", "Số phiên, tỷ suất kỳ, cao/thấp, khối lượng, độ biến động."],
         ["fn_IndexMembers(index, asOf)", "bảng", "Thành viên chỉ số theo ảnh chụp có hiệu lực tại ngày."],
         ["fn_ClassifyImport(dataset, stageKey)", "bảng", "Phân loại từng dòng nạp: INSERT, DUPLICATE, FLAG, REJECT."]],
        [6.4, 2.0, 7.6], "Năm hàm người dùng")
d.code(f.block("repeatable", "R01__functions.sql", "CREATE OR ALTER FUNCTION dbo.fn_ReturnPct"), 8)
d.code(f.block("repeatable", "R01__functions.sql", "CREATE OR ALTER FUNCTION dbo.fn_PriceHistory"), 8)
fid = f.value("SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = 'FPT'")
names, rows = result_sets("SELECT TOP (5) TradeDate, ClosePrice, PreviousClose, PriceChange, ReturnPct, MovingAverage20 "
                          "FROM dbo.fn_PriceHistory(1, ?, NULL, NULL) ORDER BY TradeDate DESC", fid)[0]
result_table(names, rows, "fn_PriceHistory cho mã FPT", note=False)
d.p("Phần quyết định của hàm phân loại nạp: cùng một định nghĩa được dùng cho bản xem trước và cho lúc ghi, nên người dùng thấy đúng "
    "những gì sẽ xảy ra.")
classify = sql_definition("dbo.fn_ClassifyImport")
d.code(classify[classify.rindex("  SELECT RowNumber, InstrumentId"):], 8)

d.h2("5.7. Transaction và đồng thời")
d.p("Thủ tục minh họa thực hiện COMMIT, ROLLBACK hoặc gây lỗi giữa transaction trên bảng riêng `app.TransactionDemo`:")
d.code(sql_definition("app.usp_RunTransactionDemo"), 8)
demo = []
for scenario in ("ROLLBACK", "ERROR"):
    names, rows = result_sets("EXEC app.usp_RunTransactionDemo @Scenario = ?", scenario)[-1]
    demo += rows
result_table(names, demo, "Kết quả chạy kịch bản ROLLBACK và ERROR", take=2, note=False, limit=140)
d.p("Đồng thời được xử lý ở ba điểm: `sp_getapplock` trong thủ tục nạp; chỉ mục duy nhất có lọc `UX_SyncJob_Running` cùng "
    "`UPDLOCK, HOLDLOCK` để mỗi tập dữ liệu chỉ có một lần đồng bộ đang chạy; và khóa chính chống trùng ở mức cuối cùng. Kiểm thử cho "
    "bốn phiên cùng mở đồng bộ (đúng một phiên thành công) và hai phiên cùng nạp 40 dòng (40 dòng được chấp nhận đúng một lần).")

d.h2("5.8. Toàn vẹn dữ liệu")
d.p("Ràng buộc liên bảng “giá chỉ thuộc ngày sàn có giao dịch” không biểu diễn được bằng CHECK nên dùng trigger theo tập hợp:")
d.code(f.block("repeatable", "R04__triggers.sql", "CREATE OR ALTER TRIGGER"), 8)
attempts = []
for case in ("PK", "FK", "UNIQUE", "NOTNULL", "CHECK", "DEFAULT", "TRIGGER"):
    row = db.query("operator", "EXEC app.usp_IntegrityDemo @Case = ?", (case,))[0]
    outcome = "Bị chặn" if row["Outcome"] == "BLOCKED" else "Giá trị mặc định được điền"
    message = (row["ErrorMessage"] or f"CreatedAt = {row['DefaultValue']}").split(". ")[0]
    attempts.append([case, outcome, row["ErrorNumber"] or "-", message[:110]])
d.table(["Phép thử", "Kết quả", "Mã lỗi", "Thông báo của SQL Server"], attempts, [2.2, 2.8, 1.4, 9.6],
        "Kết quả bảy phép thử toàn vẹn (mọi thay đổi đều được ROLLBACK)", size=9)

d.h2("5.9. Phân quyền")
security = f.script("repeatable", "R05__security.sql")
d.code(security[security.index("IF DATABASE_PRINCIPAL_ID"):security.index("GRANT EXECUTE ON ops.usp_LoadReferenceData")].rstrip(), 8)
d.p("Mỗi yêu cầu của ứng dụng chạy dưới `EXECUTE AS USER`: trang đọc dùng `ml_reader`, thao tác ghi dùng `ml_operator`. Cả hai không "
    "phải sysadmin hay db_owner, không thể tạo, xóa bảng hay ghi trực tiếp vào bảng nghiệp vụ.")

d.h2("5.10. Chỉ mục và tối ưu truy vấn")
perf = []
for case in ("cross_section", "history"):
    out = lab.measure(db, case, runs=5)
    for variant in out["variants"]:
        perf.append([out["title"], variant["label"], ", ".join(variant["operators"]) if isinstance(variant["operators"], list) else variant["operators"],
                     vn(variant["logical_reads"]), vn(variant["rows_read"]), f"{variant['median_ms']:.2f}"])
    assert out["same_result"]
d.table(["Trường hợp", "Đường truy cập", "Toán tử", "Trang đọc", "Dòng đọc", "ms"], perf, [3.0, 3.7, 4.5, 1.6, 1.8, 1.4],
        "Đo trên kế hoạch thực thi thật (trung vị 5 lần chạy)", size=8.5)
d.p("Hai cách truy cập trả về cùng kết quả; chỉ mục đúng giảm mạnh số trang và số dòng phải đọc. Thời gian mili-giây phụ thuộc máy và "
    "trạng thái bộ đệm nên chỉ có giá trị tham khảo; số trang đọc là chỉ số ổn định hơn. Với cỡ dữ liệu này, mọi phương án đều nhanh.")
d.p("Một điểm tối ưu khác: thủ tục tra cứu truyền `@InstrumentId` vào `fn_PeriodStatistics` và dùng `OPTION (RECOMPILE)` để tìm đúng "
    "dải khóa của một mã thay vì quét toàn bảng.")

# ====================================================================== 6. data
d.h1("Quản lý dữ liệu thật")
d.h2("6.1. Nguồn và quyền sử dụng")
d.table(["Nguồn", "Dùng cho", "Ghi chú"],
        [["DNSE (Entrade) chart API", "OHLCV cổ phiếu và chỉ số; lịch phiên suy từ ngày chỉ số có giao dịch.", "Công khai, không cần khóa; giá đã điều chỉnh, nghìn đồng."],
         ["VNDIRECT API", "Hồ sơ doanh nghiệp, ngành ICB, thành phần VN30/HNX30; đối chiếu giá đóng cửa.", "Công khai, không cần khóa."],
         ["Công bố của HOSE", "Danh sách VN30 kỳ 1/2026.", "Tài liệu công bố."],
         ["Tệp người dùng", "Dữ liệu nhập thủ công.", "Đánh dấu chưa kiểm chứng, lưu riêng."]], [3.8, 7.0, 5.2], "Nguồn dữ liệu")
d.p("Quyền phân phối lại dữ liệu của nhà cung cấp **chưa được xác lập**; dữ liệu chỉ dùng cục bộ cho mục đích học tập. Không có dữ liệu "
    "thời gian thực, và không quan sát nào được sinh giả.")
d.h2("6.2. Độ phủ")
d.table(["Chỉ tiêu", "Giá trị"],
        [["Số mã cổ phiếu", vn(facts["instruments"])], ["Quan sát giá cổ phiếu", vn(facts["observations"])], ["Giá trị chỉ số", vn(facts["index_values"])],
         ["Ngày giao dịch", vn(facts["sessions"])], ["Từ ngày - đến ngày", f"{facts['first_date']} - {facts['last_date']}"],
         ["Phiên kỳ vọng / phiên thiếu", f"{vn(facts['expected_sessions'])} / {vn(facts['missing_sessions'])}"],
         ["Độ phủ theo lịch", f"{COVERAGE:.2f}%".replace(".", ",")]], [8.0, 8.0], "Độ phủ dữ liệu")
d.p("Phiên thiếu là phiên sàn có giao dịch nhưng mã không có bản ghi (chẳng hạn tạm ngừng giao dịch). Hệ thống hiển thị chúng thay vì "
    "nội suy.")
d.h2("6.3. Quy trình thu thập và kiểm tra")
d.bullets(["Tính cửa sổ cần lấy cho từng mã: từ phiên đã lưu cuối cùng lùi 7 ngày, hoặc từ 2023-01-01 với mã mới.",
           "Gọi nhà cung cấp, thử lại tối đa ba lần, có khoảng nghỉ giữa các mã.",
           "Chỉ giữ bar đã chốt (phiên hôm nay sau 15:15 giờ Việt Nam).",
           "Ghi vào staging, phân loại bằng `fn_ClassifyImport`, nạp bằng `usp_ImportDailyPrices`.",
           "Ghi kết quả từng mã vào `ops.SyncJobItem`; trạng thái lần chạy là SUCCEEDED, PARTIAL hoặc FAILED."], "List Number")
d.h2("6.4. Trùng lặp, thiếu và điều chỉnh")
d.p("Chạy lại đồng bộ không thêm dòng nào: dòng giống hệt được đếm là DUPLICATE. Giá khác với giá đã lưu được xếp vào "
    "`ops.PriceRevision` chờ duyệt, không ghi đè. Lỗi nhà cung cấp làm lần chạy FAILED hoặc PARTIAL nhưng dữ liệu cũ giữ nguyên, giao "
    "diện vẫn hiện ngày dữ liệu. Lần chạy RUNNING bị bỏ dở quá 30 phút được đóng ở lần chạy kế tiếp.")
recon = [c for c in live["checks"] if c["area"] == "reconciliation"]
d.h2("6.5. Đối soát độc lập")
d.p("Kịch bản `verify_live.py` tải lại toàn bộ lịch sử từ DNSE và so từng giá trị với cơ sở dữ liệu:")
d.table(["Đối tượng", "Kết quả", "Số đo"],
        [["Giá cổ phiếu" if "stock" in c["check"] else "Giá trị chỉ số", c["status"], c["detail"]] for c in recon],
        [3.2, 1.8, 11.0], f"Đối soát ngày {live['run_at'][:10]}", size=9)

# ====================================================================== 7. application
d.h1("Ứng dụng")
d.p("Ứng dụng có năm phân hệ, giao diện bằng tiếng Việt (giữ nguyên từ khóa SQL, tên đối tượng và mã chứng khoán). Mỗi trang có mục “Màn hình này đọc cơ sở dữ liệu như thế nào” cho biết đối "
    "tượng SQL phía sau. Các ảnh dưới đây chụp từ ứng dụng đang chạy với dữ liệu thật; riêng ảnh nhập tệp và đồng bộ trước–sau chụp trên bản sao tạm "
    "của cơ sở dữ liệu để không ghi vào bản chính.")


def screen(file: str, title: str, text: str):
    d.figure(SHOTS / f"{file}.png", title, 15.6)
    d.p(text)


d.h2("7.1. Tổng quan")
screen("overview", "Trang tổng quan", "Các chỉ tiêu được tính từ bảng gốc: số mã, quan sát, ngày giao dịch, độ phủ, phiên mới nhất và lần đồng bộ "
       "gần nhất; biểu đồ chỉ số, mã tăng giảm mạnh nhất và hiệu suất ngành (`vw_IndustryPerformance`).")
d.h2("7.2. Dữ liệu thị trường")
screen("market-instruments", "Danh mục mã", "Tìm theo mã hoặc tên, lọc theo sàn, ngành, chỉ số, sắp xếp và phân trang; xuất đúng tập đang lọc. "
       "Cuối trang là biểu mẫu thêm mã mới từ nhà cung cấp.")
screen("instrument-fpt", "Chi tiết một mã", "Hồ sơ, tư cách thành viên chỉ số, trạng thái theo dõi và thống kê theo kỳ từ `usp_GetInstrumentSummary`.")
screen("instrument-fpt-chart", "Biểu đồ và lịch sử OHLCV", "Nến và khối lượng theo khoảng ngày; bảng lịch sử từ `fn_PriceHistory` gồm thay đổi và "
       "trung bình 20 phiên.")
screen("market-compare", "So sánh mã", "Chỉ số hóa về 100 tại phiên chung đầu tiên, kết quả của `usp_CompareInstruments`.")
screen("market-statistics", "Thống kê theo kỳ", "Tỷ suất, cao thấp, khối lượng trung bình và độ biến động từ `fn_PeriodStatistics`.")
screen("market-calendar", "Lịch giao dịch", "Ngày có phiên và số mã có dữ liệu, đọc từ `TradingSession`.")
d.h2("7.3. Quản lý dữ liệu")
screen("data-datasets", "Quản lý tập dữ liệu", "Hai tập tách biệt: dữ liệu nhà cung cấp và dữ liệu người dùng.")
screen("import-preview", "Xem trước khi nhập", "Tệp mẫu `import_demo.csv` gồm các dòng thật và bốn bản sao bị làm hỏng cố ý; mỗi dòng bị từ chối "
       "có mã lý do. Chưa có gì được ghi.")
screen("import-abort", "Chế độ Hủy", "Có dòng bị từ chối thì không nạp dòng nào; lô được ghi sổ với trạng thái FAILED kèm lý do.")
screen("import-result", "Kết quả nhập", "Chế độ Bỏ qua (SKIP) nạp dòng hợp lệ trong một transaction và báo số dòng bị loại.")
screen("import-rejects", "Sổ nhập và dòng bị từ chối", "Mọi lần nạp được ghi sổ; dòng bị loại xuất được ra tệp.")
screen("data-export", "Xuất dữ liệu", "CSV, XLSX hoặc JSON theo tập dữ liệu, mã và khoảng ngày; chuỗi giống công thức bảng tính được vô hiệu hóa.")
screen("sync-before", "Trước khi đồng bộ", "Bản sao tạm đã bỏ phiên 18/12/2026 nên phiên mới nhất là 17/12/2026.")
screen("sync-after", "Sau khi đồng bộ", "Bấm Đồng bộ ngay: hệ thống lấy lại 62 dòng từ DNSE, phiên mới nhất trở về 18/12/2026.")
screen("data-sync", "Đồng bộ", "Chạy tay, kiểm tra lại toàn bộ lịch sử, cấu hình tự động, lịch sử các lần chạy và đối chiếu nhà cung cấp.")
screen("data-quality", "Chất lượng dữ liệu", "Phiên thiếu, biến động vượt biên độ, khối lượng bằng 0, giá chờ duyệt, độ phủ từng mã.")
d.h2("7.4. Khám phá cơ sở dữ liệu")
screen("explorer-dailyprice", "Cấu trúc một bảng", "Cột, khóa, khóa dự tuyển, phụ thuộc hàm và giải thích 3NF.")
screen("explorer-constraints", "Ràng buộc, chỉ mục và nội dung", "Định nghĩa đọc trực tiếp từ catalog của SQL Server; nội dung có tìm kiếm và xuất.")
screen("explorer-erd", "ERD và danh sách khóa ngoại", "Bốn sơ đồ khớp với lược đồ đang triển khai.")
d.h2("7.5. Thực hành SQL")
screen("lab-query", "Truy vấn nghiệp vụ", "Văn bản SQL, khái niệm minh họa và tham số.")
screen("lab-query-having", "Truy vấn GROUP BY và HAVING", "Số dòng, thời gian thực thi và nút xuất.")
screen("lab-view", "View", "Định nghĩa, xem trước, lọc và xuất.")
screen("lab-procedure", "Thủ tục", "Thực thi và xem từng tập kết quả.")
screen("lab-function", "Hàm", "Gọi hàm với tham số, xem câu lệnh và định nghĩa.")
screen("lab-transactions", "Transaction và toàn vẹn", "Nút thử gửi thao tác thật đến SQL Server rồi ROLLBACK.")
screen("lab-performance", "So sánh chỉ mục", "Số trang và số dòng đọc lấy từ kế hoạch thực thi thật.")
d.h2("7.6. Liên kết giao diện với SQL")
d.p("Không có nút nào mô phỏng: mỗi thao tác gửi câu lệnh tham số hóa đến SQL Server. API không nhận SQL tự do; tên bảng, cột sắp xếp "
    "và view được đối chiếu với danh sách cho phép; lỗi của SQL Server được dịch thành thông báo tiếng Việt kèm mã yêu cầu để tra log.")

# ====================================================================== 8. testing
d.h1("Kiểm thử và đánh giá")
d.h2("8.1. Kiểm thử tự động")
d.p("Kiểm thử cơ sở dữ liệu chạy trên các CSDL tạm `MarketLab_t_*` do chính bộ test tạo và xóa; dữ liệu giả chỉ tồn tại trong đó.")
d.table(["Bộ kiểm thử", "Đạt / tổng", "Trạng thái"],
        [[name, f"{ok} / {total}", "PASS" if ok == total else "FAIL"] for name, ok, total in TESTS], [10.5, 3.0, 2.5],
        "Kết quả kiểm thử của bản cuối")
d.p("Phạm vi được kiểm: triển khai sạch và chạy lại, từ chối CSDL lạ, script gộp qua `sqlcmd`, mọi ràng buộc, phân quyền, hàm so với "
    "tính tay, 16 truy vấn, chống chèn SQL, đồng bộ lặp lại, lỗi nhà cung cấp, phục hồi lần chạy bỏ dở, đồng thời, nhập CSV/XLSX hợp "
    "lệ và sai, xuất đúng dữ liệu, thao tác trên trình duyệt, hành vi khi mất kết nối CSDL.")
d.h2("8.2. Kiểm chứng trên cơ sở dữ liệu vận hành")
area_vn = {"environment": "Môi trường", "data provenance": "Nguồn gốc", "integrity": "Toàn vẹn", "security": "Bảo mật",
           "coursework": "Học phần", "UI vs SQL": "Giao diện-SQL", "export": "Xuất", "application": "Ứng dụng", "reconciliation": "Đối soát"}
d.table(["Nhóm", "Phép kiểm", "Kết quả"], [[area_vn.get(c["area"], c["area"]), c["check"], c["status"]] for c in live["checks"]],
        [3.0, 11.0, 2.0], f"{len(live['checks'])} phép kiểm trực tiếp, ngày {live['run_at'][:10]}", size=9)
d.h2("8.3. Đối chiếu yêu cầu")
d.p("Bảng sau nối mỗi yêu cầu với mã SQL, đối tượng cơ sở dữ liệu, giao diện, phép kiểm chứng, mục báo cáo và số slide trình bày.")
d.section(landscape=True)
req_vn = ["Ít nhất 6 bảng nghiệp vụ ở 3NF", "PRIMARY KEY", "FOREIGN KEY", "UNIQUE, khóa dự tuyển", "NOT NULL", "DEFAULT", "CHECK",
          "Dữ liệu đủ để kiểm thử", "Ít nhất 10 truy vấn", "INNER, LEFT, RIGHT, FULL OUTER JOIN", "GROUP BY, HAVING, truy vấn con",
          "UNION/INTERSECT/EXCEPT, LIKE, BETWEEN, TOP", "Ít nhất 3 view", "Ít nhất 3 thủ tục", "Ít nhất 2 hàm", "Transaction, xử lý lỗi",
          "Đồng thời, chống trùng", "Trigger toàn vẹn", "Phân quyền tối thiểu", "Chỉ mục, tối ưu", "Script triển khai lại được",
          "Quản lý danh mục mã", "Nhập CSV/XLSX có kiểm tra", "Xuất CSV/XLSX/JSON", "Đồng bộ tự động và thủ công"]
assert len(req_vn) == len(TRACE)
d.table(["Yêu cầu", "SQL / mã nguồn", "Đối tượng", "Giao diện", "Kiểm chứng", "Mục", "Slide"],
        [[vi, row[1], row[2].replace("see query mapping", "Bảng ánh xạ 5.3"), row[3], row[4], row[5], slides]
         for vi, row, slides in zip(req_vn, TRACE, trace_slides())],
        [4.1, 5.2, 4.6, 4.5, 6.0, 1.1, 1.6], "Ma trận truy vết yêu cầu", size=8)
d.section(landscape=False)
d.h2("8.4. Hạn chế")
d.bullets(["Ứng dụng không có đăng nhập người dùng; chỉ nghe trên 127.0.0.1 và dành cho một người dùng cục bộ.",
           "Phụ thuộc hai API công khai không có cam kết dịch vụ; quyền phân phối lại dữ liệu chưa được xác lập.",
           "Dữ liệu cuối phiên, giá điều chỉnh; không lưu sự kiện doanh nghiệp nên không giải thích được từng lần điều chỉnh.",
           "Lịch sử thành phần chỉ số chỉ gồm các ảnh chụp đã ghi.",
           "Chưa có lịch sao lưu tự động và chưa thử tải với khối lượng lớn hơn nhiều bậc."])

# ====================================================================== 9. deployment
d.h1("Triển khai và kết luận")
d.h2("9.1. Triển khai")
d.p("Yêu cầu: Windows, SQL Server 2019 trở lên (đã kiểm thử trên 17.0), xác thực Windows, ODBC Driver 18, uv, Node.js. Một lệnh:")
d.code("pwsh -ExecutionPolicy Bypass -File .\\Start-MarketLab.ps1", 9.5)
d.p("Lệnh kiểm tra phụ thuộc và máy chủ, tạo hoặc nâng cấp CSDL `MarketLab` (không xóa gì), nạp danh mục lần đầu, dựng giao diện, chạy "
    "dịch vụ và worker, kiểm tra sức khỏe và mở http://127.0.0.1:8010. Chỉ dùng SSMS:")
d.code("sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\\sql\\01_deploy_all.sql\n"
       "sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\\sql\\02_populate_genuine_data.sql")
d.h2("9.2. Kết luận")
d.p(f"Nhóm đã xây dựng một cơ sở dữ liệu quan hệ đạt 3NF gồm {len(business)} bảng nghiệp vụ, lưu {vn(facts['observations'])} quan sát "
    "giá thật khớp hoàn toàn với nhà cung cấp tại thời điểm đối soát, với toàn vẹn được bảo đảm trong chính SQL Server và được khai "
    "thác qua ứng dụng web. Bài học chính: đặt quy tắc ở tầng dữ liệu, giữ nguồn gốc của từng dòng, và chỉ khẳng định điều đã đo được.")
d.p("Hướng phát triển: xác thực người dùng, lưu sự kiện doanh nghiệp, sao lưu định kỳ, phân vùng bảng giá khi dữ liệu tăng nhiều.")

heading = d.doc.add_heading("TÀI LIỆU THAM KHẢO", 1)
heading.paragraph_format.page_break_before = True
d.bullets(["Microsoft, “Transact-SQL reference (Database Engine)”, https://learn.microsoft.com/sql/t-sql/language-reference",
           "Microsoft, “sp_getapplock (Transact-SQL)”, https://learn.microsoft.com/sql/relational-databases/system-stored-procedures/sp-getapplock-transact-sql",
           "Microsoft, “Create filtered indexes”, https://learn.microsoft.com/sql/relational-databases/indexes/create-filtered-indexes",
           "FastAPI documentation, https://fastapi.tiangolo.com",
           "React documentation, https://react.dev",
           "Mã nguồn dự án MarketLab (thư mục `marketlab/`): database/, backend/, frontend/, tests/, evidence/."], "List Number")
for paragraph in d.doc.paragraphs[-6:]:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

heading = d.doc.add_heading("PHỤ LỤC", 1)
heading.paragraph_format.page_break_before = True
d.h2("Từ điển dữ liệu (bảng nghiệp vụ)")
d.chapter = "P"
d.tables = 0
for name in business:
    refs = [x for x in f.foreign_keys if x["child"] == name]
    rows = []
    for c in f.columns(name):
        keys = ["PK"] if c["is_pk"] else []
        keys += [f"FK {x['parent'].split('.')[1]}" for x in refs if c["name"] in re.split(r"\W+", x["columns"])]
        rows.append([c["name"], f.type_name(c), "NULL" if c["is_nullable"] else "NOT NULL", ", ".join(keys),
                     (c["default_value"] or "").strip("()")])
    d.table(["Cột", "Kiểu", "Null", "Khóa", "Mặc định"], rows, [4.0, 3.1, 2.1, 4.2, 2.6], name, size=9)

OUT.mkdir(parents=True, exist_ok=True)
target = OUT / "BaoCao_MarketLab.docx"
d.save(target)
print(target)
