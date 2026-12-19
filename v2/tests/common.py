"""Shared infrastructure for the MarketLab V2 test-suite.

Safety rules enforced here (not just documented):
  * Tests only ever create/drop databases named MarketLabV2_t_<digits>_<tag>; MarketLabV2_Demo and every V1/user database are refused.
  * A scratch database is dropped only if it carries the MarketLabSchema extended property (we created it).
  * Nothing here prints connection secrets: authentication is Windows integrated security, no passwords exist.
Results are appended to a JSON-serialisable list; statuses: PASS | FAIL | BLOCKED | NOT RUN | NOT APPLICABLE.
"""
from __future__ import annotations
import datetime as dt, json, os, re, subprocess, tempfile, time, traceback
from pathlib import Path
import pyodbc
pyodbc.pooling = False  # before the very first test connection

ROOT = Path(__file__).resolve().parents[2]
SERVER = os.environ.get("MARKETLAB_SQL_SERVER", "localhost")
SQL_AIO = ROOT / "v2" / "sql" / "all_in_one.sql"
V1_AIO = ROOT / "sql" / "all_in_one.sql"
SAFE = re.compile(r"^MarketLabV2_t_[0-9]{6,14}_[A-Za-z0-9]{1,16}$")
DRIVER = "ODBC Driver 18 for SQL Server"

def git_sha() -> str:
    try:
        sha = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "v2", "sql", "tests", "scripts", "data"], capture_output=True, text=True).stdout.strip()
        return sha + ("+dirty" if dirty else "")   # a SHA is only evidence for the code it names: say so when the tree has uncommitted changes
    except Exception:
        return "unknown"

def connect(db: str = "master", autocommit: bool = True, timeout: int = 60) -> pyodbc.Connection:
    cs = f"Driver={{{DRIVER}}};Server={SERVER};Database={db};Trusted_Connection=yes;TrustServerCertificate=yes;"
    c = pyodbc.connect(cs, autocommit=autocommit, timeout=timeout)
    c.add_output_converter(-155, lambda v: v)  # keep datetimeoffset raw (not used)
    return c

def scalar(c, sql, *args):
    cur = c.cursor(); cur.execute(sql, *args)
    row = cur.fetchone()
    while row is None and cur.nextset():
        row = cur.fetchone()
    return None if row is None else row[0]

def rows(c, sql, *args):
    cur = c.cursor(); cur.execute(sql, *args)
    while cur.description is None and cur.nextset():
        pass
    return [tuple(r) for r in cur.fetchall()] if cur.description else []

def run(c, sql, *args):
    cur = c.cursor(); cur.execute(sql, *args)
    while cur.nextset():
        pass
    return cur

def err_number(exc: BaseException) -> int | None:
    """SQL Server error number from a pyodbc error. The driver renders '...[SQL Server]<message> (<number>) (SQLExecDirectW)';
    anchoring on the driver suffix avoids picking numbers that appear inside the message text (e.g. a duplicate key value '(90009)')."""
    m = re.findall(r"\((\d+)\) \(SQL[A-Za-z]+\)", str(exc))
    return int(m[-1]) if m else None
def attempt(c, sql, *args):
    """Run SQL expecting possible failure. Returns (error_number or None, message or '')."""
    try:
        cur = c.cursor(); cur.execute(sql, *args)
        while cur.nextset():
            pass
        return None, ""
    except pyodbc.Error as e:
        return err_number(e), str(e)

def sqlcmd(path: Path | str, db: str | None = None, server: str | None = None, extra: list[str] | None = None, text: str | None = None, timeout: int = 900):
    """Run a script with sqlcmd (-I quoted identifiers ON, -b abort on error, UTF-8). Returns (returncode, combined output)."""
    tmp = None
    if text is not None:
        fd, tmp = tempfile.mkstemp(suffix=".sql"); os.close(fd)
        Path(tmp).write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8")); path = tmp
    cmd = ["sqlcmd", "-S", server or SERVER, "-E", "-C", "-I", "-b", "-f", "65001", "-W", "-s", "|", "-i", str(path)]
    if db:
        cmd += ["-d", db]
    cmd += extra or []
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    finally:
        if tmp:
            Path(tmp).unlink(missing_ok=True)

# The interactive verifier sets a private journal, never a database name.
_owned = {}
_journal = os.environ.get("MARKETLAB_SCRATCH_JOURNAL")

def _record(name, action, guid):
    if _journal:
        with open(_journal, "a", encoding="utf-8") as file:
            file.write(json.dumps(dict(name=name, action=action, guid=guid))+"\n")

def _guid(c, name):
    return scalar(c, "SELECT CONVERT(varchar(36),database_guid) FROM sys.database_recovery_status WHERE database_id=DB_ID(?)",name)

def create_scratch(name):
    if not SAFE.fullmatch(name) or name in _owned:
        raise ValueError("Invalid or reused scratch name")
    c = connect()
    try:
        # CREATE is atomic and fails on collision. Never adopt an existing database.
        run(c, f"CREATE DATABASE [{name}]")
        guid = _guid(c,name)
        if not guid:
            raise RuntimeError("Missing scratch database GUID")
        _owned[name] = guid
        _record(name, "created", guid)
    finally:
        c.close()

