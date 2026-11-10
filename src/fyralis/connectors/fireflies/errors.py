class FirefliesAcquisitionError(Exception):
    """Safe Fireflies failure; messages exclude credentials and provider payloads."""


class FirefliesAuthenticationError(FirefliesAcquisitionError):
    pass


class FirefliesAccessOrExistenceUnknown(FirefliesAcquisitionError):
    pass


class FirefliesMalformedResponse(FirefliesAcquisitionError):
    pass


class FirefliesGraphQLError(FirefliesAcquisitionError):
    pass


class FirefliesNormalizationError(Exception):
    """Safe deterministic normalization failure; messages exclude provider content."""
