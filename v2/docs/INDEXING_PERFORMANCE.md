# INDEXING_PERFORMANCE — chỉ mục và đo hiệu năng (V2)

Nguồn số liệu: `v2/evidence/benchmark/results.json` và `RESULTS.md` (sinh bởi `v2/scripts/benchmark.py`). Mọi con số dưới đây chép từ file đó; tỉ lệ được **tính ra từ các số trong cùng bảng**, không có phần trăm nào khác.

## 1. Phương pháp (và giới hạn)

* **CSDL benchmark riêng, dùng một lần**: mỗi quy mô dựng từ lược đồ V2 vào CSDL tạm `MarketLabV2_t_<ts>_b<scale>`, nạp dữ liệu **mô phỏng xác định** (không ngẫu nhiên, đều đặn) bằng INSERT … SELECT theo tập, rồi xoá CSDL. Không chạm CSDL nào khác.
* Ba quy mô: **10 000**, **100 000**, **1 000 000** dòng `DailyPrice` (100 mã × 100 phiên; 500 × 200; 1000 × 1000). Dự báo: 2 800 / 34 000 / 388 000; thành viên chỉ số: 500 / 2 500 / 5 000.
* Mỗi cấu hình: 1 lần chạy khởi động + **5 lần đo**, lấy **trung vị**. `SET STATISTICS IO, TIME ON`. *Logical reads* là số xác định (so sánh chính); thời gian (ms) chỉ là phụ — nhiễu ở giá trị nhỏ.
* Cấu hình: `ALL_INDEXES` và 5 cấu hình mỗi cái **vô hiệu hoá (`ALTER INDEX … DISABLE`)** đúng một chỉ mục không-khoá-chính rồi `REBUILD` lại.
* **Cache ấm.** Không chạy `DBCC DROPCLEANBUFFERS` (ảnh hưởng toàn instance) ⇒ không có số đo I/O vật lý lạnh.
* Một máy, một instance, **một lần thực thi cho mỗi cấu hình** (không lặp độc lập nhiều ngày). Dữ liệu đều, không lệch (skew) như thị trường thật ⇒ kết quả chỉ hợp lệ như **bằng chứng định tính về ảnh hưởng của chỉ mục**, không dự đoán thời gian thực tế.
* Kế hoạch thực thi (`SHOWPLAN_XML`) được ghi lại cho mỗi truy vấn (toán tử vật lý + chỉ mục dùng) trong `results.json`.

## 2. Các chỉ mục V2 và lý do

| Chỉ mục | Định nghĩa | Phục vụ | Bằng chứng |
|---|---|---|---|
| `PK_DailyPrice` | `(DatasetId, StockId, TradeDate)` | tra cứu điểm; lịch sử một mã (B1, B2) | kế hoạch dùng `PK_DailyPrice`; 2 reads ở cả ba quy mô |
| `IX_DailyPrice_Date` | `(DatasetId, TradeDate, StockId) INCLUDE (ClosePrice, Volume)` | **mặt cắt ngang** một ngày / cửa sổ ngày cho mọi mã (B3, B4, nền của B9/B10) | xem §3 — **hiệu quả rõ** |
| `IX_DailyPrice_Batch` | `(DatasetId, BatchId)` | đối chiếu sổ cái (đếm dòng theo lô, Q26, FK) | xem §3 — hiệu quả 3.7× ở 1M |
| `IX_IndexMembership_Stock` | `(StockId, ValidFrom) INCLUDE (IndexId, ValidTo)` | thành viên theo mã (trigger Dependents, B6) | hiệu quả nhỏ về tuyệt đối (2 so với 31 reads ở 1M) |
| `IX_Prediction_Date` | `(OriginDate, RunId, StockId) INCLUDE (ProbabilityPositive)` | dự báo theo ngày gốc (B8) và pipeline đánh giá | hiệu quả rõ (15 so với 1695 reads ở 1M) |
| `IX_ModelRun_Model` | `(ModelId, DatasetId, TargetId)` | tra run theo mô hình | **KHÔNG được benchmark chứng minh** (§4) |
| `UX_ImportBatch_Source`, `UX_ImportBatch_OpenManual` | chỉ mục duy nhất có điều kiện | **tính đúng đắn** (51052; “get-or-create”), không phải hiệu năng | `IMP-*`, `CONC-03/04` |

## 3. Kết quả (logical reads trung vị / ms trung vị) — truy vấn liên quan trực tiếp

Quy mô **1 000 000** dòng giá:

