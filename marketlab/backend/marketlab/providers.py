"""HTTP clients for the two public data providers. Nothing is synthesised: if a provider does not answer,
the caller gets a ProviderError and the stored data stays as it is.

DNSE      GET https://services.entrade.com.vn/chart-api/v2/ohlcs/{stock|index}?symbol&resolution=1D&from&to
          daily bars as parallel arrays t/o/h/l/c/v; stock prices are provider-adjusted, in thousand VND.
VNDIRECT  GET https://api-finfo.vndirect.com.vn/v4/{stocks|industry_classification|stock_prices}
          company reference data, ICB industries, index constituents; stock_prices is used only to cross-check.
Both are public and need no key. DNSE's realtime API (which needs a key) is not used.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone

import httpx

DNSE_BASE = "https://services.entrade.com.vn/chart-api/v2/ohlcs"
VNDIRECT_BASE = "https://api-finfo.vndirect.com.vn/v4"
HEADERS = {"User-Agent": "MarketLab/3.0 (course project)", "Accept": "application/json"}
ICT = timezone(timedelta(hours=7))
MAX_WINDOW_DAYS = 400
SESSION_FINAL_AFTER_ICT = (15, 15)      # HOSE and HNX have closed; before this today's bar is provisional
INDEX_SYMBOLS = {"VNINDEX": "VNINDEX", "VN30": "VN30", "HNXINDEX": "HNX", "HNX30": "HNX30"}


class ProviderError(RuntimeError):
    """The provider did not answer with usable data."""


def last_final_date(now: datetime | None = None) -> date:
    """Latest calendar date whose daily bar can be final; a bar of a session still trading is never stored."""
    local = (now or datetime.now(ICT)).astimezone(ICT)
    return local.date() if (local.hour, local.minute) >= SESSION_FINAL_AFTER_ICT else local.date() - timedelta(days=1)


def client() -> httpx.Client:
    return httpx.Client(headers=HEADERS, timeout=45.0)


def _get_json(http: httpx.Client, url: str, params: dict, attempts: int = 3, pause: float = 1.5) -> dict:
    last = "no response"
    for attempt in range(1, attempts + 1):
        try:
            response = http.get(url, params=params)
            if response.status_code == 200:
                body = response.json()
                if isinstance(body, dict):
                    return body
                last = "unexpected payload"
            else:
                last = f"HTTP {response.status_code}"
        except (httpx.HTTPError, ValueError) as exc:
            last = type(exc).__name__
        if attempt < attempts:
            time.sleep(pause * attempt)
    raise ProviderError(f"{url.split('//', 1)[-1].split('/', 1)[0]} không phản hồi sau {attempts} lần thử ({last})")


def parse_bars(body: dict, start: date, end: date) -> dict[date, tuple]:
    """{trading date: (open, high, low, close, volume)} from a DNSE payload. The date is the ICT calendar date."""
    if "t" not in body:
        raise ProviderError("dữ liệu DNSE trả về không đúng định dạng")
    columns = [body.get(k) or [] for k in ("t", "o", "h", "l", "c", "v")]
    if len({len(c) for c in columns}) > 1:
        raise ProviderError("các mảng dữ liệu DNSE có độ dài khác nhau")
    bars: dict[date, tuple] = {}
    for epoch, o, h, low, c, v in zip(*columns):
        day = datetime.fromtimestamp(int(epoch), tz=ICT).date()
        if start <= day <= end and None not in (o, h, low, c, v):
            bars[day] = (round(float(o), 4), round(float(h), 4), round(float(low), 4), round(float(c), 4), int(v))
    return bars


def daily_bars(http: httpx.Client, kind: str, symbol: str, start: date, end: date) -> list[tuple]:
    """Daily bars of one stock or index in [start, end], oldest first: (date, open, high, low, close, volume)."""
    bars: dict[date, tuple] = {}
    cursor = start
    while cursor <= end:
        window_end = min(cursor + timedelta(days=MAX_WINDOW_DAYS - 1), end)
        body = _get_json(http, f"{DNSE_BASE}/{kind}", {
            "symbol": symbol, "resolution": "1D",
            "from": int(datetime.combine(cursor, datetime.min.time(), tzinfo=ICT).timestamp()),
            "to": int(datetime.combine(window_end, datetime.max.time(), tzinfo=ICT).timestamp()),
        })
        bars.update(parse_bars(body, cursor, window_end))
        cursor = window_end + timedelta(days=1)
    return [(d, *bars[d]) for d in sorted(bars)]


def index_constituents(http: httpx.Client, index_code: str) -> list[dict]:
    body = _get_json(http, f"{VNDIRECT_BASE}/stocks", {"q": f"indexCode:{index_code}", "size": 200})
    return body.get("data") or []


def company_profiles(http: httpx.Client, codes: list[str]) -> list[dict]:
    body = _get_json(http, f"{VNDIRECT_BASE}/stocks", {"q": "code:" + ",".join(sorted(codes)), "size": 500})
    return body.get("data") or []


def industries(http: httpx.Client) -> list[dict]:
    """ICB level 1 (sectors) and level 2 (industry groups), each with the codes of its member companies."""
    out: list[dict] = []
    for level in (1, 2):
        body = _get_json(http, f"{VNDIRECT_BASE}/industry_classification", {"q": f"industryLevel:{level}", "size": 200})
        out.extend(body.get("data") or [])
    return out


def latest_raw_close(http: httpx.Client, code: str) -> tuple[date, float] | None:
    """VNDIRECT unadjusted latest close, used only to cross-check the latest DNSE close."""
    try:
        body = _get_json(http, f"{VNDIRECT_BASE}/stock_prices", {"sort": "date:desc", "q": f"code:{code}", "size": 1}, attempts=2)
        row = (body.get("data") or [])[0]
        return date.fromisoformat(str(row["date"])[:10]), float(row["close"])
    except (ProviderError, IndexError, KeyError, TypeError, ValueError):
        return None
