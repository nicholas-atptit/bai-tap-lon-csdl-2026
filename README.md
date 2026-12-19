# MarketLab — Thiết kế và triển khai cơ sở dữ liệu quan hệ quản lý dữ liệu thị trường tài chính

Bài tập lớn học phần **Hệ quản trị cơ sở dữ liệu (INT14167)** — Học viện Công nghệ Bưu chính Viễn thông (PTIT).

MarketLab lưu dữ liệu giá cuối phiên của cổ phiếu HOSE/HNX trong Microsoft SQL Server, bảo vệ dữ liệu bằng
ràng buộc, giao dịch và phân quyền tối thiểu, đồng bộ định kỳ từ các API công khai, và khai thác dữ liệu qua một
ứng dụng web tiếng Việt gồm năm phân hệ. Sản phẩm hiện hành nằm trong thư mục [`marketlab/`](marketlab/README.md);
các thư mục `v2/`, `sql/`, `docs/`, `report/`, `slides/` là các phiên bản bài tập trước, được giữ nguyên để tra cứu
lịch sử.

> **Dữ liệu nhà cung cấp không được phân phối lại trong kho này.** Quyền phân phối lại dữ liệu DNSE/VNDIRECT chưa
> được xác lập. Kho chứa mã nguồn, lược đồ, tài liệu và bằng chứng tổng hợp; tệp dữ liệu thô
> `02_populate_genuine_data.sql` được tái tạo cục bộ bằng một lệnh có sẵn (xem mục 10).

---

## 1. Giới thiệu

Dữ liệu giá chứng khoán theo phiên tưởng như đơn giản nhưng rất dễ sai khi được lưu trong các tệp rời: một mã có
thể xuất hiện hai lần trong cùng một ngày, giá cao nhất có thể thấp hơn giá thấp nhất, ngày nghỉ lễ có thể bị ghi
như một phiên giao dịch, và một lần nhập lỗi có thể phá hỏng toàn bộ chuỗi thời gian. MarketLab đặt các quy tắc đó
vào chính SQL Server thay vì chỉ tin vào giao diện: khóa chính, khóa ngoại, ràng buộc CHECK, trigger, thủ tục nhập
dữ liệu all-or-nothing và phân quyền theo vai trò.

Ứng dụng đi kèm giúp người dùng cuối nhìn thấy cùng một dữ liệu mà cơ sở dữ liệu bảo vệ: duyệt danh mục và biểu đồ
giá, nhập tệp CSV/XLSX có xem trước, xuất CSV/XLSX/JSON, đồng bộ từ nhà cung cấp, khám phá lược đồ từ `sys.*`, và
chạy 16 truy vấn nghiệp vụ cùng các view, thủ tục, hàm, giao dịch mẫu ngay trong trình duyệt.

## 2. Thành viên nhóm

| Họ và tên | Mã sinh viên | Vai trò |
|---|---|---|
| Lương Minh Quân | D24DCKD070 | Thiết kế cơ sở dữ liệu, backend, đồng bộ dữ liệu, báo cáo |
| Phùng Quốc Khánh Nam | D24DCKD059 | Giao diện web, kiểm thử, slide và kịch bản thuyết trình |

Giảng viên hướng dẫn: **Vũ Tiến Tài**. Học phần: Hệ quản trị cơ sở dữ liệu — INT14167.

## 3. Mục tiêu nghiệp vụ

- **Một nguồn dữ liệu giá duy nhất** cho cổ phiếu và chỉ số HOSE/HNX, có ngày hiệu lực và nguồn gốc cho từng dòng.
- **Toàn vẹn dữ liệu ở tầng CSDL**: không trùng quan sát, OHLC hợp lệ, phiên giao dịch phải nằm trong lịch, mọi dòng
  giá phải thuộc một lô nhập và một tập dữ liệu.
- **Nhập dữ liệu có kiểm soát**: xem trước, phân loại từng dòng, từ chối dòng sai, không ghi một phần.
- **Đồng bộ lặp lại được**: tác vụ nền theo lịch, chạy tay, chạy lại toàn bộ lịch sử; dòng trùng được bỏ qua, giá bị
  nhà cung cấp điều chỉnh được đưa vào hàng chờ duyệt thay vì ghi đè.
