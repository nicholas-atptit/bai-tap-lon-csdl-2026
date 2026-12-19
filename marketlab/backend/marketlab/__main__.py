"""Command line:  python -m marketlab <command>

  check           verify the SQL Server connection and report what the database already holds
  deploy          create or update the database (never drops anything)
  load-reference  industries, instruments and index snapshots from the providers
  sync            one synchronization run (--backfill to request the whole history)
  serve           the web application
  worker          the automatic synchronization worker
  script          write the combined SSMS deployment script
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .config import Settings
from .db import Db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marketlab")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    sub.add_parser("deploy")
    sub.add_parser("load-reference")
    p = sub.add_parser("sync")
    p.add_argument("--backfill", action="store_true")
    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=8010)
    p = sub.add_parser("worker")
    p.add_argument("--once", action="store_true")
    p = sub.add_parser("script")
    p.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = Settings.from_env()

    if args.command == "check":
        from .deploy import status
        print(json.dumps(status(cfg)))
    elif args.command == "deploy":
        from .deploy import deploy
        applied = deploy(cfg)
        print(f"{cfg.database}: " + (", ".join(applied) if applied else "already up to date"))
    elif args.command == "load-reference":
        from .reference import load_reference
        print(json.dumps(load_reference(Db(cfg))))
    elif args.command == "sync":
        from .sync import run_sync
        show = lambda n, total, ticker: print(f"\r  {n}/{total} {ticker:<6}", end="", flush=True)
        summary = run_sync(Db(cfg), "BACKFILL" if args.backfill else "MANUAL", progress=show)
        print("\n" + json.dumps(summary))
        return 0 if summary["Status"] != "FAILED" else 1
    elif args.command == "serve":
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(cfg), host="127.0.0.1", port=args.port, log_level="info")
    elif args.command == "worker":
        from .worker import run
        return run(cfg, once=args.once)
    elif args.command == "script":
        from .deploy import combined_script
        args.output.write_text(combined_script(cfg.database), encoding="utf-8-sig")
        print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
