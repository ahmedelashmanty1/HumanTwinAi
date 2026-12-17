"""Functions executed by the RQ worker. Keep them importable without the web app."""

import platform
import time
from datetime import UTC, datetime
from typing import Any


def ping(delay_s: float = 0.0) -> dict[str, Any]:
    """Sample job proving API -> Redis -> worker -> result works end to end."""
    if delay_s:
        time.sleep(min(delay_s, 5.0))
    return {"pong": True, "worker_host": platform.node(), "finished_at": datetime.now(UTC).isoformat()}