- **Học và kiểm chứng SQL**: 16 truy vấn nghiệp vụ, 9 view, 11 thủ tục, 5 hàm, trigger và các tình huống
  COMMIT/ROLLBACK chạy được ngay trong ứng dụng.
- **Truy vết yêu cầu**: mỗi yêu cầu của học phần ánh xạ tới SQL, đối tượng CSDL, màn hình và bài kiểm thử.

## 4. Kiến trúc hệ thống

```text
┌──────────────────────────────┐
│ Trình duyệt (React 19 + TS)  │  http://127.0.0.1:8010
│ 5 phân hệ, tiếng Việt        │
└──────────────┬───────────────┘
               │ JSON /api/*
┌──────────────▼───────────────┐        ┌─────────────────────────┐
│ FastAPI + Uvicorn            │        │ Worker đồng bộ (tiến    │
│ kiểm tra tham số, xuất/nhập  │        │ trình riêng, 30 giây)   │
└──────────────┬───────────────┘        └────────────┬────────────┘
               │ pyodbc, Windows Authentication      │
┌──────────────▼─────────────────────────────────────▼────────────┐
│ SQL Server — CSDL MarketLab                                     │
│  dbo : bảng nghiệp vụ, view, hàm, thủ tục, trigger              │
│  ops : lô nhập, lịch đồng bộ, hàng chờ duyệt, phiên bản lược đồ │
│  stg : bảng tạm nhận dữ liệu tệp trước khi kiểm tra             │
│  app : thư viện truy vấn, metadata, demo giao dịch              │
└──────────────┬──────────────────────────────────────────────────┘
               │ HTTPS, API công khai không cần khóa
      ┌────────▼─────────┐      ┌──────────────────────┐
      │ DNSE chart API   │      │ VNDIRECT finfo API   │
      │ OHLCV cuối phiên │      │ danh mục, ngành, rổ  │
      └──────────────────┘      └──────────────────────┘
```

Mỗi yêu cầu HTTP mở một kết nối ngắn rồi `EXECUTE AS USER` vào `ml_reader` (chỉ đọc) hoặc `ml_operator` (được ghi
qua thủ tục). Không có mật khẩu trong kho, không có SQL tự do từ trình duyệt, và ứng dụng chỉ nghe trên
`127.0.0.1`.

## 5. Công nghệ

| Lớp | Công nghệ |
|---|---|
| Cơ sở dữ liệu | Microsoft SQL Server 2019+ (kiểm thử trên 17.0.1165.4), T-SQL, SSMS / `sqlcmd` |
| Backend | Python 3.11+ (kiểm thử trên 3.14), FastAPI, Uvicorn, pyodbc, httpx, openpyxl |
| Frontend | React 19, TypeScript, Vite, Vitest, Testing Library |
| Kiểm thử | pytest (unit, database, ingestion/API, browser), Playwright với Microsoft Edge |
| Công cụ | Windows, PowerShell 7, `uv`, Node.js 20+, ODBC Driver 18 for SQL Server |

## 6. Thiết kế cơ sở dữ liệu

### 6.1. Mô hình và chuẩn hóa

Lược đồ quan hệ đạt **3NF** với 11 bảng nghiệp vụ trong schema `dbo` (22 bảng người dùng nếu tính cả `ops`, `stg`,
`app`). Các bảng chính:

