"""Idempotency (CI02, NFR05): every create request carries an Idempotency-Key header.

The first successful response is stored in `idempotency_key` (per user, endpoint and key) in the same transaction
as the records it created. A retry with the same key and the same body gets that stored response back and creates
nothing. The same key with a different body is refused (409), so a key cannot be reused by mistake.
The column `response_hash` holds a hash of the request body (the fingerprint the retry must match).
"""

import hashlib
import json
import re
import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.errors import ApiError
from app.db.models import IdempotencyKey

_KEY = re.compile(r"^[A-Za-z0-9_\-]{8,128}$")


def require_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    if idempotency_key is None:
        raise ApiError(400, "idempotency_key_required", "Send an Idempotency-Key header with every create request.")
    if not _KEY.match(idempotency_key):
        raise ApiError(400, "idempotency_key_invalid", "Idempotency-Key must be 8-128 letters, digits, - or _.")
    return idempotency_key


def fingerprint(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


async def _stored(db: AsyncSession, user_id: uuid.UUID, endpoint: str, key: str) -> IdempotencyKey | None:
    row: IdempotencyKey | None = await db.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id, IdempotencyKey.endpoint == endpoint, IdempotencyKey.key == key
        )
    )
    return row


def _replay[M: BaseModel](row: IdempotencyKey, request_hash: str, model: type[M]) -> M:
    if row.response_hash != request_hash:
        raise ApiError(409, "idempotency_key_reused", "This Idempotency-Key was already used for a different request.")
    return model.model_validate(row.response_body)


async def run_once[M: BaseModel](
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    endpoint: str,
    key: str,
    payload: Any,
    model: type[M],
    work: Callable[[], Awaitable[M]],
) -> M:
    """Run `work` (which adds records but does not commit) once per key, then commit it with the stored response."""
    request_hash = fingerprint(payload)
    prior = await _stored(db, user_id, endpoint, key)
    if prior is not None:
        return _replay(prior, request_hash, model)
    result = await work()
    db.add(
        IdempotencyKey(
            key=key,
            user_id=user_id,
            endpoint=endpoint,
            response_hash=request_hash,
            response_body=result.model_dump(mode="json"),
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        # A concurrent retry with the same key committed first: return its response, keep nothing of ours.
        await db.rollback()
        prior = await _stored(db, user_id, endpoint, key)
        if prior is None:
            raise
        return _replay(prior, request_hash, model)
    return result
