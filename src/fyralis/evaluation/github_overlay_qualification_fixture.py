"""Isolated retry-policy fixture for exact GitHub PR-overlay qualification."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class QualificationRetryPolicy:
    """Bound retry count and exponential delay for a qualification operation."""

    max_attempts: int = 3
    base_delay_seconds: int = 2
    max_delay_seconds: int = 10

    def __post_init__(self) -> None:
        if self.max_attempts <= 0 or self.base_delay_seconds <= 0 or self.max_delay_seconds <= 0:
            raise ValueError("qualification retry bounds must be positive")

    def delay_before_attempt(self, attempt: int) -> int:
        """Return the capped delay before a retry attempt numbered from two."""

        if not 2 <= attempt <= self.max_attempts:
            raise ValueError("retry attempt must be between 2 and max_attempts")
        exponential_delay = self.base_delay_seconds * (1 << (attempt - 2))
        return min(exponential_delay, self.max_delay_seconds)

    def can_retry_after_failure(self, failed_attempt: int) -> bool:
        """Return whether another attempt remains after the given failure."""

        if not 1 <= failed_attempt <= self.max_attempts:
            raise ValueError("failed attempt must be between 1 and max_attempts")
        return failed_attempt < self.max_attempts
