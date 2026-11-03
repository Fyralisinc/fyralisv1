class GrafanaAcquisitionError(Exception):
    """Safe Grafana failure; messages exclude credentials and provider payloads."""


class GrafanaAuthenticationError(GrafanaAcquisitionError):
    pass


class GrafanaAccessOrExistenceUnknown(GrafanaAcquisitionError):
    pass


class GrafanaMalformedResponse(GrafanaAcquisitionError):
    pass
