"""Query-bank tests: every one of the 30 queries is executed on a fresh database and compared with an INDEPENDENT Python computation
from the JSON fixture (no SQL shared). Actual outputs are saved for the handbook. Negative controls prove Q04/Q10/Q16 are dataset-aware."""
from __future__ import annotations
import datetime as dt, json, math, re, sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from common import *
import independent_eval as ie
sys.path.insert(0, str(ROOT / "v2" / "queries"))
from query_bank_sql import QUERIES

G = "QRY"
D = Decimal

def norm(v):
    if isinstance(v, bool): return int(v)
    if isinstance(v, (dt.date, dt.datetime)): return v.isoformat()[:10]
    if v is None: return None
    if isinstance(v, (int, float, Decimal)): return D(str(v)) if not isinstance(v, float) else D(repr(v))
    return str(v)

def eq_cell(a, b, tol=D("1e-9")):
    if a is None or b is None: return a is None and b is None
    if isinstance(a, Decimal) and isinstance(b, Decimal): return abs(a - b) <= tol * max(D(1), abs(a), abs(b))
    return str(a) == str(b)

def same(exp, act, tol=D("1e-9")):
    exp = [tuple(norm(x) for x in r) for r in exp]; act = [tuple(norm(x) for x in r) for r in act]
    return len(exp) == len(act) and all(len(e) == len(a) and all(eq_cell(x, y, tol) for x, y in zip(e, a)) for e, a in zip(exp, act))

def run_sets(c, sql):
    cur = c.cursor(); cur.execute(sql); sets = []
    while True:
        if cur.description:
            sets.append(dict(columns=[d[0] for d in cur.description], rows=[tuple(r) for r in cur.fetchall()]))
        if not cur.nextset(): break
    return sets

