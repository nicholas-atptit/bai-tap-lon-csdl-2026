"""Run from Verify-Interactive.ps1. Private outputs only. Never checkout into the source."""
import hashlib, json, os, shutil, subprocess, sys, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRANCH = "improvement/marketlab-v2-database-hardening"
if len(sys.argv)==1:
    # Same entry point for a workstation where PowerShell file execution is restricted.
    import datetime, secrets
    area = ROOT.parent / "MarketLab-Verification"
    OUT = area / (datetime.datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(3))
    OUT.mkdir(parents=True)
    (area/"LATEST.txt").write_text(str(OUT), encoding="utf-8")
    os.environ["MARKETLAB_SCRATCH_JOURNAL"] = str(OUT/"scratch.jsonl")
else:
    OUT = Path(sys.argv[1]).resolve()
for key in ("VITE_API_BASE_URL","MARKETLAB_STATIC_DIR","PYTHONPATH","PYTHONOPTIMIZE","UV_PROJECT_ENVIRONMENT"):
    os.environ.pop(key,None)
os.environ["MARKETLAB_ODBC_DRIVER"]="ODBC Driver 18 for SQL Server"
CLONE = OUT/"clone"
V2 = CLONE/"v2"
JOURNAL = OUT/"scratch.jsonl"
if OUT.parent != ROOT.parent/"MarketLab-Verification" or not OUT.is_dir() or CLONE.exists():
    sys.exit("Expected a new, dedicated evidence workspace")
if os.environ.get("MARKETLAB_SCRATCH_JOURNAL") != str(JOURNAL) or JOURNAL.exists():
    sys.exit("Expected new scratch journal")
os.environ.update(MARKETLAB_SQL_SERVER="localhost",PYTHONUTF8="1",npm_config_update_notifier="false")
report = {"release":"BLOCKED","visual_review":"NOT RUN","steps":{}, "sql_counts":None}
steps = report["steps"]

def save():
    (OUT/"summary.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    (OUT/"SUMMARY.md").write_text("# MarketLab verification\n\n"+str(report.get("sha",""))+"\n\n"+
        "\n".join(f"* {k} — {v}" for k,v in steps.items())+"\n\nSQL: "+str(report["sql_counts"])+
        "\n\nHuman review of rendered pages and release approval pending.\n",encoding="utf-8")

def git(folder,*args):
    return subprocess.check_output(["git",*args],cwd=folder,text=True).strip()

def run(key,cmd,cwd=CLONE,blocked=False):
    print("Running",key,flush=True)
    with (OUT/(key+".log")).open("wb") as log:
        p = subprocess.run(cmd,cwd=cwd,stdout=log,stderr=subprocess.STDOUT)
    steps[key] = "PASS" if not p.returncode else "BLOCKED" if blocked else "FAIL"
    save()
    return not p.returncode

def require(value,reason):
    if not value:
        raise RuntimeError(reason)

def clean():
    events = [json.loads(x) for x in JOURNAL.read_text().splitlines()] if JOURNAL.exists() else []
    live = {}
    for e in events:
        if e["action"]=="created":
            require(e["name"] not in live and e["guid"],"duplicate allocation")
            live[e["name"]] = e["guid"]
        else:
            require(e["action"]=="dropped" and live.pop(e["name"])==e["guid"],"unexpected cleanup")
    report["scratch_remaining"] = list(live)
    report["scratch_created"] = sum(e["action"]=="created" for e in events)
    steps["cleanup"] = "FAIL" if live else "PASS" if events else "NOT RUN"
    save()
    require(not live,"Unreleased scratch DB; inspect journal, do not drop by pattern")