| Bảng | Vai trò | Khóa |
|---|---|---|
| `dbo.Exchange` | Sàn giao dịch, tiền tệ, biên độ giá | `ExchangeId` |
| `dbo.Industry` | Ngành ICB phân cấp | `IndustryId`, `ParentIndustryId` |
| `dbo.Instrument` | Cổ phiếu đang/theo dõi | `InstrumentId`; `UNIQUE(ExchangeId, Ticker)` |
| `dbo.Dataset` | Tập dữ liệu và nguồn gốc | `DatasetId` |
| `dbo.DataSource` | Nhà cung cấp, URL, ghi chú quyền | `SourceId` |
| `dbo.TradingSession` | Lịch phiên theo sàn | `(ExchangeId, TradeDate)` |
| `dbo.DailyPrice` | OHLCV cuối phiên | `(DatasetId, InstrumentId, TradeDate)` |
| `dbo.MarketIndex` | Chỉ số VNINDEX, VN30, HNX, HNX30 | `IndexId` |
| `dbo.IndexSnapshot` | Ảnh chụp thành phần chỉ số theo ngày | `SnapshotId` |
| `dbo.IndexSnapshotMember` | Giải N–N chỉ số–mã | `(SnapshotId, InstrumentId)` |
| `dbo.IndexPrice` | Giá trị chỉ số theo phiên | `(DatasetId, IndexId, TradeDate)` |

Các bảng vận hành `ops.ImportBatch`, `ops.ImportReject`, `ops.PriceRevision`, `ops.SyncJob`, `ops.SyncSchedule`,
`ops.SchemaVersion`… lưu lô nhập, dòng bị từ chối, hàng chờ điều chỉnh giá, lịch sử đồng bộ và phiên bản script.
Bảng `stg.PriceImport` là vùng đệm cho tệp tải lên.

Thiết kế loại bỏ phụ thuộc bắc cầu: `Ticker → Exchange → Currency, PriceLimit` tách thành `Exchange`;
`Ticker → Industry → Sector` tách thành `Industry`; tên công ty, sàn và đơn vị giá không lặp trong `DailyPrice`.
`DailyPrice` giữ khóa ngoại ghép `(DatasetId, BatchId)` để lô nhập và tập dữ liệu không bao giờ mâu thuẫn. Phân tích
đầy đủ 1NF/2NF/3NF, khóa dự tuyển và phụ thuộc hàm nằm trong [`docs/NORMALIZATION.md`](marketlab/docs/NORMALIZATION.md).

### 6.2. Đối tượng CSDL

Theo bằng chứng kiểm chứng trên CSDL vận hành (`marketlab/evidence/live_verification.json`):

| Nhóm | Số lượng |
|---|---|
| Bảng nghiệp vụ `dbo` | 11 |
| Tổng bảng người dùng | 22 |
| View nghiệp vụ | 9 |
| Thủ tục lưu trữ | 11 |
| Hàm do người dùng định nghĩa | 5 |
| Trigger | 1 (`trg_DailyPrice_TradingSession`) |
| Khóa ngoại | 24 |
| Ràng buộc CHECK | 35 |
| Unique index (không tính PK) | 13 |
| Default constraint | 30 |
| Truy vấn trong thư viện | 16 (`W01`–`W16`) |

Bộ SQL đầy đủ nằm trong [`marketlab/database/versioned`](marketlab/database/versioned) (V001–V004, chạy một lần, có
checksum) và [`marketlab/database/repeatable`](marketlab/database/repeatable) (R01–R07, `CREATE OR ALTER`).

### 6.3. ERD

![ERD khái niệm](marketlab/docs/erd/conceptual.png)

- [ERD khái niệm (SVG)](marketlab/docs/erd/conceptual.svg)
- [ERD vật lý — nhóm thị trường](marketlab/docs/erd/physical-market.svg)
- [ERD vật lý — nhóm vận hành](marketlab/docs/erd/physical-operations.svg)
- [ERD vật lý — nhóm tham chiếu](marketlab/docs/erd/physical-reference.svg)
- Mã nguồn sơ đồ: [`marketlab/docs/erd/model.json`](marketlab/docs/erd/model.json)

## 7. Ảnh chụp ứng dụng

Các ảnh dưới đây được chụp từ ứng dụng đang chạy với dữ liệu thật, dùng cho báo cáo và slide của bài tập.

| Tổng quan | Dữ liệu thị trường |
|---|---|
| ![Tổng quan](marketlab/deliverables/screenshots/overview.png) | ![Dữ liệu thị trường](marketlab/deliverables/screenshots/market-instruments.png) |