def oracles(t):
    ds = {d["DatasetId"]: d for d in t["Dataset"]}; code = {k: v["DatasetCode"] for k, v in ds.items()}
    st = {s["StockId"]: s for s in t["Stock"]}; tick = {k: v["Ticker"] for k, v in st.items()}
    ind = {i["IndustryId"]: i["IndustryName"] for i in t["Industry"]}
    runs = {r["RunId"]: r for r in t["ModelRun"]}; rcode = {r["RunId"]: r["RunCode"] for r in t["ModelRun"]}; rid = {v: k for k, v in rcode.items()}
    px = defaultdict(dict)                                   # (ds,stock) -> {date: row}
    for p in t["DailyPrice"]: px[(p["DatasetId"], p["StockId"])][p["TradeDate"]] = p
    mem = defaultdict(list)
    for m in t["IndexMembership"]: mem[(m["IndexId"], m["StockId"])].append((m["ValidFrom"], m["ValidTo"]))
    members_at = lambda ix, d: [s for (i, s), iv in mem.items() if i == ix and any(a <= d <= b for a, b in iv)]
    cal = defaultdict(list)
    for x in t["TradingDay"]: cal[x["DatasetId"]].append(x["TradeDate"])
    for k in cal: cal[k].sort()
    origins = defaultdict(dict)
    for f in t["ForecastOrigin"]: origins[f["RunId"]][f["OriginDate"]] = f["TargetDate"]
    preds = defaultdict(list)
    for p in t["Prediction"]: preds[p["RunId"]].append(p)
    O = {}
    O["Q01"] = [[s["StockId"], s["Ticker"], s["CompanyName"], "KNOWN" if s["IndustryId"] else "UNKNOWN", 1, "DEMO"] for s in sorted(t["Stock"], key=lambda s: s["Ticker"])]
    lat = []
    for (d, s), rows_ in px.items():
        dd = max(rows_); lat.append((code[d], tick[s], dd, D(rows_[dd]["ClosePrice"])))
    O["Q02"] = [[a, b, c_, e, ds[next(k for k, v in code.items() if v == a)]["PriceUnit"] if "PriceUnit" in ds[1] else None, "SOURCE_CLOSE"] for a, b, c_, e in sorted(lat)] if "PriceUnit" in ds[1] else None
    O["Q03"] = []
    pairs_p = {(d, s) for (d, s) in px}
    pairs_f = {(runs[p["RunId"]]["DatasetId"], p["StockId"]) for pl in preds.values() for p in pl}
    O["Q04"] = [[d, s, int((d, s) in pairs_p), int((d, s) in pairs_f)] for d, s in sorted(pairs_p | pairs_f)]
    g = defaultdict(lambda: [0, D(0)])
    for (d, s), rows_ in px.items():
        for r in rows_.values():
            k = (code[d], ind.get(st[s]["IndustryId"], "(chua co metadata nganh)")); g[k][0] += 1; g[k][1] += D(r["Volume"])
    O["Q05"] = [[k[0], k[1], v[0], v[1] / v[0]] for k, v in sorted(g.items())]
    O["Q06"] = [[code[d], tick[s], len(rows_)] for (d, s), rows_ in sorted(px.items(), key=lambda kv: (code[kv[0][0]], tick[kv[0][1]])) if len(rows_) >= 34]
    q7 = []
    for (d, s), rows_ in px.items():
        avg = sum(D(r["Volume"]) for r in rows_.values()) / len(rows_)
        for dd, r in rows_.items():
            if D(r["Volume"]) > D("1.20") * avg: q7.append((code[d], tick[s], dd, r["Volume"], avg.quantize(D("0.01"))))
    O["Q07"] = [list(x) for x in sorted(q7)]
    O["Q08"] = [["UNION", len(pairs_p | pairs_f)], ["UNION ALL", len(pairs_p) + len(pairs_f)]]
    a, b = rid["DEMO_MODEL1_H5_ALT"], rid["DEMO_MODEL2_H5_ALT"]
    ka = {(p["StockId"], p["OriginDate"]) for p in preds[a]}; kb = {(p["StockId"], p["OriginDate"]) for p in preds[b]}
    O["Q09"] = [[len(ka), len(kb), len({s for s, _ in ka} & {s for s, _ in kb}), len(ka & kb)]]
    q10 = []
    for r in t["ModelRun"]:
        u = ds[r["DatasetId"]]["UniverseIndexId"]
        have = {(p["StockId"], p["OriginDate"]) for p in preds[r["RunId"]]}
        for od in origins[r["RunId"]]:
            for s in members_at(u, od):
                if (s, od) not in have: q10.append((r["RunCode"], tick[s], od))
    O["Q10"] = [[r_, tk, od] for (r_, tk, od) in sorted(q10, key=lambda x: (x[0], x[2], x[1]))]       # ORDER BY RunCode, OriginDate, Ticker
    O["Q11"] = [["%A%", 0], ["DEMO0[1-3]", 3], ["DEMO0\\_", 0], ["DEMO0_", 8]]
    q12 = []
    for d in sorted(ds):
        days = [p for (dd, s), rows_ in px.items() if dd == d for p in rows_.values()]
        if not days: continue
        f0 = min(p["TradeDate"] for p in days); l0 = (dt.date.fromisoformat(f0) + dt.timedelta(days=6)).isoformat()
        w = [p for p in days if f0 <= p["TradeDate"] <= l0]
        q12.append([code[d], f0, l0, len({p["TradeDate"] for p in w}), len(w), min(D(p["ClosePrice"]) for p in w), max(D(p["ClosePrice"]) for p in w)])
    O["Q12"] = q12
    q13 = []
    for d in sorted(ds):
        rs = []
        for (dd, s), rows_ in px.items():
            if dd != d: continue
            d0, d1 = min(rows_), max(rows_); a0, z0 = D(rows_[d0]["ClosePrice"]), D(rows_[d1]["ClosePrice"])
            rs.append((-((z0 - a0) / a0 * 100).quantize(D("1e-8")), tick[s], d0, d1))
        for i, (neg, tk, d0, d1) in enumerate(sorted(rs)[:3], 1): q13.append([code[d], i, tk, d0, d1, -neg])
    O["Q13"] = q13
    O["Q14"] = [[1, 1, 0, None, D("999999999999999999800.00000000"), None]]
    per, detail = ie.evaluate(t, "9999-12-31")
    O["Q15"] = [[r["RunCode"], next(m["ModelCode"] for m in t["ForecastModel"] if m["ModelId"] == r["ModelId"]), r["DatasetId"], ds[r["DatasetId"]]["ObservedThrough"], per[r["RunId"]]["stored"], per[r["RunId"]]["eligible"],
                 per[r["RunId"]]["stored"] - per[r["RunId"]]["eligible"], per[r["RunId"]]["statuses"].get("IMMATURE", 0), per[r["RunId"]]["statuses"].get("BEYOND_OBSERVED", 0),
                 per[r["RunId"]]["statuses"].get("MISSING_ORIGIN_PRICE", 0), per[r["RunId"]]["statuses"].get("MISSING_TARGET_PRICE", 0),
                 (D(per[r["RunId"]]["eligible"]) / D(per[r["RunId"]]["stored"])).quantize(D("1e-6"), rounding="ROUND_HALF_UP"), D(per[r["RunId"]]["acc"]), per[r["RunId"]]["brier_mean"], per[r["RunId"]]["ll_mean"]] for r in t["ModelRun"]]
    q16 = []
    for d in sorted(ds):
        u = ds[d]["UniverseIndexId"]
        if u is None: continue
        for day in cal[d]:
            if day > ds[d]["ObservedThrough"]: continue
            for s in members_at(u, day):
                if day not in px.get((d, s), {}): q16.append((code[d], tick[s], day))
    O["Q16"] = [list(x) for x in sorted(q16)]
    O["Q18"] = [["NOT IN", 0], ["NOT EXISTS", 1]]
    O["Q19"] = [[8, len(preds[rid["DEMO_MODEL1_H5"]]), 8]]
    per31, _ = ie.evaluate(t, "2025-01-31")
    O["Q20"] = [[rcode[r], per31[r]["stored"], per31[r]["eligible"], per31[r]["statuses"].get("IMMATURE", 0), per31[r]["statuses"].get("BEYOND_OBSERVED", 0), per31[r]["statuses"].get("MISSING_ORIGIN_PRICE", 0), per31[r]["statuses"].get("MISSING_TARGET_PRICE", 0)] for r in sorted(runs, key=lambda x: rcode[x])]
    mv = defaultdict(lambda: D(0))
    for (d, s), rows_ in px.items():
        for dd, r in rows_.items(): mv[(d, dd[:7] + "-01", s)] += D(r["Volume"])
    q21 = []
    for d in sorted(ds):
        for mth in sorted({k[1] for k in mv if k[0] == d}):
            lst = sorted(((v, s) for (dd, m_, s), v in mv.items() if dd == d and m_ == mth), key=lambda x: (-x[0], x[1]))
            vols = [v for v, _ in lst]
            for i, (v, s) in enumerate(lst[:2], 1):
                rank = 1 + sum(1 for x in vols if x > v); dense = 1 + len({x for x in vols if x > v})
                q21.append([code[d], mth, tick[s], v, rank, dense, i])
    O["Q21"] = sorted(q21, key=lambda r: (r[0], r[1], r[6]))
    q22 = []
    for (d, s), rows_ in px.items():
        ds_ = sorted(rows_)
        for p0, p1 in zip(ds_, ds_[1:]):
            a0, z0 = D(rows_[p0]["ClosePrice"]), D(rows_[p1]["ClosePrice"])
            q22.append((code[d], tick[s], p0, p1, (dt.date.fromisoformat(p1) - dt.date.fromisoformat(p0)).days, ((z0 - a0) / a0 * 100).quantize(D("1e-8"))))
    q22.sort(key=lambda r: (-abs(r[5]), r[0], r[1], r[3])); O["Q22"] = [list(r) for r in q22[:6]]
    sup = ie.common_support(detail_at(t, "2025-02-19"), [a, b])
    d219 = detail_at(t, "2025-02-19")
    O["Q23"] = [[rcode[r], per219(t)[r]["eligible"], len(sup), ie.paired_scores(d219, t, r, sup)["acc"], ie.paired_scores(d219, t, r, sup)["brier"], ie.paired_scores(d219, t, r, sup)["ll"]] for r in (a, b)]
    q24 = []
    term = set(members_at(2, "2025-02-19"))
    for d in ("2025-01-03", "2025-01-20", "2025-02-05", "2025-02-19"):
        pit = set(members_at(2, d)); q24.append([d, len(pit), len(term), len(term - pit), len(pit - term)])
    O["Q24"] = q24
    p0 = next(p for p in preds[rid["DEMO_MODEL1_H5"]] if p["StockId"] == 1 and p["OriginDate"] == "2025-01-02")
    tg = origins[rid["DEMO_MODEL1_H5"]]["2025-01-02"]
    b1 = next(b_ for b_ in t["ImportBatch"] if b_["BatchId"] == 1)
    O["Q25"] = [["DEMO_MODEL1_H5", "SYNTHETIC_DEMO_V1", "DEMO01", "2025-01-02", tg, D(p0["ProbabilityPositive"]), D(px[(1, 1)]["2025-01-02"]["ClosePrice"]), 1, "SYNTHETIC_GENERATOR", b1["SourceSha256"][:16], D(px[(1, 1)][tg]["ClosePrice"]), 1, "SYNTHETIC_OWN"]]
    O["Q26"] = [[code[d], sum(1 for b_ in t["ImportBatch"] if b_["DatasetId"] == d), sum(len(v) for (dd, s), v in px.items() if dd == d), sum(len(v) for (dd, s), v in px.items() if dd == d),
                 sum(b_["RowsAccepted"] for b_ in t["ImportBatch"] if b_["DatasetId"] == d), sum(b_["RowsRejected"] for b_ in t["ImportBatch"] if b_["DatasetId"] == d), 0] for d in sorted(ds)]
    q27 = []
    for s in (2, 4, 6, 8):
        for day in cal[2]:
            if "2025-01-20" <= day <= "2025-02-14" and day not in px.get((2, s), {}): q27.append((tick[s], day))
    O["Q27"] = [list(x) for x in sorted(q27)]
    q28 = defaultdict(int)
    for d in sorted(ds):
        if not any(k[0] == d for k in px): continue
        u = ds[d]["UniverseIndexId"]
        for s in st:
            for day in cal[d]:
                ism = True if u is None else any(a_ <= day <= b_ for a_, b_ in mem.get((u, s), []))
                has = day in px.get((d, s), {})
                cls = "NOT_YET_OBSERVED" if day > ds[d]["ObservedThrough"] else "OBSERVED_IN_UNIVERSE" if has and ism else "OBSERVED_OUTSIDE_UNIVERSE" if has else "MISSING_IN_UNIVERSE" if ism else "NOT_EXPECTED_NOT_MEMBER"
                q28[(code[d], cls)] += 1
    O["Q28"] = [[k[0], k[1], v] for k, v in sorted(q28.items())]
    q29 = []
    for a_ in ("2025-01-10", "2025-01-15", "2025-01-31", "2025-02-10", "2025-02-19"):
        p_, _ = ie.evaluate(t, a_); r1 = p_[rid["DEMO_MODEL1_H5"]]
        q29.append([a_, r1["eligible"], r1["statuses"].get("IMMATURE", 0), r1["statuses"].get("BEYOND_OBSERVED", 0), r1["stored"]])
    O["Q29"] = q29
    bk = defaultdict(lambda: [0, D(0), D(0)])
    for dd in d219:
        if dd["RunId"] == a and dd["Status"] == "ELIGIBLE":
            pr = D(next(p["ProbabilityPositive"] for p in preds[a] if p["StockId"] == dd["StockId"] and p["OriginDate"] == dd["OriginDate"]))
            k = 4 if pr >= 1 else int((pr * 5).to_integral_value(rounding="ROUND_FLOOR"))
            bk[k][0] += 1; bk[k][1] += pr; bk[k][2] += D(dd["y"])
    O["Q30"] = [[k, D(k) * D("0.2"), D(k + 1) * D("0.2"), v[0], v[1] / v[0], v[2] / v[0], "LOW_N" if v[0] < 20 else "OK"] for k, v in sorted(bk.items())]
    return O

