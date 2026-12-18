# TRANSACTIONS_CONCURRENCY — giao dịch, khoá, cô lập và deadlock (V2)

Mọi con số trong tài liệu này đến từ phép chạy thực trên **SQL Server 17.0.1165.4 (2025) Standard Developer Edition**, một instance, một máy. Test nằm ở `v2/tests/t_proc.py`, `t_conc.py`, `t_import.py`; kết quả máy-đọc-được ở `v2/evidence/final/results.json`. Mục không chạy được ghi **NOT VERIFIED**.

## 1. ACID — mỗi tính chất được bảo đảm bởi cơ chế nào

| Tính chất | Cơ chế trong V2 | Bằng chứng |
|---|---|---|
| **Atomicity** | `usp_AddPrediction`, `usp_InsertDailyPrice` tự mở `BEGIN TRAN` khi `@@TRANCOUNT=0`; lỗi giữa chừng ⇒ không dư `ForecastOrigin` mồ côi. `usp_ImportDailyPrices` hoặc ghi **tất cả** dòng hợp lệ hoặc không dòng nào (`ABORT`). Trigger đa dòng: một lệnh `UPDATE` 17 dòng bị từ chối **cả lệnh** | `PROC-14`, `IMP-*`, `INT-21` |
| **Consistency** | PK/FK/CHECK/UNIQUE khai báo + 15 trigger set-based cho quy tắc liên bảng (xem `ERROR_CODES.md`) | `INT-01…53` |
| **Isolation** | Khoá phạm vi `UPDLOCK,HOLDLOCK` ở các “kiểm tra rồi ghi”; chỉ mục unique có điều kiện làm “get-or-create” an toàn; thử cả 5 mức cô lập (§5) | `CONC-01…18` |
| **Durability** | Sổ cái nhập (`ImportBatch`) ghi bản ghi `FAILED` **ngoài** giao dịch đã rollback — bền kể cả khi lần nạp thất bại; sao lưu/khôi phục: xem §8 | `IMP-*` (FAILED ledger), §8 |

## 2. Hợp đồng giao dịch của từng thủ tục ghi

| Thủ tục | Không có giao dịch của người gọi | Trong giao dịch của người gọi | Lỗi do thủ tục tự phát hiện | Lỗi từ trigger |
|---|---|---|---|---|
| `usp_InsertDailyPrice` | tự `BEGIN…COMMIT`; lỗi ⇒ rollback toàn bộ | `SAVE TRANSACTION`; lỗi ⇒ rollback về savepoint, giao dịch người gọi dùng tiếp (`XACT_STATE()=1`) | 51010–51014, 51044, 51012, 51055 → khả phục hồi | kiểm tra trước khi ghi nên hầu như không xảy ra |
| `usp_AddPrediction` | như trên | như trên | 51013–51015, 51002, 51041 → khả phục hồi | như trên |
| `usp_ImportDailyPrices` | tự quản lý **hai** giao dịch (nạp + sổ cái FAILED) | **từ chối** (51050): sổ cái phải bền, không thể bền bên trong giao dịch người gọi | 51051–51054 | — |
| `usp_GetModelPerformance`, `usp_CompareModels` | chỉ đọc | chỉ đọc | 51016–51021 | — |

Cả hai thủ tục ghi dùng `SET XACT_ABORT OFF` **có chủ ý** (lý do ở §3).

## 3. Phép đo hành vi engine (SQL Server 17.0) — thay cho các giả định

Thí nghiệm dùng kết nối `autocommit` + `BEGIN TRAN` tường minh (pyodbc `autocommit=False` bật *implicit transactions* nên gây nhiễu). Cột “State” là `XACT_STATE()` ngay sau lỗi, trong `CATCH`.

