"""Curate the evidence of ONE complete test run into v2/evidence/final/ (the folder that is committed) and write SUMMARY.md from results.json.
No number in SUMMARY.md is typed by hand.  The run must be a complete run (all suites); a partial run is refused.
  python v2/scripts/build_final_evidence.py [RUN_DIR]        (default: newest complete run under v2/evidence/runs)"""
from __future__ import annotations
import json, os, re, shutil, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "v2" / "evidence" / "runs"
FINAL = ROOT / "v2" / "evidence" / "final"
NEED = {"APP", "E2E", "DEP", "INT", "EVAL", "PROC", "IMP", "SEC", "CONC", "MIG", "COMPAT", "QRY", "DEMO", "WS", "DOCS"}
COPY = ["results.json", "summary.txt", "query_outputs.json", "migration_schema_diff.json", "v1_tests_on_v2.log", "v1_queries_on_v2.log", "deploy_main.log"]

def redact(text: str) -> str:
    for v in {os.environ.get("USERNAME", ""), os.environ.get("COMPUTERNAME", ""), os.environ.get("USERDOMAIN", "")}:
        if v and len(v) > 2: text = re.sub(re.escape(v), "<redacted>", text, flags=re.I)
    return re.sub(r"(?i)\bServer [\w.-]+(?=, Line \d+)", "Server <redacted>", text)

def complete(run: Path) -> bool:
    try: d = json.loads((run / "results.json").read_text(encoding="utf-8"))
    except Exception: return False
    return NEED <= {r["group"] for r in d["results"]}

def main():
    run = Path(sys.argv[1]) if len(sys.argv) > 1 else next((r for r in sorted(RUNS.iterdir(), reverse=True) if complete(r)), None)
    if run is None or not complete(run): sys.exit("no complete run found (a partial --only run cannot be curated)")
    d = json.loads((run / "results.json").read_text(encoding="utf-8"))
    if not all((run / f).is_file() for f in COPY):
        sys.exit("missing evidence inputs")
    if any(r["status"] in ("FAIL","BLOCKED") or (r["status"]=="NOT RUN" and r["test_id"]!="CONC-20") for r in d["results"]): sys.exit("incomplete run")
    for shot in ("overview", "import_ok"):
        if not (run/"e2e_screens"/(shot+".png")).is_file():
            sys.exit("missing current E2E capture")
    if FINAL.exists():   # replace only what this script writes; other evidence (object_inventory.json, clone_repro.json) is kept
        for p in FINAL.iterdir():
            if p.is_file() and (p.name in COPY or p.name == "SUMMARY.md"): p.unlink()
            elif p.name == "demo_outputs": shutil.rmtree(p)
    FINAL.mkdir(parents=True, exist_ok=True)
    for f in COPY:
        s = run / f
        if s.exists(): (FINAL / f).write_text(redact(s.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
    if (run / "demo_outputs").exists():
        (FINAL / "demo_outputs").mkdir(); [(FINAL / "demo_outputs" / p.name).write_text(redact(p.read_text(encoding="utf-8")), encoding="utf-8") for p in (run / "demo_outputs").glob("*.txt")]
    import struct
    images = FINAL / "e2e_screens"
    images.mkdir(exist_ok=True)
    for name in ("overview", "import_ok"):
        raw = (run/"e2e_screens"/(name+".png")).read_bytes()
        if raw[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II",raw[16:24]) != (1280,900):
            raise ValueError("Invalid browser capture")
        (images/(name+".png")).write_bytes(raw)
    res = d["results"]; tot = Counter(r["status"] for r in res); grp = defaultdict(Counter)
    for r in res: grp[r["group"]][r["status"]] += 1
    order = ["PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE"]
    L = ["# SUMMARY — kết quả của MỘT lần chạy đầy đủ (sinh tự động từ results.json)", "",
         f"* Engine: {d['engine']['version']} — {d['engine'].get('edition', '')}".rstrip(" —"),
         f"* Commit chạy test: `{d['commit_sha']}`" + ("  ⚠ cây làm việc có thay đổi chưa commit lúc chạy" if "dirty" in d["commit_sha"] else "  (cây làm việc sạch)"),
         f"* Thư mục chạy gốc: `{run.name}` (không commit; bản chọn lọc nằm ở đây)", "",
         "| Trạng thái | Số test |", "|---|---|", *[f"| {s} | {tot[s]} |" for s in order if tot[s]], f"| **Tổng** | **{len(res)}** |", "",
         "| Nhóm | " + " | ".join(o for o in order if tot[o]) + " |", "|---|" + "---|" * len([o for o in order if tot[o]])]
    for g in sorted(grp): L.append(f"| {g} | " + " | ".join(str(grp[g][o]) for o in order if tot[o]) + " |")
    L += ["", "## Mọi test KHÔNG ở trạng thái PASS", "", "| Test | Trạng thái | Lý do/ghi chú |", "|---|---|---|"]
    for r in res:
        if r["status"] != "PASS":
            note = (r["error"] or str(r["actual"])).replace("|", "\\|").replace("\n", " ")[:220]
            L.append(f"| {r['test_id']} | {r['status']} | {redact(note)} |")
    if not any(r["status"] != "PASS" for r in res): L.append("| — | — | không có |")
    L += ["", "NOT RUN / NOT VERIFIED nghĩa là **chưa được kiểm chứng**, không phải đã đạt. NOT APPLICABLE chỉ dùng cho 6 test V1 bị thay thế có chủ ý (xem `docs/V1_COMPATIBILITY.md`).", ""]
    (FINAL / "SUMMARY.md").write_text("\n".join(L), encoding="utf-8")
    print("curated", run.name, "->", FINAL, dict(tot))

if __name__ == "__main__":
    main()