| Truy vấn | Đủ chỉ mục | Thiếu chỉ mục nhắm tới | Tỉ lệ reads (tính từ 2 số) |
|---|---|---|---|
| B3 mặt cắt một ngày | 11 reads / 0 ms | 5 828 reads / 20 ms (thiếu `IX_DailyPrice_Date`) | ≈ 530× |
| B4 cửa sổ 10 phiên, TB theo mã | 65 reads / 3 ms | 9 596 reads / 29 ms (thiếu `IX_DailyPrice_Date`) | ≈ 148× |
| B5 đếm dòng của một lô | 2 618 reads / 79 ms | 9 598 reads / 62 ms (thiếu `IX_DailyPrice_Batch`) | ≈ 3.7× reads; thời gian **không** theo chiều cải thiện (79 so với 62 ms) |
| B6 thành viên của một mã | 2 reads / 0 ms | 31 reads / 0 ms (thiếu `IX_IndexMembership_Stock`) | ≈ 15.5× reads, nhưng 31 reads vẫn rất nhỏ |
| B8 dự báo của một ngày gốc | 15 reads / 1 ms | 1 695 reads / 37 ms (thiếu `IX_Prediction_Date`) | ≈ 113× |
| B9 bảng điểm run (`fn_ModelPerformance`) | 2 331 856 reads / 3 115 ms | 2 657 237 reads / 6 811 ms (thiếu `IX_Prediction_Date`) | ≈ 1.14× reads; ≈ 2.2× thời gian |
| B10 đầu vào so sánh (`fn_EligiblePredictions`) | 2 331 848 reads / 2 250 ms | 2 657 229 reads / 27 204 ms (thiếu `IX_Prediction_Date`) | ≈ 1.14× reads; ≈ 12.1× thời gian — *chưa điều tra nguyên nhân* (reads chỉ tăng ~14%, kế hoạch khác) |

Quy mô nhỏ hơn cho cùng xu hướng, độ lớn tăng theo cỡ dữ liệu: B3 — 2 reads (đủ) so với 96 reads (thiếu `IX_DailyPrice_Date`) ở 10k; 9 so với 941 ở 100k; 11 so với 5 828 ở 1M. B8 — 3 so với 20 (10k), 10 so với 155 (100k), 15 so với 1 695 (1M). Bảng đầy đủ mọi truy vấn × cấu hình: `v2/evidence/benchmark/RESULTS.md`.

Kết luận có cơ sở:
1. `IX_DailyPrice_Date` và `IX_Prediction_Date` cắt số trang đọc theo cấp số lớn ở truy vấn mặt cắt ngang/ngày gốc và **mức chênh lớn lên theo cỡ dữ liệu** (quét thay vì seek).
2. `IX_DailyPrice_Batch` có lợi về số trang cho truy vấn theo lô, nhưng thời gian ở 1M không cải thiện trong lần đo này.
3. `IX_IndexMembership_Stock` có lợi rất nhỏ về tuyệt đối ở quy mô tested (bảng nhỏ).

## 4. Điều benchmark **không** chứng minh

* **`IX_ModelRun_Model`:** truy vấn B7 dùng `PK_ModelRun` (kế hoạch ghi trong `results.json`) và `ModelRun` chỉ có 2 dòng trong mọi quy mô ⇒ không thể kết luận ích lợi. Chỉ mục này nhỏ (0.02 MB); giữ lại vì hỗ trợ tra cứu theo khoá ngoại `ModelId`, nhưng **chưa có bằng chứng đo được** — người chấm có thể xem là ứng viên loại bỏ.
* **Chi phí ghi:** đo nạp ~10 100 dòng vào dataset mới khi bật/tắt hai chỉ mục của `DailyPrice`: 10k: 0.219 s so với 0.189 s; 100k: 0.171 s so với 0.301 s; 1M: 0.162 s so với 0.085 s (có chỉ mục so với tắt). Chiều chênh lệch **không nhất quán** giữa các quy mô ⇒ nhiễu/thứ tự chạy lấn át; **không rút được kết luận về chi phí duy trì chỉ mục** từ thí nghiệm này.
* Không đo I/O vật lý lạnh, không đo tải đồng thời, không đo dữ liệu lệch; không xét phân vùng/columnstore (ngoài phạm vi).
* Chưa điều tra: vì sao B10 chậm 12× khi thiếu `IX_Prediction_Date` dù reads chỉ tăng ~14%.

## 5. Tái lập

```powershell
uv run --no-project --with pyodbc python v2/scripts/benchmark.py --scales 10k,100k,1m --reps 5
```
Mất vài phút (1M: nạp ~28 s + đo). Mỗi lần chạy tạo và xoá CSDL tạm riêng; kết quả ghi đè `v2/evidence/benchmark/`.
