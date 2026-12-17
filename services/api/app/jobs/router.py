import asyncio
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import Me
from app.common.errors import ApiError, ErrorBody
from app.common.idempotency import require_idempotency_key
from app.db.models import Job
from app.db.session import get_session
from app.jobs import queue

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

JobStatus = Literal["queued", "started", "finished", "failed", "timeout"]


class JobOut(BaseModel):
    job_id: uuid.UUID
    kind: str
    status: JobStatus
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


def _out(job: Job) -> JobOut:
    return JobOut(
        job_id=job.job_id,
        kind=job.kind,
        status=job.status,
        result=job.result,
        error=job.error,
        created_at=job.created_at,
        finished_at=job.finished_at,
    )


@router.post(
    "/ping",
    status_code=202,
    response_model=JobOut,
    responses={400: {"model": ErrorBody}, 401: {"model": ErrorBody}, 503: {"model": ErrorBody}},
)
async def enqueue_ping(
    me: Me,
    session: Annotated[AsyncSession, Depends(get_session)],
    _key: Annotated[str, Depends(require_idempotency_key)],
) -> JobOut:
    """Enqueue the sample `ping` job. Poll GET /api/v1/jobs/{job_id} for the result."""
    job = Job(job_id=uuid.uuid4(), kind="ping", status="queued", user_id=me.user_id)
    session.add(job)
    await session.commit()
    await session.refresh(job)
    try:
        await asyncio.to_thread(queue.enqueue, "app.jobs.tasks.ping", str(job.job_id), 30)
    except Exception as exc:
        job.status, job.error = "failed", "queue unavailable"
        await session.commit()
        raise ApiError(503, "queue_unavailable", "The job queue is not reachable. Try again.") from exc
    return _out(job)


@router.get("/{job_id}", response_model=JobOut, responses={401: {"model": ErrorBody}, 404: {"model": ErrorBody}})
async def get_job(job_id: uuid.UUID, me: Me, session: Annotated[AsyncSession, Depends(get_session)]) -> JobOut:
    """A job of the signed-in user. Another user's job answers 404, the same as a missing one (NFR07)."""
    job = await session.get(Job, job_id)
    if job is None or job.user_id != me.user_id:
        raise ApiError(404, "not_found", "No job with this ID.")
    if job.status in ("queued", "started"):
        live = await asyncio.to_thread(queue.fetch, str(job_id))
        if live is not None and live[0] != job.status:
            job.status, result, job.error = live
            job.result = result if isinstance(result, dict) else None
            if job.status in ("finished", "failed", "timeout"):
                job.finished_at = datetime.now(UTC)
            await session.commit()
    return _out(job)
