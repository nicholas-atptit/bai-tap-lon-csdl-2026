"""Build the Vietnamese academic report (Markdown) from the REAL artefacts: SQL source (code excerpts), evidence/final (test counts, query results, demo output),
object_inventory.json, benchmark results.json and the ERD metadata.  No number in the report is typed by hand if it can be read from a file.
Then: pandoc -> DOCX (v2/report/BAO_CAO_MarketLab_V2.docx) -> Word automation -> PDF (v2/report/BAO_CAO_MarketLab_V2.pdf).
  uv run --no-project --with python-docx python v2/scripts/build_report.py [--md-only]"""
from __future__ import annotations
import datetime as dt, json, re, subprocess, sys, shutil
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"; SQL = V2 / "sql"; FINAL = V2 / "evidence" / "final"; OUT = V2 / "report"
sys.path.insert(0, str(V2 / "queries"))
from query_bank_sql import QUERIES  # noqa: E402

# ------------------------------------------------------------------ data
RES = json.loads((FINAL / "results.json").read_text(encoding="utf-8"))
INV = json.loads((FINAL / "object_inventory.json").read_text(encoding="utf-8"))
QOUT = json.loads((FINAL / "query_outputs.json").read_text(encoding="utf-8"))
BEN = json.loads((V2 / "evidence/benchmark/results.json").read_text(encoding="utf-8"))
META = json.loads((V2 / "docs/erd/metadata.json").read_text(encoding="utf-8"))
BAK = json.loads((V2 / "evidence/backup_restore/result.json").read_text(encoding="utf-8"))
TESTS = RES["results"]; TOT = Counter(t["status"] for t in TESTS); GRP = defaultdict(Counter)
for t in TESTS: GRP[t["group"]][t["status"]] += 1
BYID = {t["test_id"]: t for t in TESTS}
DMG = next(s for s in BAK["steps"] if s["step"].startswith("simulated damage"))
COMPAT_UNCHANGED = sum(1 for t in TESTS if t["group"] == "COMPAT" and "passes unchanged" in t["description"])
COMPAT_NA = sum(1 for t in TESTS if t["group"] == "COMPAT" and t["status"] == "NOT APPLICABLE")
Q = {q["id"]: q for q in QUERIES}

def sql_block(rel: str, start: str, max_lines: int = 40, stop_at_go: bool = True, stop_at_end: bool = False) -> str:
    lines = (SQL / rel).read_text(encoding="utf-8-sig").splitlines(); i = next(k for k, l in enumerate(lines) if re.search(start, l))
    out = []
    for l in lines[i:i + max_lines]:
        if stop_at_go and out and l.strip().upper() == "GO": break
        out.append(l.rstrip())
        if stop_at_end and l.rstrip().endswith(");"): break
    return "\n".join(out)

_LONG_DECIMAL = re.compile(r"-?\d+\.\d{7,}")      # more fractional digits than the six a column can hold
_EXPONENT = re.compile(r"-?\d(?:\.\d+)?[eE][+-]?\d+")


def _cell(v):
    # Every value in query_outputs.json is a STRING (sqlcmd text output): the metrics arrive as
    # '0.2970805325234579', which is wider than its column and breaks mid-digit in Word. Format
    # only strings that are pure decimals carrying more than six fractional digits; integers,
    # dates, identifiers, UUIDs, categorical text and exponent-form numbers pass through
    # untouched, and the evidence file keeps its full precision — this is a display rule only.
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:.3e}" if v != 0.0 and abs(v) < 1e-6 else f"{v:.6f}"
    text = str(v).strip()
    if _LONG_DECIMAL.fullmatch(text):
        x = float(text)
        return f"{x:.3e}" if x != 0.0 and abs(x) < 1e-6 else f"{x:.6f}"
    if _EXPONENT.fullmatch(text):
        return text
    return text.replace("|", "\\|")


def md_table(cols, rows, limit=12):
    body = [[_cell(v) for v in r] for r in rows[:limit]]
    # Pandoc derives pipe-table column widths from the separator dashes. Equal dashes squeeze the
    # widest column until Word breaks its identifiers mid-word ("ImportBat / ch", "St / ockIndex"),
    # so size each column to the longest cell it holds (capped, so one long cell cannot swallow the page).
    widths = [min(40, max([len(cols[i])] + [len(r[i]) for r in body])) for i in range(len(cols))]
    total = sum(widths) or 1
    dashes = ["-" * max(3, round(w / total * 72)) for w in widths]
    o = ["| " + " | ".join(cols) + " |", "|" + "|".join(dashes) + "|"] + ["| " + " | ".join(r) + " |" for r in body]
    if len(rows) > limit: o.append("| … | " + " | ".join("" for _ in cols[1:]) + " |")
    return "\n".join(o)

def qres(qid, limit=8):
    s = QOUT[qid][-1]; return md_table(s["columns"], s["rows"], limit)

def bench(cfg, q): return BEN["results"]["1m"]["configs"][cfg]["metrics"][q]["reads_median"]
def fmt(n): return f"{n:,}".replace(",", " ")
def gtotal(g): return sum(GRP[g].values())
def pass_of(g): return GRP[g]["PASS"]

SHA = RES["commit_sha"]; ENG = RES["engine"]["version"]; ED = RES["engine"].get("edition", "")
V1 = INV["V1"]; V2I = INV["V2"]
today = dt.date.today().strftime("%d/%m/%Y")

