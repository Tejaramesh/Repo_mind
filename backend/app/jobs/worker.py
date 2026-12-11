"""Worker entry point (T077): python -m app.jobs.worker.

Loop: claim (which also reaps expired leases), run the job, sleep when idle. SIGTERM finishes the
current job and exits cleanly.
"""

from __future__ import annotations

import logging
import signal
import time

from app.config import LEASE_RENEW_SECONDS
from app.ingestion.pipeline import run_job
from app.jobs import queue

log = logging.getLogger("repomind.worker")
IDLE_SLEEP_SECONDS = 2.0
_stop = False


def _request_stop(*_args) -> None:
    global _stop
    _stop = True


def run_once(providers) -> bool:
    """Claim and run one job. Returns False when no job was queued."""
    job = queue.claim()
    if job is None:
        return False
    last_renewal = [time.monotonic()]

    def heartbeat() -> None:
        if time.monotonic() - last_renewal[0] >= LEASE_RENEW_SECONDS:
            queue.renew_lease(job["owner_id"], job["job_id"])
            last_renewal[0] = time.monotonic()

    run_job(job, providers, heartbeat=heartbeat)
    return True


def main(providers_factory) -> int:
    # Without a handler the JSON event lines (including the failure reason code) are dropped.
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    providers = providers_factory()
    while not _stop:
        if not run_once(providers):
            time.sleep(IDLE_SLEEP_SECONDS)
    return 0


if __name__ == "__main__":
    from app.providers import build_production_providers

    raise SystemExit(main(build_production_providers))
