"""Build the defense presentation (PPTX, 16:9) from the same evidence as the report, then export PDF with PowerPoint automation.
  uv run --no-project --with python-pptx --with matplotlib python v2/scripts/build_slides.py [--pptx-only]"""
from __future__ import annotations
import subprocess, sys
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Cm, Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_report as R   # data only (module-level loads; build() is not called)

OUT = R.OUT; NAVY = RGBColor(0x1F, 0x2A, 0x44); ACC = RGBColor(0x0B, 0x6E, 0x99); GREY = RGBColor(0x55, 0x5B, 0x66); LIGHT = RGBColor(0xEE, 0xF2, 0xF7); RED = RGBColor(0xB0, 0x30, 0x30)
prs = Presentation(); prs.slide_width = Cm(33.867); prs.slide_height = Cm(19.05)
BLANK = prs.slide_layouts[6]; SLIDES = []

def tb(slide, x, y, w, h, text="", size=18, bold=False, color=NAVY, font="Calibri", align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    s = slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h)); tf = s.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Cm(0.1); tf.margin_top = tf.margin_bottom = Cm(0.05)
    p = tf.paragraphs[0]; p.alignment = align; r = p.add_run(); r.text = text; r.font.size = Pt(size); r.font.bold = bold; r.font.color.rgb = color; r.font.name = font
    return tf

def new(title, n):
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Cm(0.5)); bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
    tb(s, 1.5, 1.0, 30.8, 1.8, title, 30, True)
    tb(s, 1.5, 17.9, 22, 0.8, "MarketLab VN30 V2 — Lương Minh Quân, B24DCKD070 — dữ liệu mô phỏng", 11, color=GREY)
    tb(s, 30.5, 17.9, 2.0, 0.8, str(n), 11, color=GREY, align=PP_ALIGN.RIGHT)
    SLIDES.append(s); return s

def bullets(slide, items, x=1.5, y=3.2, w=30.8, h=13.5, size=20, gap=6):
    tf = slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h)).text_frame; tf.word_wrap = True
    for i, it in enumerate(items):
        lvl = 0
        if isinstance(it, tuple): lvl, it = it
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.space_after = Pt(gap)
        r = p.add_run(); r.text = ("• " if lvl == 0 else "– ") + it; r.font.size = Pt(size - 3 * lvl); r.font.color.rgb = NAVY if lvl == 0 else GREY; r.font.name = "Calibri"
        if lvl: p.level = 1
    return tf

def code(slide, text, x, y, w, h, size=12):
    box = slide.shapes.add_shape(1, Cm(x), Cm(y), Cm(w), Cm(h)); box.fill.solid(); box.fill.fore_color.rgb = LIGHT; box.line.color.rgb = RGBColor(0xC8, 0xD0, 0xDA)
    tf = box.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.TOP; tf.margin_left = tf.margin_right = Cm(0.3)
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = PP_ALIGN.LEFT; r = p.add_run(); r.text = line if line else " "
        r.font.size = Pt(size); r.font.name = "Consolas"; r.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)

def table(slide, header, rows, x, y, w, col_w=None, size=13, row_h=0.9):
    sh = slide.shapes.add_table(len(rows) + 1, len(header), Cm(x), Cm(y), Cm(w), Cm(row_h * (len(rows) + 1))); t = sh.table
    if col_w:
        tot = sum(col_w)
        for i, cw in enumerate(col_w): t.columns[i].width = Cm(w * cw / tot)
    for ci, h in enumerate(header):
        c = t.cell(0, ci); c.text = str(h); c.fill.solid(); c.fill.fore_color.rgb = NAVY
        for p in c.text_frame.paragraphs:
            for r in p.runs: r.font.size = Pt(size); r.font.bold = True; r.font.color.rgb = RGBColor(255, 255, 255); r.font.name = "Calibri"
    for ri, row in enumerate(rows, 1):
        for ci, v in enumerate(row):
            c = t.cell(ri, ci); c.text = "NULL" if v is None else str(v); c.fill.solid(); c.fill.fore_color.rgb = RGBColor(255, 255, 255) if ri % 2 else LIGHT
            for p in c.text_frame.paragraphs:
                for r in p.runs: r.font.size = Pt(size); r.font.color.rgb = NAVY; r.font.name = "Calibri"
    return t

