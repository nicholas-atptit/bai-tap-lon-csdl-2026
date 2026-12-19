"""Build a complete MarketLab database from the public providers, then export the SSMS scripts.

Why this exists
---------------
``deliverables/sql/02_populate_genuine_data.sql`` contains provider rows whose redistribution rights are
not established, so Git does not track it.  A fresh clone therefore has the schema but no observations.
This script performs the same retrieval the application performs - VNDIRECT reference data, DNSE daily
bars from the dataset history start - and then writes the five SSMS scripts plus the import demo file.
Nothing is synthesised: if a provider is unavailable the command fails and the database keeps whatever
it already held.

Usage (from ``marketlab/backend``)::

    uv run python ..\\scripts\\bootstrap_real_data.py --database MarketLab
    uv run python ..\\scripts\\bootstrap_real_data.py --database MarketLab --verify

``--verify`` additionally rebuilds a disposable ``MarketLab_t_*_sql`` database with ``sqlcmd`` from the
exported scripts and compares every exported table with the operational database.

Requirements: Windows, SQL Server with Windows authentication, ODBC Driver 18, network access to
services.entrade.com.vn and api-finfo.vndirect.com.vn.  The script never drops or truncates anything.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from marketlab.config import Settings  # noqa: E402
from marketlab.db import Db  # noqa: E402
from marketlab.deploy import deploy, status  # noqa: E402
from marketlab.reference import load_reference  # noqa: E402
from marketlab.sync import run_sync  # noqa: E402

OUT = ROOT / "deliverables" / "sql"
DEMO = ROOT / "deliverables" / "demo" / "import_demo.csv"
DEMO_TICKERS = ("FPT", "HPG", "VNM")
DEMO_SESSIONS = 3


def _number(value) -> str:
    """A decimal as SQL Server stores it, without trailing zeros (48.7000 -> 48.7)."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def _next_saturday(day: dt.date) -> dt.date:
    """The first Saturday strictly after ``day``; a weekend date the calendar must reject."""
    return day + dt.timedelta(days=(5 - day.weekday()) % 7 or 7)


def write_demo_csv(cfg: Settings) -> Path:
    """Recreate ``deliverables/demo/import_demo.csv`` from the stored data.

    Nine genuine rows (the last three sessions of FPT, HPG and VNM) followed by four deliberate
    corruptions used by the import demonstration: an unknown ticker, a malformed date, a weekend
    session and a bar whose high is below its low.
    """
    db = Db(cfg)
    dataset = db.one("SELECT DatasetId FROM dbo.Dataset WHERE DatasetCode = 'DNSE_EOD'")
    if dataset is None:
        raise SystemExit("DNSE_EOD dataset is missing; deploy the database first.")
    rows = db.query(
        "reader",
        """
        WITH ranked AS (
            SELECT i.Ticker, p.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume,
                   ROW_NUMBER() OVER (PARTITION BY i.Ticker ORDER BY p.TradeDate DESC) AS rn
            FROM dbo.DailyPrice p
            JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId
            WHERE p.DatasetId = ? AND i.Ticker IN ('FPT', 'HPG', 'VNM')
        )
        SELECT Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume
        FROM ranked WHERE rn <= ? ORDER BY Ticker, TradeDate
        """,
        (dataset["DatasetId"], DEMO_SESSIONS),
    )
    if len(rows) < 2 * DEMO_SESSIONS:
        raise SystemExit("Not enough stored sessions for FPT, HPG and VNM to build the demo file.")

    def line(row) -> list[str]:
        return [row["Ticker"], str(row["TradeDate"]), _number(row["OpenPrice"]), _number(row["HighPrice"]),
                _number(row["LowPrice"]), _number(row["ClosePrice"]), str(int(row["Volume"]))]

    genuine = [line(r) for r in rows]
    first, second = genuine[0][:], genuine[1][:]
    unknown_ticker = first[:]
    unknown_ticker[0] = "FPTX"
    bad_date = first[:]
    bad_date[1] = dt.date.fromisoformat(bad_date[1]).strftime("%d/%m/%Y")
    weekend = first[:]
    weekend[1] = _next_saturday(dt.date.fromisoformat(genuine[-1][1])).isoformat()
    bad_ohlc = second[:]
    bad_ohlc[3], bad_ohlc[4] = bad_ohlc[4], bad_ohlc[3]

    DEMO.parent.mkdir(parents=True, exist_ok=True)
    with DEMO.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Ticker", "TradeDate", "Open", "High", "Low", "Close", "Volume"])
        writer.writerows(genuine + [unknown_ticker, bad_date, weekend, bad_ohlc])
    return DEMO


