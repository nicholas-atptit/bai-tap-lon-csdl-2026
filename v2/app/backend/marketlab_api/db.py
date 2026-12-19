"""SQL Server access. Every request opens a short session, impersonates ONE of two WITHOUT LOGIN database users
(least privilege: the reader has no base-table permission at all), runs parameterised T-SQL and reverts.
No SQL text is ever built from request values: values travel as ODBC parameters; identifiers come from fixed whitelists."""
from __future__ import annotations
import datetime as dt
import decimal
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

import pyodbc

from .config import Settings
from .errors import ApiError, translate

# Measured: a pooled ODBC connection that is closed while impersonating a WITHOUT LOGIN user fails on reuse ("session is in the kill state", 596).
# We REVERT before closing, but pooling is switched off as well so that a failed REVERT can never poison a later request.
pyodbc.pooling = False

ROLE_USERS ={"reader": "ml_app_reader", "operator": "ml_app_operator"}   # fixed literals, never request-derived

def jsonable(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return bytes(v).hex()
    return v

def _dicts(cur: pyodbc.Cursor) -> list[dict]:
    names = [c[0] for c in cur.description]
    return [{n: jsonable(x) for n, x in zip(names, r)} for r in cur.fetchall()]

class Db:
    def __init__(self, settings: Settings):
        self.settings = settings

    @contextmanager
    def session(self, role: str) -> Iterator[pyodbc.Connection]:
        user = ROLE_USERS[role]
        try:
            c = pyodbc.connect(self.settings.connection_string(), autocommit=True, timeout=10)
        except pyodbc.Error as e:
            raise ApiError(503, "DATABASE_UNAVAILABLE", "Khong ket noi duoc SQL Server.") from e
        try:
            c.timeout = self.settings.query_timeout_s
            try:
                c.cursor().execute(f"EXECUTE AS USER = '{user}'")
            except pyodbc.Error as e:
                raise ApiError(503, "API_LAYER_MISSING", "Chua cai lop api (v2/app/sql/10_api_layer.sql) hoac thieu quyen impersonate.") from e
            try:
                yield c
            finally:
                try:
                    c.cursor().execute("IF XACT_STATE() <> 0 ROLLBACK TRANSACTION; REVERT;")
                except pyodbc.Error as e:
                    raise translate(e) from e
        finally:
            c.close()

    def query_sets(self, role: str, sql: str, params: Sequence[Any] = ()) -> list[list[dict]]:
        """All result sets of one statement/batch (stored procedures may return several)."""
        try:
            with self.session(role) as c:
                cur = c.cursor()
                cur.execute(sql, *params)
                out: list[list[dict]] = []
                while True:
                    if cur.description is not None:
                        out.append(_dicts(cur))
                    if not cur.nextset():
                        break
                return out
        except pyodbc.Error as e:
            raise translate(e) from e

    def query(self, role: str, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        sets = self.query_sets(role, sql, params)
        return sets[0] if sets else []

    def one(self, role: str, sql: str, params: Sequence[Any] = ()) -> dict | None:
        r = self.query(role, sql, params)
        return r[0] if r else None
