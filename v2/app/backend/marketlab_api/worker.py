"""MarketLab synchronization worker.

Runs as its own process and is started by app/Start-MarketLab.ps1 together with the API. Every
``interval_minutes`` it asks SQL Server (app.vw_SyncStatus) whether automatic synchronisation is enabled,
and if so calls the same sync_market() routine the API uses for a manual run. Nothing is scheduled in
Python memory that SQL Server cannot see: the SQL status row is the single source of truth.

Signals: SIGINT/SIGTERM set a stop flag, the worker closes its heartbeat row and exits. Use
``--once`` to run one pass and exit (used by the acceptance test and by cron if you ever prefer it).
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from datetime import datetime, timezone

from marketlab_api.config import Settings
from marketlab_api.db import Db
from marketlab_api.marketdata import sync_market

WORKER_NAME = "marketlab-sync-worker"
log = logging.getLogger("marketlab.worker")


class Worker:
    def __init__(self, db: Db, cfg: Settings, poll_seconds: int = 30):
        self.db, self.cfg, self.poll_seconds = db, cfg, poll_seconds
        self.stop = threading.Event()
        self.last_auto_run = 0.0

    # -------------------------------------------------------------- heartbeat
    def beat(self, status: str, note: str | None = None) -> None:
        try:
            with self.db.session("operator") as conn:
                cur = conn.cursor()
                cur.execute("EXEC app.usp_Heartbeat @WorkerName=?,@Status=?,@Note=?", (WORKER_NAME, status, note))
                while cur.nextset():
                    pass
        except Exception as exc:  # noqa: BLE001 - a heartbeat must never kill the worker
            log.warning("heartbeat failed: %s", str(exc)[:200])

    # -------------------------------------------------------------- schedule query
    def due(self) -> dict | None:
        """Return the dataset row whose automatic interval has elapsed, or None."""
        rows = self.db.query(
            "operator",
            "SELECT DatasetId,DatasetCode,AutoEnabled,IntervalMinutes,LastSuccessfulSyncAt,RunningSyncs,"
            "LastSyncStatus,LastStoredSession FROM app.vw_SyncStatus ORDER BY DatasetId")
        now = time.time()
        for row in rows:
            if not row["AutoEnabled"] or row["RunningSyncs"]:
                continue
            last = row["LastSuccessfulSyncAt"]
            interval = int(row["IntervalMinutes"] or 60) * 60
            # Never auto-run inside the first poll after start-up unless the dataset is older than the interval,
            # so a restart of the worker does not create a burst of manual-looking syncs.
            if last is None:
                return row
            stamp = last if isinstance(last, datetime) else datetime.fromisoformat(str(last))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            if now - stamp.timestamp() >= interval:
                return row
        return None

    # -------------------------------------------------------------- main loop
    def run_forever(self) -> int:
        signal.signal(signal.SIGINT, lambda *_: self.stop.set())
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        self.beat("STARTING", f"worker started on {self.cfg.database}")
        log.info("worker started on %s/%s", self.cfg.server, self.cfg.database)
        next_poll = 0.0
        while not self.stop.is_set():
            now = time.time()
            if now >= next_poll:
                next_poll = now + self.poll_seconds
                try:
                    row = self.due()
                except Exception as exc:  # noqa: BLE001 - database may be briefly unavailable
                    log.warning("schedule check failed: %s", str(exc)[:200])
                    self.beat("ERROR", f"schedule check failed: {str(exc)[:200]}")
                    row = None
                if row is not None:
                    self.beat("SYNCING", f"dataset {row['DatasetId']} {row['DatasetCode']}")
                    try:
                        result = sync_market(self.db, self.cfg, mode="SCHEDULED")
                        log.info("scheduled sync: %s", result.get("status"))
                        self.beat("IDLE", f"last sync {result.get('status')} "
                                          f"({result.get('rows_new', 0)} new rows)")
                    except Exception as exc:  # noqa: BLE001 - keep the worker alive and visible
                        log.exception("scheduled sync failed")
                        self.beat("ERROR", str(exc)[:300])
                else:
                    # Refresh the heartbeat on every pass so app.vw_WorkerStatus shows a live worker,
                    # not only the moment its status last changed.
                    self.beat("IDLE", "waiting for the next interval")
            self.stop.wait(min(self.poll_seconds, 5))
        self.beat("STOPPED", "worker stopped by request")
        return 0

    def beat_status(self) -> str | None:
        try:
            rows = self.db.query("reader", "SELECT Status FROM app.vw_WorkerStatus WHERE WorkerName=?", (WORKER_NAME,))
            return rows[0]["Status"] if rows else None
        except Exception:  # noqa: BLE001
            return None

    def run_once(self) -> int:
        """One scheduled pass: perform a sync only when the SQL settings say one is due."""
        self.beat("STARTING", "single pass")
        try:
            row = self.due()
            if row is None:
                self.beat("IDLE", "no dataset due")
                print("no dataset due")
                return 0
            self.beat("SYNCING", f"dataset {row['DatasetId']}")
            result = sync_market(self.db, self.cfg, mode="SCHEDULED")
            self.beat("IDLE", f"last sync {result.get('status')}")
            print(result.get("status"), result.get("rows_new"))
            return 0
        except Exception as exc:  # noqa: BLE001
            self.beat("ERROR", str(exc)[:300])
            print("ERROR", str(exc)[:300])
            return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="MarketLab synchronization worker")
    ap.add_argument("--once", action="store_true", help="run one scheduled pass and exit")
    ap.add_argument("--poll", type=int, default=30, help="seconds between schedule checks")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Settings.from_env()
    worker = Worker(Db(cfg), cfg, poll_seconds=max(5, args.poll))
    return worker.run_once() if args.once else worker.run_forever()


if __name__ == "__main__":
    sys.exit(main())