def pic(slide, path, x, y, w=None, h=None):
    return slide.shapes.add_picture(str(path), Cm(x), Cm(y), Cm(w) if w else None, Cm(h) if h else None)

def chart_png() -> Path:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    rows = [("B3 mặt cắt một ngày", R.bench("ALL_INDEXES", "B3"), R.bench("WITHOUT_IX_DailyPrice_Date", "B3")),
            ("B4 cửa sổ 10 phiên", R.bench("ALL_INDEXES", "B4"), R.bench("WITHOUT_IX_DailyPrice_Date", "B4")),
            ("B8 dự báo theo ngày gốc", R.bench("ALL_INDEXES", "B8"), R.bench("WITHOUT_IX_Prediction_Date", "B8")),
            ("B5 đếm dòng theo lô", R.bench("ALL_INDEXES", "B5"), R.bench("WITHOUT_IX_DailyPrice_Batch", "B5"))]
    fig, ax = plt.subplots(figsize=(11.5, 5.6), dpi=170); w = 0.38; xs = range(len(rows))
    ax.bar([i - w / 2 for i in xs], [r[1] for r in rows], w, label="đủ chỉ mục", color="#0B6E99")
    ax.bar([i + w / 2 for i in xs], [r[2] for r in rows], w, label="thiếu chỉ mục nhắm tới", color="#B03030")
    ax.set_yscale("log"); ax.set_ylabel("logical reads (trung vị, thang log)"); ax.set_xticks(list(xs)); ax.set_xticklabels([r[0] for r in rows], fontsize=11)
    for i, r in enumerate(rows):
        ax.text(i - w / 2, r[1] * 1.15, f"{r[1]:,}".replace(",", " "), ha="center", fontsize=11); ax.text(i + w / 2, r[2] * 1.15, f"{r[2]:,}".replace(",", " "), ha="center", fontsize=11)
    ax.legend(fontsize=11); ax.spines[["top", "right"]].set_visible(False); ax.set_ylim(1, 60000); fig.tight_layout()
    import tempfile; p = Path(tempfile.mkdtemp(prefix="ml_chart_")) / "reads.png"; fig.savefig(p); plt.close(fig); return p