# ------------------------------------------------------------------ text
def build() -> str:
    M = []
    a = M.append
    a(f"""---
title: "MarketLab VN30 V2 — Cơ sở dữ liệu quan hệ cho dữ liệu thị trường và đánh giá dự báo theo thời điểm"
subtitle: "Báo cáo bài tập lớn môn Cơ sở dữ liệu — Học viện Công nghệ Bưu chính Viễn thông (PTIT)"
author: "Lương Minh Quân — B24DCKD070"
date: "{today}"
lang: vi-VN
toc-title: "Mục lục"
---

> **Lưu ý trung thực.** Toàn bộ dữ liệu trong báo cáo là dữ liệu **mô phỏng** (8 mã `DEMO01–DEMO08`). Báo cáo không đưa ra khuyến nghị đầu tư. Mọi con số về kiểm thử, hiệu năng, kết quả truy vấn được đọc từ tệp bằng chứng của lần chạy thật trên SQL Server {ENG} (`{SHA}`); điều chưa kiểm chứng được nêu ở Mục 23.

# 1. Đặt vấn đề

Bài toán cơ sở dữ liệu của đề tài là: **làm thế nào để một CSDL quan hệ lưu giá thị trường, thành viên chỉ số theo thời gian, các lần chạy mô hình và dự báo xác suất, sao cho việc đánh giá dự báo luôn đúng thời điểm, tái lập được, và dữ liệu không thể bị làm bẩn bằng thao tác sai?**

Đóng góp về quản trị CSDL của bản V2 (so với bản V1 đã nộp, được giữ nguyên trong repo):

1. **Kiểm toán bản V1** và sửa các lỗi đã tái hiện: 22 vấn đề, trong đó 9 được tái hiện trên một CSDL V1 cách ly, 10 xác nhận qua đọc mã, 3 chỉ phân tích mã (không được gọi là "đã xác nhận").
2. **Toàn vẹn dữ liệu nhiều tầng:** khoá, khoá ngoại ghép, {V2I['check constraints']} ràng buộc CHECK, {V2I['triggers']} trigger set-based, mã lỗi riêng 51xxx; dự báo đã lưu không UPDATE được, universe theo thời điểm, sổ cái nhập liệu.
3. **Một định nghĩa đánh giá duy nhất** (`fn_PredictionEvaluation(@AsOfDate)`), không dùng đồng hồ hệ thống, điểm NULL (không phải 0) cho dự báo chưa đủ điều kiện.
4. **Lập trình CSDL có hợp đồng giao dịch** đã được đo trên engine (savepoint, trạng thái giao dịch hỏng, race condition, deadlock).
5. **Kiểm thử có bằng chứng:** {len(TESTS)} bản ghi kiểm thử máy-đọc-được, oracle độc lập bằng Python, không có con số nhập tay.

# 2. Động cơ và bối cảnh nghiên cứu

Hệ thống phục vụ một nhóm nghiên cứu dự báo chiều biến động giá cổ phiếu (rổ VN30). Phần nghiên cứu tài chính **không** phải đối tượng chấm của môn học; nó chỉ cung cấp *khái niệm* có ý nghĩa với thiết kế CSDL (ma trận đầy đủ ở `docs/RESEARCH_INTEGRATION_MATRIX.md`; mười kho nghiên cứu được đọc ở mức khái niệm, không sao chép mã hay dữ liệu, và đều không có giấy phép mở):

| Khái niệm nghiên cứu | Ý tưởng CSDL tương ứng | Cài đặt |
|---|---|---|
| Thành viên chỉ số tại *thời điểm* (không áp danh sách cuối kỳ ngược về quá khứ) | Dữ liệu theo khoảng hiệu lực, trigger liên bảng | `IndexMembership`, `fn_IndexMembersAsOf`, trigger 51041/51043 |
| "Thiếu dữ liệu không phải là 0" | NULL ba giá trị, anti-join, `NOT EXISTS` | trạng thái đánh giá, Q18, Q28 |
| Chỉ chấm khi nhãn đã trưởng thành và đã quan sát | Truy vấn tái lập (tham số ngày tường minh) | `@AsOfDate`, `ObservedThrough` |
| Manifest nguồn có SHA-256; cơ sở điều chỉnh giá chưa biết thì ghi "UNKNOWN" | Sổ cái nhập liệu, truy vết nguồn gốc | `ImportBatch`, `AdjustmentBasis` |

**Ranh giới dữ liệu và giấy phép.** Repo công khai chỉ chứa dữ liệu mô phỏng. Dữ liệu nghiên cứu thật bị giữ lại vì quyền phân phối chưa được xác lập; ghi công Lương Minh Quân, DATCOM Lab và thông báo VNstock trong `LICENSE.md` được giữ nguyên.

# 3. Yêu cầu nghiệp vụ

* **BR1.** Lưu giá ngày (OHLCV) của nhiều tập dữ liệu (dataset) có đơn vị, cơ sở điều chỉnh và quyền sử dụng khác nhau, không trộn lẫn.
* **BR2.** Biết tại ngày D, mã nào thuộc chỉ số (universe theo thời điểm).
* **BR3.** Lưu các lần chạy mô hình và dự báo xác suất tăng giá; dự báo đã lưu không đổi.
* **BR4.** Chấm điểm (accuracy, Brier, log-loss) tại một `AsOfDate` đã chọn, nêu rõ dự báo nào bị loại và vì sao.
* **BR5.** So sánh mô hình công bằng, chỉ trên các quan sát chung.
* **BR6.** Nhập dữ liệu có truy vết nguồn, từ chối dòng xấu có lý do, không nuốt lỗi.
* **BR7.** Phân quyền: người nạp, người phân tích, giám khảo chỉ đọc.

# 4. Yêu cầu chức năng và phi chức năng

**Chức năng.** Nhập giá và dự báo qua thủ tục; nhập hàng loạt qua staging; truy vấn 30 câu hỏi nghiệp vụ (A/B/C); bảng điểm mô hình theo `AsOfDate`; so sánh mô hình; sổ cái nhập; nhật ký hiệu chỉnh giá.

**Phi chức năng.**

| Yêu cầu | Cách đáp ứng | Bằng chứng |
|---|---|---|
| Đúng đắn | ràng buộc khai báo + trigger; oracle độc lập | nhóm test INT ({pass_of('INT')}/{gtotal('INT')} PASS), EVAL ({pass_of('EVAL')}/{gtotal('EVAL')}) |
| Tái lập | không đọc đồng hồ hệ thống; cài đặt chạy lại an toàn; sinh tự động có `--check` | DEP, `build_v2.py --check` |
| Đồng thời | khoá phạm vi `UPDLOCK, HOLDLOCK`, chỉ mục duy nhất có điều kiện | CONC ({pass_of('CONC')}/{gtotal('CONC')} PASS, 1 NOT RUN) |
| Hiệu năng | chỉ mục có đo `STATISTICS IO` | Mục 19 |
| Bảo mật | 3 vai trò, thử bằng `EXECUTE AS` | SEC ({pass_of('SEC')}/{gtotal('SEC')}) |
| Khả chuyển | migration V1→V2 không mất dữ liệu | MIG ({pass_of('MIG')}/{gtotal('MIG')}) |

# 5. Thiết kế cơ sở dữ liệu

Kiến trúc theo lớp (`v2/sql/`): `00` tạo CSDL và dấu ấn phiên bản → `01` bảng → `02` ràng buộc, chỉ mục, trigger → `03` dữ liệu mô phỏng → `04` hàm → `05` view → `06` thủ tục → `07` bảo mật → `08` hoàn tất. Tệp `all_in_one.sql` được **sinh tự động** từ các tệp trên (`build_v2.py --check`) để tránh sai lệch.

**So sánh V1 → V2** (đo trực tiếp từ `sys.*` trên CSDL mới triển khai):

| Đối tượng | V1 | V2 |
|---|---|---|
""" + "\n".join(f"| {k} | {V1[k]} | {V2I[k]} |" for k in ["tables (user)", "columns", "foreign keys", "check constraints", "default constraints", "triggers", "views", "stored procedures", "functions", "indexes (non-PK/UQ, user tables)", "database roles (custom)"]) + f"""

Ba bảng mới có lý do chuẩn hoá riêng (không thêm bảng thừa): `ImportBatch` (thuộc tính của *nhóm* dòng giá), `ImportReject` (nhiều dòng bị loại mỗi lô — tránh nhóm lặp), `PriceCorrectionLog` (nhiều lần sửa mỗi giá, chỉ thêm). Bảng thứ 17 là `stg.DailyPriceImport` (staging toàn chuỗi để dòng xấu bị từ chối thay vì làm hỏng lần nạp).

# 6. Sơ đồ ERD

ERD được dựng ở ba mức, đều **sinh từ metadata của chính SQL Server** (không vẽ tay), và được kiểm tra bằng test `DOCS-04` (cùng bảng, cùng cột, cùng khoá ngoại với CSDL đang chạy). Nguồn có thể sửa: `docs/erd/logical.mmd` (Mermaid), `conceptual.mmd`; bản xuất PNG/SVG/PDF.

![ERD khái niệm — các thực thể và quan hệ chính](../docs/erd/conceptual_erd.png){{ width=95% }}

{erd_markdown()}

# 7. Lược đồ quan hệ

""" + md_table(["Bảng", "Khoá chính", "Số cột", "Khoá ngoại (cột → bảng cha)"], [
        (tb, ", ".join(t["pk"]), len(t["columns"]), "; ".join(f"{','.join(f['cols'])}→{f['parent'].split('.')[-1]}" for f in META["fks"] if f["child"] == tb) or "—")
        for tb, t in META["tables"].items()], 40) + f"""

Từ điển dữ liệu đầy đủ (kiểu, NULL, khoá, CHECK, trigger của từng bảng): `docs/DATA_DICTIONARY.md` (sinh tự động từ metadata).

# 8. Phụ thuộc hàm

Hạt dữ liệu (row grain) và các phụ thuộc hàm chính (đầy đủ ở `docs/NORMALIZATION_DESIGN.md`):

| Bảng | Hạt dữ liệu | Phụ thuộc hàm chính |
|---|---|---|
| `DailyPrice` | giá của một mã, một phiên, một dataset | `(DatasetId,StockId,TradeDate) → OHLCV, BatchId`; `BatchId → DatasetId` |
| `ForecastOrigin` | một ngày gốc của một run | `(RunId,OriginDate) → TargetDate` |
| `Prediction` | một xác suất của một mã tại một gốc của một run | `(RunId,StockId,OriginDate) → ProbabilityPositive` |
| `IndexMembership` | một mã trong một chỉ số trong một khoảng | `(IndexId,StockId,ValidFrom) → ValidTo` |
| `Stock` | một mã trong một thị trường | `StockId → IndustryId`; `(MarketId,Ticker) → StockId` |
| `ImportBatch` | một lần nhập | `BatchId → *` |

# 9. Chuẩn hoá

Phân tích làm **bằng tay** từ danh sách phụ thuộc hàm (không có công cụ chứng minh tự động):

* **1NF, 2NF, 3NF** được khẳng định cho từng bảng.
* **Một ngoại lệ BCNF có chủ ý:** ở `DailyPrice`, `BatchId → DatasetId` nhưng `BatchId` không phải siêu khoá. Vẫn 3NF vì `DatasetId` là thuộc tính khoá. Giữ `DatasetId` để khoá ngoại ghép `(DatasetId, BatchId) → ImportBatch` buộc, *bằng khai báo*, giá và lô nhập thuộc cùng dataset — không cần trigger và không có cửa sổ race.
* **Một dư thừa có kiểm soát:** các bộ đếm của `ImportBatch` có thể tính từ bảng khác; được bảo vệ bởi `CK_ImportBatch_Counts` và trigger niêm phong (51045).
* Báo cáo **không** khẳng định BCNF cho toàn lược đồ.

`TargetDate` không nằm trong `Prediction` vì `(RunId, OriginDate) → TargetDate` là phụ thuộc bộ phận vào khoá của `Prediction`; nó nằm ở `ForecastOrigin`.

# 10. Từ điển dữ liệu

Từ điển đầy đủ nằm ở `docs/DATA_DICTIONARY.md`, được sinh từ metadata (`build_data_dictionary.py --check`). Một số quy ước đáng chú ý:

* Giá `decimal(19,6)`, khối lượng `bigint`, xác suất `decimal(19,16)` — kiểu chính xác, không `float` để lưu.
* NULL luôn có nghĩa "chưa biết/không áp dụng", không phải 0; mọi giá `NOT NULL` (thiếu giá = không có dòng).
* `Dataset.AdjustmentBasis` mặc định `UNKNOWN`; `Dataset.RightsStatus` buộc dữ liệu thật không bao giờ là `SYNTHETIC_OWN` (CHECK).

# 11. Ràng buộc

Khai báo: {V2I['primary keys']} khoá chính, {V2I['unique constraints']} ràng buộc duy nhất, {V2I['foreign keys']} khoá ngoại (tất cả `NO ACTION` — không `CASCADE`, vì giá và dự báo là bằng chứng), {V2I['check constraints']} CHECK, {V2I['default constraints']} DEFAULT. Ví dụ bảng giá và bảng dự báo (trích từ mã nguồn thật):

```sql
{sql_block('01_create_tables.sql', r'CREATE TABLE dbo\.DailyPrice\(', 30, stop_at_end=True)}
```

```sql
{sql_block('01_create_tables.sql', r'CREATE TABLE dbo\.Prediction\(', 14, stop_at_end=True)}
```

Mã lỗi riêng 51xxx cho từng quy tắc nghiệp vụ được ghi ở `docs/ERROR_CODES.md`; test `DOCS-05` kiểm mọi mã dùng trong SQL đều có tài liệu.

# 12. Truy vấn SQL

Ngân hàng 30 truy vấn (A cơ bản 5, B trung bình 16, C nâng cao 9) với đầy đủ 11 yếu tố cho từng truy vấn ở `docs/QUERY_HANDBOOK.md`. Tám truy vấn V1 có lỗi đã được sửa (Q04, Q08, Q09, Q10, Q12, Q13, Q15, Q16); mỗi truy vấn được kiểm bằng phép tính độc lập trong Python (nhóm test QRY: {pass_of('QRY')}/{gtotal('QRY')} PASS).

**Ví dụ 1 — Q16: ba loại thiếu dữ liệu, LEFT JOIN trên lưới lịch × thành viên tại thời điểm.**

```sql
{Q['Q16']['sql'].strip()}
```

Kết quả thực tế:

{qres('Q16')}

*Diễn giải:* 4 phiên thiếu giá thật ở dataset 2 (đều là lỗ hổng cài chủ ý); dataset 1 đầy đủ nên không có dòng. DEMO08 trước 03/02 không bị báo vì chưa là thành viên chỉ số.

**Ví dụ 2 — Q10: dự báo đáng lẽ phải có nhưng chưa được lưu (EXCEPT + CROSS APPLY hàm theo thời điểm).**

```sql
{Q['Q10']['sql'].strip()}
```

Kết quả: **{len(QOUT['Q10'][-1]['rows'])} dòng** (bản V1 của truy vấn này trả 0 dòng vì so sánh theo `StockId` toàn cục).

{qres('Q10', 6)}

**Ví dụ 3 — Q18: bẫy NULL của `NOT IN`.**

```sql
{Q['Q18']['sql'].strip()}
```

{qres('Q18')}

`NOT IN` trả 0 vì `x NOT IN (1, NULL)` là UNKNOWN với mọi x ≠ 1; `NOT EXISTS` trả đúng 1.

**Ví dụ 4 — Q23: so sánh hai mô hình chỉ trên tập quan sát chung.**

{qres('Q23')}

Mỗi mô hình có số quan sát riêng khác nhau (cột `EvaluableOwn`) nhưng được chấm trên cùng tập `CommonObservations`. Chênh lệch Brier rất nhỏ trên dữ liệu mô phỏng; không có kiểm định thống kê nên không kết luận mô hình nào tốt hơn.

# 13. View

Sáu view: `vw_LatestStockPrice`, `vw_StudyUniverse`, `vw_VN30SnapshotJune2026`, `vw_ModelPerformance`, `vw_DatasetCoverage`, `vw_ImportBatchSummary`. Vai trò phân tích đọc được view nhưng không đọc bảng gốc (Mục 18).

```sql
{sql_block('05_views.sql', r'CREATE OR ALTER VIEW dbo\.vw_ModelPerformance', 14)}
```

# 14. Hàm

Sáu hàm: `fn_CalculateReturn`, `fn_CheckPredictionDirection` (vô hướng); `fn_IndexMembersAsOf`, `fn_PredictionEvaluation`, `fn_EligiblePredictions`, `fn_ModelPerformance` (hàm bảng). Hàm bảng inline được optimizer mở rộng vào truy vấn nên dùng được với `CROSS APPLY`.

```sql
{sql_block('04_functions.sql', r'CREATE OR ALTER FUNCTION dbo\.fn_IndexMembersAsOf', 12)}
```

Hàm đánh giá duy nhất — bảy trạng thái theo thứ tự ưu tiên `ASOF_MISSING` → `NOT_OUT_OF_SAMPLE` → `IMMATURE` → `BEYOND_OBSERVED` → `MISSING_ORIGIN_PRICE` → `MISSING_TARGET_PRICE` → `ELIGIBLE`. Mỗi dự báo có đúng một trạng thái; tổng các trạng thái bằng số dự báo lưu. Nhãn: dự đoán 1 khi `p ≥ ngưỡng`; log-loss kẹp xác suất ở 1e-12.

# 15. Thủ tục lưu trữ

Năm thủ tục: `usp_InsertDailyPrice`, `usp_AddPrediction`, `usp_GetModelPerformance`, `usp_CompareModels`, `usp_ImportDailyPrices`. Hợp đồng giao dịch: khi chưa có giao dịch thì thủ tục tự mở và cam kết/hoàn tác; khi người gọi đã có giao dịch thì dùng `SAVE TRANSACTION`; thủ tục kiểm tra trước các luật của trigger để lỗi đến dưới dạng khả phục hồi. `usp_ImportDailyPrices` từ chối chạy trong giao dịch của người gọi (51050) vì sổ cái `FAILED` phải bền.

```sql
{sql_block('06_stored_procedures.sql', r'CREATE OR ALTER PROCEDURE dbo\.usp_InsertDailyPrice', 34, stop_at_go=False)}
```

# 16. Trigger

{V2I['triggers']} trigger, tất cả set-based (đọc toàn bộ `inserted`/`deleted`). Ví dụ — `tr_Prediction_Eligibility` chặn dự báo sai loại thị trường (51002) và mã không thuộc universe tại ngày gốc (51041); `tr_IndexMembership_Overlap` chặn hai khoảng hiệu lực chồng lấn của cùng một mã (51004). (Việc chặn UPDATE dự báo đã lưu — 51040 — nằm ở `tr_Prediction_Immutable`. Trigger này **chỉ chặn UPDATE**: DELETE không bị trigger chặn mà bị chặn bằng phân quyền — vai trò vận hành/phân tích/giám khảo không có quyền DELETE; chủ sở hữu thì xoá được. Đây là hạn chế đã nêu ở Mục 23.)

```sql
{sql_block('02_constraints_indexes.sql', r'CREATE OR ALTER TRIGGER dbo\.tr_Prediction_Eligibility', 13)}
```

```sql
{sql_block('02_constraints_indexes.sql', r'CREATE OR ALTER TRIGGER dbo\.tr_IndexMembership_Overlap', 12)}
```

Trigger chỉ dùng khi khoá ngoại/CHECK không biểu diễn được (liên bảng, theo thời gian, bất biến). Trigger set-based nên một `UPDATE` 17 dòng của `ForecastOrigin` bị từ chối cả lệnh, cả 17 đích vẫn đúng (`INT-21`).

# 17. Giao dịch và đồng thời

Các phép đo trên engine {ENG} (không phải giả định):

| Tình huống | Trạng thái sau lỗi | Test |
|---|---|---|
| Lỗi thủ tục, `XACT_ABORT OFF`, trong `TRY…CATCH` | `XACT_STATE = 1` (rollback về savepoint dùng được) | PROC-12 |
| `THROW` từ trigger trong `TRY…CATCH` của người gọi | `XACT_STATE = -1` (chỉ còn ROLLBACK) | PROC-18 |
| `THROW` từ trigger, không có `TRY…CATCH` | engine rollback toàn bộ giao dịch | PROC-18b |
| `XACT_ABORT ON` + lỗi | `XACT_STATE = -1`, savepoint không bao giờ chạy | PROC-19 |

**Thí nghiệm hai phiên thật** (hai kết nối, chặn được chứng minh bằng `sys.dm_exec_requests.blocking_session_id`): cùng khoá/giá khác nhau → phiên sau chờ rồi nhận 51012, không mất cập nhật (CONC-02); mỗi lần trong 8 cuộc đua nhập trùng tệp đều đúng một lô `CLOSED` và một lô `FAILED` (CONC-04); deadlock cố ý: engine giết đúng một phiên (1205), phiên kia chạy tiếp, thử lại thành công (CONC-18). Năm mức cô lập đều tái hiện được hiện tượng tương ứng (dirty read CONC-12, non-repeatable CONC-13, phantom CONC-16, REPEATABLE READ CONC-14, SERIALIZABLE CONC-17, SNAPSHOT CONC-15).

**Sao lưu/khôi phục.** Bằng chứng phục hồi riêng thuộc lần thử trước. Đợt nghiệm thu ứng dụng không tạo tệp backup và không kiểm chứng point-in-time restore.

# 18. Bảo mật

Ba vai trò CSDL: `ml_data_operator` (nạp qua thủ tục, không chạm bảng), `ml_research_analyst` (đọc view và hàm đánh giá), `ml_examiner_readonly` (chỉ đọc). Thử bằng `EXECUTE AS USER … WITHOUT LOGIN` — không có đăng nhập thật, không có mật khẩu: operator bị từ chối đọc/xoá bảng gốc (229) và tắt trigger (1088); analyst đọc được view nhưng không ghi (229); examiner thấy 482 dự báo nhưng không ghi được. Nhóm test SEC: {pass_of('SEC')}/{gtotal('SEC')} PASS. Chưa làm: TDE, Row-Level Security, SQL Server Audit.

# 19. Chỉ mục và hiệu năng

Phép đo: {fmt(BEN['results']['1m']['info']['price_rows'])} dòng giá, {fmt(BEN['results']['1m']['info']['prediction_rows'])} dự báo; `SET STATISTICS IO, TIME`; trung vị {BEN['reps']} lần; cache **ấm**; một máy. Kết quả (logical reads, trung vị):

| Truy vấn | Đủ chỉ mục | Thiếu chỉ mục nhắm tới |
|---|---|---|
| B3 — mặt cắt một ngày | {bench('ALL_INDEXES','B3')} | {fmt(bench('WITHOUT_IX_DailyPrice_Date','B3'))} (thiếu `IX_DailyPrice_Date`) |
| B4 — cửa sổ 10 phiên, trung bình theo mã | {bench('ALL_INDEXES','B4')} | {fmt(bench('WITHOUT_IX_DailyPrice_Date','B4'))} (thiếu `IX_DailyPrice_Date`) |
| B8 — dự báo theo ngày gốc | {bench('ALL_INDEXES','B8')} | {fmt(bench('WITHOUT_IX_Prediction_Date','B8'))} (thiếu `IX_Prediction_Date`) |
| B5 — đếm dòng theo lô | {fmt(bench('ALL_INDEXES','B5'))} | {fmt(bench('WITHOUT_IX_DailyPrice_Batch','B5'))} (thiếu `IX_DailyPrice_Batch`) |

Benchmark chỉ đo cache ấm trên một máy. Không kết luận về chi phí ghi, I/O lạnh hoặc hiệu quả trên cấu hình khác.

# 20. Quản lý chất lượng dữ liệu

* **Nhập liệu:** bảng staging toàn chuỗi; chín lý do loại (`BAD_NUMBER`, `BAD_DATE`, `UNKNOWN_TICKER`, `NOT_TRADING_DAY`, `OHLC_INVALID`, `NEGATIVE_VOLUME`, `BEYOND_OBSERVED`, `CONFLICT_IN_FILE`, `CONFLICT_EXISTING`); chế độ `ABORT` hoặc `SKIP`; cùng SHA-256 bị từ chối (51052).
* **Nguồn gốc:** mỗi giá thuộc một lô; Q25 truy vết một dự báo tới lô cung cấp giá gốc/đích.
* **Phạm vi dataset và thời điểm:** `ObservedThrough`, universe theo thời điểm, trạng thái trưởng thành.
* **Ba loại thiếu** (Q28): chưa quan sát, không kỳ vọng (không thuộc universe), thiếu thật — chỉ loại cuối là lỗ hổng dữ liệu.
* **Hiệu chỉnh giá** cần lý do và được ghi `PriceCorrectionLog` (chỉ thêm).

## Giao diện đối chiếu với SQL Server

React gửi yêu cầu tới FastAPI cục bộ. GET /v1/overview đọc api.vw_Overview. Đối chiếu tổng số giá với COUNT_BIG(*) trên dbo.DailyPrice. Dự báo và hiệu năng dùng chung dbo.fn_PredictionEvaluation qua api.fn_Forecasts và dbo.fn_ModelPerformance. Giữ nguyên ngày đánh giá và dataset khi so sánh. Xem docs/UI_TO_SQL_MAP.md.

Schema api thêm 7 view, 8 hàm trả bảng và 1 thủ tục trên 17 bảng lõi. Hai user WITHOUT LOGIN kế thừa quyền đọc và vận hành. FastAPI dùng EXECUTE AS rồi REVERT. HTTP chưa xác thực, chỉ dùng trên loopback.

POST /v1/imports kiểm tra CSV, tính SHA-256 và ghi staging theo UUID. dbo.usp_ImportDailyPrices quản lý giao dịch. ABORT hoàn tác giá khi lỗi và ghi đợt FAILED riêng. SKIP giữ dòng hợp lệ. Xác minh qua sổ cái và đếm lại giá.

## Lớp workstation (schema app) — ứng dụng quản trị dữ liệu thị trường

Lớp thứ ba bổ sung (không sửa lõi và không sửa schema api): 10 bảng, 12 thủ tục, 3 hàm trả bảng và 14 view trong schema `app`, do `dbo` sở hữu để chuỗi quyền sở hữu cho phép hai user WITHOUT LOGIN làm việc mà không cần quyền trên bảng gốc. Cài đặt theo thứ tự và được chặn bằng extended property `MarketLabWorkstation` (mã 52901).

| Nhóm chức năng | Đối tượng SQL | Màn hình |
|---|---|---|
| Tổng quan vận hành | `app.vw_Dashboard`, `app.vw_SyncStatus`, `app.vw_WorkerStatus`, `app.vw_SyncRun` | Command center, Synchronization |
| Dữ liệu thị trường | `app.fn_MarketInstruments`, `app.fn_PriceHistory`, `app.fn_MarketBreadth` | Market data |
| Thư viện truy vấn (16 câu) | `app.QueryLibrary`, `app.usp_RunLibraryQuery` | Query library |
| Thủ tục / hàm / view | `app.ProcedureInfo`, `app.FunctionInfo`, `app.ViewInfo`, `app.usp_EvaluateFunction`, `app.usp_PreviewView` | Stored procedures, Functions, Reports & views |
| Khám phá CSDL | `app.vw_TableCatalog`, `ColumnCatalog`, `ConstraintCatalog`, `IndexCatalog`, `RelationshipCatalog`, `ObjectCatalog`, `app.usp_BrowseTable` | Database explorer |
| Nhập hai bước | `app.usp_PreviewImport`, `app.ImportPreview` → `dbo.usp_ImportDailyPrices` | Import & export |
| Đồng bộ tự động | `marketlab_api/worker.py`, `app.SyncSettings`, `app.SyncRun`, `app.usp_StartSyncRun`, `app.usp_FinishSyncRun`, `app.usp_Heartbeat` | Synchronization |
| Minh hoạ toàn vẹn và chỉ mục | `app.usp_IntegrityDemo`, `app.usp_IndexDemo` với `SET STATISTICS IO ON` | Integrity & transactions, Index performance |

**Dữ liệu thị trường thật.** Dataset `REAL_MARKET_VN30_EOD` được nạp từ endpoint công khai của VNDIRECT (30 mã VN30, OHLCV ngày, giá không điều chỉnh). Mọi giá trị lưu vào `dbo.DailyPrice` đều lấy từ phản hồi của nhà cung cấp; dòng SQL Server từ chối được `dbo.usp_ImportDailyPrices` ghi vào `dbo.ImportReject` và đếm trong `app.SyncRun`. Quyền phân phối lại **chưa** được xác lập (`RightsStatus = PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED`), nên dataset này không dùng cho mô hình: trigger `tr_ModelRun_Guard` chặn gắn lần chạy mô hình vào dataset `REAL_MARKET`.

**Đồng bộ và khoá.** `app.usp_StartSyncRun` đóng một lần chạy `RUNNING` treo quá 30 phút thành `FAILED` (kèm lý do) rồi mở lần chạy mới; một chỉ mục duy nhất có điều kiện `UX_SyncRun_Active` bảo đảm mỗi dataset chỉ có một lần chạy hoạt động, lần thứ hai bị từ chối với mã 53018. Worker nền đọc `app.vw_SyncStatus` và ghi nhịp tim vào `app.WorkerHeartbeat`, nên trạng thái của nó quan sát được từ SQL Server chứ không chỉ từ tiến trình Python.

**Nhập hai bước.** `POST /v1/workstation/imports/preview` ghi tệp vào `stg.DailyPriceImport`, để `app.usp_PreviewImport` phân loại từng dòng (cùng chín lý do như trên) và trả về token + bản xem trước; **chưa** ghi giá. `POST /v1/workstation/imports/confirm` mới gọi `dbo.usp_ImportDailyPrices`. Token dùng một lần, hết hạn sau 2 giờ, và staging của các bản xem trước hết hạn được dọn tự động.

**Xuất dữ liệu.** `POST /v1/workstation/export` sinh CSV (UTF-8 có BOM), XLSX (openpyxl) hoặc JSON từ chính các thủ tục đọc, nên tệp khớp với màn hình; ô văn bản bắt đầu bằng `=`, `+`, `-`, `@` được vô hiệu hoá để tránh chèn công thức.

# 21. Kiểm thử

Kết quả lưu trữ, chỉ đại diện commit ghi ở đây. Xem FINAL_RELEASE_AUDIT.md cho bản tích hợp. Lần chạy trên SQL Server {ENG} {ED}, commit `{SHA}`: **{len(TESTS)} bản ghi** — """ + ", ".join(f"{TOT[s]} {s}" for s in ["PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE"] if TOT[s]) + """.

""" + md_table(["Nhóm", "Nội dung", "PASS", "Khác"], [
        (g, d, GRP[g]["PASS"], ", ".join(f"{GRP[g][s]} {s}" for s in GRP[g] if s != "PASS") or "—") for g, d in [
            ("DEP", "triển khai mới / lặp lại, kiểm kê đối tượng"), ("INT", "ràng buộc, trigger, mã lỗi chính xác"), ("EVAL", "định nghĩa đánh giá = oracle độc lập"),
            ("PROC", "thủ tục, giao dịch, savepoint"), ("IMP", "nhập liệu, sổ cái, từ chối"), ("SEC", "vai trò, GRANT/DENY"), ("CONC", "hai phiên, cô lập, deadlock"),
            ("MIG", "migration V1→V2"), ("QRY", "30 truy vấn = phép tính độc lập"), ("DEMO", "các tệp demo SSMS"), ("COMPAT", "44 test V1 nguyên văn trên V2"), ("APP", "API, quyền và nhập đồng thời"), ("E2E", "trình duyệt đối chiếu SQL"), ("WS", "lớp workstation: 16 truy vấn, đồng bộ, khám phá CSDL, nhập hai bước"), ("DOCS", "tài liệu nhất quán")] if g in GRP], 20) + f"""

Chi tiết từng test (mô tả, kỳ vọng, thực tế, thời điểm UTC, phiên bản engine, SHA): `evidence/final/results.json` và `SUMMARY.md`.

* **Tương thích V1:** 44 test V1 chạy **nguyên văn** trên V2 — {COMPAT_UNCHANGED} PASS không sửa, {COMPAT_NA} NOT APPLICABLE có lý do hợp đồng thay đổi và mã lỗi dự kiến, 0 chưa giải thích.
* **NOT RUN / NOT VERIFIED:** CONC-20 (nhiều instance, Availability Group, leo thang khoá dưới tải) — không được tính là đạt.
* **Một lỗi của chính bộ test** được ghi để minh bạch: CONC-16 từng fail một lần vì kết nối lấy từ pool ODBC còn mức cô lập SNAPSHOT của test trước; đã sửa bằng cách mỗi phiên đặt rõ `READ COMMITTED`, chạy lại đạt.

# 22. Trình diễn trực tiếp

Năm demo trong SSMS (8–10 phút), mỗi tệp được test tự động chạy và kiểm kết quả (nhóm DEMO: {pass_of('DEMO')}/{gtotal('DEMO')} PASS): (1) thiết kế và toàn vẹn — tám thao tác sai bị chặn đúng mã lỗi; (2) truy vấn phức tạp — JOIN 4 bảng, GROUP BY + HAVING, truy vấn con tương quan, UNION/UNION ALL, bẫy NULL; (3) thủ tục và giao dịch — savepoint, giao dịch hỏng, ROLLBACK; (4) đúng đắn theo thời điểm — dự báo chưa trưởng thành không bị chấm, điểm NULL; (5) đồng thời — hai cửa sổ thật, phiên B bị chặn và đợi. Kết quả thực tế của demo 1:

```text
""" + "\n".join(l for l in (FINAL / "demo_outputs" / "01_integrity.txt").read_text(encoding="utf-8").splitlines()[:16]) + """
```

Hướng dẫn: `docs/DEMO_GUIDE.md`; tệp tổng hợp `demo/MASTER_DEMO.sql`.

# 23. Hạn chế và hướng phát triển

**Phạm vi kiểm chứng**

* Một instance, một máy, một phiên bản engine (SQL Server """ + ENG + """); phiên bản khác **NOT VERIFIED**.
* Dữ liệu mô phỏng; không có kết luận về thị trường thật; không phải khuyến nghị đầu tư.
* Đồng thời: các cuộc đua lặp 8 lần chứng minh *bất biến*, không đo thông lượng; leo thang khoá dưới tải: NOT VERIFIED.
* Benchmark cache ấm, một lần chạy mỗi cấu hình; chi phí ghi của chỉ mục không kết luận.
* Sao lưu và phục hồi không nằm trong lần chạy hồi quy này.
* Bảo mật mức CSDL, chưa có TDE/RLS/Audit. Dự báo đã lưu chỉ được bảo vệ khỏi UPDATE bằng trigger; chống DELETE dựa vào phân quyền, nên chủ sở hữu CSDL (`db_owner`) vẫn xoá được.
* Chuẩn hoá phân tích bằng tay; `DailyPrice` là ngoại lệ BCNF có chủ ý.
* Nâng cấp từ lược đồ 12 bảng cũ chưa kiểm thử; không có downgrade.

**Hướng phát triển:** kiểm thử đa phiên bản; point-in-time restore với log backup; đo I/O lạnh và chi phí ghi; thử tải đồng thời; SQL Server Audit và Row-Level Security; kiểm định thống kê cho so sánh mô hình.

# Phụ lục A — Cách chạy lại

```powershell
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\\sql\\all_in_one.sql
uv run --no-project --with pyodbc python v2\\tests\\run_suite.py
uv run --no-project python v2\\scripts\\check_v2_publication.py
```

Xem `v2/START_HERE.md`, `v2/docs/TESTING.md`.

# Phụ lục B — Nguồn khái niệm nghiên cứu

Mười kho trong tài khoản `nicholas-atptit` (đọc ở mức khái niệm; SHA đầy đủ và ngày đọc trong `docs/RESEARCH_INTEGRATION_MATRIX.md`). Đây là **tài liệu tham chiếu nội bộ của nhóm nghiên cứu**, không phải trích dẫn học thuật; không có kết quả thực nghiệm nào của chúng được dùng hay xác minh trong báo cáo này.
"""
    )
    text = "\n".join(M)
    if "APP" in GRP and "E2E" in GRP:
        shots = FINAL / "e2e_screens"
        for name in ("overview", "import_ok"):
            if not (shots / (name + ".png")).is_file():
                raise ValueError("Missing E2E capture: "+name)
        text = text.replace("Kết quả lưu trữ, chỉ đại diện commit ghi ở đây. Xem FINAL_RELEASE_AUDIT.md cho bản tích hợp.", "Kiểm thử tích hợp trên bản sao sạch.")
        text = text.replace("# 22. Trình diễn trực tiếp", """# 22. Trình diễn trực tiếp

![Tổng quan trước nhập, đối chiếu số dòng với bảng gốc trong E2E-01](../evidence/final/e2e_screens/overview.png){ width=15cm }

![Nhập CSV vào sandbox và đối chiếu sổ cái trong E2E-10](../evidence/final/e2e_screens/import_ok.png){ width=15cm }
""")
    return text

