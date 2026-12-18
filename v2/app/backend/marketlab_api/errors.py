"""One error contract for every endpoint: {"detail": str, "code": str, "request_id": str}.
SQL errors raised by the V2 code (51xxx core, 52xxx api layer) are translated; anything else is a generic 500 without internals."""
from __future__ import annotations
import re

class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str, extra: dict | None = None):
        super().__init__(detail)
        self.status, self.code, self.detail, self.extra = status, code, detail, extra or {}

# SQL error number -> HTTP status. Everything not listed is NOT echoed to the client.
_STATUS = {51052: 409, 51053: 422, 51054: 409, 51050: 500, 51051: 422, 51014: 404, 52003: 404, 229: 403, 230: 403, 262: 403}

def sql_error_number(exc: BaseException) -> int | None:
    m = re.findall(r"\((\d+)\) \(SQL[A-Za-z]+\)", str(exc))
    return int(m[-1]) if m else None

def _message(exc: BaseException) -> str:
    m = re.search(r"\[SQL Server\](.*?) \(\d+\) \(SQL[A-Za-z]+\)", str(exc), re.S)
    return (m.group(1) if m else "").strip()

def translate(exc: BaseException) -> ApiError:
    n = sql_error_number(exc)
    if n is not None and (51000 <= n < 53000):
        return ApiError(_STATUS.get(n, 422), f"SQL_{n}", "Yeu cau bi co so du lieu tu choi.")
    if n in (229, 230, 262):
        return ApiError(403, "PERMISSION_DENIED", "Vai tro ung dung khong du quyen cho thao tac nay.")
    return ApiError(500, "DATABASE_ERROR", "Loi co so du lieu.")
