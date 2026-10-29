class GmailAcquisitionError(Exception):
    """Safe Gmail acquisition failure without credentials or provider content."""


class GmailHistoryExpired(GmailAcquisitionError):
    """The mailbox history cursor is no longer valid and requires full resync."""


class GmailMalformedResponse(GmailAcquisitionError):
    """The provider response did not satisfy the selected closed contract."""
