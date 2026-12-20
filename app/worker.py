"""Durable SQLite queue worker. Run as a separate process."""
import logging
import time

from . import store
from .domain import Batch
from .main import run_batch

log = logging.getLogger(__name__)

def process_one():
    job = store.claim_job()
    if job is None:
        return False
    try:
        batch = Batch.model_validate_json(job["payload"])
        result = run_batch(batch)
        store.finish_job(job["id"], job["token"], result["id"])
    except Exception:
        log.exception("Job processing failed id=%s", job["id"])
        store.finish_job(job["id"], job["token"])
    return True

def main():
    logging.basicConfig(level=logging.INFO)
    try:
        while True:
            if not process_one():
                time.sleep(1)
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
