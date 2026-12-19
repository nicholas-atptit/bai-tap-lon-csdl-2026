"""V2 publication gate. Exit 0 only if every check passes. Run from anywhere:  uv run --no-project --with pypdf==7.4.1 python v2/scripts/check_v2_publication.py [--base c8f7c39]
Checks: (1) V1 files byte-identical to the baseline commit; (2) no secrets / private absolute paths / credentials in tracked V2 text;
(3) no forbidden binary/db/env files; (4) the public sample is synthetic only; (5) no oversized file; (6) generated files are in sync."""
from __future__ import annotations
import argparse, os, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"
BASE = "c8f7c3924594e8b135e4f02a7548a9bdddcd8a38"
SECRET = [
    (r"(?i)\b(password|pwd)\s*=\s*[^\s;'\"]{3,}", "password assignment"),
    (r"(?i)\bTrustServerCertificate\b.*\bUID\s*=", "connection string with UID"),
    (r"(?i)\bUID\s*=\s*\w+\s*;\s*PWD\s*=", "UID/PWD pair"),
    (r"sk-[A-Za-z0-9]{20,}", "API key (sk-)"),
    (r"ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}", "GitHub token"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"(?i)CREATE\s+LOGIN\b", "CREATE LOGIN in a script"),
]
PRIVATE_PATH = [r"[A-Za-z]:\\Users\\", r"/home/[a-z]+/", r"O:\\btl csdl", r"\\\\[A-Za-z0-9_-]+\\[A-Za-z0-9$_-]+"]
FORBIDDEN_EXT = {".bak", ".mdf", ".ldf", ".ndf", ".env", ".pfx", ".pem", ".key", ".db", ".sqlite", ".mlflow"}
TEXT_EXT = {".sql", ".py", ".md", ".json", ".csv", ".txt", ".ps1", ".mmd", ".svg", ".yml", ".yaml", ".html", ".tsx", ".ts", ".css", ".lock", ".log", ".js", ".toml"}
MAX_BYTES = 25 * 1024 * 1024
SELF = Path(__file__).resolve()

def sh(*args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=True)

