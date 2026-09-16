class JiraAcquisitionError(Exception):
    """Safe connector failure whose message contains no response body or credential."""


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
