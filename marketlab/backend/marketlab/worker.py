"""Automatic synchronization. A separate process that asks SQL Server whether a run is due; the schedule and
its state live only in the database, so the web page and the worker can never disagree."""
from __future__ import annotations

import logging
import signal
import threading

from .config import Settings
from .db import Db
from .errors import ApiError
from .sync import run_sync

log = logging.getLogger("marketlab.worker")
WORKER = "sync-worker"
POLL_S = 30

# A run is due when automatic sync is on, nothing is running, and the last attempt is older than the interval.
# A failed attempt also waits a full interval, so an unavailable provider is not hammered.
DUE_SQL = """
SELECT s.DatasetId
FROM ops.SyncSchedule AS s
WHERE s.IsEnabled = 1
  AND NOT EXISTS (SELECT 1 FROM ops.SyncJob j WHERE j.DatasetId = s.DatasetId AND j.Status = 'RUNNING'
                  AND j.StartedAt > DATEADD(minute, -30, SYSUTCDATETIME()))
  AND NOT EXISTS (SELECT 1 FROM ops.SyncJob j WHERE j.DatasetId = s.DatasetId
                  AND j.StartedAt > DATEADD(minute, -s.IntervalMinutes, SYSUTCDATETIME()))
"""


def beat(db: Db, status: str, note: str | None = None) -> None:
    try:
        with db.session("operator") as conn:
            conn.execute("UPDATE ops.WorkerHeartbeat SET Status=?, LastSeenAt=SYSUTCDATETIME(), Note=? WHERE WorkerName=?",
                         status, (note or "")[:300] or None, WORKER)
    except ApiError as exc:          # a heartbeat must never stop the worker
        log.warning("heartbeat failed: %s", exc.detail)


def tick(db: Db) -> str:
    """One scheduling decision. Returns the outcome as text."""
    if not db.query("reader", DUE_SQL):
        return "idle"
    beat(db, "SYNCING", "đang đồng bộ tự động")
    summary = run_sync(db, "SCHEDULED")
    return f"{summary['Status']}: {summary['RowsInserted']} dòng mới"


def run(cfg: Settings, once: bool = False) -> int:
    db, stop = Db(cfg), threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    log.info("worker started for %s", cfg.database)
    note = "đang chờ lượt kế tiếp"
    while not stop.is_set():
        try:
            outcome = tick(db)
            if outcome != "idle":
                note = f"lần chạy cuối {outcome}"
                log.info(note)
            beat(db, "IDLE", note)
        except ApiError as exc:
            log.warning("%s", exc.detail)
            beat(db, "ERROR", exc.detail)
        except Exception as exc:  # noqa: BLE001 - keep the worker alive and visible
            log.exception("scheduled run failed")
            beat(db, "ERROR", type(exc).__name__)
        if once:
            return 0
        stop.wait(POLL_S)
    beat(db, "STOPPED", "đã dừng theo yêu cầu")
    return 0
