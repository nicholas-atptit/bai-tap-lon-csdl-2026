# NORMALIZATION_DESIGN — phân tích khoá, phụ thuộc hàm và chuẩn hoá (V2)

Mọi khẳng định dưới đây được rút ra từ DDL thực tế `v2/sql/01_create_tables.sql` (16 bảng thực thể + 1 bảng staging). Phân tích chuẩn hoá làm **bằng tay** từ danh sách phụ thuộc hàm (FD) được liệt kê; không có công cụ chứng minh tự động. Vì thế:

* **1NF, 2NF, 3NF** được khẳng định cho từng bảng (kèm FD).
* **BCNF** chỉ khẳng định khi *mọi* định thức đã liệt kê là siêu khoá. Có **một ngoại lệ BCNF** (`DailyPrice`) và **một phép phi chuẩn hoá có kiểm soát** (`ImportBatch`) — ghi rõ ở §3.

## 1. Hạt dữ liệu (row grain), khoá và chính sách NULL

| Bảng | Một dòng = | Khoá chính | Khoá ứng viên khác | Cột có thể NULL (ý nghĩa) |
|---|---|---|---|---|
| `Market` | một thị trường | `MarketId` | `MarketCode` | — |
| `Industry` | một ngành | `IndustryId` | `IndustryCode` | — |
| `Stock` | một mã trong một thị trường | `StockId` | `(MarketId,Ticker)` | `CompanyName`, `IndustryId` = **chưa biết** (không bịa) |
| `StockIndex` | một chỉ số | `IndexId` | `(MarketId,IndexCode)`, `(IndexId,MarketId)` | — |
| `IndexMembership` | một mã thuộc một chỉ số trong **một khoảng** `[ValidFrom,ValidTo]` | `(IndexId,StockId,ValidFrom)` | — | — |
| `Dataset` | một tập dữ liệu có ngữ nghĩa cố định | `DatasetId` | `DatasetCode` | `UniverseIndexId` = chưa chỉ định vũ trụ |
| `TradingDay` | một phiên giao dịch của một dataset | `(DatasetId,TradeDate)` | — | — |
| `ImportBatch` | một lần nhập (sổ cái) | `BatchId` | `(DatasetId,BatchId)`; `(DatasetId,SourceSha256)` có điều kiện | `SourceSha256` (NULL khi không có tệp), `FailureReason`, `FinishedAt` |
| `ImportReject` | một dòng nguồn bị từ chối | `(BatchId,RowNumber)` | — | `ReasonDetail` |
| `DailyPrice` | giá OHLCV của một mã trong một phiên của một dataset | `(DatasetId,StockId,TradeDate)` | — | — (mọi giá `NOT NULL`: thiếu giá = **không có dòng**, không phải 0) |
| `PriceCorrectionLog` | một lần hiệu chỉnh giá | `CorrectionId` | — | — |
| `ForecastModel` | một mô hình | `ModelId` | `ModelCode` | — |
| `TargetDefinition` | một định nghĩa nhãn (horizon, quy tắc) | `TargetId` | `TargetCode`, `(HorizonSessions,OutputType,LabelRule)` | — |
| `ModelRun` | một lần chạy mô hình trên một dataset | `RunId` | `RunCode` | `SelectedC`, `CompletedAt` |
| `ForecastOrigin` | một ngày gốc của một run | `(RunId,OriginDate)` | — | — |
| `Prediction` | một xác suất của một mã tại một gốc của một run | `(RunId,StockId,OriginDate)` | — | — |
| `stg.DailyPriceImport` | một dòng thô đang chờ nạp (tạm thời) | `(StageKey,RowNumber)` | — | mọi cột chuỗi (cố ý: dữ liệu xấu phải bị từ chối chứ không làm hỏng lần nạp) |

Chính sách NULL: NULL luôn có nghĩa **“không biết/không áp dụng”**, không bao giờ là 0. Trong đánh giá, số điểm của dự báo không đủ điều kiện là NULL (`EVAL-09/10`).

