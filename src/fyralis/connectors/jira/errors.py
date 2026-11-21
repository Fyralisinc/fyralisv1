import math


class JiraAcquisitionError(Exception):
    """Safe connector failure whose message contains no response body or credential."""


class JiraAcquisitionUnavailable(JiraAcquisitionError):
    """An exhausted bounded provider outage; authentication and policy errors stay terminal."""

    def __init__(self, message: str, *, retry_after_seconds: float = 0) -> None:
        if (
            type(retry_after_seconds) not in {int, float}
            or not math.isfinite(retry_after_seconds)
            or retry_after_seconds < 0
        ):
            raise ValueError("Jira retry delay must be finite and nonnegative")
        super().__init__(message)
        self.retry_after_seconds = float(retry_after_seconds)


class JiraAuthenticationError(JiraAcquisitionError):
    pass


class JiraAccessOrExistenceUnknown(JiraAcquisitionError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Jira access or existence is unknown (HTTP {status_code})")


class JiraMalformedResponse(JiraAcquisitionError):
    pass


class JiraCheckpointConflict(JiraAcquisitionError):
    pass