| Đồng bộ nhà cung cấp | Thực hành SQL |
|---|---|
| ![Đồng bộ](marketlab/deliverables/screenshots/data-sync.png) | ![Thực hành SQL](marketlab/deliverables/screenshots/lab-query.png) |

Bộ ảnh đầy đủ (31 ảnh, kèm `marks.json` chứa toạ độ điểm nhấn dùng khi dựng slide) nằm trong
[`marketlab/deliverables/screenshots`](marketlab/deliverables/screenshots).

## 8. Chức năng chính

1. **Tổng quan** — số mã, số quan sát, phiên mới nhất, độ phủ dữ liệu, biểu đồ và cảnh báo chất lượng.
2. **Dữ liệu thị trường** — danh mục cổ phiếu, hồ sơ doanh nghiệp, biểu đồ nến, so sánh nhiều mã, thống kê kỳ,
   lịch giao dịch; thêm mã mới hoặc tạm dừng theo dõi.
3. **Quản lý dữ liệu** — nhập CSV/XLSX hai bước (xem trước rồi ghi), báo cáo dòng bị từ chối, lịch sử lô nhập, xuất
   CSV/XLSX/JSON, đồng bộ tay và tự động, theo dõi tiến trình worker.
4. **Khám phá cơ sở dữ liệu** — duyệt bảng/view từ `sys.*`, xem cột, khóa, ràng buộc, chỉ mục, quan hệ và ERD; hiển
   thị số dòng thực tế.
5. **Thực hành SQL** — chạy 16 truy vấn tham số hóa, 9 view, 11 thủ tục, 5 hàm; minh họa CHECK/FK/NOT NULL bị từ chối,
   COMMIT/ROLLBACK và lỗi trong giao dịch; mọi thay đổi của phần minh họa đều được hoàn nguyên.

Điểm nhấn kỹ thuật: nhập dữ liệu all-or-nothing qua `stg.PriceImport` + `dbo.usp_ImportDailyPrices`; chống chạy
đồng thời bằng `sp_getapplock` và unique filtered index; phân quyền `ml_reader`/`ml_operator`; trigger buộc mỗi
dòng giá phải có phiên tương ứng; hàng chờ `ops.PriceRevision` cho giá bị nhà cung cấp điều chỉnh.

## 9. Cài đặt

Yêu cầu:

