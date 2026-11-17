from fyralis.connectors.http import SourceHttpUnavailable


class GmailAcquisitionError(Exception):
    """Safe Gmail acquisition failure without credentials or provider content."""


class GmailAcquisitionUnavailable(SourceHttpUnavailable, GmailAcquisitionError):
    """Bounded provider transport retries exhausted; retain worker cleanup semantics."""


class GmailHistoryExpired(GmailAcquisitionError):
    """The mailbox history cursor is no longer valid and requires full resync."""


class GmailMalformedResponse(GmailAcquisitionError):
    """The provider response did not satisfy the selected closed contract."""


class GmailNormalizationError(Exception):
    """A sealed Gmail bundle could not be replayed into the closed semantic contract."""
