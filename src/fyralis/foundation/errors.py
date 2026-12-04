class FyralisError(Exception):
    """Base for typed application failures."""


class ContractConflict(FyralisError):
    pass


class StaleSnapshot(FyralisError):
    pass


class RedactedProviderError(RuntimeError):
    """Safe provider diagnostic excluding source text, credentials and response bodies."""


class ModelProviderError(RuntimeError):
    """A model transport could not complete an admitted request."""

    failure_category = "provider_unclassified"

    def __init__(self, message: str, *, failure_category: str | None = None) -> None:
        super().__init__(message)
        if failure_category is not None:
            self.failure_category = failure_category
