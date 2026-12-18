"""Settings come from environment variables only; no credentials exist anywhere (Windows integrated authentication)."""
from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    server: str = "localhost"
    database: str = "MarketLabV2_Demo"
    driver: str = "ODBC Driver 18 for SQL Server"
    query_timeout_s: int = 30
    max_upload_bytes: int = 5 * 1024 * 1024        # same ceiling as the cloud project's CSV validator
    max_upload_rows: int = 50_000
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")

    @staticmethod
    def from_env() -> "Settings":
        e = os.environ.get
        return Settings(server=e("MARKETLAB_SQL_SERVER", "localhost"), database=e("MARKETLAB_DB", "MarketLabV2_Demo"),
                        driver=e("MARKETLAB_ODBC_DRIVER", "ODBC Driver 18 for SQL Server"))

    def connection_string(self) -> str:
        return (f"Driver={{{self.driver}}};Server={self.server};Database={self.database};"
                "Trusted_Connection=yes;TrustServerCertificate=yes;")
