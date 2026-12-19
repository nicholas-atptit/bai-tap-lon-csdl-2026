"""Loads reference data (industries, instruments, index snapshots) through ops.usp_LoadReferenceData.

The tracked universe is: the current VN30 and HNX30 members published by VNDIRECT, plus the members of the
recorded HOSE VN30 disclosure that are no longer in the index (their history stays queryable).
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime

from . import providers
from .config import ROOT
from .db import Db
from .errors import ApiError
from .providers import ICT, ProviderError

log = logging.getLogger("marketlab.reference")
CURRENT_INDEXES = ("VN30", "HNX30")
SNAPSHOT_FILES = sorted((ROOT / "database" / "data").glob("vn30_snapshot_*.json"))


def _clean(value) -> str | None:
    text = str(value or "").strip()
    return text or None


def build_payload(constituents: dict[str, list[dict]], profiles: list[dict], classification: list[dict],
                  disclosures: list[dict], as_of: date) -> dict:
    """Pure function: provider responses -> the JSON document the stored procedure expects."""
    by_code = {p["code"]: p for p in profiles}
    for members in constituents.values():
        for m in members:
            by_code.setdefault(m["code"], m)

    industry_rows, member_industry = [], {}
    for item in classification:
        level = str(item.get("industryLevel"))
        code = str(item["industryCode"]).zfill(4)
        parent = _clean(item.get("higherLevelCode"))
        industry_rows.append({"code": code, "nameEn": _clean(item.get("englishName")), "nameVi": _clean(item.get("vietnameseName")),
                              "parent": parent.zfill(4) if level == "2" and parent else None})
        if level == "2":
            for ticker in str(item.get("codeList") or "").split(","):
                member_industry[ticker.strip()] = code

    instruments = []
    for code in sorted(by_code):
        p = by_code[code]
        exchange = str(p.get("floor") or "").upper()
        if exchange not in ("HOSE", "HNX") or not _clean(p.get("companyName")):
            log.warning("instrument %s skipped: exchange or company name missing", code)
            continue
        isin = _clean(p.get("isin"))
        instruments.append({"exchange": exchange, "ticker": code, "nameVi": _clean(p.get("companyName")),
                            "nameEn": _clean(p.get("companyNameEng")), "shortName": _clean(p.get("shortName")),
                            "isin": isin if isin and len(isin) == 12 else None,
                            "listed": _clean(p.get("listedDate")), "industry": member_industry.get(code)})

    snapshots = [{"indexCode": index, "asOf": as_of.isoformat(), "source": "VNDIRECT",
                  "note": f"Constituents returned by the VNDIRECT API on {as_of.isoformat()}.",
                  "tickers": sorted(m["code"] for m in members)}
                 for index, members in constituents.items() if members]
    snapshots += disclosures
    return {"industries": industry_rows, "instruments": instruments, "snapshots": snapshots}


def load_reference(db: Db) -> dict:
    disclosures = [json.loads(p.read_text(encoding="utf-8")) for p in SNAPSHOT_FILES]
    with providers.client() as http:
        constituents = {code: providers.index_constituents(http, code) for code in CURRENT_INDEXES}
        if any(len(v) < 25 for v in constituents.values()):
            raise ProviderError("VNDIRECT returned an incomplete constituent list; nothing was changed")
        codes = {m["code"] for v in constituents.values() for m in v}
        codes.update(t for d in disclosures for t in d["tickers"])
        profiles = providers.company_profiles(http, sorted(codes))
        classification = providers.industries(http)
    as_of = datetime.now(ICT).date()
    # A new snapshot is recorded only when membership differs from the latest one already stored.
    stored = {}
    for row in db.query("reader", "SELECT IndexCode, SnapshotId, AsOfDate, Ticker FROM dbo.vw_IndexConstituents WHERE SourceCode = 'VNDIRECT'"):
        stored.setdefault(row["IndexCode"], {}).setdefault((row["AsOfDate"], row["SnapshotId"]), set()).add(row["Ticker"])
    payload = build_payload(constituents, profiles, classification, disclosures, as_of)
    payload["snapshots"] = [s for s in payload["snapshots"]
                            if s["source"] != "VNDIRECT" or not stored.get(s["indexCode"])
                            or stored[s["indexCode"]][max(stored[s["indexCode"]])] != set(s["tickers"])]
    result = db.query("operator", "EXEC ops.usp_LoadReferenceData @Json = ?", (json.dumps(payload, ensure_ascii=False),))[0]
    log.info("reference data: %s", result)
    return result


def add_instrument(db: Db, ticker: str) -> dict:
    """Start tracking one more HOSE or HNX share, described by the provider. Its history arrives with the next sync."""
    ticker = ticker.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,10}", ticker):
        raise ApiError(422, "VALIDATION_ERROR", "Mã chứng khoán gồm 3 đến 10 chữ cái hoặc chữ số.")
    if db.query("reader", "SELECT InstrumentId FROM dbo.Instrument WHERE Ticker = ?", (ticker,)):
        raise ApiError(409, "INSTRUMENT_EXISTS", f"{ticker} đã có trong danh mục.")
    try:
        with providers.client() as http:
            profiles = [p for p in providers.company_profiles(http, [ticker]) if p.get("code") == ticker]
            classification = providers.industries(http) if profiles else []
    except ProviderError as exc:
        log.warning("add instrument %s: %s", ticker, exc)
        raise ApiError(502, "PROVIDER_UNAVAILABLE", "Nhà cung cấp dữ liệu không phản hồi. Không có thay đổi nào.") from exc
    payload = build_payload({}, profiles, classification, [], datetime.now(ICT).date())
    if not payload["instruments"]:
        raise ApiError(404, "TICKER_NOT_LISTED", f"Nhà cung cấp không có cổ phiếu HOSE hoặc HNX nào tên {ticker}.")
    db.query("operator", "EXEC ops.usp_LoadReferenceData @Json = ?", (json.dumps(payload, ensure_ascii=False),))
    return {"ticker": ticker, "exchange": payload["instruments"][0]["exchange"], "name": payload["instruments"][0]["nameEn"]}