## 2. Phụ thuộc hàm và chuẩn hoá từng bảng

Ký hiệu: `X → Y` là phụ thuộc hàm; “khoá” trong cột “định thức” nghĩa là siêu khoá.

| Bảng | FD chính (tất cả định thức) | 1NF | 2NF | 3NF | BCNF |
|---|---|---|---|---|---|
| `Market` | `MarketId → *`, `MarketCode → *` | ✔ | ✔ (khoá đơn) | ✔ | ✔ (cả hai định thức là khoá) |
| `Industry` | `IndustryId → *`, `IndustryCode → *` | ✔ | ✔ | ✔ | ✔ |
| `Stock` | `StockId → *`, `(MarketId,Ticker) → *` | ✔ | ✔ | ✔ (tên ngành nằm ở `Industry`, không lặp ở `Stock`) | ✔ |
| `StockIndex` | `IndexId → *`, `(MarketId,IndexCode) → *` | ✔ | ✔ | ✔ | ✔ |
| `IndexMembership` | `(IndexId,StockId,ValidFrom) → ValidTo,EvidenceNote` | ✔ | ✔ (mọi cột không khoá phụ thuộc cả ba cột khoá) | ✔ | ✔ — *Quy tắc “không chồng lấn” không phải FD; được thi hành bằng trigger (`51004`)* |
| `Dataset` | `DatasetId → *`, `DatasetCode → *` | ✔ | ✔ | ✔ | ✔ |
| `TradingDay` | toàn khoá | ✔ | ✔ | ✔ | ✔ |
| `ImportReject` | `(BatchId,RowNumber) → ReasonCode,ReasonDetail,RawRecord` | ✔ | ✔ | ✔ | ✔ |
| `PriceCorrectionLog` | `CorrectionId → *` | ✔ | ✔ | ✔ | ✔ |
| `ForecastModel`, `ModelRun` | `RunId → *`, `RunCode → *` | ✔ | ✔ | ✔ (`Horizon` không nằm ở `ModelRun`; lấy qua `TargetId`) | ✔ |
| `TargetDefinition` | `TargetId → *`, `TargetCode → *`, `(HorizonSessions,OutputType,LabelRule) → TargetId` | ✔ | ✔ | ✔ | ✔ (`OutputType`, `LabelRule` bị CHECK về một giá trị: FD tầm thường) |
| `ForecastOrigin` | `(RunId,OriginDate) → TargetDate` | ✔ | ✔ | ✔ | ✔ |
| `Prediction` | `(RunId,StockId,OriginDate) → ProbabilityPositive,LoadedAt` | ✔ | ✔ | ✔ | ✔ |
| `DailyPrice` | `(DatasetId,StockId,TradeDate) → OHLCV,BatchId,LoadedAt` **và** `BatchId → DatasetId` | ✔ | ✔ (`DatasetId` là thuộc tính khoá nên `BatchId→DatasetId` không phải phụ thuộc bộ phận vào khoá theo nghĩa vi phạm) | ✔ (vế phải `DatasetId` là thuộc tính nguyên thuỷ/prime) | ✘ — xem §3 |
| `ImportBatch` | `BatchId → *`; `RowsReceived = RowsAccepted + RowsAlreadyPresent + RowsRejected` khi `Status='CLOSED'` | ✔ | ✔ | ⚠ — xem §3 | không khẳng định |

## 3. Hai điểm không “sạch” — và lý do giữ lại