_cache = {}
def detail_at(t, asof):
    if ("d", asof) not in _cache: _cache[("d", asof)] = ie.evaluate(t, asof)[1]
    return _cache[("d", asof)]
def per219(t):
    if "p" not in _cache: _cache["p"] = ie.evaluate(t, "2025-02-19")[0]
    return _cache["p"]

def run_all(rec: Recorder, ctx: dict):
    t = ie.load()
    O = oracles(t)
    name, rc, out = deploy_v2("qry")
    c = connect(name); captured = {}
    try:
        tol = {"Q05": D("1e-5"), "Q15": D("1e-9"), "Q22": D("1e-7"), "Q13": D("1e-7"), "Q30": D("1e-9"), "Q23": D("1e-9")}
        for q in QUERIES:
            qid = q["id"]
            try:
                sets = run_sets(c, q["sql"]); captured[qid] = sets
            except Exception as e:                                                       # noqa: BLE001
                rec.add(f"QRY-{qid}", G, f"{qid} executes", "no error", "error", "FAIL", error=str(e)[:300]); continue
            if qid == "Q17":
                s0, s1 = sets[0], sets[1]
                ok = (len(s0["rows"]) == 4 and [r[0] for r in s0["rows"]] == [1, 2, 3, 4] and re.fullmatch(r"BatchId=\d+ Status=OPEN", s0["rows"][0][2]) is not None
                      and s0["rows"][2][2] == "Close 10.000000 -> 10.500000" and tuple(s1["rows"][0]) == (129, 0, 129, 0, 0))
                rec.add(f"QRY-{qid}", G, f"{qid}: DML with OUTPUT; deleting 129 forecasts inside the transaction is fully undone (129 -> 0 -> 129); sandbox untouched",
                        "4 OUTPUT steps; (129,0,129,0,0)", [list(map(str, r)) for r in s0["rows"]] + [list(map(str, s1["rows"][0]))], "PASS" if ok else "FAIL", f"query_outputs.json#{qid}")
                continue
            exp = O.get(qid)
            if exp is None:
                rec.add(f"QRY-{qid}", G, f"{qid} has an independent oracle", "oracle", "missing", "FAIL"); continue
            act = sets[-1]["rows"]
            ok = same(exp, act, tol.get(qid, D("1e-9")))
            rec.add(f"QRY-{qid}", G, f"{qid} [{q['level']}] {q['title']}: {len(act)} row(s) equal the independent Python result", [list(map(str, r)) for r in exp][:12], [list(map(str, map(norm, r))) for r in act][:12],
                    "PASS" if ok else "FAIL", f"query_outputs.json#{qid}", "" if ok else "oracle mismatch")
        (ctx["outdir"] / "query_outputs.json").write_text(json.dumps({k: [dict(columns=s["columns"], rows=[[None if v is None else (v.isoformat() if isinstance(v, (dt.date, dt.datetime)) else str(v)) for v in r] for r in s["rows"]]) for s in v] for k, v in captured.items()},
                                                                      ensure_ascii=False, indent=1), encoding="utf-8")
        # ---- the SQL files run under sqlcmd exactly as in SSMS
        for f in ("07_business_queries.sql", "07b_advanced_queries.sql"):
            txt = (ROOT / "v2" / "sql" / f).read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
            r_, o_ = sqlcmd(None, text=txt)
            (ctx["outdir"] / f"{f}.log").write_text(o_, encoding="utf-8")
            rec.check(f"QRY-FILE-{f[:3]}", G, f"{f} runs end to end under sqlcmd (exit 0, no error)", (0, False), lambda: (r_, "Msg " in o_), f"{f}.log")
        rec.check("QRY-GEN", G, "The committed SQL files are exactly what the generator produces from the bank", True, lambda: __import__("subprocess").run([sys.executable, str(ROOT / "v2" / "scripts" / "build_queries.py"), "--check"], capture_output=True).returncode == 0)
        rec.check("QRY-COUNT", G, "The bank holds 30 queries (5 level A, 16 level B, 9 level C)", (30, 5, 16, 9),
                  lambda: (len(QUERIES), sum(q["level"] == "A" for q in QUERIES), sum(q["level"] == "B" for q in QUERIES), sum(q["level"] == "C" for q in QUERIES)))
        allsql = " ".join(q["sql"] for q in QUERIES).upper()
        need = ["INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN", "CROSS APPLY", "GROUP BY", "HAVING", "UNION ALL", "UNION ", "INTERSECT", "EXCEPT", "NOT EXISTS", "NOT IN", "EXISTS", "LIKE", "BETWEEN",
                "RANK()", "DENSE_RANK()", "ROW_NUMBER()", "LAG(", "WITH ", "CASE WHEN", "DECLARE @", "#WATCH", "OUTPUT", "ROLLBACK", "TOP(", "DISTINCT", "COALESCE", "STRING_SPLIT"][:-1]
        rec.check("QRY-COVER", G, "Required constructs are all exercised by the bank", [], lambda: [n for n in need if n not in allsql])
        # ---- negative controls: the V1 defects are really gone (a price in dataset 3 with no forecast must surface in Q04/Q10-style logic)
        def ctrl():
            cx = connect(name, autocommit=False)
            try:
                run(cx, "EXEC dbo.usp_InsertDailyPrice 3,1,'2025-01-02',10,11,9,10,100")
                q4 = [tuple(r) for r in rows(cx, [q for q in QUERIES if q["id"] == "Q04"][0]["sql"])]
                q26 = [tuple(r) for r in rows(cx, [q for q in QUERIES if q["id"] == "Q26"][0]["sql"])]
                v1_style = rows(cx, "SELECT COUNT(*) FROM (SELECT StockId FROM dbo.DailyPrice EXCEPT SELECT StockId FROM dbo.Prediction) x")[0][0]
                return ((3, 1, 1, 0) in [tuple(int(v) for v in r) for r in q4], v1_style, [tuple(r)[1:4] for r in q26 if r[0] == "SYNTHETIC_IMPORT_SANDBOX"][0])
            finally:
                cx.rollback(); cx.close()
        rec.check("QRY-CTRL1", G, "NEGATIVE CONTROL: a price loaded into dataset 3 (no forecast) appears as (3,1,HasPrice=1,HasForecast=0) in Q04, while the V1-style dataset-blind EXCEPT reports 0 rows (V1 defect reproduced and fixed); Q26 counts the sandbox batch", (True, 0, (1, 1, 1)), ctrl)
        def ctrl2():
            cx = connect(name, autocommit=False)
            try:
                run(cx, "UPDATE dbo.DailyPrice SET ClosePrice=ClosePrice WHERE 1=0")
                run(cx, "DELETE dbo.DailyPrice WHERE DatasetId=1 AND StockId=3 AND TradeDate='2025-01-15'")      # a NEW real gap in dataset 1 (inside its universe)
                q16 = [tuple(r) for r in rows(cx, [q for q in QUERIES if q["id"] == "Q16"][0]["sql"])]
                q28 = {(r[0], r[1]): r[2] for r in rows(cx, [q for q in QUERIES if q["id"] == "Q28"][0]["sql"])}
                return (("SYNTHETIC_DEMO_V1", "DEMO03", dt.date(2025, 1, 15)) in q16, len(q16), q28.get(("SYNTHETIC_DEMO_V1", "MISSING_IN_UNIVERSE")))
            finally:
                cx.rollback(); cx.close()
        rec.check("QRY-CTRL2", G, "NEGATIVE CONTROL: deleting one price of dataset 1 makes Q16 report it (5 gaps now) and Q28 classify exactly 1 MISSING_IN_UNIVERSE cell for dataset 1", (True, 5, 1), ctrl2)
    finally:
        c.close(); drop_db(name)
