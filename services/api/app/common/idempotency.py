"""Idempotency (CI02, NFR05): every create request carries an Idempotency-Key header.

Increment 0 ships the header contract and validation. Storing and replaying the first response
(table `idempotency_key`) is wired into the create endpoints from Increment 1 on.
"""

import re
from typing import Annotated

from fastapi import Header

from app.common.errors import ApiError

_KEY = re.compile(r"^[A-Za-z0-9_\-]{8,128}$")


def require_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    if idempotency_key is None:
        raise ApiError(400, "idempotency_key_required", "Send an Idempotency-Key header with every create request.")
    if not _KEY.match(idempotency_key):
        raise ApiError(400, "idempotency_key_invalid", "Idempotency-Key must be 8-128 letters, digits, - or _.")
    return idempotency_key
