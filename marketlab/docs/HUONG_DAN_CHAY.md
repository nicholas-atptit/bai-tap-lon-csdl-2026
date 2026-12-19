# MarketLab – Hướng dẫn chạy (cho người chấm)

## Yêu cầu

Windows; SQL Server 2019 trở lên (đã kiểm thử trên bản 17.0 Developer), đăng nhập Windows có quyền tạo cơ sở dữ
liệu; ODBC Driver 18 for SQL Server; PowerShell 7; [uv](https://docs.astral.sh/uv/); Node.js 20 trở lên.
Lần chạy đầu cần mạng để tải thư viện Python và giao diện.

## Cách 1 – Nạp đúng dữ liệu của nhóm rồi chạy ứng dụng (khuyến nghị)

Mở PowerShell tại thư mục `marketlab`. Nếu tệp `deliverables\sql\02_populate_genuine_data.sql` chưa có (bản clone
Git không chứa dữ liệu nhà cung cấp vì quyền phân phối lại chưa được xác lập), tạo lại bằng một lệnh:

```powershell
cd backend
uv sync --frozen
uv run python ..\scripts\bootstrap_real_data.py --database MarketLab
```

Lệnh này triển khai CSDL, nạp danh mục từ VNDIRECT, tải lịch sử giá từ DNSE (từ 2023-01-03) rồi ghi các tệp
`deliverables\sql\01`–`05` và `deliverables\demo\import_demo.csv`. Cần mạng; nếu nhà cung cấp không phản hồi,
lệnh dừng và không thay đổi dữ liệu đã lưu. Sau đó:

```powershell
sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\sql\01_deploy_all.sql
sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\sql\02_populate_genuine_data.sql
pwsh -ExecutionPolicy Bypass -File .\Start-MarketLab.ps1 -NoWorker
```

Trình duyệt mở <http://127.0.0.1:8010>. Bấm Ctrl+C để dừng. `-NoWorker` tắt đồng bộ tự động để số liệu giữ
đúng như trong báo cáo và slide; nút **Đồng bộ ngay** vẫn dùng được khi có mạng.

`01_deploy_all.sql` chỉ chạy khi chưa có cơ sở dữ liệu `MarketLab` và không xóa gì.

## Cách 2 – Chỉ dùng SSMS

Mở và chạy lần lượt `01`, `02`, sau đó `03_business_queries.sql`, `04_objects_demo.sql`,
`05_integrity_transactions.sql` (các phép thử ở tệp 05 đều được ROLLBACK).

## Dữ liệu kiểm tra chức năng nhập tệp

`deliverables\demo\import_demo.csv`: 9 dòng giá thật và 4 dòng cố ý làm hỏng. Trong **Quản lý dữ liệu → Nhập tệp**,
xem trước rồi chọn **Hủy** để thấy không dòng nào được ghi.

## Lưu ý về dữ liệu

Giá và thông tin doanh nghiệp lấy từ API công khai của DNSE và VNDIRECT. Quyền phân phối lại chưa được xác lập:
gói này chỉ dùng để chấm bài, xin không đăng công khai tệp `02_populate_genuine_data.sql`.
