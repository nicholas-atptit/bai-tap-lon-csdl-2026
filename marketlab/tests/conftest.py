"""Every database test runs in its own disposable database named MarketLab_t_<time>_<pid>_<n>, which this file
creates and drops. The operational database is never opened by these tests, and the synthetic rows below exist
only inside those disposable databases."""
from __future__ import annotations

import datetime as dt
import itertools
import os

import pyodbc
import pytest

from marketlab import providers, sync
from marketlab.config import Settings
from marketlab.db import Db
from marketlab.deploy import deploy
from marketlab.providers import ProviderError
from marketlab.reference import build_payload

PREFIX = "MarketLab_t_"
SERVER = os.environ.get("MARKETLAB_SQL_SERVER", "localhost")
_counter = itertools.count(1)
FINAL_DATE = dt.date(2026, 3, 31)


def new_name() -> str:
    return f"{PREFIX}{dt.datetime.now():%y%m%d%H%M%S}_{os.getpid()}_{next(_counter)}"


def drop_database(name: str) -> None:
    assert name.startswith(PREFIX), f"refusing to drop {name}"
    conn = pyodbc.connect(Settings(server=SERVER).connection_string("master"), autocommit=True)
    try:
        if conn.execute("SELECT DB_ID(?)", name).fetchval() is not None:
            conn.execute(f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            conn.execute(f"DROP DATABASE [{name}]")
    finally:
        conn.close()


@pytest.fixture(scope="module")
def make_settings():
    """Factory for names of disposable databases; all of them are dropped after the module."""
    created: list[str] = []

    def make() -> Settings:
        name = new_name()
        created.append(name)
        return Settings(server=SERVER, database=name)

    yield make
    for name in created:
        drop_database(name)


def admin(cfg: Settings) -> pyodbc.Connection:
    """A direct (not impersonated) connection to a disposable database, for arranging and asserting."""
    assert cfg.database.startswith(PREFIX)
    return pyodbc.connect(cfg.connection_string(), autocommit=True)


def scalar(cfg: Settings, sql: str, *params):
    conn = admin(cfg)
    try:
        return conn.execute(sql, *params).fetchval()
    finally:
        conn.close()


# ------------------------------------------------------------------ test data (disposable databases only)
def weekdays(start: dt.date, end: dt.date) -> list[dt.date]:
    days = (start + dt.timedelta(n) for n in range((end - start).days + 1))
    return [d for d in days if d.weekday() < 5]


SESSIONS = weekdays(dt.date(2026, 1, 5), FINAL_DATE)
STOCKS = {"ZZA": ("HOSE", 20.0), "ZZB": ("HOSE", 45.0), "ZZC": ("HOSE", 80.0), "ZZH": ("HNX", 12.0)}
INDEX_LEVEL = {"VNINDEX": 1200.0, "VN30": 1300.0, "HNX": 230.0, "HNX30": 450.0}


def bar(base: float, i: int) -> tuple:
    close = round(base + (i % 9) * 0.2 + i * 0.01, 2)
    return (close - 0.1, close + 0.3, close - 0.4, close, 100_000 + 1_000 * (i % 13))


class FakeMarket:
    """Stands in for the DNSE chart API. Tests can make symbols fail or restate a stored bar."""

    def __init__(self):
        self.bars = {s: {d: bar(base, i) for i, d in enumerate(SESSIONS)} for s, (_, base) in STOCKS.items()}
        self.index = {s: {d: bar(base, i) for i, d in enumerate(SESSIONS)} for s, base in INDEX_LEVEL.items()}
        self.failing: set[str] = set()
        self.calls: list[tuple] = []

    def daily_bars(self, http, kind, symbol, start, end):
        self.calls.append((kind, symbol, start, end))
        if symbol in self.failing:
            raise ProviderError(f"{symbol} unavailable (test)")
        source = self.index if kind == "index" else self.bars
        return [(d, *v) for d, v in sorted(source.get(symbol, {}).items()) if start <= d <= end]


@pytest.fixture
def fake_market(monkeypatch):
    market = FakeMarket()
    monkeypatch.setattr(providers, "daily_bars", market.daily_bars)
    monkeypatch.setattr(providers, "last_final_date", lambda now=None: FINAL_DATE)
    monkeypatch.setattr(sync, "PAUSE_S", 0)
    return market


def reference_payload() -> dict:
    def profile(code, floor):
        return {"code": code, "floor": floor, "companyName": f"Công ty thử nghiệm {code}",
                "companyNameEng": f"Test company {code}", "isin": f"VNTEST000{code}"[:12], "listedDate": "2020-01-02"}

    profiles = [profile(c, floor) for c, (floor, _) in STOCKS.items()]
    classification = [
        {"industryLevel": "1", "industryCode": "1000", "englishName": "SECTOR ONE", "vietnameseName": "Ngành một", "codeList": ""},
        {"industryLevel": "2", "industryCode": "1100", "englishName": "Group one", "vietnameseName": "Nhóm một",
         "higherLevelCode": "1000", "codeList": "ZZA,ZZB"},
        {"industryLevel": "2", "industryCode": "1200", "englishName": "Group two", "vietnameseName": "Nhóm hai",
         "higherLevelCode": "1000", "codeList": "ZZC"},
    ]
    earlier = {"indexCode": "VN30", "asOf": "2026-01-10", "source": "HOSE_DISCLOSURE", "note": "test list",
               "tickers": ["ZZA", "ZZB"]}
    return build_payload({"VN30": [{"code": "ZZA"}, {"code": "ZZC"}], "HNX30": [{"code": "ZZH"}]},
                         profiles, classification, [earlier], dt.date(2026, 3, 1))


def seed_reference(cfg: Settings) -> None:
    import json
    Db(cfg).query("operator", "EXEC ops.usp_LoadReferenceData @Json = ?", (json.dumps(reference_payload(), ensure_ascii=False),))


@pytest.fixture(scope="module")
def deployed(make_settings) -> Settings:
    cfg = make_settings()
    deploy(cfg)
    return cfg


@pytest.fixture(scope="module")
def seeded(make_settings) -> Settings:
    """A deployed database with reference data and one completed synchronization from the fake provider."""
    cfg = make_settings()
    deploy(cfg)
    seed_reference(cfg)
    with pytest.MonkeyPatch.context() as patch:
        market = FakeMarket()
        patch.setattr(providers, "daily_bars", market.daily_bars)
        patch.setattr(providers, "last_final_date", lambda now=None: FINAL_DATE)
        patch.setattr(sync, "PAUSE_S", 0)
        summary = sync.run_sync(Db(cfg), "BACKFILL")
        assert summary["Status"] == "SUCCEEDED", summary
    return cfg