def main():
    require(git(ROOT,"branch","--show-current")==BRANCH and not git(ROOT,"status","--porcelain"),"Wrong branch or dirty source")
    sha = report["sha"] = git(ROOT,"rev-parse","HEAD")
    require(run("clone",["git","clone","--no-hardlinks","--single-branch","--branch",BRANCH,str(ROOT),str(CLONE)],OUT),"Clone failed")
    report["clone_sha"] = git(CLONE,"rev-parse","HEAD")
    require(report["clone_sha"]==sha and not git(CLONE,"status","--porcelain"),"Clone identity mismatch")
    uv = ["uv","run","--no-project","--python","3.14"]
    app = uv+["--with-requirements","v2/app/backend/requirements.lock","python"]
    run("windows-identity",["whoami"])
    run("drivers",app+["-c","import pyodbc;print(pyodbc.drivers());assert 'ODBC Driver 18 for SQL Server' in pyodbc.drivers()"])
    run("sqlcmd-version",["sqlcmd","-?"])
    sqlok = run("sqlcmd",["sqlcmd","-S","localhost","-d","master","-E","-C","-b","-l","8","-Q",
        "SET NOCOUNT ON; SELECT SERVERPROPERTY('ProductVersion'),SERVERPROPERTY('Edition'),CONNECTIONPROPERTY('auth_scheme'); IF HAS_PERMS_BY_NAME(NULL,NULL,'CREATE ANY DATABASE')<>1 AND ISNULL(IS_SRVROLEMEMBER('dbcreator'),0)=0 AND ISNULL(IS_MEMBER('db_owner'),0)=0 AND ISNULL(HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','CREATE DATABASE'),0)=0 THROW 53001,'No scratch create permission',1;"],blocked=True)
    doc = uv+sum((["--with",dep] for dep in ("python-docx==1.2.0","python-pptx==1.0.2","matplotlib==3.11.2","pymupdf==2.3","pypdf==7.4.1")),[])+["python"]
    pub = uv+["--with","pypdf==7.4.1","python","v2/scripts/check_v2_publication.py"]
    npm = [shutil.which("npm.cmd"),"--prefix","v2/app/frontend"]
    py = [sys.executable,"-X","utf8"]
    for script in ("build_v2","build_master_demo","build_queries","build_data_dictionary","build_query_handbook","build_sql_map"):
        run(script,py+[f"v2/scripts/{script}.py","--check"])
    run("publication",pub)
    run("manifest",py+["v2/scripts/build_release_manifest.py","--verify"])
    run("contract",app+["v2/tests/app_contract.py"])
    web = run("npm-ci",npm+["ci","--no-audit","--no-fund"],blocked=True)
    if web:
        run("vitest",npm+["test"])
        run("typescript-vite",npm+["run","build"])
    odbcok = run("odbc",app+["-c","import sys;sys.path.insert(0,'v2/tests');from common import engine_info;print(engine_info())"],blocked=True)
    if not sqlok or not odbcok:
        steps["fresh_clone"]="BLOCKED"
        steps["regression"]="BLOCKED"
        return
    steps["fresh_clone"]="BLOCKED"
    ok = run("regression",app+["v2/tests/run_suite.py"])
    clean()
    runs = list((V2/"evidence/runs").glob("*/results.json"))
    require(len(runs)==1,"No unique fresh results")
    raw = runs[0].parent
    report["raw"] = str(raw.relative_to(OUT))
    result = json.loads(runs[0].read_text(encoding="utf-8"))
    report["sql_counts"] = result["summary"]
    tests = {t["test_id"]:t["status"] for t in result["results"]}
    report["specific"] = {k:tests.get(k,"NOT RUN") for k in
        ("DEP-01","DEP-09","QRY-Q17","DEMO-03c","APP-05","APP-06","APP-41","APP-42","E2E-01","E2E-10","E2E-12","DOCS-04")}
    save()
    require(result["commit_sha"]==sha[:12] and not git(CLONE,"status","--porcelain"),"Source drift or dirty regression")
    require(ok and set(report["specific"].values())=={"PASS"} and report["scratch_created"]>0,"Not all acceptance checks ran successfully")
    require(len(list((raw/"e2e_screens").glob("*.png")))>=13,"Missing E2E screenshots")
    require(all(v=="PASS" for k,v in steps.items() if k!="fresh_clone"),"Non-SQL gate failed")
    steps["fresh_clone"]="PASS"
    require(run("benchmark",app+["v2/scripts/benchmark.py","--scales","10k,100k,1m","--reps","5"]),"Benchmark failed")
    clean()
    b = json.loads((V2/"evidence/benchmark/results.json").read_text())
    require(b["commit"]==sha[:12] and b["results"]["1m"]["info"]["constraints_trusted"],"Benchmark provenance or trust failed")
    require(run("inventory",app+["v2/scripts/object_inventory.py"]),"Inventory failed")
    clean()
    require(run("curate",py+["v2/scripts/build_final_evidence.py",str(raw)]),"Curation failed")
    require(run("queries-current",py+["v2/scripts/build_query_handbook.py"]),"Query output failed")
    # Do not carry a historical clone receipt into the integrated deliverables.
    previous = V2/"evidence/final/clone_repro.json"
    if previous.exists():
        previous.rename(OUT/"historical-clone.json")
    previous.write_text(json.dumps({"source_head":sha,"cloned_head":report["clone_sha"],
        "source_tree_clean_under_v2":True,"suite":{"exit":0,"total":report["sql_counts"]},
        "steps":dict(steps),"limits":"Local Windows clone before document packaging. Visual review pending."},indent=2))
    # Preserve inherited PDF files outside the clone. Only a new Office export can satisfy rendering.
    old = OUT/"historical-pdf"
    old.mkdir()
    for name in ("report","slides"):
        for pdf in (V2/name).glob("*.pdf"):
            pdf.rename(old/pdf.name)
    for kind,script in (("report","build_report"),("slides","build_slides")):
        ok = run(kind,doc+["v2/scripts/"+script+".py"])
        if ok:
            pdf, = (V2/kind).glob("*.pdf")
            run(kind+"-pages",doc+["v2/scripts/render_check.py",str(pdf),str(OUT/"pages"/kind)])
    run("post-build-publication",pub)
    run("post-build-manifest",py+["v2/scripts/build_release_manifest.py"])
    run("post-build-verify",py+["v2/scripts/build_release_manifest.py","--verify"])
    require(git(ROOT,"rev-parse","HEAD")==sha and not git(ROOT,"status","--porcelain"),"Original checkout changed")
    require(all(v=="PASS" for v in steps.values()),"Review failed steps")
    report["release"]="PENDING VISUAL REVIEW"

try:
    main()
except Exception:
    (OUT/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
finally:
    for key in ("regression","fresh_clone","inventory","benchmark","curate","report","slides","report-pages","slides-pages"):
        steps.setdefault(key,"NOT RUN")
    save()
    clean()
    files = []
    for folder, dirs, names in os.walk(OUT):
        dirs[:] = [n for n in dirs if n not in {".git","node_modules","dist","__pycache__"}]
        files.extend(Path(folder)/n for n in names if n!="SHA256SUMS")
    (OUT/"SHA256SUMS").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.relative_to(OUT).as_posix()+"\n" for p in sorted(files)),encoding="utf-8")
    print("Evidence:",OUT,report["release"],flush=True)
sys.exit(0 if report["release"]=="PENDING VISUAL REVIEW" else 1)
