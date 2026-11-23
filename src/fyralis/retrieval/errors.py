from typing import Literal

from fyralis.foundation import FyralisError


class RetrievalError(FyralisError):
    pass


class RetrievalNotFound(RetrievalError):
    pass


class RetrievalHandleError(RetrievalError):
    pass


class RetrievalSourceReferenceError(RetrievalHandleError):
    """Only malformed/ambiguous source addresses, never authority or handle faults."""

    def __init__(
        self,
        message: str,
        *,
        code: Literal["invalid_source_reference", "ambiguous_source_reference"],
    ) -> None:
        self.code = code
        super().__init__(message)


class RetrievalStaleSnapshot(RetrievalError):
    pass


class RetrievalBudgetExceeded(RetrievalError):
    pass