| Tình huống | `@@TRANCOUNT`/`XACT_STATE()` sau lỗi | Việc trước đó của người gọi | Test |
|---|---|---|---|
| Lỗi thủ tục (`THROW`) hoặc lệnh lỗi thường, `XACT_ABORT OFF`, trong `TRY…CATCH` | state **1** | còn nguyên; rollback về savepoint dùng được | `PROC-12`, `PROC-20` |
| `THROW` **từ trigger**, trong `TRY…CATCH` của người gọi | state **−1** (doomed: chỉ còn `ROLLBACK`) | mất (khi rollback) | `PROC-18` |
| `THROW` từ trigger, **không** có `TRY…CATCH` | `@@TRANCOUNT=0` — engine rollback **toàn bộ** giao dịch | **mất sạch** | `PROC-18b` |
| `XACT_ABORT ON` + lỗi bất kỳ (trong `TRY…CATCH`) | state **−1** | savepoint không bao giờ chạy | `PROC-19` |

**Hệ quả thiết kế.** (a) Nhánh `ROLLBACK TRANSACTION <savepoint>` của V1 dưới `XACT_ABORT ON` là mã chết (`BASELINE_AUDIT` B-10); (b) V2 dùng `XACT_ABORT OFF`; (c) vì lỗi trigger không phục hồi được, thủ tục **kiểm tra lại mọi luật của trigger trước lần ghi đầu tiên** để lỗi đến dưới dạng khả phục hồi (`PROC-17`: 51041 đến ở state 1, không có `ForecastOrigin` mồ côi).

Một đính chính so với giả định ban đầu của tôi: tôi từng cho rằng lỗi trigger luôn để lại state −1; phép đo cho thấy còn một nhánh khác (không `TRY…CATCH` ⇒ mất cả giao dịch). Tài liệu này theo phép đo.

## 4. Thí nghiệm hai phiên (cô lập thực sự — hai kết nối, hai luồng)

Chặn được **chứng minh** bằng `sys.dm_exec_requests.blocking_session_id` (không chỉ bằng thời gian chờ).

| ID | Tình huống | Kết quả quan sát |
|---|---|---|
| CONC-01 | Cùng một giá do hai phiên chèn | B bị chặn bởi A (khoá phạm vi), sau đó thấy dòng của A và ghi `AlreadyPresent`; 1 dòng, không lỗi |
| CONC-02 | Cùng khoá, **giá trị khác** | B chờ rồi lỗi **51012**; giá trị của A còn lại (không mất cập nhật) |
| CONC-03 | Hai nhân viên điền hai ô trống khi chưa có lô thủ công | Đúng **một** lô `MANUAL_ENTRY` đang mở, cả hai dòng gắn vào đó (chỉ mục unique có điều kiện `UX_ImportBatch_OpenManual`) |
| CONC-04 | Cùng tệp (cùng SHA-256) nhập đồng thời, **8 lần** | mỗi lần: đúng 1 lô `CLOSED`, 1 lô `FAILED` (51052 hoặc 51054), đúng 1 dòng giá |
| CONC-05 | Hai tệp khác SHA, cùng khoá, cùng giá trị, 8 lần | 1 dòng giá; đúng một lô ghi nhận “accepted”; mọi lần thử đều có dòng sổ cái |
| CONC-06 | Hai tệp cùng khoá, giá trị khác, 8 lần | 1 dòng giá, 1 bên thắng, không trộn giá trị |
| CONC-08 | Hai phiên chèn khoảng thành viên **chồng lấn**, 8 lần | không bao giờ cả hai cùng lưu: kết quả là một lỗi 51004 hoặc một nạn nhân deadlock 1205 |
| CONC-09/10 | Chèn dự báo × thu hẹp thành viên (hai thứ tự) | bên sau **bị chặn** rồi bị từ chối (51043 hoặc 51041); không dự báo nào nằm ngoài vũ trụ |
| CONC-18 | Deadlock cố ý (cập nhật ngược thứ tự) | engine giết đúng **một** phiên bằng **1205**, rollback nó; phiên kia chạy tiếp; **thử lại** của nạn nhân thành công |

CONC-08: trong 8 lần đua, kết quả quan sát được là 6 lần lỗi 51004 và 2 lần deadlock 1205 (số lần có thể khác ở máy/lần chạy khác; điều được khẳng định là *bất biến* “không bao giờ cả hai cùng lưu”, không phải tỉ lệ).

