"""Pure functions: no database, no network."""
from __future__ import annotations

import datetime as dt
import io

import pytest
from openpyxl import Workbook, load_workbook

from marketlab import exporting, importing, providers
from marketlab.config import Settings
from marketlab.errors import ApiError, translate
from marketlab.lab import bind, convert
from marketlab.reference import build_payload
from marketlab.sync import sync_window

HEADER = "Ticker,TradeDate,Open,High,Low,Close,Volume\n"


def epoch(day: str, hour: int = 9) -> int:
    return int(dt.datetime.fromisoformat(f"{day}T{hour:02d}:00:00+07:00").timestamp())


def test_parse_bars_uses_vietnam_calendar_date_and_window():
    body = {"t": [epoch("2026-01-05", 0), epoch("2026-01-06"), epoch("2026-02-01")],
            "o": [1, 2, 3], "h": [1.5, 2.5, 3.5], "l": [0.5, 1.5, 2.5], "c": [1.2, 2.2, 3.2], "v": [10, 20, 30]}
    bars = providers.parse_bars(body, dt.date(2026, 1, 1), dt.date(2026, 1, 31))
    assert list(bars) == [dt.date(2026, 1, 5), dt.date(2026, 1, 6)]
    assert bars[dt.date(2026, 1, 5)] == (1.0, 1.5, 0.5, 1.2, 10)


@pytest.mark.parametrize("body", [{}, {"t": [1], "o": [], "h": [1], "l": [1], "c": [1], "v": [1]}])
def test_parse_bars_rejects_broken_payloads(body):
    with pytest.raises(providers.ProviderError):
        providers.parse_bars(body, dt.date(2026, 1, 1), dt.date(2026, 1, 31))


def test_todays_bar_is_not_final_before_the_close():
    at = lambda h, m: dt.datetime(2026, 3, 10, h, m, tzinfo=providers.ICT)
    assert providers.last_final_date(at(14, 59)) == dt.date(2026, 3, 9)
    assert providers.last_final_date(at(15, 15)) == dt.date(2026, 3, 10)


def test_sync_window():
    start, final = dt.date(2023, 1, 1), dt.date(2026, 3, 31)
    assert sync_window(None, start, final, False) == (start, final)
    assert sync_window(dt.date(2026, 3, 31), start, final, False) == (dt.date(2026, 3, 24), final)
    assert sync_window(dt.date(2026, 3, 31), start, final, True) == (start, final)
    assert sync_window(None, dt.date(2026, 4, 1), final, False) is None


def test_build_payload_skips_unusable_instruments_and_links_industries():
    payload = build_payload(
        {"VN30": [{"code": "AAA"}, {"code": "BBB"}]},
        [{"code": "AAA", "floor": "HOSE", "companyName": "A", "isin": "too-short"}, {"code": "BBB", "floor": "UPCOM", "companyName": "B"}],
        [{"industryLevel": "2", "industryCode": "537", "higherLevelCode": "500", "codeList": "AAA", "englishName": "x", "vietnameseName": "y"}],
        [], dt.date(2026, 1, 2))
    assert [i["ticker"] for i in payload["instruments"]] == ["AAA"]
    assert payload["instruments"][0]["industry"] == "0537" and payload["instruments"][0]["isin"] is None
    assert payload["industries"][0]["parent"] == "0500"
    assert payload["snapshots"][0]["source"] == "VNDIRECT" and payload["snapshots"][0]["tickers"] == ["AAA", "BBB"]


def test_csv_accepts_reordered_and_aliased_columns():
    rows = importing.parse_csv(b"\xef\xbb\xbfsymbol,date,Volume,Close,Low,High,Open\nFPT,2026-01-05,9,4,3,5,2\n\n", 10)
    assert rows == [(2, ["FPT", "2026-01-05", "2", "5", "3", "4", "9"])]