1. **`DailyPrice`: `BatchId → DatasetId` (vi phạm BCNF, thoả 3NF).** Cột `DatasetId` được lưu lại *và* `BatchId` xác định dataset. Định thức `BatchId` không phải siêu khoá của `DailyPrice`. Phi chuẩn hoá này **có chủ ý**: khoá ngoại tổng hợp `FK_DailyPrice_Batch (DatasetId,BatchId) → ImportBatch(DatasetId,BatchId)` buộc *khai báo* rằng giá và lô nhập thuộc cùng một dataset — không cần trigger, không có cửa sổ race. Nếu bỏ `DatasetId` khỏi `DailyPrice`, khoá chính phải chứa `BatchId`, và cùng một `(Stock, Date)` có thể xuất hiện ở hai lô → mất ràng buộc duy nhất cần có. Kiểm thử: `IMP-17` (không có giá nào trỏ sang lô của dataset khác), `INT-*` (FK).
2. **`ImportBatch`: bộ đếm dẫn xuất.** `RowsReceived` có thể tính được từ `DailyPrice`/`ImportReject`; việc lưu bộ đếm là *dư thừa có kiểm soát* để đối chiếu nhanh (Q26). Dư thừa này **được bảo vệ**: `CK_ImportBatch_Counts` buộc khi `CLOSED` phải cân bằng, và trigger `tr_ImportBatch_Seal` chặn sửa sau khi đóng (`51045`). Đây là một sự đánh đổi được thừa nhận, không phải sự “tuân thủ 3NF”.

Các FD “theo thiết kế” không nằm trong bất kỳ bảng nào (tức đã được loại bỏ dư thừa so với bảng phẳng): `(RunId,OriginDate) → TargetDate` ở `ForecastOrigin` (không lặp ở mỗi dòng `Prediction`); `StockId → IndustryId` ở `Stock`; `TargetId → HorizonSessions` ở `TargetDefinition`; `DatasetId → MarketId` ở `Dataset`.

## 4. Bảng mới của V2 và lý do (không thêm bảng thừa)

| Bảng mới | Vì sao *phải* là bảng riêng | Không thể thay bằng… |
|---|---|---|
| `ImportBatch` | Một lần nhập có thuộc tính riêng (nguồn, SHA-256, người nhập, bộ đếm, trạng thái) áp cho **nhiều** dòng giá → thuộc tính của nhóm, không phải của dòng giá | cột trên `DailyPrice` (lặp theo từng dòng, vi phạm 2NF/3NF) |
| `ImportReject` | Một lô có **nhiều** dòng bị từ chối, mỗi dòng có lý do riêng | cột trên `ImportBatch` (nhóm lặp, vi phạm 1NF) |
| `PriceCorrectionLog` | Một giá có thể bị hiệu chỉnh **nhiều lần**; cần cả giá trị cũ lẫn mới, lý do, người sửa, và phải chỉ-thêm | cột `LastCorrected…` trên `DailyPrice` (mất lịch sử) |

Cân nhắc nhưng **không thêm**: bảng lịch dùng chung (đã có `TradingDay` theo dataset vì lịch phụ thuộc dataset); bảng lịch sử đổi mã; phân cấp ngành nhiều tầng; bảng riêng cho nhãn thực tế (nhãn là dẫn xuất từ giá — tính trong `fn_PredictionEvaluation`, lưu sẽ tạo dư thừa có thể lệch).

## 5. Toàn vẹn nhiều bảng không biểu diễn được bằng FK/CHECK

Những quy tắc sau cần trigger (set-based, mọi trigger kiểm tra toàn bộ `inserted/deleted`, không đọc “hàng đầu tiên”): khoảng thành viên không chồng lấn (51004); dự báo chỉ cho mã thuộc vũ trụ tại ngày gốc (51041) và không thu hẹp thành viên làm mồ côi dự báo (51043); dự báo bất biến sau khi lưu (51040); thủ tục chỉ sửa một giá đã có khi có `@AllowUpdate` và lý do, đồng thời ghi `PriceCorrectionLog` (51012/51055); sổ cái đã đóng bất biến (51045) và không xoá (51046); nhật ký hiệu chỉnh chỉ thêm (51047). Xem `ERROR_CODES.md`, kiểm thử ở nhóm `INT`, `PROC`, `IMP`, `CONC`.
