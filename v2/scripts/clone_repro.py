"""G14 — fresh-clone reproducibility. Clones the committed branch into a NEW temp directory (local clone, no network), then from that clone runs:
  build_v2 --check, build_master_demo --check, build_data_dictionary --check, build_query_handbook --check, check_v2_publication, and the FULL test suite
(which creates and drops its own uniquely named scratch databases). Writes v2/evidence/runs/clone_repro.json (paths redacted).
Limits (also written to the file): same machine, same SQL Server instance and version; it proves the committed files are self-sufficient, not that a different machine works.
  uv run --no-project --with pyodbc python v2/scripts/clone_repro.py [--no-suite]"""
from __future__ import annotations
import datetime as dt, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "v2" / "evidence" / "runs" / "clone_repro.json"

def run(cmd, cwd, timeout=1800):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout + p.stderr)

def redact(s, *paths):
    for p in (*paths, os.environ.get("UV_CACHE_DIR"), ROOT.parent, Path.home(), tempfile.gettempdir()):
        if p:
            for variant in (str(p),str(p).replace("\\","/")):
                s = re.sub(re.escape(variant), "<LOCAL>", s, flags=re.I)
    for k in ("USERNAME", "COMPUTERNAME", "USERDOMAIN"):
        v = os.environ.get(k)
        if v and len(v) > 2: s = re.sub(re.escape(v), "<REDACTED>", s, flags=re.I)
    return re.sub(r"(?i)[A-Z]:[\\/][^\r\n]*", "<LOCAL>", s)

def main():
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "v2"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="ml_clone_")); dst = tmp / "clone"
    steps = []
    rc, o = run(["git", "clone", "--no-hardlinks", "--quiet", "--branch", branch, str(ROOT), str(dst)], tmp)
    steps.append({"step": "git clone --branch <branch> (local)", "exit": rc})
    if rc:
        sys.exit("Local clone failed: "+redact(o[-240:],ROOT,tmp))
    cloned = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dst, capture_output=True, text=True).stdout.strip()
    py = ["uv", "run", "--no-project", "--python", "3.14"]
    pyo = py + ["--with-requirements", "v2/app/backend/requirements.lock"]
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        sys.exit("BLOCKED npm unavailable")
    web = [npm, "--prefix", "v2/app/frontend"]
    checks = [("build_v2.py --check", py + ["python", "v2/scripts/build_v2.py", "--check"]), ("build_master_demo.py --check", py + ["python", "v2/scripts/build_master_demo.py", "--check"]),
              ("build_data_dictionary.py --check", py + ["python", "v2/scripts/build_data_dictionary.py", "--check"]), ("build_query_handbook.py --check", py + ["python", "v2/scripts/build_query_handbook.py", "--check"]),
              ("check_v2_publication.py", py + ["--with","pypdf==7.4.1","python", "v2/scripts/check_v2_publication.py"])]
    checks += [
        ("manifest SHA-256", py + ["python","v2/scripts/build_release_manifest.py","--verify"]),
        ("API contract", pyo + ["python","v2/tests/app_contract.py"]),
        ("npm ci", web + ["ci","--no-audit","--no-fund"]),
        ("Vitest", web + ["test"]),
        ("TypeScript + Vite", web + ["run","build"]),
    ]
    for name, cmd in checks:
        rc, o = run(cmd, dst); steps.append({"step": name, "exit": rc, "tail": redact(o.strip()[-400:], dst)})
    suite = None
    if "--no-suite" not in sys.argv:
        rc, o = run(pyo + ["python", "v2/tests/run_suite.py"], dst, 3000)
        m = re.search(r"TOTAL (\{.*?\})", o); suite = {"exit": rc, "total": m.group(1) if m else None, "tail": redact(o.strip()[-900:], dst)}
        steps.append({"step": "run_suite.py (full)", "exit": rc, "total": suite["total"]})
    rc, output = run(["git","status","--porcelain"],dst)
    steps.append({"step":"clean clone after tests","exit":rc or int(bool(output.strip()))})
    res = {"timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "branch": branch, "source_head": head, "cloned_head": cloned,
           "source_tree_clean_under_v2": not dirty, "steps": steps, "suite": suite,
           "all_steps_exit_0": all(s["exit"] == 0 for s in steps) if steps else False,
           "limits": "Same machine, same SQL Server instance/version, local Git clone, dependencies via cache or registry. Local execution only; not a different machine or a different engine version (NOT VERIFIED)."}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    res["verified"] = not dirty and head == cloned and suite is not None and bool(suite["total"]) and res["all_steps_exit_0"]
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    if res["all_steps_exit_0"] and dst.resolve().parent == tmp.resolve() and dst.name == "clone":
        shutil.rmtree(dst, ignore_errors=True)
    else:
        print("Inspect failed clone:",dst)
    print(json.dumps({k: res[k] for k in ("source_head", "cloned_head", "all_steps_exit_0")}), [(s["step"], s["exit"]) for s in steps])
    return 0 if res["verified"] or ("--no-suite" in sys.argv and not dirty and head == cloned and res["all_steps_exit_0"]) else 1

if __name__ == "__main__":
    sys.exit(main())
