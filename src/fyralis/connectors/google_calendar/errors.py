class GoogleCalendarAcquisitionError(Exception):
    """Safe Calendar acquisition failure without credentials or provider content."""


class GoogleCalendarAccessOrExistenceUnknown(GoogleCalendarAcquisitionError):
    """Calendar event access or existence is ambiguous and does not prove deletion."""


class GoogleCalendarAclUnavailable(GoogleCalendarAcquisitionError):
    """The credential subject cannot currently read the selected calendar ACL."""


class GoogleCalendarSyncExpired(GoogleCalendarAcquisitionError):
    """One Calendar collection requires a complete full resynchronization."""


class GoogleCalendarMalformedResponse(GoogleCalendarAcquisitionError):
    """The provider response did not satisfy the selected closed contract."""


class GoogleCalendarNormalizationError(ValueError):
    """Exact Calendar custody could not produce a trusted semantic dossier."""
