"""One error contract for every endpoint: {"detail": str, "code": str, "request_id": str}.
SQL errors raised by the database code (51xxx core, 52xxx api layer, 53xxx workstation layer) are translated;
anything else is a generic 500 without internals.
"""
from __future__ import annotations

import re


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str, extra: dict | None = None):
        super().__init__(detail)
        self.status, self.code, self.detail, self.extra = status, code, detail, extra or {}


# SQL error number -> HTTP status. Everything not listed is NOT echoed to the client.
_STATUS = {51052: 409, 51053: 422, 51054: 409, 51050: 500, 51051: 422, 51014: 404, 52003: 404,
           53012: 404, 53002: 404, 53007: 404, 53009: 404, 229: 403, 230: 403, 262: 403}

_DETAIL = {
    51052: "The same file content (identical SHA-256) was already imported into this dataset.",
    51053: "The import was aborted: one or more rows were rejected.",
    51054: "A batch with this source already exists for the dataset.",
    51051: "The import file or its staging rows are not valid.",
    51014: "Dataset not found.",
    52003: "Dataset not found.",
    53012: "Dataset not found.",
    53002: "Unknown library query id.",
    53007: "This view is not exposed for preview.",
    53009: "This function is not exposed.",
    229: "The application role does not have permission for this action.",
    230: "The application role does not have permission for this action.",
    262: "The application role does not have permission for this action.",
}


def sql_error_number(exc: BaseException) -> int | None:
    m = re.findall(r"\((\d+)\) \(SQL[A-Za-z]+\)", str(exc))
    return int(m[-1]) if m else None


def _message(exc: BaseException) -> str:
    m = re.search(r"\[SQL Server\](.*?) \(\d+\) \(SQL[A-Za-z]+\)", str(exc), re.S)
    return (m.group(1) if m else "").strip()


def translate(exc: BaseException) -> ApiError:
    n = sql_error_number(exc)
    if n is not None and (51000 <= n < 54000):
        msg = _DETAIL.get(n)
        detail = msg if msg else ("The request was rejected by the database: " + (_message(exc) or "constraint violation"))
        return ApiError(_STATUS.get(n, 422), f"SQL_{n}", detail)
    if n in (229, 230, 262):
        return ApiError(403, "PERMISSION_DENIED", "The application role does not have permission for this action.")
    return ApiError(500, "DATABASE_ERROR", "A database error occurred.")