def test_xlsx_reads_dates_and_whole_numbers():
    book = Workbook()
    book.active.append(importing.COLUMNS)
    book.active.append(["FPT", dt.datetime(2026, 1, 5), 2.5, 5, 2, 4, 900.0])
    data = io.BytesIO()
    book.save(data)
    assert importing.parse_xlsx(data.getvalue(), 10) == [(2, ["FPT", "2026-01-05", "2.5", "5", "2", "4", "900"])]


@pytest.mark.parametrize("name,data,code", [
    ("a.csv", b"", "FILE_EMPTY"),
    ("a.csv", HEADER.encode(), "FILE_EMPTY"),
    ("a.csv", b"Ticker,TradeDate\nFPT,2026-01-05\n", "FILE_HEADER"),
    ("a.csv", (HEADER + "FPT,2026-01-05,1,1,1,1\n").encode(), "FILE_COLUMNS"),
    ("a.csv", (HEADER + "FPT,2026-01-05,1,1,1,1," + "9" * 41 + "\n").encode(), "FILE_FIELD_TOO_LONG"),
    ("a.csv", b"\xff\xfe\x00T", "FILE_ENCODING"),
    ("a.csv", HEADER.encode() + b"\x00\n", "FILE_BINARY"),
    ("a.csv", (HEADER + 'FPT,"2026-01-05,1,1,1,1,1\n').encode(), "FILE_SYNTAX"),
    ("a.xlsx", b"not a zip file", "FILE_XLSX"),
    ("a.xls", b"x", "FILE_TYPE"),
])
def test_malformed_files_are_refused(name, data, code):
    with pytest.raises(ApiError) as caught:
        importing.parse_file(name, data, 1_000_000, 100)
    assert caught.value.code == code


def test_file_limits():
    with pytest.raises(ApiError) as big:
        importing.parse_file("a.csv", b"x" * 11, 10, 100)
    assert big.value.status == 413
    with pytest.raises(ApiError) as long:
        importing.parse_csv((HEADER + "FPT,2026-01-05,1,1,1,1,1\n" * 3).encode(), 2)
    assert long.value.code == "FILE_TOO_MANY_ROWS"


def test_exports_neutralise_formulas_but_keep_numbers():
    rows = [{"Name": "=HYPERLINK(\"x\")", "Value": -1.5}, {"Name": "@cmd", "Value": None}]
    text = exporting.to_csv(rows, ["Name", "Value"]).decode("utf-8-sig").splitlines()
    assert text[1].startswith("\"'=HYPERLINK") and text[1].endswith(",-1.5") and text[2] == "'@cmd,"
    sheet = load_workbook(io.BytesIO(exporting.to_xlsx(rows, ["Name", "Value"]))).active
    assert sheet["A2"].value == "'=HYPERLINK(\"x\")" and sheet["A2"].data_type == "s" and sheet["B2"].value == -1.5


def test_parameter_conversion_and_binding():
    spec = [{"name": "From", "type": "date", "default": "2026-01-01"}, {"name": "N", "type": "int", "default": "5"}]
    assert bind(spec, {}) == [dt.date(2026, 1, 1), 5]
    for bad in ({"N": "abc"}, {"N": "-1"}, {"From": "2026-13-01"}, {"Other": "1"}, {"N": ""}):
        with pytest.raises(ApiError):
            bind(spec, bad)
    with pytest.raises(ApiError):
        convert({"name": "p", "type": "decimal"}, "NaN")
    with pytest.raises(ApiError):
        convert({"name": "p", "type": "choice", "choices": ["A"]}, "B")


def test_database_name_is_validated():
    with pytest.raises(ValueError):
        Settings(database="x]; DROP DATABASE y;--")


def test_error_translation_never_leaks_engine_text():
    business = Exception("[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Unknown ticker. (51010) (SQLExecDirectW)")
    other = Exception("[42S02] [SQL Server]Invalid object name 'secret.table'. (208) (SQLExecDirectW)")
    assert (translate(business).status, translate(business).detail) == (404, "Unknown ticker.")
    assert "secret" not in translate(other).detail and translate(other).status == 500
