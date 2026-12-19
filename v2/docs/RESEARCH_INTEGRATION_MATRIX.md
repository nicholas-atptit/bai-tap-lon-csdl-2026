# RESEARCH_INTEGRATION_MATRIX — khái niệm nghiên cứu đưa vào thiết kế CSDL V2

**Nguyên tắc.** Chỉ lấy **khái niệm** (ý tưởng thiết kế, tên gọi, quy tắc kiểm soát); không sao chép mã, dữ liệu, bảng kết quả hay văn bản của kho nghiên cứu. Mọi repo dưới đây đều ở tài khoản `nicholas-atptit`, đều **PUBLIC** nhưng **không có giấy phép mở** (hoặc giấy phép “Other”): theo mặc định mọi quyền được bảo lưu → chỉ tham chiếu ý tưởng. Không clone repo; chỉ đọc README/manifest qua GitHub API. Dữ liệu thị trường thật **không** nhập vào V2; bản demo công khai chỉ dùng dữ liệu mô phỏng `DEMO01–DEMO08`.

Nhãn quyết định: **CORE** (đã cài đặt và kiểm thử trong V2) · **EXTENSION** (khả thi, mô tả hướng mở rộng, chưa cài hoặc cài một phần) · **REFERENCE ONLY** (chỉ để tham chiếu) · **OUT OF SCOPE**.

## 1. Các commit đã kiểm tra

| Repo | Commit đầy đủ | Ngày commit (UTC) | Hiển thị / giấy phép |
|---|---|---|---|
| `VSEF-PTIT-NEU` | `a264d80941fcf12ceb007fba4c04dd33771ecfdc` | 2026-07-14 | PUBLIC / “Other” (độc quyền) |
| `VSEF_NEU_PTIT_Research_1` (nhánh `research/vn100-evidence-hardening-v1`) | `2084b702f4987fdc97722cf2c8c21855a79abe17` | 2026-07-14 | PUBLIC |
| `VSEF-PTIT-NEU-v7-clone-3` | `c28932104639f565bfbf500bbf0eeb57ef7169cc` | 2026-05-27 | PUBLIC |
| `VN30-Data-up-to-01062026` | `99e65d155360549620e42b07907a5dc48db3ebab` | 2026-08-02 | PUBLIC / không giấy phép |
| `data-Asean-stock-market` | `af270cd5fae5a739064b89cbb57fe3145df94e24` | 2026-07-04 | PUBLIC |
| `Cross-Sectional-Excess-Return-Predictability-in-ASEAN-Equity-Markets` | `39d2f4aa3b29e9d28220c42adaf03bfcd2e28d4dac4fbba7f6b48ed2009337da` (đúng như API trả về) | 2026-12-14 | PUBLIC |
| `Point-in-Time-Benchmark-Across-Five-ASEAN-Markets` | `9d6e6f552b6fde6ca1d132cc34feb3b5e7ed4847` | 2026-10-31 | PUBLIC / không giấy phép |
| `When-Missing-Disclosures-Are-Not-Zero-Events` | `18b8533351830ee06a2477f0b44c19f8ba6850de` | 2026-12-16 | PUBLIC / không giấy phép |
| `PAKDD27-PTIT` | `a5c07b25bffb105515107356d909e8cf9b6ed819` | 2026-11-14 | PUBLIC (bản thảo ẩn danh, chưa công bố) |
| `Predictive-Uncertainty-Beyond-Risk-Controls-` | `f78680f4aaaacaba2f697d3a2d6bfc07e1a4d4a7` | 2026-12-02 | PUBLIC (bản thảo, chưa nộp) |

Ghi chú: SHA được lấy bằng `gh api repos/…/commits/<tiền tố>` ngày 2026-12-18; đó là commit tôi đã đọc ở các lượt kiểm tra trước. Một số kho đã có commit mới hơn kể từ đó thì **không** được xét.

## 2. Ma trận tích hợp

