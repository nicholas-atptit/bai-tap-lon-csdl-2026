"""Safe, repeatable deployment of the database scripts.

database/versioned/V*.sql    applied once, in order; a checksum is recorded and a changed script is refused.
database/repeatable/R*.sql   CREATE OR ALTER objects, re-applied whenever their checksum changes.

Deployment only creates and alters; it never drops a database, a table or a row of business data. It refuses to
touch a database that already contains tables but was not created by it.
"""
from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

import pyodbc

from .config import ROOT, Settings

log = logging.getLogger("marketlab.deploy")
SCRIPTS = ROOT / "database"


def batches(script: str) -> list[str]:
    return [b for b in re.split(r"(?im)^[ \t]*GO[ \t]*\r?$", script) if b.strip()]


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def scripts(kind: str) -> list[Path]:
    return sorted((SCRIPTS / kind).glob("*.sql"))


def _run(conn: pyodbc.Connection, path: Path) -> None:
    for number, batch in enumerate(batches(path.read_text(encoding="utf-8-sig")), 1):
        try:
            cur = conn.execute(batch)
            while cur.nextset():
                pass
        except pyodbc.Error as e:
            raise RuntimeError(f"{path.name}, batch {number}: {e}") from e


def status(cfg: Settings) -> dict:
    """Read-only preflight: server version, whether the database exists and how much data it holds."""
    master = pyodbc.connect(cfg.connection_string("master"), autocommit=True, timeout=15)
    try:
        version = master.execute("SELECT CONVERT(nvarchar(40), SERVERPROPERTY('ProductVersion'))").fetchval()
        exists = master.execute("SELECT DB_ID(?)", cfg.database).fetchval() is not None
    finally:
        master.close()
    result = {"server": cfg.server, "version": version, "database": cfg.database, "exists": exists,
              "instruments": 0, "observations": 0}
    if exists:
        conn = pyodbc.connect(cfg.connection_string(), autocommit=True, timeout=15)
        try:
            if conn.execute("SELECT OBJECT_ID(N'dbo.DailyPrice')").fetchval() is not None:
                result["instruments"] = conn.execute("SELECT COUNT(*) FROM dbo.Instrument").fetchval()
                result["observations"] = conn.execute("SELECT COUNT_BIG(*) FROM dbo.DailyPrice").fetchval()
        finally:
            conn.close()
    return result


def ensure_database(cfg: Settings) -> bool:
    """Create the database if it does not exist. Returns True when it was created."""
    master = pyodbc.connect(cfg.connection_string("master"), autocommit=True, timeout=15)
    try:
        if master.execute("SELECT DB_ID(?)", cfg.database).fetchval() is not None:
            return False
        master.execute(f"CREATE DATABASE [{cfg.database}]")
        master.execute(f"ALTER DATABASE [{cfg.database}] SET READ_COMMITTED_SNAPSHOT ON")
        return True
    finally:
        master.close()


def deploy(cfg: Settings) -> list[str]:
    """Bring cfg.database up to date. Returns the names of the scripts applied in this run."""
    created = ensure_database(cfg)
    conn = pyodbc.connect(cfg.connection_string(), autocommit=True, timeout=15)
    applied: list[str] = []
    try:
        has_ledger = conn.execute("SELECT OBJECT_ID(N'ops.SchemaVersion')").fetchval() is not None
        if not has_ledger and not created:
            if conn.execute("SELECT COUNT(*) FROM sys.tables").fetchval():
                raise RuntimeError(f"Database {cfg.database} already contains tables that MarketLab did not create. "
                                   "Hãy chọn tên cơ sở dữ liệu khác; không có thay đổi nào.")
        done = {} if not has_ledger else {r[0]: r[1] for r in conn.execute("SELECT ScriptName, Checksum FROM ops.SchemaVersion")}
        for path in scripts("versioned"):
            digest = checksum(path)
            if path.name in done:
                if done[path.name] != digest:
                    raise RuntimeError(f"{path.name} was changed after it was applied. Add a new versioned script instead.")
                continue
            _run(conn, path)
            conn.execute("INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES (?, ?)", path.name, digest)
            applied.append(path.name)
        # Repeatable scripts depend on one another, so if any changed they are all re-applied in order.
        repeatable = scripts("repeatable")
        if any(done.get(p.name) != checksum(p) for p in repeatable) or applied:
            for path in repeatable:
                _run(conn, path)
                conn.execute("DELETE ops.SchemaVersion WHERE ScriptName = ?; "
                             "INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES (?, ?)", path.name, path.name, checksum(path))
                applied.append(path.name)
    finally:
        conn.close()
    log.info("deployment of %s: %d script(s) applied", cfg.database, len(applied))
    return applied


def combined_script(database: str = "MarketLab") -> str:
    """One SSMS-ready script with the same content, for review and manual deployment."""
    head = [f"""/* MarketLab - complete deployment script (generated from database/versioned and database/repeatable).
   Run in SSMS or:  sqlcmd -S localhost -E -C -b -I -i deploy_all.sql
   It creates the database [{database}] only if it does not exist and refuses to run over an existing one. */
SET NOCOUNT ON;
GO
IF DB_ID(N'{database}') IS NOT NULL THROW 50000, 'Database {database} already exists. Nothing was changed.', 1;
GO
CREATE DATABASE [{database}];
GO
ALTER DATABASE [{database}] SET READ_COMMITTED_SNAPSHOT ON;
GO
USE [{database}];
GO
SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;
GO
"""]
    for kind in ("versioned", "repeatable"):
        for path in scripts(kind):
            text = path.read_text(encoding="utf-8-sig").rstrip()
            if not re.search(r"(?im)^[ \t]*GO[ \t]*$\s*\Z", text):
                text += "\nGO"
            head.append(f"\n/* ================= {kind}/{path.name} ================= */\n{text}\n"
                        f"INSERT ops.SchemaVersion(ScriptName, Checksum) VALUES ('{path.name}', '{checksum(path)}');\nGO\n")
    return "".join(head)
