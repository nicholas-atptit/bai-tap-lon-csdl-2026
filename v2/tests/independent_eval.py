"""Independent re-implementation of the evaluation definition, written from the specification (v2/docs/EVALUATION_DEFINITION.md)
and run on the JSON fixture - it shares NO code or SQL expression with fn_PredictionEvaluation.

Definition recap
  status precedence : ASOF_MISSING > NOT_OUT_OF_SAMPLE > IMMATURE (target > asof) > BEYOND_OBSERVED (target > ObservedThrough)
                      > MISSING_ORIGIN_PRICE > MISSING_TARGET_PRICE > ELIGIBLE
  actual label      : 1 if close(target) > close(origin) else 0 (tie -> 0)        predicted label : 1 if p >= threshold
  Brier  = mean((p - y)^2)      LogLoss = mean(-ln(clip(p_of_actual_class, 1e-12)))   Accuracy = mean(pred == y)
"""
from __future__ import annotations
import json, math
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EPS = 1e-12

def load(path: Path | None = None) -> dict:
    return json.loads((path or ROOT / "v2" / "data" / "sample" / "tables.json").read_text(encoding="utf-8"))

def evaluate(t: dict, asof: str | None):
    """Return {run_id: dict(stored, statuses{}, eligible, acc, brier, logloss, coverage)} and the per-row list."""
    prices = {(r["DatasetId"], r["StockId"], r["TradeDate"]): Decimal(str(r["ClosePrice"])) for r in t["DailyPrice"]}
    origins = {(r["RunId"], r["OriginDate"]): r["TargetDate"] for r in t["ForecastOrigin"]}
    runs = {r["RunId"]: r for r in t["ModelRun"]}
    ds = {d["DatasetId"]: d for d in t["Dataset"]}
    per_run, detail = {}, []
    for rid in runs:
        per_run[rid] = dict(stored=0, statuses={}, eligible=0, hits=0, brier=0.0, ll=0.0)
    for p in t["Prediction"]:
        rid = p["RunId"]; run = runs[rid]; d = ds[run["DatasetId"]]
        tgt = origins[(rid, p["OriginDate"])]
        prob = Decimal(str(p["ProbabilityPositive"])); thr = Decimal(str(run["Threshold"]))
        a = prices.get((run["DatasetId"], p["StockId"], p["OriginDate"])); z = prices.get((run["DatasetId"], p["StockId"], tgt))
        if asof is None: st = "ASOF_MISSING"
        elif p["OriginDate"] <= run["ValidationEnd"]: st = "NOT_OUT_OF_SAMPLE"
        elif tgt > asof: st = "IMMATURE"
        elif tgt > d["ObservedThrough"]: st = "BEYOND_OBSERVED"
        elif a is None: st = "MISSING_ORIGIN_PRICE"
        elif z is None: st = "MISSING_TARGET_PRICE"
        else: st = "ELIGIBLE"
        s = per_run[rid]; s["stored"] += 1; s["statuses"][st] = s["statuses"].get(st, 0) + 1
        row = dict(RunId=rid, StockId=p["StockId"], OriginDate=p["OriginDate"], TargetDate=tgt, Status=st)
        if st == "ELIGIBLE":
            y = 1 if z > a else 0; pred = 1 if prob >= thr else 0; pf = float(prob)
            pc = pf if y == 1 else 1.0 - pf
            s["eligible"] += 1; s["hits"] += int(pred == y); s["brier"] += (pf - y) ** 2; s["ll"] += -math.log(max(EPS, pc))
            row.update(y=y, pred=pred)
        detail.append(row)
    for rid, s in per_run.items():
        n = s["eligible"]
        s["acc"] = s["hits"] / n if n else None
        s["brier_mean"] = s["brier"] / n if n else None
        s["ll_mean"] = s["ll"] / n if n else None
        s["coverage"] = n / s["stored"] if s["stored"] else None
    return per_run, detail

def common_support(detail: list[dict], run_ids: list[int]) -> set:
    sets = []
    for rid in run_ids:
        sets.append({(d["StockId"], d["OriginDate"], d["TargetDate"]) for d in detail if d["RunId"] == rid and d["Status"] == "ELIGIBLE"})
    out = sets[0]
    for s in sets[1:]:
        out &= s
    return out

def paired_scores(detail: list[dict], t: dict, rid: int, support: set):
    runs = {r["RunId"]: r for r in t["ModelRun"]}
    prob = {(p["RunId"], p["StockId"], p["OriginDate"]): float(Decimal(str(p["ProbabilityPositive"]))) for p in t["Prediction"]}
    n = h = 0; br = ll = 0.0
    for d in detail:
        if d["RunId"] == rid and d["Status"] == "ELIGIBLE" and (d["StockId"], d["OriginDate"], d["TargetDate"]) in support:
            pf = prob[(rid, d["StockId"], d["OriginDate"])]; y = d["y"]
            n += 1; h += int(d["pred"] == y); br += (pf - y) ** 2; ll += -math.log(max(EPS, pf if y == 1 else 1.0 - pf))
    return dict(n=n, acc=h / n if n else None, brier=br / n if n else None, ll=ll / n if n else None)