| # | Nguồn (repo @ commit) | Khái niệm | Hiện thực trong MarketLab V1 | Cơ hội SQL | Quyết định | Liên quan học thuật (môn CSDL) | Hạn chế IP | Trạng thái | Bằng chứng |
|---|---|---|---|---|---|---|---|---|---|
| R1 | Point-in-Time-Benchmark @ `9d6e6f55` | **Point-in-time (PIT) vs danh sách cuối kỳ áp ngược** — không dựng lịch sử thành viên từ danh sách hiện tại | `IndexMembership` có khoảng `ValidFrom/ValidTo` nhưng không dùng khi chèn dự báo hay trong Q16 | Hàm `fn_IndexMembersAsOf`; trigger chặn dự báo cho mã không thuộc vũ trụ (51041) và chặn thu hẹp khoảng làm mồ côi dự báo (51043); Q10/Q16/Q24 | **CORE** | Khoá thời gian tương đối (temporal data), ràng buộc liên bảng bằng trigger, khoảng không chồng lấn | Chỉ ý tưởng; không có dữ liệu thành viên thật | Đã cài + kiểm thử | `INT-24..27`, `PROC-17`, `EVAL-17`, `QRY-Q16`, `QRY-Q24` |
| R2 | When-Missing-Disclosures-Are-Not-Zero-Events @ `18b85333` | **Thiếu ≠ 0**: phân biệt ba loại thiếu; “fail-closed” — không điền số 0 | V1 làm mất dòng thiếu giá bằng `INNER JOIN` (B-14) | `fn_PredictionEvaluation` với 7 trạng thái; `ActualLabel` và số điểm là **NULL**, không phải 0; Q28 phân loại 5 loại ô | **CORE** | Ngữ nghĩa NULL ba giá trị, `NOT IN` với NULL (Q18), LEFT/RIGHT JOIN | Chỉ ý tưởng | Đã cài + kiểm thử | `EVAL-07..10`, `QRY-Q18`, `QRY-Q28` |
| R3 | VSEF_NEU_PTIT_Research_1 @ `2084b702` (nhánh `research/vn100-evidence-hardening-v1`) | **Kiểm soát bằng chứng / chặn rò rỉ**: chỉ chấm điểm khi nhãn đã trưởng thành và nằm trong khoảng đã quan sát | V1 có `ObservedThrough` nhưng không có kế toán loại trừ | AsOfDate tường minh; trạng thái `IMMATURE`, `BEYOND_OBSERVED`, `NOT_OUT_OF_SAMPLE`; Q29 (đường trưởng thành) | **CORE** | Tính tái lập của truy vấn (không đọc đồng hồ), định nghĩa duy nhất | Chỉ ý tưởng | Đã cài + kiểm thử | `EVAL-13`, `DEP-07`, `QRY-Q29` |
| R4 | VN30-Data-up-to-01062026 @ `99e65d15` | **Bảng kê nguồn (manifest) có SHA-256; cơ sở điều chỉnh giá “không rõ” trừ khi chứng minh được** | V1 chỉ có `ManifestPath`, `PriceBasis` | `ImportBatch(SourceSha256)`, `Dataset.AdjustmentBasis` mặc định `UNKNOWN`, sổ cái nhập `ImportReject`, Q25 (truy vết nguồn), Q26 (đối chiếu sổ cái) | **CORE** (khái niệm) / **REFERENCE ONLY** (dữ liệu) | Nhật ký/ledger, toàn vẹn tham chiếu, truy vết dữ liệu | **Dữ liệu thật KHÔNG được nhập**: tệp thị trường thật; quyền công bố bị chặn (BLOCKED) | Đã cài; dữ liệu thật: **không dùng** | `IMP-*`, `INT-45..46`, `QRY-Q25`, `QRY-Q26` |
| R5 | VSEF-PTIT-NEU-v7-clone-3 @ `c2893210` | **Cổng nhà cung cấp dữ liệu & quản trị tuyên bố**: mỗi tuyên bố gắn bằng chứng; top-k là họ chỉ số riêng | Không có | `usp_ImportDailyPrices` + sổ cái; ghi `ImportedBy`; (xếp hạng top-k theo dataset ở Q13/Q21 là minh hoạ SQL, không phải chỉ số) | **EXTENSION** | Kiểm toán, truy vết người dùng | Ý tưởng; “không phải khuyến nghị đầu tư” | Một phần | `SEC-*`, `IMP-*` |
| R6 | VSEF-PTIT-NEU @ `a264d809` | Kho độc quyền (tên/định danh cũ của dự án) | — | — | **REFERENCE ONLY** | — | Giấy phép “Other” (độc quyền) → không lấy gì ngoài việc xác nhận lịch sử | Không tích hợp | — |
| R7 | Cross-Sectional-Excess-Return… @ `39d2f4aa` | Lợi suất vượt trội so với trung bình cùng thị trường, xếp hạng phần trăm, Rank IC theo ngày | V1 chỉ có nhãn tăng/giảm | Xếp hạng theo cửa sổ (Q21: `RANK/DENSE_RANK/ROW_NUMBER` theo tháng); chưa có chỉ số Rank IC | **EXTENSION** (xếp hạng trong SQL) / **OUT OF SCOPE** (Rank IC, mô hình học máy) | Hàm cửa sổ, `PARTITION BY` | Bài đã có ISBN/IEEE: không chép văn bản; không có DOI để trích | Một phần | `QRY-Q21` |
| R8 | data-Asean-stock-market @ `af270cd5` | Dữ liệu nhiều thị trường ASEAN | `Market` có sẵn nhưng demo chỉ một thị trường | Bảng `Market` + khoá `MarketId`; kiểm tra “mã sai thị trường” (51002) | **EXTENSION** (lược đồ sẵn sàng) / dữ liệu **REFERENCE ONLY** | Khoá ngoại tổng hợp, ràng buộc liên thị trường | Không nhập dữ liệu | Lược đồ hỗ trợ; dữ liệu: không | `INT-*` (nhóm 51002) |
| R9 | PAKDD27-PTIT @ `a5c07b25` | Lỗi xây dựng đăng ký sự kiện lan sang phép đo hạ nguồn | — | Kiểm tra chất lượng khi nhập (9 lý do loại: `ImportReject`); `ABORT` so với `SKIP` | **EXTENSION** (nhập có kiểm tra) | Toàn vẹn dữ liệu, giao dịch nhập | Bản thảo chưa công bố → không trích | Đã cài phần nhập | `IMP-01..17` |
| R10 | Predictive-Uncertainty-Beyond-Risk-Controls- @ `f78680f4` | Đánh giá bất định có kiểm soát thông tin (information-controlled) | — | So sánh mô hình **chỉ trên tập quan sát chung** (`usp_CompareModels`, Q23); hiệu chỉnh xác suất theo nhóm có cờ `LOW_N` (Q30) | **EXTENSION** (SQL) / **OUT OF SCOPE** (mô hình bất định) | Truy vấn tổng hợp có điều kiện, kiểm soát hiểu sai do kích thước mẫu nhỏ | Bản thảo chưa nộp → không trích | Một phần | `EVAL-21..22`, `QRY-Q23`, `QRY-Q30` |

## 3. Điều không làm (ranh giới)

* Không dùng nhánh `origin/feature/marketlab-working-product` (chứa dữ liệu nghiên cứu thật).
* Không nhập dữ liệu thật từ `VN30-Data-up-to-01062026` hay `data-Asean-stock-market`; không suy diễn lịch sử thành viên từ danh sách VN30 hiện tại (đúng nguyên tắc R1).
* Không có chỉ số hiệu suất đầu tư, không có khuyến nghị đầu tư; toàn bộ phép tính trên dữ liệu mô phỏng chỉ để minh hoạ SQL.
* Bảng trên là **bản đọc khái niệm** từ README/manifest; **không** tái chạy hay xác minh kết quả thực nghiệm của các bài nghiên cứu, và **không** dùng chúng làm tài liệu tham khảo học thuật trong báo cáo (không có DOI hợp lệ để trích).
