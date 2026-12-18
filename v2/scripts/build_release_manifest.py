"""Write v2/RELEASE_MANIFEST.md: every file of the V2 deliverable with size and SHA-256, grouped by folder, plus the commit it was generated from.
Files listed = tracked + untracked-not-ignored files under v2/ (so it can be generated before the commit), excluding the manifest itself.
  uv run --no-project python v2/scripts/build_release_manifest.py [--check]"""
from __future__ import annotations
import hashlib, subprocess, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; V2 = ROOT / "v2"; OUT = V2 / "RELEASE_MANIFEST.md"
PURPOSE = {"app": "SQL API, FastAPI và React", "sql": "SQL triển khai (đánh số, + all_in_one.sql sinh tự động)", "migrations": "V1 → V2", "data": "dữ liệu MÔ PHỎNG", "queries": "ngân hàng truy vấn",
           "demo": "kịch bản demo SSMS", "tests": "bộ kiểm thử", "scripts": "bộ sinh/benchmark/kiểm tra", "docs": "tài liệu", "report": "báo cáo học thuật",
           "slides": "bài trình bày", "evidence": "bằng chứng (kết quả thật)", "diagrams": "sơ đồ", "": "tệp gốc của v2"}

def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout

def files():
    names = set(git("ls-files", "--cached", "--others", "--exclude-standard", "--", "v2").splitlines())
    return sorted(n for n in names if n != "v2/RELEASE_MANIFEST.md")

def build() -> str:
    head = git("rev-parse", "HEAD").strip(); branch = git("branch", "--show-current").strip(); base = "c8f7c3924594e8b135e4f02a7548a9bdddcd8a38"
    groups = defaultdict(list)
    for n in files():
        p = ROOT / n; rel = n[3:]; top = rel.split("/")[0] if "/" in rel else ""
        groups[top].append((rel, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()))
    o = ["# RELEASE_MANIFEST — danh sách tệp của bản V2 kèm SHA-256", "",
         f"* Nhánh: `{branch}`; sinh từ cây làm việc dựa trên commit `{head[:12]}`; commit gốc `main` = `{base[:12]}` (không bị chạm).",
         "* Danh sách gồm mọi tệp theo dõi + chưa theo dõi nhưng không bị bỏ qua dưới `v2/`, trừ chính tệp này; sinh bằng `scripts/build_release_manifest.py` (`--check` so sánh với tệp hiện có).",
         "* Mã băm cho phép kiểm tra tệp đã nhận có đúng như đã phát hành; **không** chứng minh tác giả (không có chữ ký số).",
         "* Tệp V1 ở thư mục gốc repo **không** thuộc danh sách vì không bị sửa (byte-identical với `main`; test `COMPAT-00`).", ""]
    total = sum(len(v) for v in groups.values()); o.append(f"Tổng: **{total}** tệp.\n")
    for g in sorted(groups):
        o += [f"## {g or '(gốc v2)'} — {PURPOSE.get(g, '')} ({len(groups[g])} tệp)", "", "| Tệp | Byte | SHA-256 |", "|---|---|---|"]
        o += [f"| `{r}` | {s} | `{h}` |" for r, s, h in groups[g]]; o.append("")
    return "\n".join(o)

if __name__ == "__main__":
    text = build()
    if "--check" in sys.argv or "--verify" in sys.argv:
        cur = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        # compare the file table only (the header line names HEAD, which legitimately moves at commit time)
        body = lambda s: [l for l in s.splitlines() if l.startswith("| `")]
        ok = body(cur) == body(text); print("manifest", "in sync" if ok else "OUT OF DATE"); sys.exit(0 if ok else 1)
    OUT.write_text(text, encoding="utf-8", newline="\n"); print("wrote", OUT, len(files()), "files")
