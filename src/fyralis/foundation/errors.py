class FyralisError(Exception):
    """Base for typed application failures."""


class ContractConflict(FyralisError):
    pass


class StaleSnapshot(FyralisError):
    pass


class RedactedProviderError(RuntimeError):
    """Safe provider diagnostic excluding source text, credentials and response bodies."""