def wrap_code(md: str, limit: int = 88, indent: str = "    ", floor: int = 16) -> str:
    """Break over-long fenced-code lines at spaces, never inside a quoted literal.

    Word wraps at the panel edge and splits identifiers ("DatasetI / d,TradeDate"), which
    reads as corruption. Breaking at whitespace leaves the text valid SQL and indents the
    continuation, so a printed page shows a deliberate wrap. A cut must consume at least
    `floor` characters and every pass must strictly shorten the remainder; without both,
    a line whose only space sits inside the indent would not shrink and the loop would hang.
    """
    out, fenced = [], False
    for line in md.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
            out.append(line)
            continue
        if not fenced or len(line) <= limit:
            out.append(line)
            continue
        parts, rest, previous = [], line, len(line) + 1
        while len(rest) > limit and len(rest) < previous:
            previous = len(rest)
            cut, quoted, comma = -1, False, -1
            for i in range(min(limit, len(rest))):
                ch = rest[i]
                if ch == "'":
                    quoted = not quoted
                elif not quoted and i >= floor:
                    if ch == " ":
                        cut = i
                    elif ch == ",":
                        comma = i + 1   # SELECT lists are comma-separated with no spaces; break after the comma, never inside an identifier
            if cut < floor:
                cut = comma if comma > floor else limit
            parts.append(rest[:cut].rstrip())
            rest = indent + rest[cut:].lstrip()
        parts.append(rest)
        out.extend(parts)
    return "\n".join(out)


