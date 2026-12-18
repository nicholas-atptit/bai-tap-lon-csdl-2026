"""G14 — fresh-clone reproducibility. Clones the committed branch into a NEW temp directory (local clone, no network), then from that clone runs:
  build_v2 --check, build_master_demo --check, build_data_dictionary --check, build_query_handbook --check, check_v2_publication, and the FULL test suite
(which creates and drops its own uniquely named scratch databases). Writes v2/evidence/final/clone_repro.json (paths redacted).
Limits (also written to the file): same machine, same SQL Server instance and version; it proves the committed files are self-sufficient, not that a different machine works.
  uv run --no-project --with pyodbc python v2/scripts/clone_repro.py [--no-suite]"""
from __future__ import annotations
import datetime as dt, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "v2" / "evidence" / "final" / "clone_repro.json"

def run(cmd, cwd, timeout=1800):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout + p.stderr)

def redact(s, *paths):
    for p in paths: s = s.replace(str(p), "<CLONE>").replace(str(p).replace("\\", "/"), "<CLONE>")
    for k in ("USERNAME", "COMPUTERNAME", "USERDOMAIN"):
        v = os.environ.get(k)
        if v and len(v) > 2: s = re.sub(re.escape(v), "<REDACTED>", s, flags=re.I)
    return s

def main():
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "v2"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="ml_clone_")); dst = tmp / "clone"
    steps = []
    rc, o = run(["git", "clone", "--quiet", "--branch", branch, str(ROOT), str(dst)], tmp)
    steps.append({"step": "git clone --branch <branch> (local)", "exit": rc})
    cloned = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dst, capture_output=True, text=True).stdout.strip()
    py = ["uv", "run", "--no-project"]; pyo = ["uv", "run", "--no-project", "--with", "pyodbc"]
    checks = [("build_v2.py --check", py + ["python", "v2/scripts/build_v2.py", "--check"]), ("build_master_demo.py --check", py + ["python", "v2/scripts/build_master_demo.py", "--check"]),
              ("build_data_dictionary.py --check", py + ["python", "v2/scripts/build_data_dictionary.py", "--check"]), ("build_query_handbook.py --check", py + ["python", "v2/scripts/build_query_handbook.py", "--check"]),
              ("check_v2_publication.py", py + ["python", "v2/scripts/check_v2_publication.py"])]
    for name, cmd in checks:
        rc, o = run(cmd, dst); steps.append({"step": name, "exit": rc, "tail": redact(o.strip()[-400:], dst)})
    suite = None
    if "--no-suite" not in sys.argv:
        rc, o = run(pyo + ["python", "v2/tests/run_suite.py"], dst, 3000)
        m = re.search(r"TOTAL (\{.*?\})", o); suite = {"exit": rc, "total": m.group(1) if m else None, "tail": redact(o.strip()[-900:], dst)}
        steps.append({"step": "run_suite.py (full)", "exit": rc, "total": suite["total"]})
    res = {"timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "branch": branch, "source_head": head, "cloned_head": cloned,
           "source_tree_clean_under_v2": not dirty, "steps": steps, "suite": suite,
           "all_steps_exit_0": all(s["exit"] == 0 for s in steps) if steps else False,
           "limits": "Same machine, same SQL Server instance/version, local clone (no network, no remote). Shows the COMMITTED files are self-sufficient; not a different machine or a different engine version (NOT VERIFIED)."}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({k: res[k] for k in ("source_head", "cloned_head", "all_steps_exit_0")}), [(s["step"], s["exit"]) for s in steps])
    return 0 if res["all_steps_exit_0"] and head == cloned else 1

if __name__ == "__main__":
    sys.exit(main())
