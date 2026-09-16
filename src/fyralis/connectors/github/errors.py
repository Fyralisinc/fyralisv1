class GitHubAcquisitionError(Exception):
    """Safe acquisition failure; messages omit credentials and provider bodies."""


class GitHubAcquisitionConflict(GitHubAcquisitionError):
    pass


class GitHubAccessOrExistenceUnknown(GitHubAcquisitionError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"GitHub access or existence is unknown (HTTP {status_code})")
