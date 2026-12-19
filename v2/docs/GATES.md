# Nghiệm thu tích hợp · 19/12/2026

**BLOCKED trước phát hành.** Bảng này thay thế kết luận của các đợt cũ bên dưới. Tiếp quản từ c75b44eaa78912f42e715123b2d374a2ac4ff27b. Bản b2d02b8134d2ef9c3ab9ea10a5ef62284ef5da98 đã chạy thử trong clone cục bộ. SHA của mỗi lần chạy mới nằm trong summary.json cùng clone_sha. Chưa có commit nào được nghiệm thu đầy đủ.

| Cổng | Trạng thái | Bằng chứng và giới hạn |
|---|---|---|
| Historical upstream baseline | PASS trong phạm vi đối chiếu | main c8f7c3924594e8b135e4f02a7548a9bdddcd8a38. Cả 8 file có tên máy vẫn công khai, giống từng byte với Git và SHA-256 trong v2/evidence/baseline_exceptions.json. Không sửa V1 hay lịch sử. |
| V2 và mọi file ngoài ngoại lệ | PASS khi quét ứng viên | 12/12 kiểm tra. Trong clone riêng, thử đổi một byte của log V1 và thêm tên máy viết khác hoa thường vào file V2 đều bị từ chối. Đã khôi phục và xác minh cây sạch. Ngoại lệ chỉ dành cho định danh máy có sẵn trong 8 blob cố định. Phải quét lại sau khi dựng tài liệu mới. |
| API cục bộ, web và tài liệu sinh tự động | PASS trên clone b2d02b8 | 5/5 kiểm tra hợp đồng, npm ci, Vitest 17/17, TypeScript, Vite, sáu bộ sinh và manifest. |
| SQL và clone đầy đủ | BLOCKED | SQLSTATE 08001 trong tài khoản sandbox. Hai dịch vụ SQL đang chạy, Driver 18 có mặt. Không thay đổi xác thực, không mở database nghiên cứu. |
| Kiểm thử cần database | NOT RUN | Kiểm tra DEMO-03c, APP-05/06, APP-41/42, E2E và toàn bộ các nhóm bằng results.json của lần chạy mới. Không gộp kết quả cũ. |
| Office và duyệt trực quan | BLOCKED | COM 0x80070520. Chưa có PDF tích hợp hoặc ảnh giao diện chạy với SQL. Bản Office/PDF trong Git vẫn thuộc đợt lõi. |
| Phạm vi loại trừ | NOT APPLICABLE chỉ khi có lý do trong từng bản ghi | Không nâng NOT RUN hoặc BLOCKED thành PASS. Chưa xác minh multi-instance, Availability Group, point-in-time restore, cache lạnh, edition khác và chuyển đổi từ 12 bảng. |

## Chạy trong tài khoản Windows có quyền SQL

Chạy từ PowerShell bằng Python 3, không cần thay đổi execution policy. Verify-Interactive.ps1 cũng dùng cùng bộ điều phối. Cần Git, uv, Python 3.14, npm, sqlcmd, Driver 18, Edge hoặc Chrome, Pandoc, Word và PowerPoint. Lần chuẩn bị cần cache hoặc quyền tải gói.

~~~powershell
python -X utf8 v2/scripts/verify_interactive.py
~~~

Lệnh trên chạy từ gốc repo. Thư mục MarketLab-Verification nằm cạnh repo và chứa LATEST.txt trỏ đến lần chạy riêng. Không công bố dữ liệu thô. Script kiểm tra HEAD sạch, clone, cài gói, chạy suite và benchmark trên database thử có GUID riêng, ghi scratch.jsonl, thu ảnh và soạn tài liệu trong clone khi cổng dữ liệu đạt. Thư mục pages chứa ảnh render để duyệt từng trang, không phải bằng chứng tự động đạt về bố cục. Xem summary.json, SUMMARY.md, SHA256SUMS, các log, clone/v2/evidence/runs và clone/v2/evidence/final. Không tự push.

---

## Hồ sơ lịch sử trước khi tách phạm vi công bố

## Ứng viên tích hợp V2.1 · chưa phát hành

Lõi V2 giữ 17 bảng, 21 FK, 31 CHECK, 15 trigger và 3 role. Số view / thủ tục / hàm lần lượt là 4 / 4 / 3 ở V1, 6 / 5 / 6 ở lõi V2 và 13 / 6 / 14 sau khi cài schema api. Hai user WITHOUT LOGIN thuộc các role hiện có. Có 11 màn hình, nhập CSV qua staging và kiểm tra Q17 sau demo 03.

Xem [cách chạy](../app/README.md) và [quyết định phát hành](../FINAL_RELEASE_AUDIT.md). Các số liệu và cổng kiểm thử bên dưới thuộc bản lõi trước tích hợp.

# GATES — cổng chấp nhận G1–G14, đánh giá trung thực

