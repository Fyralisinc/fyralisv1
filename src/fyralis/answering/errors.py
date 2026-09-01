from fyralis.foundation import FyralisError


class QuestionAnsweringError(FyralisError):
    """A question could not be released through the trusted answering boundary."""


class QuestionCoverageChanged(QuestionAnsweringError):
    """Reconciliation coverage changed while the answer was being formed."""


class QuestionNotAnswered(QuestionAnsweringError):
    """The semantic run did not produce a releasable grounded answer."""


class QuestionCitationError(QuestionAnsweringError):
    """The terminal answer's trusted citation closure is inconsistent."""
