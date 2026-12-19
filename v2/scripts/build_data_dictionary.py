"""Generate v2/docs/DATA_DICTIONARY.md from v2/docs/erd/metadata.json (itself read from SQL Server) plus the table purposes below.  [--check]"""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PURPOSE = {
 "dbo.Market": "Thị trường (mã, tên, tiền tệ). Gốc của mọi phạm vi 'cùng thị trường'.",
 "dbo.Industry": "Ngành (danh mục tham chiếu), có ghi chú bằng chứng. Mã cổ phiếu có thể chưa có ngành (NULL = chưa biết).",
 "dbo.Stock": "Mã cổ phiếu trong một thị trường; `IsSynthetic` đánh dấu mã mô phỏng.",
 "dbo.StockIndex": "Chỉ số (ví dụ rổ mô phỏng DEMOPIT) thuộc một thị trường.",
 "dbo.IndexMembership": "Thành viên chỉ số theo **khoảng hiệu lực** `[ValidFrom, ValidTo]` — nền tảng của universe point-in-time; không chồng lấn (trigger 51004).",
 "dbo.Dataset": "Một tập dữ liệu có ngữ nghĩa cố định: loại (SYNTHETIC/REAL_PRIVATE), cơ sở giá, đơn vị, `ObservedThrough`, cơ sở điều chỉnh, quyền sử dụng, universe. Bất biến khi đã dùng (51007).",
 "dbo.TradingDay": "Lịch phiên **theo dataset**; giá và dự báo phải rơi vào lịch này.",
 "dbo.ImportBatch": "Sổ cái nhập liệu: nguồn, SHA-256, bộ đếm, trạng thái OPEN/CLOSED/FAILED, người nhập. Đóng rồi là bất biến, không xoá.",
 "dbo.ImportReject": "Chi tiết từng dòng bị từ chối của một lô (lý do + bản ghi thô).",
 "dbo.DailyPrice": "Giá OHLCV theo (dataset, mã, ngày), mỗi dòng thuộc một lô nhập cùng dataset. Thiếu giá = không có dòng.",
 "dbo.PriceCorrectionLog": "Nhật ký hiệu chỉnh giá (giá trị cũ/mới, lý do, người sửa); chỉ thêm.",
 "dbo.ForecastModel": "Mô hình dự báo (danh mục).",
 "dbo.TargetDefinition": "Định nghĩa nhãn: horizon (số phiên), kiểu đầu ra, quy tắc nhãn; bất biến khi đã dùng.",
 "dbo.ModelRun": "Một lần chạy mô hình trên một dataset: cửa sổ huấn luyện/kiểm định, ngưỡng, lớp đánh giá. Bất biến khi đã có dự báo (51006).",
 "dbo.ForecastOrigin": "Ngày gốc của một run và ngày đích tương ứng (lưu một lần cho mỗi gốc, không lặp theo mã).",
 "dbo.Prediction": "Xác suất tăng giá của một mã tại một gốc của một run. Append-only (51040).",
 "stg.DailyPriceImport": "Bảng staging (chuỗi) cho `usp_ImportDailyPrices`; tạm thời, khoá theo `StageKey`.",
}
NOTES = {
 ("dbo.Dataset", "AdjustmentBasis"): "UNKNOWN/UNADJUSTED/ADJUSTED. Mặc định UNKNOWN: không giả định giá đã điều chỉnh.",
 ("dbo.Dataset", "RightsStatus"): "Quyền dữ liệu; CHECK buộc dữ liệu REAL_PRIVATE không bao giờ là SYNTHETIC_OWN.",
 ("dbo.Dataset", "UniverseIndexId"): "Chỉ số định nghĩa universe kỳ vọng; khoá ngoại ghép (cùng thị trường); đóng băng khi đã có run.",
 ("dbo.Dataset", "ObservedThrough"): "Ngày cuối mà nguồn đã quan sát; dự báo có ngày đích sau mốc này không bao giờ được chấm (BEYOND_OBSERVED).",
 ("dbo.DailyPrice", "BatchId"): "Lô nhập cung cấp dòng giá; khoá ngoại ghép (DatasetId, BatchId) bảo đảm cùng dataset.",
 ("dbo.DailyPrice", "LoadedAt"): "Thời điểm nạp (UTC), mặc định `SYSUTCDATETIME()` — chỉ để kiểm toán, không dùng trong đánh giá.",
 ("dbo.ImportBatch", "SourceSha256"): "SHA-256 của tệp nguồn (thường); chỉ mục duy nhất có điều kiện chặn nhập cùng tệp hai lần.",
 ("dbo.ImportBatch", "ImportedBy"): "`SUSER_SNAME()` của người nhập.",
 ("dbo.Prediction", "ProbabilityPositive"): "Xác suất đóng cửa ngày đích > đóng cửa ngày gốc; CHECK 0..1.",
 ("dbo.ModelRun", "Threshold"): "Ngưỡng nhãn dự đoán: p ≥ ngưỡng ⇒ 1.",
 ("dbo.ModelRun", "EvaluationClass"): "SYNTHETIC_TEST hoặc RETROSPECTIVE_OOS; trigger buộc khớp loại dataset (51005).",
 ("dbo.ForecastOrigin", "TargetDate"): "Ngày đích; phải đúng horizon phiên theo lịch dataset (51002).",
 ("dbo.Stock", "IndustryId"): "NULL = chưa biết ngành.",
 ("dbo.Stock", "CompanyName"): "NULL = chưa biết (không bịa).",
}

