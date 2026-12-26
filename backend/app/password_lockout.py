"""One shared counter for wrong site passwords, stored in the database."""

import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import PasswordFailure

MAX_FAILURES = 10
WINDOW = timedelta(minutes=5)
LOCKOUT = timedelta(minutes=5)


def retry_after(session: Session, now: datetime | None = None) -> int:
    """Seconds left on the lockout, or 0 if not locked."""
    now = now or datetime.now(UTC)
    recent = session.scalars(
        select(PasswordFailure.created_at)
        .order_by(PasswordFailure.created_at.desc())
        .limit(MAX_FAILURES)
    ).all()
    if len(recent) < MAX_FAILURES or recent[0] - recent[-1] >= WINDOW:
        return 0
    return max(0, math.ceil((recent[0] + LOCKOUT - now).total_seconds()))


def record_failure(session: Session, now: datetime | None = None) -> int:
    """Count one wrong password, then report the lockout. Ignored while locked."""
    now = now or datetime.now(UTC)
    wait = retry_after(session, now)
    if wait:
        return wait
    session.execute(delete(PasswordFailure).where(PasswordFailure.created_at < now - 2 * WINDOW))
    session.add(PasswordFailure(created_at=now))
    session.commit()
    return retry_after(session, now)
