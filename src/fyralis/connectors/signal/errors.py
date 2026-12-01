class SignalNativeError(Exception):
    """Safe Signal-native failure without source content, local paths or secrets."""


class SignalNativeMalformedEvent(SignalNativeError):
    """A custodied signal-cli event failed the closed replay contract."""
