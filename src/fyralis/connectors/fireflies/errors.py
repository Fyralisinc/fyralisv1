from fyralis.connectors.http import SourceHttpUnavailable


class FirefliesAcquisitionError(Exception):
    """Safe Fireflies failure; messages exclude credentials and provider payloads."""


class FirefliesAcquisitionUnavailable(SourceHttpUnavailable, FirefliesAcquisitionError):
    """Bounded transport outage retaining source cleanup and supervised retry semantics."""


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
