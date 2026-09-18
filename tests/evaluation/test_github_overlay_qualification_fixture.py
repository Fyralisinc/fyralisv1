import pytest

from fyralis.evaluation.github_overlay_qualification_fixture import QualificationRetryPolicy


def test_retry_policy_uses_bounded_exponential_delay() -> None:
    policy = QualificationRetryPolicy(
        max_attempts=5,
        base_delay_seconds=2,
        max_delay_seconds=10,
    )

    assert [policy.delay_before_attempt(attempt) for attempt in range(2, 6)] == [2, 4, 8, 10]
    assert policy.can_retry_after_failure(1) is True
    assert policy.can_retry_after_failure(4) is True
    assert policy.can_retry_after_failure(5) is False


@pytest.mark.parametrize(
    ("field", "value"),
    (("max_attempts", 0), ("base_delay_seconds", 0), ("max_delay_seconds", 0)),
)
def test_retry_policy_rejects_nonpositive_bounds(field: str, value: int) -> None:
    arguments = {
        "max_attempts": 3,
        "base_delay_seconds": 2,
        "max_delay_seconds": 10,
    }
    arguments[field] = value

    with pytest.raises(ValueError, match="positive"):
        QualificationRetryPolicy(**arguments)


def test_retry_policy_rejects_attempt_outside_the_execution_range() -> None:
    policy = QualificationRetryPolicy()

    with pytest.raises(ValueError, match="between 2 and max_attempts"):
        policy.delay_before_attempt(1)
    with pytest.raises(ValueError, match="between 2 and max_attempts"):
        policy.delay_before_attempt(4)
