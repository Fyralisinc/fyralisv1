from fyralis.foundation import FyralisError


class QuestionAnsweringError(FyralisError):
    """A question could not be released through the trusted answering boundary."""


class QuestionCoverageChanged(QuestionAnsweringError):
    """Reconciliation coverage changed while the answer was being formed."""


class QuestionInputsChanged(QuestionAnsweringError):
    """Authorized original inputs no longer describe the current situation."""


class QuestionNotAnswered(QuestionAnsweringError):
    """The semantic run did not produce a releasable grounded answer."""

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


class QuestionCitationError(QuestionAnsweringError):
    """The terminal answer's trusted citation closure is inconsistent."""