## 5. Năm mức cô lập — mỗi hiện tượng được tái hiện

| Mức | Hiện tượng | Test | Quan sát |
|---|---|---|---|
| READ UNCOMMITTED | **dirty read** | CONC-12 | thấy +0.5 chưa commit; giá trị biến mất sau khi người ghi rollback |
| READ COMMITTED (mặc định) | chặn đọc bẩn | CONC-11 | người đọc chờ (hết hạn khoá `1222` sau 0.6 s) |
| READ COMMITTED | **non-repeatable read** | CONC-13 | cùng một `SELECT` trả 0 rồi +0.25 trong một giao dịch |
| READ COMMITTED | **phantom** | CONC-16 | đếm trong cùng khoảng: 0 → 1 |
| REPEATABLE READ | chặn non-repeatable | CONC-14 | người ghi bị chặn (1222), hai lần đọc khớp |
| SERIALIZABLE | chặn phantom (khoá phạm vi) | CONC-17 | người chèn bị chặn (1222), hai lần đếm bằng nhau (0, 0) |
| SNAPSHOT | không chặn | CONC-15 | người đọc không bao giờ bị chặn, thấy ảnh chụp (0) dù người ghi đã commit; giao dịch mới thấy +0.25 |

Sau mọi thí nghiệm, `CONC-19` xác nhận dữ liệu hạt giống nguyên vẹn (dataset 1: 280 dòng giá, checksum khối lượng bằng fixture).

## 6. Race condition đã tìm và cách chặn

| Race | Cơ chế chặn |
|---|---|
| “Kiểm tra tồn tại rồi INSERT” cho cùng khoá giá/dự báo | `WITH (UPDLOCK, HOLDLOCK)` trên phép kiểm tra (khoá phạm vi giữ đến COMMIT) |
| Hai lần nhập cùng tệp | chỉ mục unique có điều kiện `UX_ImportBatch_Source (DatasetId, SourceSha256) WHERE Status<>'FAILED'` → 51052; trùng khoá giá đồng thời → 51054 (thử lại) |
| Hai nhân viên cùng tạo lô thủ công | `UX_ImportBatch_OpenManual` — “get-or-create” không cần khoá ứng dụng |
| Hai khoảng thành viên chồng lấn đồng thời | trigger kiểm tra chồng lấn trong cùng giao dịch; bên thua nhận 51004 hoặc 1205 |
| Thu hẹp thành viên làm mồ côi dự báo đang chèn | trigger `tr_IndexMembership_Dependents` ↔ `tr_Prediction_Eligibility` tuần tự hoá hai chiều (CONC-09/10) |

V1 không có các chốt này cho nhập dữ liệu (xem B-18, **CODE-ANALYSIS ONLY** — chưa tái hiện được cho kịch bản V1).

## 7. Khuyến nghị cho ứng dụng gọi

* Bọc lời gọi trong `TRY…CATCH`, kiểm tra `XACT_STATE()`; nếu `-1` thì `ROLLBACK` rồi **thử lại toàn bộ** giao dịch.
* Thử lại tối đa vài lần cho 1205/51054; không thử lại 51012, 51041, 51044… (lỗi nghiệp vụ, không phải tranh chấp).
* Không bật `XACT_ABORT ON` ở phiên gọi nếu muốn dùng savepoint của thủ tục.

## 8. Sao lưu / khôi phục

Xem `BACKUP_RESTORE.md` (kết quả thật hoặc blocker chính xác; không có CSDL của người dùng bị chạm tới).

## 9. Không được xác minh

* **CONC-20 — NOT VERIFIED**: nhiều instance/Availability Group/replica; leo thang khoá dưới tải (cần ≥ 5000 khoá/lệnh) — chỉ thử một instance; benchmark chỉ nêu số liệu cho cỡ dữ liệu đã chạy.
* Chưa đo thông lượng ghi đồng thời cao (nhiều luồng liên tục); các “đua” ở trên là 8 lần mỗi kịch bản.
