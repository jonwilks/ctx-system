"""The one clock every date `ctx` writes comes from."""

import os
from datetime import date, datetime

from ctxlib.errors import CtxError


def now() -> datetime:
    """Local, naive time. The test seam CTX_TEST_NOW (an ISO timestamp) replaces it."""
    fake = os.environ.get("CTX_TEST_NOW")
    if not fake:
        return datetime.now()
    try:
        return datetime.fromisoformat(fake)
    except ValueError:
        raise CtxError(f"CTX_TEST_NOW is not an ISO timestamp: {fake}") from None


def today() -> date:
    return now().date()