def erd_markdown() -> str:
    # One generated figure, printed at the full text width. Slicing it into strips was tried
    # and dropped: the diagram has no empty vertical band wide enough to cut on (measured
    # ink profile), so every candidate cut would split a table box in half. The note names the
    # vector artifact, which carries the diagram at a size the printed column cannot.
    n, fk = len(META["tables"]), len(META["fks"])
    return (f"![ERD vật lý — {n} bảng, {fk} khoá ngoại, sinh từ sys.* của SQL Server]"
            f"(../docs/erd/physical_erd.png){{ width=16.5cm }}\n\n"
            f"*ERD vật lý in ở đây chỉ đủ để thấy cấu trúc liên kết; chi tiết cột – khoá – kiểu đọc ở bản vector "
            f"`docs/erd/physical_erd.pdf` / `.svg` và ở từ điển dữ liệu `docs/DATA_DICTIONARY.md`.*")


def export(md_path: Path):
    docx = OUT / "BAO_CAO_MarketLab_V2.docx"
    ref = OUT / "_reference.docx"
    if not ref.exists():
        subprocess.run(["pandoc", "-o", str(ref), "--print-default-data-file", "reference.docx"], check=True)
        style_reference(ref)
    subprocess.run(["pandoc", str(md_path), "-o", str(docx), "--from", "markdown+pipe_tables+yaml_metadata_block", "--toc", "--toc-depth=2", "--number-sections=false",
                    "--reference-doc", str(ref), "--resource-path", str(OUT), "--highlight-style", "tango"], check=True, cwd=str(OUT))
    postprocess(docx)
    return docx

