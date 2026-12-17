"""Twin endpoints (UC12, FR16, FR35): current twin, version history with what changed and the source records."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import DB, Me
from app.common.errors import ApiError, ErrorBody
from app.db.models import TwinState, TwinStateSource
from app.twin.service import diff, get_twin, latest_state

router = APIRouter(prefix="/api/v1/twin", tags=["twin"])
ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorBody}, 404: {"model": ErrorBody}}


class SourceOut(BaseModel):
    record_type: str = Field(examples=["allergy", "medication", "goal", "lab_result", "daily_record", "user"])
    record_id: uuid.UUID


class ChangeOut(BaseModel):
    section: str
    change: str = Field(description="added, removed or changed")
    label: str
    before: Any = None
    after: Any = None


class VersionOut(BaseModel):
    version: int
    created_at: datetime
    reason: str | None
    changes: list[ChangeOut]
    sources: list[SourceOut]


class VersionDetailOut(VersionOut):
    snapshot: dict[str, Any]


class TwinOut(BaseModel):
    twin_id: uuid.UUID
    current_version: int = Field(description="0 until the first profile save")
    updated_at: datetime | None
    snapshot: dict[str, Any] | None


async def _sources(db: DB, state_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[SourceOut]]:
    out: dict[uuid.UUID, list[SourceOut]] = {i: [] for i in state_ids}
    rows = (await db.scalars(select(TwinStateSource).where(TwinStateSource.state_id.in_(state_ids)))).all()
    for r in rows:
        out[r.state_id].append(SourceOut(record_type=r.record_type, record_id=r.record_id))
    return out


@router.get("", response_model=TwinOut, responses=ERRORS)
async def current_twin(me: Me, db: DB) -> TwinOut:
    twin = await get_twin(db, me.user_id)
    state = await latest_state(db, twin.twin_id)
    await db.commit()
    return TwinOut(
        twin_id=twin.twin_id,
        current_version=twin.current_version,
        updated_at=state.timestamp if state else None,
        snapshot=state.snapshot if state else None,
    )


@router.get("/versions", response_model=list[VersionOut], responses=ERRORS)
async def versions(me: Me, db: DB) -> list[VersionOut]:
    """All versions, newest first, each with what changed since the one before and the records behind it."""
    twin = await get_twin(db, me.user_id)
    states = (
        await db.scalars(select(TwinState).where(TwinState.twin_id == twin.twin_id).order_by(TwinState.version))
    ).all()
    sources = await _sources(db, [s.state_id for s in states])
    out = []
    previous: dict[str, Any] | None = None
    for s in states:
        out.append(
            VersionOut(
                version=s.version,
                created_at=s.timestamp,
                reason=s.reason,
                changes=[ChangeOut(**c) for c in diff(previous, s.snapshot)],
                sources=sources[s.state_id],
            )
        )
        previous = s.snapshot
    await db.commit()
    return list(reversed(out))


@router.get("/versions/{version}", response_model=VersionDetailOut, responses=ERRORS)
async def version_detail(version: int, me: Me, db: DB) -> VersionDetailOut:
    """One version with its full snapshot: exactly what a recommendation or simulation on it used (NFR11)."""
    twin = await get_twin(db, me.user_id)
    state = await db.scalar(select(TwinState).where(TwinState.twin_id == twin.twin_id, TwinState.version == version))
    if state is None:
        raise ApiError(404, "not_found", "No twin version with this number.")
    prev = await db.scalar(select(TwinState).where(TwinState.twin_id == twin.twin_id, TwinState.version == version - 1))
    sources = await _sources(db, [state.state_id])
    return VersionDetailOut(
        version=state.version,
        created_at=state.timestamp,
        reason=state.reason,
        changes=[ChangeOut(**c) for c in diff(prev.snapshot if prev else None, state.snapshot)],
        sources=sources[state.state_id],
        snapshot=state.snapshot,
    )
