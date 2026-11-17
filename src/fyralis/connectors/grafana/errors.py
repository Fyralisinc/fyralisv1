from fyralis.connectors.http import SourceHttpUnavailable


class GrafanaAcquisitionError(Exception):
    """Safe Grafana failure; messages exclude credentials and provider payloads."""


class GrafanaAuthenticationError(GrafanaAcquisitionError):
    pass


class GrafanaAccessOrExistenceUnknown(GrafanaAcquisitionError):
    pass


class GrafanaMalformedResponse(GrafanaAcquisitionError):
    pass


class GrafanaAcquisitionUnavailable(SourceHttpUnavailable, GrafanaAcquisitionError):
    """Typed bounded outage; retain source cleanup and the provider retry deadline."""