def build():
    n = 1
    # 1 title
    s = prs.slides.add_slide(BLANK); SLIDES.append(s)
    bg = s.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height); bg.fill.solid(); bg.fill.fore_color.rgb = NAVY; bg.line.fill.background()
    tb(s, 2.5, 4.5, 29, 3.5, "MarketLab VN30 V2", 54, True, RGBColor(255, 255, 255))
    tb(s, 2.5, 8.2, 29, 3.2, "Cơ sở dữ liệu quan hệ cho dữ liệu thị trường và đánh giá dự báo theo thời điểm", 26, False, RGBColor(0xDC, 0xE6, 0xF2))
    tb(s, 2.5, 13.0, 29, 1.2, "Bài tập lớn môn Cơ sở dữ liệu — PTIT", 18, False, RGBColor(0xDC, 0xE6, 0xF2))
    tb(s, 2.5, 14.3, 29, 1.2, "Lương Minh Quân — B24DCKD070", 18, True, RGBColor(255, 255, 255))
    tb(s, 2.5, 16.3, 29, 1.0, "Dữ liệu trong bài là MÔ PHỎNG; không phải khuyến nghị đầu tư", 13, False, RGBColor(0xF0, 0xC0, 0xC0))
    n += 1
    s = new("Bài toán và đóng góp về quản trị CSDL", n); n += 1
    bullets(s, ["Bài toán: lưu giá, vũ trụ chỉ số theo thời điểm, các lần chạy mô hình và dự báo; đánh giá luôn đúng thời điểm và tái lập được",
                "Kiểm toán V1: 22 vấn đề — 9 tái hiện, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã",
                f"Toàn vẹn nhiều tầng: {R.V2I['foreign keys']} khoá ngoại, {R.V2I['check constraints']} CHECK, {R.V2I['triggers']} trigger set-based, mã lỗi riêng 51xxx",
                "Một định nghĩa đánh giá duy nhất: fn_PredictionEvaluation(@AsOfDate) — không dùng đồng hồ hệ thống; NULL, không phải 0",
                f"{len(R.TESTS)} bản ghi kiểm thử lưu trữ, oracle độc lập bằng Python"], size=24, gap=14)
    s = new("Yêu cầu chức năng, phạm vi và nguồn dữ liệu", n); n += 1
    table(s, ["Nhu cầu", "Cách đáp ứng"], [
        ("Giá của nhiều dataset không trộn lẫn", "Dataset (đơn vị, cơ sở điều chỉnh, quyền) + khoá (DatasetId, StockId, TradeDate)"),
        ("Mã thuộc chỉ số tại ngày D", "IndexMembership theo khoảng hiệu lực + fn_IndexMembersAsOf"),
        ("Dự báo không đổi, chấm đúng thời điểm", "Trigger chặn UPDATE dự báo (51040); fn_PredictionEvaluation"),
        ("Nhập liệu truy vết được", "ImportBatch (SHA-256), ImportReject, PriceCorrectionLog"),
        ("Phân quyền", "3 vai trò; thử bằng EXECUTE AS")], 1.5, 3.4, 30.8, [11, 19], 15, 1.5)
    tb(s, 1.5, 13.4, 30.8, 3.5, "Nguồn dữ liệu: chỉ dữ liệu MÔ PHỎNG (DEMO01–DEMO08). Dữ liệu nghiên cứu thật bị giữ lại: quyền phân phối chưa xác lập. Mười kho nghiên cứu chỉ được đọc ở mức khái niệm — không chép mã hay dữ liệu.", 17, False, RED)
    s = new("Kiến trúc CSDL: V1 → V2 (đo từ sys.*)", n); n += 1
    keys = [("tables (user)", "Bảng"), ("foreign keys", "Khoá ngoại"), ("check constraints", "CHECK"), ("triggers", "Trigger"), ("views", "View"), ("stored procedures", "Thủ tục"), ("functions", "Hàm"), ("database roles (custom)", "Vai trò")]
    table(s, ["Đối tượng", "V1", "V2"], [(l, R.V1[k], R.V2I[k]) for k, l in keys], 1.5, 3.4, 15.5, [8, 3, 3], 15, 1.35)
    bullets(s, ["Lớp: 00 tạo CSDL → 01 bảng → 02 ràng buộc/trigger → 03 dữ liệu → 04 hàm → 05 view → 06 thủ tục → 07 bảo mật → 08 hoàn tất",
                "all_in_one.sql được sinh tự động, kiểm bằng --check",
                "Dấu ấn phiên bản MarketLabSchema=2.0 + MarketLabDeployState=COMPLETE",
                "17 bảng = 16 thực thể + 1 staging; thêm ImportBatch, ImportReject, PriceCorrectionLog"], x=18.0, y=3.4, w=14.3, h=13, size=17, gap=8)
    s = new("ERD vật lý — sinh từ metadata của SQL Server", n); n += 1
    pic(s, R.V2 / "docs/erd/physical_erd.png", 1.5, 3.0, w=22.0)
    tb(s, 24.2, 4.0, 8.2, 10, f"{len(R.META['tables'])} bảng, {len(R.META['fks'])} khoá ngoại.\nKiểm bằng test DOCS-04: cùng bảng, cột, khoá ngoại với CSDL đang chạy.\nNguồn sửa được: logical.mmd, conceptual.mmd.", 16, color=GREY)
    s = new("Lược đồ quan hệ và hạt dữ liệu", n); n += 1
    table(s, ["Bảng", "Một dòng =", "Khoá chính"], [
        ("DailyPrice", "giá một mã, một phiên, một dataset", "(DatasetId, StockId, TradeDate)"),
        ("IndexMembership", "một mã trong một chỉ số, một khoảng", "(IndexId, StockId, ValidFrom)"),
        ("ForecastOrigin", "một ngày gốc của một run", "(RunId, OriginDate)"),
        ("Prediction", "xác suất của một mã tại một gốc của một run", "(RunId, StockId, OriginDate)"),
        ("ImportBatch", "một lần nhập (sổ cái)", "BatchId"),
        ("TradingDay", "một phiên của một dataset", "(DatasetId, TradeDate)")], 1.5, 3.4, 30.8, [6, 14, 10], 15, 1.5)
    tb(s, 1.5, 14.6, 30.8, 3.0, "Thiếu giá = không có dòng (mọi giá NOT NULL), không phải 0.\nTargetDate nằm ở ForecastOrigin vì (RunId, OriginDate) → TargetDate; để ở Prediction là phụ thuộc bộ phận.", 17, color=GREY)
    s = new("Chuẩn hoá: 3NF, và một ngoại lệ BCNF có chủ ý", n); n += 1
    bullets(s, ["Phân tích bằng tay từ phụ thuộc hàm; 1NF, 2NF, 3NF cho từng bảng",
                "DailyPrice: BatchId → DatasetId, BatchId không phải siêu khoá ⇒ vi phạm BCNF (vẫn 3NF)",
                (1, "Giữ có chủ ý: FK ghép (DatasetId, BatchId) → ImportBatch buộc giá và lô cùng dataset bằng khai báo, không cần trigger"),
                "ImportBatch: bộ đếm dẫn xuất — dư thừa có kiểm soát (CHECK + trigger niêm phong 51045)",
                "Ba bảng mới đều có lý do: nhóm dòng, nhóm lặp, lịch sử nhiều lần",
                "Không khẳng định BCNF cho toàn lược đồ"], size=24, gap=14)
    s = new("Khoá và ràng buộc", n); n += 1
    code(s, R.sql_block("01_create_tables.sql", r"CREATE TABLE dbo\.Prediction\(", 14, stop_at_end=True), 1.5, 3.2, 17.5, 9.6, 12)
    bullets(s, [f"{R.V2I['primary keys']} PK, {R.V2I['unique constraints']} UNIQUE, {R.V2I['foreign keys']} FK (NO ACTION, không CASCADE)", f"{R.V2I['check constraints']} CHECK, {R.V2I['default constraints']} DEFAULT",
                "FK ghép: (RunId, OriginDate) → ForecastOrigin", "Quy tắc liên bảng: trigger (Mục 16 báo cáo)"], x=19.8, y=3.2, w=12.5, h=8, size=16, gap=8)
    tb(s, 1.5, 13.6, 30.8, 1.5, "Mã lỗi riêng 51xxx cho từng quy tắc (ERROR_CODES.md); test DOCS-05 kiểm mọi mã đều có tài liệu", 15, color=GREY)
    s = new("Truy vấn SQL: 30 câu, A / B / C", n); n += 1
    code(s, R.Q["Q18"]["sql"].strip(), 1.5, 3.2, 20, 5.8, 12)
    bullets(s, ["Q18 (hiển thị): bẫy NULL của NOT IN", f"Q10 (EXCEPT + CROSS APPLY, dự báo đáng lẽ có nhưng chưa lưu): {len(R.QOUT['Q10'][-1]['rows'])} dòng; V1 trả 0 dòng (so theo StockId toàn cục)", "8 truy vấn V1 có lỗi được sửa", f"Mỗi truy vấn = phép tính Python độc lập ({R.pass_of('QRY')}/{R.gtotal('QRY')} PASS)"], x=22.3, y=3.2, w=10, h=9, size=15, gap=7)
    table(s, R.QOUT["Q18"][-1]["columns"], R.QOUT["Q18"][-1]["rows"], 1.5, 10.2, 12, [3, 5], 14, 1.1)
    tb(s, 14.0, 10.4, 18, 2.5, "Q18: NOT IN trả 0 vì cột con có NULL; NOT EXISTS trả đúng 1.", 16, color=GREY)
    s = new("Hàm và view: một định nghĩa đánh giá duy nhất", n); n += 1
    code(s, R.sql_block("04_functions.sql", r"CREATE OR ALTER FUNCTION dbo\.fn_IndexMembersAsOf", 10), 1.5, 3.0, 20, 5.2, 11)
    table(s, ["#", "Trạng thái", "Ý nghĩa"], [(1, "ASOF_MISSING", "không có AsOfDate"), (2, "NOT_OUT_OF_SAMPLE", "gốc nằm trong mẫu huấn luyện"), (3, "IMMATURE", "đích sau AsOfDate"), (4, "BEYOND_OBSERVED", "đích sau ObservedThrough"),
                                     (5, "MISSING_ORIGIN_PRICE", "thiếu giá gốc"), (6, "MISSING_TARGET_PRICE", "thiếu giá đích"), (7, "ELIGIBLE", "chấm điểm")], 1.5, 8.7, 20, [1, 6, 8], 12, 0.95)
    bullets(s, ["Mỗi dự báo đúng một trạng thái; tổng = số dự báo lưu", "Điểm của dòng không đủ điều kiện là NULL", "Hoà → nhãn 0; p ≥ ngưỡng → 1; log-loss kẹp 1e-12", "6 view, 6 hàm (2 vô hướng, 4 hàm bảng inline)"], x=22.3, y=3.2, w=10, h=13, size=15, gap=8)
    s = new("Thủ tục và trigger", n); n += 1
    code(s, R.sql_block("02_constraints_indexes.sql", r"CREATE OR ALTER TRIGGER dbo\.tr_Prediction_Eligibility", 13), 1.5, 3.2, 19.5, 11.5, 11)
    bullets(s, ["5 thủ tục; hợp đồng giao dịch rõ: tự mở giao dịch hoặc dùng savepoint", "Kiểm trước luật của trigger ⇒ lỗi khả phục hồi", "usp_ImportDailyPrices từ chối giao dịch ngoài (51050): sổ cái FAILED phải bền", f"{R.V2I['triggers']} trigger set-based; UPDATE 17 dòng bị từ chối cả lệnh (INT-21)"], x=21.5, y=3.2, w=10.9, h=12, size=14, gap=8)
    s = new("Giao dịch và đồng thời — đo trên engine, không giả định", n); n += 1
    table(s, ["Tình huống", "Trạng thái sau lỗi", "Test"], [("Lỗi thủ tục, XACT_ABORT OFF, trong TRY…CATCH", "XACT_STATE = 1 (savepoint dùng được)", "PROC-12"), ("THROW từ trigger trong TRY…CATCH", "XACT_STATE = −1 (chỉ ROLLBACK)", "PROC-18"),
                                              ("THROW từ trigger, không TRY…CATCH", "engine rollback cả giao dịch", "PROC-18b"), ("XACT_ABORT ON + lỗi", "−1, savepoint không bao giờ chạy", "PROC-19")], 1.5, 3.4, 30.8, [12, 11, 4], 14, 1.2)
    bullets(s, ["Hai phiên thật; chặn chứng minh bằng sys.dm_exec_requests", "Cùng khoá, giá khác: phiên sau chờ rồi nhận 51012 (CONC-02)", "Deadlock cố ý: một nạn nhân 1205, thử lại thành công (CONC-18)", "Cô lập: dirty read, non-repeatable, phantom đều tái hiện; REPEATABLE READ / SERIALIZABLE / SNAPSHOT như lý thuyết",
                "CONC-20 (nhiều instance, leo thang khoá dưới tải): NOT VERIFIED"], y=10.2, h=7, size=16, gap=6)
    s = new("Bảo mật: ba vai trò, thử bằng EXECUTE AS", n); n += 1
    table(s, ["Vai trò", "Được", "Bị từ chối (thực tế)"], [("ml_data_operator", "nạp qua thủ tục", "đọc/xoá bảng gốc (229), tắt trigger (1088)"), ("ml_research_analyst", "đọc view và hàm đánh giá", "đọc bảng gốc, gọi thủ tục ghi (229)"), ("ml_examiner_readonly", "xem 482 dự báo", "mọi thao tác ghi (229)")], 1.5, 3.4, 30.8, [7, 9, 12], 15, 1.5)
    bullets(s, ["Users WITHOUT LOGIN — không đăng nhập thật, không mật khẩu trong repo", f"Nhóm test SEC: {R.pass_of('SEC')}/{R.gtotal('SEC')} PASS", "Chưa làm: TDE, Row-Level Security, SQL Server Audit"], y=9.5, h=6, size=18, gap=8)
    s = new("Chỉ mục và hiệu năng — số đo thật", n); n += 1
    pic(s, chart_png(), 1.5, 3.0, w=19.5)
    bullets(s, [f"{R.fmt(R.BEN['results']['1m']['info']['price_rows'])} dòng giá, {R.fmt(R.BEN['results']['1m']['info']['prediction_rows'])} dự báo", f"STATISTICS IO, trung vị {R.BEN['reps']} lần, cache ấm, một máy", "Không chứng minh: chi phí ghi của chỉ mục; IX_ModelRun_Model; I/O lạnh", f"B3 với đủ chỉ mục: {R.bench('ALL_INDEXES', 'B3')} logical reads"], x=21.6, y=3.2, w=10.8, h=12, size=14, gap=8)
    s = new("Chất lượng dữ liệu theo thời điểm", n); n += 1
    rows28 = [r for r in R.QOUT["Q28"][-1]["rows"] if r[0] == "SYNTHETIC_DEMO_V2_ALT"]
    table(s, ["Loại ô (dataset 2)", "Số ô"], [(r[1], r[2]) for r in rows28], 1.5, 3.4, 15, [9, 3], 14, 1.2)
    bullets(s, ["Q28: ba loại thiếu — chưa quan sát, không kỳ vọng, thiếu thật", "Chỉ MISSING_IN_UNIVERSE là lỗ hổng dữ liệu", "Thiếu ≠ 0; NULL ba giá trị; NOT IN với NULL (Q18)", "Mỗi giá truy được nguồn: Q25 → ImportBatch (SHA-256)", "9 lý do loại khi nhập; ABORT hoặc SKIP"], x=17.2, y=3.4, w=15, h=12, size=16, gap=8)
    s = new("Đối chiếu giao diện với SQL Server", n); n += 1
    bullets(s, ["React → FastAPI → schema api → 17 bảng lõi",
                "Lớp api thêm 7 view, 8 hàm trả bảng và 1 thủ tục",
                "Tổng quan gọi /v1/overview. Đối chiếu api.vw_Overview với COUNT_BIG(*) trên dbo.DailyPrice.",
                "CSV → SHA-256 → staging → usp_ImportDailyPrices. ABORT hoàn tác giá và lưu đợt FAILED.",
                "Hai user WITHOUT LOGIN, EXECUTE AS và REVERT. HTTP chưa xác thực, chỉ demo cục bộ."], size=22, gap=12)
    integrated = "APP" in R.GRP and "E2E" in R.GRP
    if integrated:
        s = new("Đối chiếu trước và sau khi nhập CSV", n); n += 1
        for x, name, caption in [(1.1,"overview","E2E-01 · Tổng quan trước khi nhập"),
                                 (17.3,"import_ok","E2E-10 · Sổ cái sau khi nhập")]:
            pic(s,R.FINAL/"e2e_screens"/(name+".png"),x,3.3,w=15.4)
            tb(s,x,14.6,15.4,1.8,caption,16,True)
    s = new("Lớp workstation (schema app): ứng dụng quản trị dữ liệu", n); n += 1
    table(s, ["Lớp", "Schema", "Đối tượng"], [("Lõi V2", "dbo, stg", "17 bảng, 6 view, 5 thủ tục, 6 hàm, 15 trigger"),
                                              ("Lớp api", "api", "7 view, 8 hàm trả bảng, 1 thủ tục"),
                                              ("Workstation (bổ sung)", "app", "10 bảng, 14 view, 12 thủ tục, 3 hàm trả bảng, 16 truy vấn")], 1.5, 3.4, 30.8, [7, 4, 19], 15, 1.3)
    bullets(s, ["Không sửa lõi, không sửa schema api — chỉ thêm; cài theo thứ tự, chặn bằng extended property MarketLabWorkstation",
                "Mọi đối tượng app do dbo sở hữu ⇒ chuỗi quyền sở hữu: ml_app_reader / ml_app_operator làm việc mà không có quyền trên bảng gốc",
                "16 truy vấn thư viện (W01–W16) lưu trong app.QueryLibrary; client chỉ gửi QueryId + tham số đã bind, không bao giờ gửi SQL",
                "Khám phá CSDL từ sys.*: bảng, cột, ràng buộc, chỉ mục, khoá ngoại, định nghĩa đối tượng",
                "Màn hình Integrity & transactions chạy thật PK/FK/UNIQUE/NOT NULL/CHECK/DEFAULT/COMMIT/ROLLBACK và báo mã lỗi engine trả về"], y=9.4, h=9, size=18, gap=8)
    s = new("Dữ liệu thị trường thật: nạp, đồng bộ, nhập hai bước", n); n += 1
    bullets(s, ["VNDIRECT public API v4 → marketlab_api/marketdata.py → staging → dbo.usp_ImportDailyPrices → dbo.DailyPrice",
                "Dataset REAL_MARKET_VN30_EOD: 30 mã VN30, OHLCV ngày, giá không điều chỉnh; mọi giá trị đến từ phản hồi nhà cung cấp",
                "Dòng bị SQL Server từ chối (CHECK/OHLC/lịch) ghi vào dbo.ImportReject; không vá dữ liệu",
                "Quyền phân phối chưa xác lập: RightsStatus = PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED; trigger tr_ModelRun_Guard cấm gắn mô hình vào dataset REAL_MARKET",
                "Worker nền đọc app.vw_SyncStatus, ghi nhịp tim vào app.WorkerHeartbeat; chỉ mục lọc UX_SyncRun_Active bảo đảm một lần chạy mỗi dataset",
                "usp_StartSyncRun tự đóng lần chạy RUNNING treo quá 30 phút thành FAILED rồi mở lần mới (lần thứ hai bị từ chối 53018)",
                "Nhập hai bước: preview (app.usp_PreviewImport, chưa ghi giá) → confirm (dbo.usp_ImportDailyPrices); token một lần, hạn 2 giờ",
                "Xuất CSV/XLSX/JSON từ chính thủ tục đọc; ô bắt đầu bằng = + - @ được vô hiệu hoá"], size=19, gap=10)
    s = new("Kết quả kiểm thử tích hợp" if integrated else "Kiểm thử theo bằng chứng lưu trữ", n); n += 1
    grp = [(g, R.GRP[g]["PASS"], ", ".join(f"{R.GRP[g][st]} {st}" for st in R.GRP[g] if st != "PASS") or "—") for g in ["DEP", "INT", "EVAL", "PROC", "IMP", "SEC", "CONC", "MIG", "QRY", "DEMO", "COMPAT", "APP", "E2E", "WS", "DOCS"] if g in R.GRP]
    table(s, ["Nhóm", "PASS", "Khác"], grp, 1.5, 3.2, 17, [4, 3, 8], 12, 0.80)
    bullets(s, [f"Commit {R.SHA} • {len(R.TESTS)} bản ghi: " + ", ".join(f"{R.TOT[k]} {k}" for k in ["PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE"] if R.TOT[k]),
                f"44 test V1 chạy nguyên văn: {R.COMPAT_UNCHANGED} PASS, {R.COMPAT_NA} NOT APPLICABLE có giải thích",
                f"SQL Server {R.ENG}; commit {R.SHA}", "Demo SSMS: integrity · SQL phức tạp · giao dịch · đúng thời điểm · hai cửa sổ"], x=19.2, y=3.2, w=13.2, h=13, size=15, gap=8)
    s = new("Hạn chế — nói trước khi được hỏi", n); n += 1
    bullets(s, [f"Một instance, một phiên bản engine ({R.ENG}); phiên bản khác: NOT VERIFIED", "Dữ liệu mô phỏng; không kết luận về thị trường; không phải khuyến nghị đầu tư",
                "Đồng thời: cuộc đua lặp 8 lần chứng minh bất biến, không đo thông lượng; leo thang khoá: NOT VERIFIED",
                "Benchmark cache ấm; chi phí ghi của chỉ mục không kết luận", "Phục hồi dữ liệu không được kiểm thử trong đợt này",
                "Chuẩn hoá bằng tay; DailyPrice là ngoại lệ BCNF có chủ ý", "Nâng cấp từ lược đồ 12 bảng: chưa kiểm thử"], size=23, gap=12)
    s = new("Kết luận", n); n += 1
    bullets(s, ["Một CSDL T-SQL có thể bảo vệ được: thiết kế có lý do, toàn vẹn bằng ràng buộc/trigger, giao dịch đã đo trên engine", "Đúng đắn theo thời điểm: AsOfDate tường minh, universe theo thời điểm, NULL thay vì 0",
                f"Mọi con số có bằng chứng: {len(R.TESTS)} bản ghi kiểm thử, benchmark, kết quả truy vấn thực", "Giới hạn được công khai; những gì chưa kiểm chứng được ghi NOT VERIFIED", "Cảm ơn thầy/cô và các bạn đã lắng nghe — xin mời đặt câu hỏi"], size=25, gap=16)

def main():
    SLD = R.V2 / "slides"; SLD.mkdir(exist_ok=True); build()
    cp = prs.core_properties; cp.author = "Lương Minh Quân — B24DCKD070"; cp.last_modified_by = cp.author; cp.title = "MarketLab VN30 V2 — bài trình bày bảo vệ môn Cơ sở dữ liệu"; cp.comments = "Dữ liệu mô phỏng; không phải khuyến nghị đầu tư"
    pptx = SLD / "TRINH_BAY_MarketLab_V2.pptx"; prs.save(str(pptx)); print("pptx", pptx.stat().st_size, "slides", len(SLIDES))
    if "--pptx-only" in sys.argv: return
    pdf = pptx.with_suffix(".pdf")
    ps = f"""$ErrorActionPreference='Stop'; $p=New-Object -ComObject PowerPoint.Application
try {{ $d=$p.Presentations.Open('{pptx}',$true,$false,$false); $d.SaveAs('{pdf}',32); $d.Close() }} finally {{ $p.Quit() }}"""
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True); print("pdf", pdf.stat().st_size)

if __name__ == "__main__":
    main()
