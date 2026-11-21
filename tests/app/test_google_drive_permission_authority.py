from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app.google_drive_permission_authority import (
    GoogleDrivePermissionReassessmentWorkerV1,
)

NOW = datetime(2026, 11, 8, tzinfo=UTC)


class Worker:
    def __init__(self) -> None:
        self.calls = 0

    def process_one(self, *, now: datetime) -> object | None:
        self.calls += 1
        return "processed"


def test_reassessment_runs_immediately_then_at_the_bounded_interval() -> None:
    worker = Worker()
    verifications = 0

    def verify() -> None:
        nonlocal verifications
        verifications += 1

    value = GoogleDrivePermissionReassessmentWorkerV1(
        worker=worker,
        verify_current=verify,
        interval=timedelta(minutes=5),
    )

    assert value.process_one(now=NOW) == "processed"
    assert value.process_one(now=NOW + timedelta(seconds=299)) == "processed"
    assert value.process_one(now=NOW + timedelta(seconds=300)) == "processed"
    assert verifications == 2
    assert worker.calls == 3

    restarted = GoogleDrivePermissionReassessmentWorkerV1(
        worker=worker,
        verify_current=verify,
        interval=timedelta(minutes=5),
    )
    restarted.process_one(now=NOW + timedelta(seconds=301))
    assert verifications == 3


def test_failed_reassessment_prevents_content_work() -> None:
    worker = Worker()

    def fail() -> None:
        raise ValueError("reviewed company group disappeared")

    value = GoogleDrivePermissionReassessmentWorkerV1(
        worker=worker,
        verify_current=fail,
        interval=timedelta(minutes=5),
    )

    with pytest.raises(ValueError, match="group disappeared"):
        value.process_one(now=NOW)
    assert worker.calls == 0


def test_reassessment_rejects_naive_time_and_nonpositive_interval() -> None:
    with pytest.raises(ValueError, match="interval"):
        GoogleDrivePermissionReassessmentWorkerV1(
            worker=Worker(), verify_current=lambda: None, interval=timedelta(0)
        )
    value = GoogleDrivePermissionReassessmentWorkerV1(
        worker=Worker(), verify_current=lambda: None, interval=timedelta(minutes=5)
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        value.process_one(now=datetime(2026, 11, 8))
