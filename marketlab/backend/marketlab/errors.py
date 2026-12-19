"""One error contract for every endpoint: {"detail": str, "code": str, "request_id": str}.
Business errors raised by the database (51001-51099) and integrity violations are shown; anything else is a
generic 500 and the detail only goes to the server log."""
from __future__ import annotations

import re


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str, extra: dict | None = None):
        super().__init__(detail)
        self.status, self.code, self.detail, self.extra = status, code, detail, extra or {}


_STATUS = {51001: 404, 51005: 409, 51007: 409, 51010: 404, 51020: 409, 51021: 409, 51031: 409}
_PERMISSION = {229, 230, 262, 15247, 15517}
# Constraint violations: safe to name the rule that fired, never the data.
_INTEGRITY = {2627: "Đã tồn tại dòng có cùng khóa.", 2601: "Đã tồn tại dòng có cùng giá trị duy nhất.",
              547: "Thay đổi vi phạm khóa ngoại hoặc ràng buộc CHECK.", 515: "Thiếu giá trị bắt buộc."}


def sql_error_number(exc: BaseException) -> int | None:
    found = re.findall(r"\((\d+)\) \(SQL[A-Za-z]+\)", str(exc))
    return int(found[0]) if found else None


def sql_message(exc: BaseException) -> str:
    m = re.search(r"\[SQL Server\](.*?) \(\d+\)", str(exc), re.S)
    return (m.group(1) if m else "").strip()


def translate(exc: BaseException) -> ApiError:
    n = sql_error_number(exc)
    if n is not None and 51000 < n < 51100:
        return ApiError(_STATUS.get(n, 422), f"SQL_{n}", sql_message(exc) or "Cơ sở dữ liệu từ chối yêu cầu.")
    if n in _PERMISSION:
        return ApiError(403, "PERMISSION_DENIED", "Vai trò ứng dụng không có quyền thực hiện thao tác này.")
    if n in _INTEGRITY:
        return ApiError(409, f"SQL_{n}", _INTEGRITY[n])
    if "HYT00" in str(exc) or "timeout" in str(exc).lower():
        return ApiError(504, "DATABASE_TIMEOUT", "Cơ sở dữ liệu không phản hồi kịp thời gian.")
    if "08001" in str(exc) or "08S01" in str(exc):
        return ApiError(503, "DATABASE_UNAVAILABLE", "Không liên lạc được với SQL Server.")
    return ApiError(500, "DATABASE_ERROR", "Đã xảy ra lỗi cơ sở dữ liệu.")
