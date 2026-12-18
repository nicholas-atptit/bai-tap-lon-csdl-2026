"""V2 publication gate. Exit 0 only if every check passes. Run from anywhere:  python v2/scripts/check_v2_publication.py [--base c8f7c39]
Checks: (1) V1 files byte-identical to the baseline commit; (2) no secrets / private absolute paths / credentials in tracked V2 text;
(3) no forbidden binary/db/env files; (4) the public sample is synthetic only; (5) no oversized file; (6) generated files are in sync."""
from __future__ import annotations
import argparse, json, re, subprocess, sys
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
TEXT_EXT = {".sql", ".py", ".md", ".json", ".csv", ".txt", ".ps1", ".mmd", ".svg", ".yml", ".yaml", ".html"}
MAX_BYTES = 25 * 1024 * 1024
SELF = Path(__file__).resolve()

def sh(*args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)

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
    files = [f for f in tracked_v2() if f.is_file()]
    # 2/3/5 -- content scan
    findings = []; ext_bad = []; big = []
    for f in files:
        rel = f.relative_to(ROOT).as_posix()
        if f.suffix.lower() in FORBIDDEN_EXT or f.name.lower() in (".env", "credentials.json"):
            ext_bad.append(rel)
        if f.stat().st_size > MAX_BYTES:
            big.append(rel)
        if f.suffix.lower() in TEXT_EXT and f.resolve() != SELF:
            try: txt = f.read_text(encoding="utf-8-sig", errors="replace")
            except OSError: continue
            for pat, what in SECRET:
                if re.search(pat, txt): findings.append(f"{rel}: {what}")
            if not rel.startswith("v2/evidence/") and not rel.startswith("v2/tests/") and not rel.startswith("v2/scripts/"):
                for pat in PRIVATE_PATH:
                    m = re.search(pat, txt)
                    if m: findings.append(f"{rel}: private path ({m.group(0)[:30]})")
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
    for script in ("build_v2.py", "build_queries.py"):
        r = subprocess.run([sys.executable, str(V2 / "scripts" / script), "--check"], capture_output=True, text=True)
        (ok if r.returncode == 0 else bad).append(f"{script} --check" + ("" if r.returncode == 0 else ": " + (r.stdout + r.stderr)[-200:]))
    for l in ok: print("PASS ", l)
    for l in bad: print("FAIL ", l)
    print(f"\n{len(ok)} passed, {len(bad)} failed ({len(files)} V2 files scanned)")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
