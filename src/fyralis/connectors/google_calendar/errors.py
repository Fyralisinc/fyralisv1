from fyralis.connectors.http import SourceHttpUnavailable


class GoogleCalendarAcquisitionError(Exception):
    """Safe Calendar acquisition failure without credentials or provider content."""


class GoogleCalendarAcquisitionUnavailable(SourceHttpUnavailable, GoogleCalendarAcquisitionError):
    """Bounded provider transport retries exhausted; retain worker cleanup semantics."""


class GoogleCalendarAccessOrExistenceUnknown(GoogleCalendarAcquisitionError):
    """Calendar event access or existence is ambiguous and does not prove deletion."""


class GoogleCalendarAclUnavailable(GoogleCalendarAcquisitionError):
    """The credential subject cannot currently read the selected calendar ACL."""


class GoogleCalendarSyncExpired(GoogleCalendarAcquisitionError):
    """One Calendar collection requires a complete full resynchronization."""

    def __init__(self, collection: str) -> None:
        self.collection = collection
        super().__init__(
            f"Google Calendar {collection} sync token expired; full resync is required"
        )


class GoogleCalendarMalformedResponse(GoogleCalendarAcquisitionError):
    """The provider response did not satisfy the selected closed contract."""


class GoogleCalendarNormalizationError(ValueError):
    """Exact Calendar custody could not produce a trusted semantic dossier."""
