# EVALUATION_DEFINITION — định nghĩa đánh giá duy nhất của V2

Một hàm — `dbo.fn_PredictionEvaluation(@AsOfDate)` (`v2/sql/04_functions.sql:39`) — là **nguồn sự thật duy nhất** cho mọi chỉ số. `fn_EligiblePredictions`, `fn_ModelPerformance`, `vw_ModelPerformance`, `usp_GetModelPerformance`, `usp_CompareModels` và các truy vấn Q15/Q20/Q23/Q29/Q30 đều đọc từ nó; không nơi nào tự tính lại điều kiện hợp lệ.

## 1. Mỗi dự báo có đúng một trạng thái

Thứ tự ưu tiên (điều kiện đầu tiên đúng thì thắng):

| # | `EvalStatus` | Điều kiện | Ý nghĩa |
|---|---|---|---|
| 1 | `ASOF_MISSING` | `@AsOfDate IS NULL` | không thể chứng minh nhãn đã trưởng thành → **không đánh giá** (không âm thầm dùng “hôm nay”) |
| 2 | `NOT_OUT_OF_SAMPLE` | `OriginDate <= ModelRun.ValidationEnd` | dự báo trong mẫu (phòng thủ chiều sâu; trigger đã chặn) |
| 3 | `IMMATURE` | `TargetDate > @AsOfDate` | kết quả chưa biết tại ngày đánh giá |
| 4 | `BEYOND_OBSERVED` | `TargetDate > Dataset.ObservedThrough` | nguồn dữ liệu chưa quan sát tới ngày đó |
| 5 | `MISSING_ORIGIN_PRICE` | không có `DailyPrice(dataset, mã, OriginDate)` | thiếu giá gốc |
| 6 | `MISSING_TARGET_PRICE` | không có `DailyPrice(dataset, mã, TargetDate)` | thiếu giá đích |
| 7 | `ELIGIBLE` | còn lại | có nhãn và điểm |

Phân hoạch được kiểm thử: ở mọi `AsOf`, tổng các trạng thái = 482 dự báo hạt giống (`EVAL-07`).

## 2. Nhãn và điểm

* `ActualLabel = 1` nếu `Close(target) > Close(origin)`, ngược lại `0` (**hoà ⇒ 0**, theo `TargetDefinition.LabelRule = CLOSE_TARGET_GT_CLOSE_ORIGIN_ELSE_ZERO`). Nhãn dựa trên **giá đóng cửa nguồn (SOURCE_CLOSE)**, không điều chỉnh (`AdjustmentBasis` mặc định `UNKNOWN`).
* `PredictedLabel = 1` nếu `ProbabilityPositive >= Threshold` (**`p = ngưỡng` ⇒ 1**).
* Brier: `(p − y)²`. Log loss tự nhiên: `−ln(p)` nếu `y=1`, `−ln(1−p)` nếu `y=0`, với xác suất bị **chặn ở 10⁻¹²** để `p=0`/`p=1` vẫn hữu hạn.
* Accuracy: tỉ lệ `PredictedLabel = ActualLabel` trên các dòng `ELIGIBLE`.
* **Không ELIGIBLE ⇒ `ActualLabel`, `PredictedLabel`, các điểm đều là NULL — không bao giờ 0** (`EVAL-10`). Không có dòng nào ELIGIBLE ⇒ mọi chỉ số tổng hợp là NULL, coverage 0 (`EVAL-09`).

## 3. Kế toán loại trừ

`fn_ModelPerformance` trả **đúng một dòng cho mỗi run**, kèm `StoredRows`, `EvaluatedRows`, `ExcludedRows`, `ImmatureRows`, `BeyondObservedRows`, `MissingOriginPriceRows`, `MissingTargetPriceRows`, `EvaluationCoverage = Evaluated/Stored`. Báo cáo một điểm số mà không nêu coverage là sai (`usp_GetModelPerformance` luôn trả cả hai).

## 4. So sánh mô hình: chỉ trên tập chung

`usp_CompareModels` chấm các run **chỉ trên các khoá `(mã, ngày gốc, ngày đích)` mà *mọi* run đều ELIGIBLE** (common support). Số quan sát riêng của từng run được báo cạnh số chung để không so sánh ngầm trên tập khác nhau (ví dụ run 3: 106 so với 100; run 4: 100 — `EVAL-21/22`). Không có giao chung ⇒ **lỗi 51021**, không phải tập rỗng (`EVAL-25/26`). Chỉ so sánh run cùng dataset và cùng định nghĩa mục tiêu (51020).

## 5. Chống tính toán sai không phát hiện được

* **Oracle độc lập:** `v2/tests/independent_eval.py` cài đặt lại toàn bộ định nghĩa bằng Python thuần trên file fixture (không dùng SQL), và test so khớp với T-SQL tại 5 ngày AsOf (`EVAL-01…05`) cùng các tình huống biên (p=0, p=1, p=ngưỡng, lợi suất 0, thiếu giá gốc/đích — `EVAL-12`, `EVAL-14` với giá trị tính tay).
* Đồng hồ hệ thống bị cấm trong view/hàm (`DEP-07`): kết quả chỉ phụ thuộc dữ liệu và tham số.

## 6. Giới hạn

* Nhãn là nhị phân (tăng/không tăng) — không phải lợi suất ròng, không phải tín hiệu giao dịch. Mọi dữ liệu công khai là **mô phỏng**; điểm số trong tài liệu chỉ minh hoạ SQL, **không** là bằng chứng về hiệu quả dự báo thị trường thật và **không** phải khuyến nghị đầu tư.
* Không có khoảng tin cậy: với quan sát ít (ví dụ nhóm hiệu chỉnh `LOW_N` ở Q30) con số chỉ mang tính mô tả.