def build():
    M = json.loads((ROOT / "v2/docs/erd/metadata.json").read_text(encoding="utf-8"))
    L = ["# DATA_DICTIONARY (sinh tự động từ metadata SQL Server — không sửa tay)", "",
         f"{len(M['tables'])} bảng, {len(M['fks'])} khoá ngoại. Kiểu dữ liệu, NULL, khoá lấy từ `sys.*`; mô tả ngắn ở cột ‘Ghi chú’. Xem thêm `NORMALIZATION_DESIGN.md` (hạt dữ liệu, FD) và `ERROR_CODES.md`.", ""]
    for tb, t in M["tables"].items():
        L += [f"## {tb}", "", PURPOSE.get(tb, ""), "", "| Cột | Kiểu | NULL | Khoá | Ghi chú |", "|---|---|---|---|---|"]
        fkmap = {}
        for f in M["fks"]:
            if f["child"] == tb:
                for c, r in zip(f["cols"], f["ref"]): fkmap.setdefault(c, []).append(f"FK→{f['parent'].split('.')[-1]}.{r}")
        for c in t["columns"]:
            keys = (["PK"] if c["name"] in t["pk"] else []) + fkmap.get(c["name"], []) + (["IDENTITY"] if c["identity"] else [])
            L.append(f"| {c['name']} | {c['type']} | {'có' if c['nullable'] else 'không'} | {', '.join(keys)} | {NOTES.get((tb, c['name']), '')} |")
        extras = []
        if t["unique"]: extras.append("**Duy nhất:** " + "; ".join(f"`{u['name']}`({', '.join(u['columns'])}){' có điều kiện' if u['filtered'] else ''}" for u in t["unique"]))
        if t["checks"]: extras.append("**CHECK:** " + "; ".join(f"`{c['name']}` `{c['definition']}`" for c in t["checks"]))
        if t["triggers"]: extras.append("**Trigger:** " + ", ".join(f"`{x}`" for x in t["triggers"]))
        if extras: L += ["", *["- " + e for e in extras]]
        L.append("")
    return "\n".join(L)

if __name__ == "__main__":
    text = build(); target = ROOT / "v2/docs/DATA_DICTIONARY.md"
    if "--check" in sys.argv:
        ok = target.exists() and target.read_text(encoding="utf-8") == text; print("PASS" if ok else "FAIL: data dictionary differs"); sys.exit(0 if ok else 1)
    target.write_text(text, encoding="utf-8"); print("wrote", target)