def cleanup_owned():
    errors = []
    for name in list(_owned):
        try:
            drop_db(name)
        except Exception as exc:
            errors.append((name, str(exc)))
    if errors:
        raise RuntimeError(errors)

def new_db_name(tag: str) -> str:
    n = f"MarketLabV2_t_{dt.datetime.now().strftime('%y%m%d%H%M%S')}_{re.sub('[^A-Za-z0-9]', '', tag)[:12]}"
    if _journal:
        import secrets
        n = "MarketLabV2_t_" + str(secrets.randbelow(9*10**13)+10**13) + "_" + n.rsplit("_",1)[1]
    assert SAFE.fullmatch(n), n
    return n

def drop_db(name: str):
    if not SAFE.match(name):
        raise ValueError(f"refusing to drop {name!r}")
    c = connect("master")
    try:
        if _journal or name in _owned:
            if name not in _owned or _guid(c,name) != _owned[name]:
                raise RuntimeError("Unowned database or changed GUID; refusing cleanup")
            run(c, f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{name}];")
            if scalar(c,"SELECT DB_ID(?)",name) is not None:
                raise RuntimeError("Scratch database remains")
            _record(name,"dropped",_owned.pop(name))
            return
        ok = scalar(c, f"SELECT CASE WHEN DB_ID(N'{name}') IS NULL THEN 0 WHEN EXISTS(SELECT 1 FROM [{name}].sys.extended_properties WHERE class=0 AND name IN (N'MarketLabSchema')) THEN 1 ELSE 2 END")
        if ok == 1:
            run(c, f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{name}];")
        elif ok == 2:
            raise RuntimeError(f"{name} exists but is not a MarketLab scratch DB; not dropped")
    finally:
        c.close()

def deploy_v2(tag: str, aio: Path = SQL_AIO, keep_name: str | None = None):
    """Create a scratch DB from v2/sql/all_in_one.sql with the DB name substituted. Returns (db_name, returncode, output)."""
    name = keep_name or new_db_name(tag)
    if _journal:
        if not keep_name:
            create_scratch(name)
        elif name not in _owned:
            raise RuntimeError("Refusing redeploy outside this run")
    text = aio.read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
    rc, out = sqlcmd(None, text=text)
    return name, rc, out

def engine_info() -> dict:
    c = connect("master")
    try:
        r = rows(c, """SELECT CAST(SERVERPROPERTY('ProductVersion') AS varchar(40)),CAST(SERVERPROPERTY('Edition') AS varchar(80)),
          CAST(SERVERPROPERTY('ProductLevel') AS varchar(20)),(SELECT compatibility_level FROM sys.databases WHERE name='master'),CAST(SERVERPROPERTY('IsIntegratedSecurityOnly') AS int)""")[0]
        return {"version": r[0], "edition": r[1], "level": r[2], "master_compat": r[3], "auth": "Windows integrated (trusted connection)",
                "os": os.name + "/" + __import__("platform").platform(), "tool": "pyodbc 5.x + sqlcmd (ODBC Driver 18)"}
    finally:
        c.close()

class Recorder:
    def __init__(self, suite: str, evidence_dir: Path):
        self.suite, self.dir, self.results = suite, evidence_dir, []
        self.engine = engine_info(); self.sha = git_sha()
    def add(self, tid, group, desc, expected, actual, status, evidence="", error=""):
        self.results.append({"test_id": tid, "group": group, "description": desc, "expected": _j(expected), "actual": _j(actual), "status": status,
            "executed_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sql_server_version": self.engine["version"],
            "commit_sha": self.sha, "evidence_file": evidence, "error": error})
    def check(self, tid, group, desc, expected, fn, evidence=""):
        """Run fn(); PASS iff its return value == expected (floats compared with 1e-12 relative tolerance)."""
        try:
            actual = fn()
            ok = _eq(expected, actual)
            self.add(tid, group, desc, expected, actual, "PASS" if ok else "FAIL", evidence)
        except Exception as e:                                                      # noqa: BLE001
            self.add(tid, group, desc, expected, None, "FAIL", evidence, f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}")
    def blocked(self, tid, group, desc, reason):
        self.add(tid, group, desc, "n/a", "n/a", "BLOCKED", error=reason)
    def summary(self):
        s = {}
        for r in self.results:
            s[r["status"]] = s.get(r["status"], 0) + 1
        return s
    def write(self, name):
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self.dir / name
        p.write_text(json.dumps({"suite": self.suite, "engine": self.engine, "commit_sha": self.sha, "summary": self.summary(), "results": self.results},
                                ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
        return p

def _j(x):
    try:
        json.dumps(x, default=str); return x
    except TypeError:
        return str(x)

def _eq(a, b):
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None:
            return a is b
        return abs(float(a) - float(b)) <= 1e-12 * max(1.0, abs(float(a)))
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_eq(a[k], b[k]) for k in a)
    try:
        from decimal import Decimal
        if isinstance(a, Decimal) or isinstance(b, Decimal):
            return Decimal(str(a)) == Decimal(str(b))
    except Exception:
        pass
    return a == b