- Windows 10/11.
- SQL Server 2019 trở lên (đã kiểm thử trên 17.0 Developer) với đăng nhập Windows được phép tạo CSDL.
- ODBC Driver 18 for SQL Server.
- PowerShell 7, [`uv`](https://docs.astral.sh/uv/), Node.js 20+.
- Mạng cho lần chạy đầu (tải thư viện và dữ liệu nhà cung cấp).

```powershell
git clone https://github.com/nicholas-atptit/bai-tap-lon-csdl-2026.git
cd bai-tap-lon-csdl-2026
```

## 10. Triển khai cơ sở dữ liệu

### Cách 1 — Một lệnh (khuyến nghị)

```powershell
pwsh -ExecutionPolicy Bypass -File .\marketlab\Start-MarketLab.ps1
```

Script kiểm tra phụ thuộc và SQL Server, tạo hoặc nâng cấp CSDL `MarketLab` (**không bao giờ DROP**), nạp danh mục
lần đầu, dựng giao diện nếu cần, chạy web server và worker, kiểm tra `/api/health` rồi mở
<http://127.0.0.1:8010>. Ctrl+C dừng cả hai tiến trình. Tùy chọn: `-Port`, `-Database`, `-Server`, `-NoBrowser`,
`-NoWorker`.

Lần đồng bộ đầu tiên của CSDL rỗng được bắt đầu từ **Quản lý dữ liệu → Đồng bộ** (hoặc do worker thực hiện); lịch sử
được tải từ 2023-01-03.

### Cách 2 — Chỉ SSMS / `sqlcmd`

`marketlab/deliverables/sql/` dựng lại toàn bộ CSDL mà không cần Python:

| Tệp | Nội dung |
|---|---|
| `01_deploy_all.sql` | CSDL, bảng, ràng buộc, chỉ mục, hàm, view, thủ tục, trigger, vai trò, thư viện truy vấn |
| `02_populate_genuine_data.sql` | Dữ liệu nhà cung cấp đã lưu, dạng `INSERT` — **không có trong Git** |
| `03_business_queries.sql` | 16 truy vấn nghiệp vụ |
| `04_objects_demo.sql` | View, thủ tục, hàm |
| `05_integrity_transactions.sql` | Kiểm thử ràng buộc và giao dịch; mọi thay đổi đều ROLLBACK |

Vì `02` chứa dữ liệu nhà cung cấp, Git không theo dõi tệp này. Trên máy có mạng, tái tạo đúng dữ liệu bằng cơ chế
truy xuất có sẵn:

```powershell
cd marketlab\backend
uv sync --frozen
uv run python ..\scripts\bootstrap_real_data.py --database MarketLab
```

Lệnh triển khai lược đồ, nạp ngành/danh mục/ảnh chụp rổ chỉ số từ VNDIRECT, tải OHLCV từ DNSE bắt đầu từ
**2023-01-03**, rồi ghi `01`–`05` và `deliverables\demo\import_demo.csv`. Chạy lại an toàn: dữ liệu đã lưu được giữ
nguyên, chỉ các tệp xuất được ghi lại. Thêm `--verify` để dựng một CSDL dùng một lần `MarketLab_t_*_sql` bằng
`sqlcmd` và so sánh từng bảng với CSDL vận hành. Nếu nhà cung cấp không phản hồi, lệnh dừng và không bịa dữ liệu.

Sau đó:

```powershell
sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\sql\01_deploy_all.sql
sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\sql\02_populate_genuine_data.sql
```

`01_deploy_all.sql` từ chối chạy nếu CSDL đã tồn tại. Script triển khai của ứng dụng chỉ tạo/ALTER, ghi checksum
từng phiên bản và không xóa bảng hay dòng nghiệp vụ.

## 11. Khởi động một lệnh

```powershell
cd marketlab
pwsh -ExecutionPolicy Bypass -File .\Start-MarketLab.ps1
```

Từ thư mục gốc kho:

```powershell
pwsh -ExecutionPolicy Bypass -File .\marketlab\Start-MarketLab.ps1
```

Script tự động: kiểm tra `uv`/`npm`/ODBC Driver 18 → `uv sync --frozen` → kiểm tra SQL Server → áp script CSDL →
nạp danh mục nếu CSDL mới → `npm ci` + `npm run build` nếu giao diện chưa có/chưa cập nhật → chạy API và worker →
chờ health → mở trình duyệt.

## 12. Cấu trúc kho

```text
README.md                     Tài liệu này
LICENSE.md                    Giấy phép sử dụng hạn chế cho học tập/nghiên cứu
marketlab/                    SẢN PHẨM HIỆN HÀNH
  README.md                   Hướng dẫn sản phẩm
  Start-MarketLab.ps1         Khởi động một lệnh
  backend/marketlab/          FastAPI, pyodbc, đồng bộ, nhập/xuất, CLI
  frontend/                   React + TypeScript + Vite
  database/versioned/         V001–V004 (chạy một lần, có checksum)
  database/repeatable/        R01–R07 (view, thủ tục, hàm, trigger, bảo mật, truy vấn)
  tests/                      150 bài kiểm thử pytest
  scripts/                    Kiểm chứng, xuất SQL, ERD, báo cáo, slide, đóng gói
  docs/                       Chuẩn hóa, truy vết, nguồn dữ liệu, ERD, hướng dẫn chạy
  deliverables/               Báo cáo, slide, kịch bản, bàn giao, SQL, ảnh chụp
  evidence/                   Kết quả kiểm thử và kiểm chứng trên CSDL vận hành
v2/                           Lõi quan hệ V2 và workstation (bài tập trước)
sql/ data/ docs/ report/ slides/ tests/ scripts/
                              Bài tập V1 trên nhánh main (giữ nguyên lịch sử)
```

## 13. Kiểm thử và kết quả

### 13.1. Kiểm thử tự động

```powershell
cd marketlab\frontend
npm ci
npm run build                                  # the browser tests need the built interface
npm test                                       # 7 bài Vitest
npm run typecheck                              # tsc --noEmit
cd ..\backend
uv run pytest                                  # 150 bài: unit, database, ingestion/API, browser
```

Kết quả của lần chạy đầy đủ gần nhất (2026-12-20, SQL Server 17.0.1165.4):

| Bộ kiểm thử | Số bài | Kết quả | Bằng chứng |
|---|---:|---|---|
| Unit + Database (deploy, ràng buộc, quyền, view, hàm, thủ tục, truy vấn) | 76 | PASS | `evidence/pytest_database.xml` |
| Ingestion/API (đồng bộ, nhập, xuất, explorer, SQL Lab) | 44 | PASS | `evidence/pytest_ingestion_api.xml` |
| Browser (Playwright + Edge) | 30 | PASS | `evidence/pytest_browser.xml` |
| Frontend (Vitest) | 7 | PASS | `evidence/vitest.json` |

Tổng: **150 bài pytest + 7 bài Vitest, 0 FAIL**. Các bài kiểm thử CSDL tạo những CSDL dùng một lần tên
`MarketLab_t_*` và chỉ xóa chính chúng; CSDL vận hành không bị mở bởi bộ kiểm thử.

### 13.2. Kiểm chứng trên CSDL vận hành

`marketlab/evidence/live_verification.md` ghi **24 PASS, 0 FAIL**:

- Mọi dòng giá đến từ đồng bộ nhà cung cấp; không có dữ liệu mô phỏng trong CSDL vận hành.
- Không có khóa ngoại/CHECK bị tắt hoặc không tin cậy; `DBCC CHECKCONSTRAINTS` không có dòng vi phạm.
- Đối soát DNSE: **60.583/60.583** quan sát giá khớp (0 thiếu, 0 thừa, 0 lệch giá/khối lượng); chỉ số **3.937/3.937** khớp.
- Giao diện và SQL khớp nhau: chỉ tiêu tổng quan, giá đóng cửa, số dòng bảng/view, kết quả 16 truy vấn và ba định dạng xuất.

### 13.3. Kiểm chứng bộ script SSMS

`marketlab/evidence/sql_scripts_verification.json` ghi cả 5 script `01`–`05` **PASS**; CSDL dựng lại bằng `sqlcmd`
có **dữ liệu giống hệt** CSDL vận hành ở cả 8 bảng được so sánh; **9/9** phép thử ràng buộc bị chặn, 0 phép thử lọt.

### 13.4. Phạm vi dữ liệu thật

| Chỉ tiêu | Giá trị |
|---|---|
| Mã theo dõi | 63 (VN30, HNX30 và các mã còn trong ảnh chụp VN30 1/2026) |
| Quan sát giá | 60.583 |
| Giá trị chỉ số | 3.937 |
| Phiên giao dịch | 986, từ 2023-01-03 đến 2026-12-18 |
| Quan sát thiếu so với lịch đầy đủ | 183 (hiển thị công khai trong Data quality) |

## 14. Hạn chế

- Ứng dụng **không có đăng nhập người dùng**; chỉ nghe trên `127.0.0.1` và dành cho một người dùng cục bộ. Không
  triển khai ra mạng.
- Dữ liệu **cuối phiên**, giá đã điều chỉnh theo nhà cung cấp; không lưu sự kiện doanh nghiệp nên không giải thích
  được từng lần điều chỉnh.
- Phụ thuộc hai API công khai không có cam kết dịch vụ; **quyền phân phối lại dữ liệu chưa được xác lập**.
- Lịch sử thành phần chỉ số chỉ gồm các ảnh chụp đã ghi, không phải chuỗi thay đổi đầy đủ.
- Chưa có lịch sao lưu tự động; chưa kiểm thử tải với khối lượng lớn hơn nhiều bậc.
- Chỉ kiểm thử trên SQL Server 17.0.1165.4; các phiên bản 2019/2022 chưa được chứng nhận runtime.
- Script khởi động yêu cầu Windows + PowerShell 7.

## 15. Tài liệu và bàn giao

| Tài liệu | Đường dẫn |
|---|---|
| Báo cáo bài tập lớn (DOCX/PDF) | [`deliverables/report/BaoCao_MarketLab.docx`](marketlab/deliverables/report/BaoCao_MarketLab.docx) · [PDF](marketlab/deliverables/report/BaoCao_MarketLab.pdf) |
| Slide thuyết trình 27 slide (PPTX/PDF) | [`deliverables/presentation/MarketLab_ThuyetTrinh.pptx`](marketlab/deliverables/presentation/MarketLab_ThuyetTrinh.pptx) · [PDF](marketlab/deliverables/presentation/MarketLab_ThuyetTrinh.pdf) |
| Kịch bản thuyết trình | [`deliverables/presentation/KichBan_ThuyetTrinh.docx`](marketlab/deliverables/presentation/KichBan_ThuyetTrinh.docx) · [PDF](marketlab/deliverables/presentation/KichBan_ThuyetTrinh.pdf) |
| Hướng dẫn demo | [`deliverables/presentation/HuongDan_Demo.docx`](marketlab/deliverables/presentation/HuongDan_Demo.docx) · [PDF](marketlab/deliverables/presentation/HuongDan_Demo.pdf) |
| Bàn giao cá nhân | [`Handoff_Luong_Minh_Quan`](marketlab/deliverables/handover/Handoff_Luong_Minh_Quan.pdf) · [`Handoff_Phung_Quoc_Khanh_Nam`](marketlab/deliverables/handover/Handoff_Phung_Quoc_Khanh_Nam.pdf) |
| Hướng dẫn chạy cho người chấm | [`docs/HUONG_DAN_CHAY.md`](marketlab/docs/HUONG_DAN_CHAY.md) |
| Chuẩn hóa 1NF/2NF/3NF | [`docs/NORMALIZATION.md`](marketlab/docs/NORMALIZATION.md) |
| Truy vết yêu cầu môn học | [`docs/TRACEABILITY.md`](marketlab/docs/TRACEABILITY.md) |
| Nguồn dữ liệu và quyền | [`docs/DATA_SOURCES.md`](marketlab/docs/DATA_SOURCES.md) |
| Bộ script SQL | [`deliverables/sql`](marketlab/deliverables/sql) |

## 16. Quyền sử dụng dữ liệu và giấy phép

Dữ liệu thị trường được truy xuất từ các endpoint công khai của **DNSE** và **VNDIRECT**. Việc truy xuất không
chuyển quyền sở hữu hoặc quyền phân phối lại dữ liệu nguồn; quyền đó vẫn thuộc nhà cung cấp/chủ thể quyền. Kho này
**không** chứa bản ghi thô, bản sao lưu CSDL hay tệp `02_populate_genuine_data.sql`; tệp đó chỉ được sinh cục bộ
cho mục đích học tập.

Mã nguồn và tài liệu của đồ án được phát hành theo [`LICENSE.md`](LICENSE.md) — **MarketLab VN30 — Restricted
Research and Academic Use License (2026)**. Đây là giấy phép hạn chế, không phải giấy phép nguồn mở. Quyền theo
pháp luật và điều kiện của bên thứ ba vẫn được giữ nguyên.

---

### Lịch sử phiên bản

- **marketlab/** — sản phẩm hiện hành: dữ liệu thật, 5 phân hệ, 150 bài kiểm thử, báo cáo/slide tiếng Việt.
- **v2/** — lõi quan hệ V2 và lớp workstation, dữ liệu mô phỏng cho bài giảng; giữ để tham chiếu.
- **sql/, docs/, report/, slides/** — bài tập V1 trên nhánh `main`; giữ nguyên lịch sử.