Mỗi cổng ghi trạng thái, **bằng chứng** (test/tệp có thể chạy lại) và **điều chưa được chứng minh**. Không cổng nào được ghi PASS khi có chặn; chặn được nêu chính xác. Số liệu tổng hợp lấy từ `evidence/final/SUMMARY.md` (sinh tự động từ `results.json`), không nhập tay ở đây.

Thang: **PASS** — bằng chứng chạy được và đạt trong phạm vi ghi rõ · **PASS (có giới hạn)** — đạt nhưng có phần chưa chứng minh nêu ngay bên dưới · **PARTIAL** — chỉ một phần · **NOT VERIFIED** — không thể kiểm trong môi trường này.

| Cổng | Nội dung | Trạng thái |
|---|---|---|
| G1 | Cô lập Git | **PASS** (cục bộ) |
| G2 | Đúng đắn CSDL | **PASS (có giới hạn)** |
| G3 | Triển khai | **PASS (có giới hạn)** |
| G4 | Migration | **PASS (có giới hạn)** |
| G5 | Đúng đắn SQL | **PASS** |
| G6 | An toàn giao dịch | **PASS (có giới hạn)** |
| G7 | Chất lượng dữ liệu | **PASS** |
| G8 | Tích hợp nghiên cứu | **PASS (có giới hạn)** |
| G9 | Hiệu năng | **PASS (có giới hạn)** |
| G10 | Bảo mật | **PASS (có giới hạn)** |
| G11 | Tài liệu | **PASS (có giới hạn)** |
| G12 | Sẵn sàng bảo vệ | **PARTIAL** |
| G13 | An toàn công bố | **PASS** (kiểm tra cục bộ; chưa đẩy lên remote) |
| G14 | Tái lập | **PASS (có giới hạn)** |

## G1 — Cô lập Git: PASS (cục bộ)
* Nhánh `improvement/marketlab-v2-database-hardening`; `main` giữ ở `c8f7c39`; không force-push, không `reset --hard`, không viết lại lịch sử. Mọi thay đổi nằm trong `v2/`.
* Các tệp V1 **byte-identical** với `c8f7c39`: `COMPAT-00` và `scripts/check_v2_publication.py` (có đối chứng âm: chèn một bí mật giả thì cổng FAIL).
* Nhánh `origin/feature/marketlab-working-product` (có dữ liệu nghiên cứu thật) **không** được dùng.
* **Chưa làm:** đẩy nhánh lên remote công khai và tạo draft PR — hành động hướng ra ngoài, chờ sinh viên chấp thuận.

## G2 — Đúng đắn CSDL: PASS (có giới hạn)
* Bằng chứng: nhóm `INT` (từng ràng buộc/trigger với mã lỗi **chính xác**), `EVAL` (định nghĩa đánh giá = oracle Python độc lập), `PROC`, `IMP`.
* Chưa chứng minh: mọi tổ hợp đầu vào (kiểm thử không phải chứng minh hình thức); chuẩn hoá phân tích bằng tay; `DailyPrice` là ngoại lệ BCNF có chủ ý.

## G3 — Triển khai: PASS (có giới hạn)
* Cài mới và cài lặp: nhóm `DEP`; `all_in_one.sql` được sinh và kiểm `--check`; từ chối tiếp quản CSDL lạ.
* Chỉ trên **SQL Server 17.0.1165.4 Developer**; phiên bản khác **NOT VERIFIED**.

## G4 — Migration: PASS (có giới hạn)
* V1 → V2: `MIG-04` (không mất dữ liệu, băm SHA-256 từng dòng), `MIG-07` (trùng bản cài mới), `MIG-10` (idempotent), `MIG-11` (tiếp tục sau gián đoạn), `MIG-12..14` (từ chối CSDL lạ, trigger tắt, lược đồ bị sửa).
* **Không hỗ trợ / chưa kiểm:** lược đồ 12 bảng cũ → V1 → V2; downgrade.

## G5 — Đúng đắn SQL: PASS
* 30 truy vấn (giữ + mới) chạy trong tệp `07*.sql` và độc lập: mỗi truy vấn = phép tính Python từ dữ liệu fixture (`QRY-*`); hai đối chứng âm cho thấy lỗi V1 thật sự sai (`QRY-CTRL1`, `QRY-CTRL2`).
* 8 truy vấn V1 có lỗi được sửa; kết quả rỗng (Q03, hai mẫu của Q11) được giải thích.

## G6 — An toàn giao dịch: PASS (có giới hạn)
* Hợp đồng giao dịch từng thủ tục, savepoint, trạng thái giao dịch hỏng, dọn dẹp sau ROLLBACK: `PROC-12`, `PROC-14`, `PROC-17`, `PROC-18`, `PROC-18b`, `PROC-19`; hai phiên thật và 5 mức cô lập: nhóm `CONC`; demo không để lại dữ liệu: `DEMO-04a`, `DEMO-04b`, `DEMO-07`.
* **NOT VERIFIED** (`CONC-20`, trạng thái NOT RUN): nhiều instance/Availability Group/replica; leo thang khoá dưới tải; thông lượng ghi cao. Các cuộc đua lặp 8 lần chứng minh bất biến, không phải tỉ lệ.
* Sao lưu/khôi phục: full backup `COPY_ONLY` → khôi phục vào CSDL **mới** đạt (`evidence/backup_restore/result.json`); **point-in-time restore NOT VERIFIED**; tệp `.bak` còn trong thư mục sao lưu của instance, cần dọn tay.