def tracked_v2():
    r = sh("git", "ls-files", "v2")
    files = [ROOT / p for p in r.stdout.splitlines() if p]
    other = sh("git", "ls-files", "--others", "--exclude-standard", "v2")
    return files + [ROOT / p for p in other.stdout.splitlines() if p]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--base", default=BASE); a = ap.parse_args()
    bad: list[str] = []; ok: list[str] = []
    # 1 -- V1 untouched
    d = sh("git", "diff", "--name-status", a.base, "--", ".", ":(exclude)v2")
    changed = [l for l in d.stdout.splitlines() if l]
    (bad if changed else ok).append(f"V1 files byte-identical to {a.base[:8]}" + (": CHANGED -> " + "; ".join(changed[:5]) if changed else ""))
    dirty = [l for l in sh("git", "status", "--porcelain", "--", ".", ":(exclude)v2").stdout.splitlines() if l]
    (bad if dirty else ok).append("no uncommitted change outside v2/" + (": " + "; ".join(dirty[:5]) if dirty else ""))
    files = [ROOT / p for p in sh("git","ls-files","-co","--exclude-standard").stdout.splitlines()]
    if not files or not all(f.is_file() and not f.is_symlink() for f in files):
        raise SystemExit("Missing or linked release file")
    # 2/3/5 -- content scan
    findings = []; ext_bad = []; big = []
    for f in files:
        rel = f.relative_to(ROOT).as_posix()
        if any(x in f.parts for x in ("node_modules",".venv","__pycache__","dist")) or f.name.lower().startswith(".env") or f.suffix.lower() in FORBIDDEN_EXT or f.name.lower() in (".env", "credentials.json"):
            ext_bad.append(rel)
        if f.stat().st_size > MAX_BYTES:
            big.append(rel)
        if f.suffix.lower() in TEXT_EXT and f.resolve() != SELF:
            try: txt = f.read_text(encoding="utf-8-sig", errors="replace")
            except OSError: raise
            for pat, what in SECRET:
                if re.search(pat, txt): findings.append(f"{rel}: {what}")
            if not rel.startswith("v2/evidence/") and not rel.startswith("v2/tests/") and not rel.startswith("v2/scripts/"):
                for pat in PRIVATE_PATH:
                    m = re.search(pat, txt)
                    if m: findings.append(f"{rel}: private path ({m.group(0)[:30]})")
    # 2b -- machine/account identifiers of whoever runs the gate (evidence included; Office containers unzipped). Natural-language words are not flagged:
    #       the account name only counts in path/e-mail/domain form; the host/domain name counts anywhere (case-insensitive).
    import hashlib
    exception = json.loads((V2/"evidence/baseline_exceptions.json").read_text(encoding="utf-8"))
    locked = ('report/MarketLabVN30_Report.docx', 'report/MarketLabVN30_Report.md', 'report/MarketLabVN30_Report.pdf', 'tests/publication_evidence/controlled_import_conflict.log', 'tests/publication_evidence/preflight.log', 'tests/reference_evidence/10_preflight.log', 'tests/reference_evidence/expected_import_conflict_demo.log', 'tests/reference_evidence/expected_migration_refusal.log')
    if a.base != BASE or exception["baseline"] != BASE or set(exception["files"]) != set(locked):
        sys.exit("Invalid historical exception scope")
    for path in locked:
        old = subprocess.check_output(["git","show",BASE+":"+path],cwd=ROOT)
        if old != (ROOT/path).read_bytes() or hashlib.sha256(old).hexdigest() != exception["files"][path]:
            sys.exit("Historical exception bytes differ: "+path)
    ok.append("Historical upstream: 8/8 SHA-256 and Git blobs match. Legacy host names remain public.")
    legacy_hosts = set()
    for path in locked:
        if path.endswith(".log"):
            legacy_hosts.update(re.findall(r"(?i)\bServer ([\w.-]+), Line \d+", (ROOT/path).read_text(errors="replace")))
    if not legacy_hosts:
        sys.exit("Cannot verify historical host identity")
    ident = []
    host_like = [v for v in {os.environ.get("COMPUTERNAME", ""), os.environ.get("USERDOMAIN", "")} if len(v) > 2]
    host_like.extend(legacy_hosts)
    user = os.environ.get("USERNAME", "")
    pats_id = [re.compile(r"\b" + re.escape(h) + r"\b", re.I) for h in host_like]
    if len(user) > 2: pats_id.append(re.compile(r"(?:[\\/]|@)" + re.escape(user) + r"\b|\b" + re.escape(user) + r"@", re.I))
    pats_id.append(re.compile(r"\bServer ([A-Za-z0-9_-]+), Line \d+", re.I))   # SQL Server error text names the host; evidence must show <redacted>
    for f in files:
        rel = f.relative_to(ROOT).as_posix(); suf = f.suffix.lower()
        # Scan the gate source for identifiers too.
        blobs = []
        if suf in TEXT_EXT or suf == ".log": blobs = [f.read_text(encoding="utf-8-sig", errors="replace")]
        elif suf == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                sys.exit("BLOCKED PDF scan requires pypdf (see clone_repro.py)")
            pdf = PdfReader(f)
            blobs = [str(pdf.metadata)] + [page.extract_text() for page in pdf.pages]
        elif suf in (".docx", ".pptx"):
            import zipfile
            with zipfile.ZipFile(f) as z: blobs = [z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith((".xml", ".rels"))]
        for b in blobs:
            if suf in (".docx", ".pptx", ".pdf"):
                for pat, what in SECRET:
                    if re.search(pat, b): findings.append(f"{rel}: {what} in document")
            for p in pats_id:
                m = p.search(b)
                if m and rel in locked and (m.group(0).casefold() in {h.casefold() for h in legacy_hosts} or
                        (m.lastindex and m.group(1).casefold() in {h.casefold() for h in legacy_hosts})):
                    continue
                if m and not (p.pattern.startswith(r"\bServer") and m.group(1).lower() in ("<redacted>", "redacted")): ident.append(f"{rel}: host/account identifier"); break
    (bad if ident else ok).append("V2 and all non-exempt files: no detected build host/account identifiers" + (": " + "; ".join(sorted(set(ident))[:8]) if ident else ""))
    (bad if findings else ok).append("no secrets / private paths in deliverables" + (": " + "; ".join(findings[:8]) if findings else ""))
    (bad if ext_bad else ok).append("no forbidden file types" + (": " + "; ".join(ext_bad[:8]) if ext_bad else ""))
    (bad if big else ok).append(f"no file over {MAX_BYTES // 1048576} MB" + (": " + "; ".join(big) if big else ""))
    # 4 -- synthetic only
    tj = V2 / "data" / "sample" / "tables.json"
    if tj.exists():
        t = json.loads(tj.read_text(encoding="utf-8"))
        nonsyn = [s["Ticker"] for s in t["Stock"] if int(s["IsSynthetic"]) != 1 or not str(s["Ticker"]).startswith("DEMO")]
        ds = [d_["DatasetCode"] for d_ in t["Dataset"] if d_["DataKind"] != "SYNTHETIC" or d_["RightsStatus"] != "SYNTHETIC_OWN"]
        (bad if nonsyn or ds else ok).append("public sample is synthetic-only (tickers DEMO*, datasets SYNTHETIC/SYNTHETIC_OWN)" + (f": {nonsyn} {ds}" if nonsyn or ds else ""))
    else:
        bad.append("v2/data/sample/tables.json missing")
    csvs = [p for p in (V2 / "data").rglob("*.csv")] if (V2 / "data").exists() else []
    realish = [p.name for p in csvs if not (p.parent.name == "sample")]
    (bad if realish else ok).append("only sample CSVs are published under v2/data" + (f": {realish}" if realish else ""))
    # 6 -- generated files in sync
    for script in ("build_v2.py", "build_queries.py", "build_sql_map.py"):
        r = subprocess.run([sys.executable, str(V2 / "scripts" / script), "--check"], capture_output=True, text=True)
        (ok if r.returncode == 0 else bad).append(f"{script} --check" + ("" if r.returncode == 0 else ": " + (r.stdout + r.stderr)[-200:]))
    for l in ok: print("PASS ", l)
    for l in bad: print("FAIL ", l)
    print(f"\n{len(ok)} passed, {len(bad)} failed ({len(files)} repository files scanned)")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