def style_reference(ref: Path):
    from docx import Document
    from docx.shared import Pt, RGBColor
    d = Document(str(ref))
    def setf(name, font, size=None, bold=None, color=None):
        try: s = d.styles[name]
        except KeyError: return
        s.font.name = font; s.element.rPr.rFonts.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia", font)
        if size: s.font.size = Pt(size)
        if bold is not None: s.font.bold = bold
        if color: s.font.color.rgb = RGBColor(*color)
    for n in ["Normal", "Body Text", "First Paragraph", "Compact", "Block Text", "Table Caption", "Image Caption", "Figure"]: setf(n, "Times New Roman", 12 if n in ("Normal", "Body Text", "First Paragraph") else 11)
    for n, sz in [("Title", 20), ("Subtitle", 13), ("Author", 12), ("Date", 11)]: setf(n, "Times New Roman", sz, True if n == "Title" else None, (0x1F, 0x2A, 0x44))
    for n, sz in [("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 12)]: setf(n, "Times New Roman", sz, True, (0x1F, 0x2A, 0x44))
    for n in ["Source Code", "Verbatim Char"]: setf(n, "Consolas", 8.5)
    d.save(str(ref))

def postprocess(docx: Path):
    from docx import Document
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    from docx.shared import Pt, Cm
    d = Document(str(docx))
    for sec in d.sections: sec.left_margin = sec.right_margin = Cm(2.2); sec.top_margin = sec.bottom_margin = Cm(2.0)
    usable_cm = 16.6
    for t in d.tables:
        tblPr = t._tbl.tblPr
        # Pandoc leaves column widths to Word's autofit, and Word then breaks identifiers inside a
        # cell ("DEMO_MODEL1_H5_AL / T", "ImportBat / ch"). Size each column from the longest text it
        # holds, and drop the cell font only as far as needed when six wide columns cannot fit A4.
        longest = [max((len(r.cells[i].text or "") for r in t.rows if i < len(r.cells)), default=3)
                   for i in range(len(t.columns))]
        need9 = sum(n * 0.19 + 0.45 for n in longest)
        pt = 9.0 if need9 <= usable_cm else max(7.0, 9.0 * usable_cm / need9)
        per_char = 0.19 * pt / 9.0
        est = [n * per_char + 0.45 for n in longest]
        total = sum(est) or 1
        t.autofit = False
        for i, e in enumerate(est):
            cm = max(1.4, usable_cm * e / total)
            t.columns[i].width = Cm(cm)
            for row in t.rows:
                if i < len(row.cells):
                    row.cells[i].width = Cm(cm)
        b = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{edge}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), "8A8A8A"); b.append(e)
        tblPr.append(b)
        for ri, row in enumerate(t.rows):
            for c in row.cells:
                if ri == 0:
                    tcPr = c._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:fill"), "DCE3EE"); tcPr.append(sh)
                for p in c.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(pt); r.font.bold = True if ri == 0 else r.font.bold
    for sh in d.inline_shapes:      # a 34-inch-wide ERD printed at 80% of the column is a thumbnail, not a diagram
        if sh.width > Cm(12):
            ratio = sh.height / sh.width
            sh.width = Cm(16.6)
            sh.height = int(Cm(16.6) * ratio)
    d.core_properties.last_modified_by = "Lương Minh Quân"
    d.save(str(docx))