## G7 — Chất lượng dữ liệu: PASS
* Thiếu ≠ 0 (điểm NULL, `EVAL-09`, `EVAL-10`), ba loại thiếu (Q28), phạm vi dataset (`ObservedThrough`), đủ điều kiện theo thời điểm (7 trạng thái, tổng = số dự báo lưu, `EVAL-07`), nguồn gốc (Q25, Q26, `ImportBatch`).

## G8 — Tích hợp nghiên cứu: PASS (có giới hạn)
* `RESEARCH_INTEGRATION_MATRIX.md`: mười kho, SHA đầy đủ, phân loại CORE/EXTENSION/REFERENCE ONLY/OUT OF SCOPE; mỗi khái niệm CORE gắn một ý tưởng CSDL và test.
* Đây là đánh giá tài liệu (không có test máy cho "mục đích học thuật"); chỉ đọc README/manifest, không chạy lại hay xác minh kết quả thực nghiệm của các kho; các kho không có giấy phép mở nên chỉ tham chiếu ý tưởng.

## G9 — Hiệu năng: PASS (có giới hạn)
* Mọi con số đến từ `evidence/benchmark/results.json` (10k/100k/1M dòng, `STATISTICS IO/TIME`, trung vị 5 lần). Không dùng phần trăm cải thiện nào thiếu hai số đo.
* Không chứng minh: chi phí ghi của chỉ mục; `IX_ModelRun_Model`; I/O lạnh; nguyên nhân B10 chậm khi thiếu `IX_Prediction_Date`.

## G10 — Bảo mật: PASS (có giới hạn)
* Ba vai trò thử bằng `EXECUTE AS USER … WITHOUT LOGIN` (nhóm `SEC`, `DEMO-05`): đúng mã từ chối (229, 1088). Không có mật khẩu/đăng nhập thật.
* Chưa làm: TDE, Row-Level Security, SQL Server Audit; `db_owner`/`sysadmin` luôn qua được trigger.

## G11 — Tài liệu: PASS (có giới hạn)
* `DOCS-01` (đủ tệp), `DOCS-03` (mọi mã test được trích dẫn có thật trong lần chạy), `DOCS-04` (ERD = lược đồ sống), `DOCS-05` (mã lỗi có tài liệu), `DOCS-06` (số đối tượng nêu trong tài liệu = CSDL thật), `DOCS-07` (không tuyên bố BCNF chung, không khẳng định đầu tư).
* Báo cáo, slide, sổ tay truy vấn, từ điển dữ liệu **được sinh từ tệp bằng chứng**; các trang đã được xuất và xem lại bằng mắt. Phần văn xuôi do người viết, có thể có sai sót không máy nào bắt được.

## G12 — Sẵn sàng bảo vệ: PARTIAL
* Có: 5 demo + tệp tổng hợp, mỗi demo được test chạy tự động (`DEMO-00` … `DEMO-08`); sổ tay vấn đáp 64 câu; sổ tay truy vấn có câu hỏi vấn đáp riêng.
* **Không thể xác minh:** việc sinh viên tự trình bày và giải thích SQL trực tiếp. Tôi chỉ chứng minh được tài liệu và kịch bản chạy đúng; cần sinh viên tập dượt.

## G13 — An toàn công bố: PASS
* `scripts/check_v2_publication.py`: V1 nguyên vẹn, không bí mật/đường dẫn riêng, không loại tệp bị cấm, kích thước hợp lý, dữ liệu chỉ mô phỏng, tệp sinh đồng bộ; đối chứng âm đạt. Đầu ra bằng chứng đã ẩn tên đăng nhập Windows và tên máy (`DEMO-99`).
* Dữ liệu nghiên cứu thật, nhánh dữ liệu thật và tệp bị hạn chế quyền **không** nằm trong nhánh.

## G14 — Tái lập: PASS (có giới hạn)
* Phương pháp: clone cục bộ nhánh đã commit vào một thư mục mới và chạy lại từ đó (`build_v2.py --check`, cổng công bố, triển khai CSDL mới và các nhóm test chính). Kết quả ghi ở tệp trên, **kèm SHA đã clone**.
* **Kết quả thực tế** (`evidence/final/clone_repro.json`): clone cục bộ commit `7725433` vào thư mục mới; 5 kiểm tra `--check`/cổng công bố đều exit 0; chạy ĐẦY ĐỦ bộ test từ bản clone: 286 PASS, 1 NOT RUN (CONC-20), 6 NOT APPLICABLE, 0 FAIL — trùng lần chạy trong cây làm việc.
* Giới hạn: cùng một máy, cùng một instance, cùng phiên bản engine; không phải một máy sạch khác.
