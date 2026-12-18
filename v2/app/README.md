# MarketLab trên máy cá nhân

Chuẩn bị một lần từ gốc repository với SQL Server, ODBC 18, sqlcmd, uv, Python 3.14 x64, Node và npm. Cài Edge hoặc Chrome cho E2E. Nếu chuẩn bị ngoại tuyến cần cache đủ gói.

~~~powershell
Get-Service MSSQLSERVER
# Nếu dịch vụ đang dừng và bạn có quyền
# Start-Service MSSQLSERVER
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql
if ($LASTEXITCODE) { throw 'core' }
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\app\sql\10_api_layer.sql
if ($LASTEXITCODE) { throw 'api' }
uv venv --python 3.14 v2/app/backend/.venv
uv pip sync --require-hashes --python v2/app/backend/.venv/Scripts/python.exe v2/app/backend/requirements.lock
npm.cmd --prefix v2/app/frontend ci --no-audit --no-fund
npm.cmd --prefix v2/app/frontend run build
.\v2\app\Start-MarketLab.ps1
~~~

Ngày bảo vệ chỉ chạy lệnh cuối khi dịch vụ SQL đã bật. Mở http://127.0.0.1:8000/ và nhấn Ctrl+C trong cửa sổ đó để dừng cả React tĩnh và API. SQL Server vẫn chạy. Không cần Internet hay AWS. Để trống VITE_API_BASE_URL khi build.

Nếu chính sách Windows chặn file ps1, dùng lệnh khởi động trực tiếp sau khi đã kiểm tra database trong SSMS.

~~~powershell
$env:MARKETLAB_STATIC_DIR = (Resolve-Path v2/app/frontend/dist).Path
.\v2\app\backend\.venv\Scripts\python.exe -m uvicorn marketlab_api.main:create_app --app-dir v2/app/backend --factory --host 127.0.0.1 --port 8000 --no-access-log
~~~

Tách tài khoản triển khai và tài khoản chạy. Tài khoản Windows chạy cần CONNECT vào MarketLabV2_Demo và IMPERSONATE trên hai user ml_app_reader và ml_app_operator. DBA cấp riêng từng quyền trên USER, tránh db_owner. Reader thuộc ml_research_analyst, operator thuộc ml_data_operator. Vai trò thứ ba ml_examiner_readonly dùng cho SSMS. Phiên đóng sau rollback nếu còn giao dịch và REVERT. Tắt pooling trước kết nối đầu.

HTTP chưa đăng nhập. Mọi tiến trình cục bộ gọi được API đều có thể yêu cầu nhập. Không mở cổng ra mạng, không chuyển tiếp proxy, chỉ dùng dữ liệu mô phỏng. Giới hạn file 5 MiB và 50.000 dòng sau khi phân tích multipart. Chưa giới hạn toàn bộ request trước khi nhận. Xem [bản đồ](../docs/UI_TO_SQL_MAP.md) và [demo](../docs/DEMO_GUIDE.md).

Chạy python v2/scripts/clone_repro.py từ cây sạch. Bản ghi ở v2/evidence/runs/clone_repro.json. Tài khoản kiểm thử cần quyền tạo database tạm. Chạy python v2/scripts/build_release_manifest.py --verify để đối chiếu SHA-256.