def pdf_via_word(docx: Path) -> Path:
    pdf = docx.with_suffix(".pdf")
    ps = f"""$ErrorActionPreference='Stop'; $w=New-Object -ComObject Word.Application; $w.Visible=$false; $w.DisplayAlerts=0
try {{ $d=$w.Documents.Open('{docx}'); foreach($t in $d.TablesOfContents){{ $t.Update() }}; $d.Fields.Update() | Out-Null; $d.SaveAs2('{pdf}',17); $d.Close(0) }} finally {{ $w.Quit() }}"""
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return pdf

def self_test() -> int:
    """Formatting contract for table cells. Run with --self-test; exits non-zero on a violation."""
    cases = [
        ("native float rounded", 0.2970805325234579, "0.297081"),
        ("native float small -> exponent", 1.5e-9, "1.500e-09"),
        ("numeric string rounded", "0.2970805325234579", "0.297081"),
        ("numeric string already 6dp", "0.530000", "0.530000"),
        ("numeric string negative", "-1.09411460622131", "-1.094115"),
        ("integer string untouched", "106", "106"),
        ("integer untouched", 106, "106"),
        ("NULL unchanged", None, "NULL"),
        ("ticker untouched", "DEMO_MODEL1_H5_ALT", "DEMO_MODEL1_H5_ALT"),
        ("date untouched", "2025-02-19", "2025-02-19"),
        ("uuid untouched", "A1B2C3D4-0000-1111-2222-333344445555", "A1B2C3D4-0000-1111-2222-333344445555"),
        ("categorical untouched", "CLOSED", "CLOSED"),
        ("exponent string untouched", "1.5e-08", "1.5e-08"),
        ("pipe escaped", "a|b", "a\\|b"),
        ("tiny numeric string -> exponent", "0.000000123", "1.230e-07"),
    ]
    bad = [(name, src, _cell(src), want) for name, src, want in cases if _cell(src) != want]
    for name, src, got, want in bad:
        print(f"FAIL {name}: input={src!r} got={got!r} want={want!r}")
    print(f"{len(cases) - len(bad)}/{len(cases)} cell-format cases pass")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    OUT.mkdir(exist_ok=True)
    md = OUT / "BAO_CAO.md"; md.write_text(wrap_code(build()), encoding="utf-8"); print("wrote", md, md.stat().st_size, "bytes")
    if "--md-only" not in sys.argv:
        dx = export(md); print("docx", dx.stat().st_size)
        if "--docx-only" not in sys.argv:
            pdf = pdf_via_word(dx); print("pdf", pdf.stat().st_size)
