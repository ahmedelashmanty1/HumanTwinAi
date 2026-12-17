"""RQ queue access. Long work (photo analysis, recommendation, simulation) runs here with timeouts (NFR02)."""

from typing import Any

from redis import Redis
from rq import Queue
from rq.job import Job as RQJob

from app.core.config import get_settings

QUEUE_NAME = "humantwin"
RQ_TO_JOB_STATUS = {
    "queued": "queued",
    "deferred": "queued",
    "scheduled": "queued",
    "started": "started",
    "finished": "finished",
    "failed": "failed",
    "stopped": "failed",
    "canceled": "failed",
}


def redis_conn() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=3, socket_timeout=5)


def get_queue() -> Queue:
    return Queue(QUEUE_NAME, connection=redis_conn())


def enqueue(func_path: str, job_id: str, timeout_s: int, **kwargs: Any) -> None:
    get_queue().enqueue(
        func_path, job_id=job_id, job_timeout=timeout_s, result_ttl=86400, failure_ttl=86400, kwargs=kwargs
    )


def fetch(job_id: str) -> tuple[str, Any, str | None] | None:
    """(status, result, error) from Redis, or None if RQ no longer knows the job."""
    try:
        job = RQJob.fetch(job_id, connection=redis_conn())
    except Exception:
        return None
    raw = job.get_status(refresh=True)
    status = RQ_TO_JOB_STATUS.get(str(getattr(raw, "value", raw)), "queued")
    error = None
    if status == "failed":
        latest = job.latest_result()
        exc = latest.exc_string if latest is not None else ""
        error = "timeout" if exc and "JobTimeoutException" in exc else "job failed"
        if error == "timeout":
            status = "timeout"
    return status, job.return_value() if status == "finished" else None, error