def counts(cfg: Settings) -> dict:
    db = Db(cfg)
    row = db.one(
        "SELECT (SELECT COUNT(*) FROM dbo.Instrument) AS instruments,"
        " (SELECT COUNT_BIG(*) FROM dbo.DailyPrice) AS observations,"
        " (SELECT COUNT_BIG(*) FROM dbo.IndexPrice) AS index_values,"
        " (SELECT COUNT(*) FROM dbo.TradingSession) AS sessions,"
        " (SELECT CONVERT(varchar(10), MIN(TradeDate), 23) FROM dbo.DailyPrice) AS first_date,"
        " (SELECT CONVERT(varchar(10), MAX(TradeDate), 23) FROM dbo.DailyPrice) AS last_date"
    )
    return row or {}


def write_scripts(cfg: Settings) -> list[Path]:
    from export_sql import build  # noqa: PLC0415 - sibling script, keeps the CLI import cheap

    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in build(cfg, cfg.database).items():
        path = OUT / name
        path.write_text(text, encoding="utf-8-sig")
        written.append(path)
        print(f"  wrote {path.relative_to(ROOT)} ({len(text) // 1024} kB)")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retrieve genuine market data and export the SSMS scripts.")
    parser.add_argument("--server", default=os.environ.get("MARKETLAB_SQL_SERVER", "localhost"))
    parser.add_argument("--database", default=os.environ.get("MARKETLAB_DB", "MarketLab"))
    parser.add_argument("--verify", action="store_true", help="rebuild a disposable database with sqlcmd and compare")
    args = parser.parse_args(argv)
    cfg = Settings(server=args.server, database=args.database)

    print(f"MarketLab data bootstrap: server={cfg.server!r} database={cfg.database!r}")
    before = status(cfg)
    print(f"  SQL Server {before['version']}; database {'exists' if before['exists'] else 'will be created'}; "
          f"{before['instruments']} instruments, {before['observations']} observations")

    applied = deploy(cfg)
    print(f"  schema: {', '.join(applied) if applied else 'already up to date'}")

    if before["instruments"] == 0:
        print("  loading industries, instruments and index snapshots from VNDIRECT ...")
        print("  " + json.dumps(load_reference(Db(cfg)), ensure_ascii=False))
    else:
        print("  reference data already present; nothing was replaced")

    if before["observations"] == 0:
        print("  downloading the full DNSE history (this can take several minutes) ...")

        def progress(n: int, total: int, ticker: str) -> None:
            if n == total or n % 10 == 0:
                print(f"    {n}/{total} {ticker}", flush=True)

        summary = run_sync(Db(cfg), "BACKFILL", progress=progress)
        print("  " + json.dumps(summary, ensure_ascii=False, default=str))
        if summary.get("Status") == "FAILED":
            print("The provider run failed; the database was left as it was. Nothing was exported.", file=sys.stderr)
            return 1
    else:
        print("  stored observations already present; nothing was downloaded again")

    facts = counts(cfg)
    if not facts.get("observations"):
        print("No observations are stored; refusing to export an empty data script.", file=sys.stderr)
        return 1
    print("  stored data: " + json.dumps(facts, ensure_ascii=False, default=str))

    print("Exporting the SSMS deliverables ...")
    write_scripts(cfg)
    demo = write_demo_csv(cfg)
    print(f"  wrote {demo.relative_to(ROOT)} ({sum(1 for _ in demo.open(encoding='utf-8')) - 1} rows)")

    if args.verify:
        from export_sql import verify  # noqa: PLC0415

        print("Verifying the exported scripts against a disposable database ...")
        result = verify(cfg)
        if result != 0:
            print("The exported scripts did not reproduce the data (see evidence/sql_scripts_verification.json).",
                  file=sys.stderr)
            return result

    print("Done. Deploy with SSMS/sqlcmd:")
    print(f"  sqlcmd -S {cfg.server} -E -C -b -I -f 65001 -i deliverables\\sql\\01_deploy_all.sql")
    print(f"  sqlcmd -S {cfg.server} -E -C -b -I -f 65001 -i deliverables\\sql\\02_populate_genuine_data.sql")
    return 0


if __name__ == "__main__":
    sys.exit(main())
