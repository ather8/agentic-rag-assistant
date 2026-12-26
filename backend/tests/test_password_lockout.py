from datetime import UTC, datetime, timedelta

from app.password_lockout import LOCKOUT, MAX_FAILURES, WINDOW, record_failure, retry_after

START = datetime(2026, 1, 1, tzinfo=UTC)


def test_locks_after_ten_failures_then_recovers(session):
    for _ in range(MAX_FAILURES - 1):
        assert record_failure(session, START) == 0
    assert record_failure(session, START) == LOCKOUT.total_seconds()
    assert retry_after(session, START + timedelta(minutes=1)) == 240
    assert retry_after(session, START + LOCKOUT) == 0
    assert record_failure(session, START + LOCKOUT) == 0


def test_old_failures_are_forgotten(session):
    for _ in range(MAX_FAILURES - 1):
        record_failure(session, START)
    assert record_failure(session, START + WINDOW) == 0
