"""Generate v2/docs/QUERY_HANDBOOK.md from the query bank (SQL), the prose notes, and the ACTUAL outputs captured by t_queries.py.
  python v2/scripts/build_query_handbook.py [--outputs v2/evidence/final/query_outputs.json] [--check]"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "v2" / "queries"))
from query_bank_sql import QUERIES
from query_notes import NOTES

MAXROWS = 12
LEVEL = {"A": "A — cơ bản", "B": "B — trung bình", "C": "C — nâng cao"}

def md_table(cols, rows, limit=MAXROWS):
    esc = lambda v: "NULL" if v is None else str(v).replace("|", "\\|")
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows[:limit]: out.append("| " + " | ".join(esc(v) for v in r) + " |")
    if len(rows) > limit: out.append(f"| … còn {len(rows) - limit} dòng nữa (đầy đủ ở `v2/evidence/final/query_outputs.json`) |" + " |" * (len(cols) - 1))
    return "\n".join(out)

def build(outputs):
    L = ["# QUERY_HANDBOOK — 30 truy vấn T-SQL của MarketLab V2", "",
         "Mỗi truy vấn có đủ: mã/mức, câu hỏi nghiệp vụ, bảng, khái niệm, T-SQL, giải thích JOIN, lược đồ kết quả, **kết quả thực tế**, diễn giải, cạm bẫy, câu hỏi vấn đáp.",
         "", "* Kết quả thực tế lấy từ phép chạy trên SQL Server 17.0.1165.4 (file `v2/evidence/final/query_outputs.json`); mỗi truy vấn được kiểm thử bằng cách so với **phép tính độc lập bằng Python** (`QRY-Qnn` trong `t_queries.py`).",
         "* Mức: **A** cơ bản (5), **B** trung bình (16), **C** nâng cao (9). Q01–Q16 giữ số thứ tự của V1; 8 truy vấn V1 có lỗi (Q04, Q08, Q09, Q10, Q12, Q13, Q15, Q16) đã được sửa — xem `BASELINE_AUDIT.md`; Q17–Q30 là mới.",
         "* Dữ liệu là **mô phỏng**; các con số chỉ để minh hoạ SQL, không phải bằng chứng về thị trường thật, không phải khuyến nghị đầu tư.", "",
         "| ID | Mức | Tiêu đề |", "|---|---|---|"]
    for q in QUERIES: L.append(f"| {q['id']} | {q['level']} | {q['title']} |")
    L.append("")
    for q in QUERIES:
        n = NOTES[q["id"]]; sets = outputs[q["id"]]
        L += [f"## {q['id']} — {q['title']}", "", f"**Mức:** {LEVEL[q['level']]}  ·  **Test:** `QRY-{q['id']}`", "",
              f"**1. Câu hỏi nghiệp vụ.** {n['biz']}", "", f"**2. Bảng/đối tượng.** {n['tables']}", "", f"**3. Khái niệm.** {n['concepts']}", "",
              "**4. T-SQL.**", "", "```sql", q["sql"].strip("\n"), "```", "", f"**5. Giải thích JOIN / cấu trúc.** {n['joins']}", ""]
        last = sets[-1]
        L += [f"**6. Lược đồ kết quả.** {len(last['columns'])} cột: `" + "`, `".join(last["columns"]) + f"` — {len(last['rows'])} dòng.", "", "**7. Kết quả thực tế.**", ""]
        if q["id"] == "Q17":
            L.append("Kết quả lịch sử trước khi sửa Q17, sandbox trống. Sau demo 03, Q17 chọn phiên trống và giữ nguyên dữ liệu đã nhập.")
        if len(sets) > 1:
            for i, s in enumerate(sets, 1): L += [f"*Tập kết quả {i}:*", "", md_table(s["columns"], s["rows"]), ""]
        elif not last["rows"]:
            L += ["*(0 dòng — tập rỗng; ý nghĩa ở mục 8.)*", ""]
        else:
            L += [md_table(last["columns"], last["rows"]), ""]
        L += [f"**8. Diễn giải.** {n['meaning']}", "", f"**9. Cạm bẫy.** {n['pitfall']}", "", f"**10. Câu hỏi vấn đáp.** {n['oral'][0]}", "", f"**11. Gợi ý trả lời.** {n['oral'][1]}", "", "---", ""]
    return "\n".join(L)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--outputs", default=str(ROOT / "v2/evidence/final/query_outputs.json")); ap.add_argument("--check", action="store_true"); a = ap.parse_args()
    outputs = json.loads(Path(a.outputs).read_text(encoding="utf-8"))
    missing = [q["id"] for q in QUERIES if q["id"] not in outputs]
    if missing: sys.exit(f"no captured output for {missing}")
    text = build(outputs); target = ROOT / "v2" / "docs" / "QUERY_HANDBOOK.md"
    if a.check:
        ok = target.exists() and target.read_text(encoding="utf-8") == text
        print("PASS: handbook matches generator" if ok else "FAIL: handbook differs"); sys.exit(0 if ok else 1)
    target.write_text(text, encoding="utf-8"); print("wrote", target, len(text), "chars")

if __name__ == "__main__":
    main()
