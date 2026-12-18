"""Generate the defence table from the same registry served by FastAPI."""
from pathlib import Path
import sys
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/"app/backend"))
from marketlab_api.sqlmap import SQL_MAP

cases = {
 "overview": ("Tổng quan","11, 11b","01"),
 "datasets": ("Quản lý dữ liệu","12","02"),
 "stocks": ("Danh mục","13–14","03"),
 "calendar": ("Lịch giao dịch","15","04"),
 "series": ("Thị trường","16–18","05"),
 "compare": ("So sánh","19–20","06"),
 "model-runs": ("Danh sách mô hình","21","07"),
 "forecasts": ("Dự báo","22–23","07"),
 "performance": ("Hiệu năng","24–25","08"),
 "coverage": ("Chất lượng","26","09"),
 "imports": ("Lịch sử nhập","27","10"),
 "import-rejects": ("Dòng lỗi","32","10"),
 "import-upload": ("Nhập CSV","28–34","10"),
}
lines = ["# Từ giao diện đến SQL Server", "",
 "Các mã dưới đây chỉ đến phép thử trong tests/t_app.py và tests/t_app_e2e.py. Trạng thái chạy ghi trong FINAL_RELEASE_AUDIT.md.",
 "R là ml_app_reader (ml_research_analyst), SELECT hoặc EXECUTE qua schema api và quyền đọc hàm đánh giá. W là ml_app_operator (ml_data_operator), ghi và dọn staging, EXECUTE thủ tục nhập và đọc sổ cái qua view.",
 "", "| Màn hình | HTTP | Đối tượng SQL | Bảng và phụ thuộc chính | Quyền | Kiểm thử |","|---|---|---|---|---|---|"]
assert set(cases) == {e["id"] for e in SQL_MAP}
for e in SQL_MAP:
    name,a,b = cases[e["id"]]
    role = {"reader":"R","operator":"W"}[e["role"]]
    lines.append(f"| {name} | {e['method']} {e['path']} | {', '.join(e['objects'])} | {', '.join(e['core'])} | {role} | APP-{a}, E2E-{b} |")
lines += ["| Bản đồ SQL | GET /v1/meta/sql-map | SQL_MAP trong sqlmap.py | Không đọc bảng | HTTP cục bộ | APP-03, APP-04, E2E-11 |",
          "| Kiểm tra kết nối | GET /v1/health | DB_NAME, SERVERPROPERTY | sys.extended_properties | R | APP-39 và kiểm tra khi khởi động |"]
out = root/"docs/UI_TO_SQL_MAP.md"
data = ("\n".join(lines)+"\n").encode()
if "--check" in sys.argv:
    sys.exit(0 if out.exists() and out.read_bytes()==data else "SQL map out of date")
out.write_bytes(data)
