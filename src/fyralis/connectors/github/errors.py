import time


def github_retry_delay_seconds(retry_after: str | None, reset_epoch: str | None) -> int:
    if retry_after and retry_after.isascii() and retry_after.isdigit():
        return int(retry_after)
    if reset_epoch and reset_epoch.isascii() and reset_epoch.isdigit():
        return max(1, int(reset_epoch) - int(time.time()))
    return 60


class GitHubAcquisitionError(Exception):
    """Safe acquisition failure; messages omit credentials and provider bodies."""


class GitHubAcquisitionConflict(GitHubAcquisitionError):
    pass


class GitHubResponseTooLarge(GitHubAcquisitionError):
    """The configured response byte ceiling was exceeded, without relaxing it."""


class GitHubAcquisitionUnavailable(GitHubAcquisitionError):
    """A transport/provider limit can resume later without new authorization."""

    def __init__(self, message: str, *, retry_after_seconds: int = 30) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class GitHubRequestBudgetExhausted(GitHubAcquisitionUnavailable):
    def __init__(self) -> None:
        super().__init__("GitHub request bound exceeded", retry_after_seconds=0)


class GitHubAccessOrExistenceUnknown(GitHubAcquisitionError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"GitHub access or existence is unknown (HTTP {status_code})")
