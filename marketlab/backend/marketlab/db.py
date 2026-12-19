"""SQL Server access. Every request opens a short session, drops to ONE of two database users without login
(reader or operator), runs parameterised T-SQL and reverts. Request values travel as ODBC parameters; identifiers
that must be spliced into SQL are taken from the database catalogue, never from the request."""
from __future__ import annotations

import datetime as dt
import decimal
import logging
import uuid
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

import pyodbc

from .config import Settings
from .errors import ApiError, translate

# A pooled connection closed while impersonating a user without login fails on reuse (error 596). We REVERT
# before closing and also disable pooling so a failed REVERT can never poison a later request.
pyodbc.pooling = False

log = logging.getLogger("marketlab.db")
ROLE_USERS = {"reader": "ml_reader", "operator": "ml_operator"}


def jsonable(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).hex()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def rows_of(cur: pyodbc.Cursor) -> list[dict]:
    names = [c[0] for c in cur.description]
    return [{n: jsonable(x) for n, x in zip(names, r)} for r in cur.fetchall()]


def result_sets(cur: pyodbc.Cursor) -> list[list[dict]]:
    out: list[list[dict]] = []
    while True:
        if cur.description is not None:
            out.append(rows_of(cur))
        if not cur.nextset():
            return out


class Db:
    def __init__(self, settings: Settings):
        self.settings = settings

    @contextmanager
    def session(self, role: str) -> Iterator[pyodbc.Connection]:
        user = ROLE_USERS[role]
        try:
            conn = pyodbc.connect(self.settings.connection_string(), autocommit=True, timeout=10)
        except pyodbc.Error as e:
            log.error("connection failed: %s", e)
            raise ApiError(503, "DATABASE_UNAVAILABLE", "Không kết nối được tới SQL Server.") from e
        try:
            conn.timeout = self.settings.query_timeout_s
            try:
                conn.execute(f"EXECUTE AS USER = '{user}'")
            except pyodbc.Error as e:
                raise ApiError(503, "DATABASE_NOT_DEPLOYED",
                               "Cơ sở dữ liệu chưa được triển khai hoặc tài khoản dịch vụ không thể mạo danh người dùng ứng dụng.") from e
            try:
                yield conn
            except pyodbc.Error as e:
                log.warning("sql error: %s", str(e)[:500])
                raise translate(e) from e
            finally:
                try:
                    conn.execute("IF XACT_STATE() <> 0 ROLLBACK TRANSACTION; REVERT;")
                except pyodbc.Error as e:            # the connection is closed right after, which also reverts
                    log.debug("revert skipped: %s", str(e)[:200])
        finally:
            conn.close()

    def sets(self, role: str, sql: str, params: Sequence[Any] = ()) -> list[list[dict]]:
        """All result sets of one statement or procedure call."""
        with self.session(role) as conn:
            cur = conn.cursor()
            cur.execute(sql, *params)
            return result_sets(cur)

    def query(self, role: str, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        out = self.sets(role, sql, params)
        return out[0] if out else []

    def one(self, sql: str, params: Sequence[Any] = (), role: str = "reader") -> dict | None:
        out = self.query(role, sql, params)
        return out[0] if out else None
