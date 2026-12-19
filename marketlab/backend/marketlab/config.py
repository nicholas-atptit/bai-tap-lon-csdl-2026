"""Settings come from environment variables. No credentials exist anywhere: SQL Server is reached with
Windows integrated authentication, and each request then drops to a least-privilege database user."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # the marketlab/ project folder


@dataclass(frozen=True)
class Settings:
    server: str = "localhost"
    database: str = "MarketLab"
    driver: str = "ODBC Driver 18 for SQL Server"
    query_timeout_s: int = 60
    max_upload_bytes: int = 5 * 1024 * 1024
    max_upload_rows: int = 50_000
    static_dir: Path = field(default=ROOT / "frontend" / "dist")

    def __post_init__(self):
        # The database name is placed inside DDL, so it is restricted to a plain identifier.
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,100}", self.database):
            raise ValueError(f"invalid database name: {self.database!r}")

    @staticmethod
    def from_env() -> "Settings":
        e = os.environ.get
        return Settings(server=e("MARKETLAB_SQL_SERVER", "localhost"), database=e("MARKETLAB_DB", "MarketLab"),
                        driver=e("MARKETLAB_ODBC_DRIVER", "ODBC Driver 18 for SQL Server"))

    def connection_string(self, database: str | None = None) -> str:
        return (f"Driver={{{self.driver}}};Server={self.server};Database={database or self.database};"
                "Trusted_Connection=yes;TrustServerCertificate=yes;")
