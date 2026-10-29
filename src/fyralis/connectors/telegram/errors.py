class TelegramAcquisitionError(Exception):
    """Safe Telegram onboarding/acquisition failure without secrets or source content."""


class TelegramMalformedResponse(TelegramAcquisitionError):
    """The provider-process response did not satisfy the selected closed contract."""


class TelegramNormalizationError(TelegramAcquisitionError):
    """Custodied Telegram bytes cannot be replayed into the closed semantic contract."""
