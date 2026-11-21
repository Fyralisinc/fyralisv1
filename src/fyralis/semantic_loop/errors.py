import re
from typing import Literal

from fyralis.foundation import FyralisError

_SAFE_PROTOCOL_ISSUE = re.compile(r"^[A-Za-z0-9_.:-]+$")


class SemanticAdmissionError(FyralisError):
    pass


class CitationAdmissionError(SemanticAdmissionError):
    pass


class HandleAdmissionError(SemanticAdmissionError):
    pass


class TargetAdmissionError(SemanticAdmissionError):
    def __init__(self, target_token: str) -> None:
        self.target_token = target_token
        super().__init__(f"Proposition handle {target_token!r} is read-only or historical")


class LifecycleAuthorityAdmissionError(SemanticAdmissionError):
    def __init__(self, target_token: str) -> None:
        self.target_token = target_token
        super().__init__(
            f"Proposition handle {target_token!r} was not issued as a lifecycle target"
        )


class EquivalentCurrentPropositionAdmissionError(SemanticAdmissionError):
    def __init__(self, target_tokens: tuple[str, ...]) -> None:
        self.target_tokens = target_tokens
        super().__init__(
            "remember duplicates issued current Proposition handle(s): " + ", ".join(target_tokens)
        )


class GroundingAdmissionError(SemanticAdmissionError):
    def __init__(self, code: str, spans: tuple[str, ...] = ()) -> None:
        self.code = code
        self.spans = spans
        suffix = "" if not spans else f": {', '.join(spans)}"
        super().__init__(f"{code}{suffix}")


class ReferenceAdmissionError(SemanticAdmissionError):
    def __init__(self, spans: tuple[str, ...]) -> None:
        self.spans = spans
        super().__init__(f"generated meaning contains unresolved references: {', '.join(spans)}")


class StateLanguageAdmissionErrors(GroundingAdmissionError):
    """Independent failures found after the language's basis and registry were available."""

    def __init__(
        self, errors: tuple[GroundingAdmissionError | ReferenceAdmissionError, ...]
    ) -> None:
        self.errors = errors
        super().__init__("object_state_language_invalid", tuple(str(error) for error in errors))


class SemanticRunError(FyralisError):
    pass


class ToolAllowanceExhausted(SemanticRunError):
    """Normal no-more-material feedback; it grants no additional work allowance."""

    def __init__(self, code: str, next_action: str) -> None:
        self.code = code
        self.feedback = {
            "status": "exhausted",
            "code": code,
            "next_action": next_action,
            "remaining_search_rounds": 0,
        }
        super().__init__(code)


class SemanticHostDefect(SemanticRunError):
    """Trusted input is invalid; model retries cannot repair this failure."""


class SemanticRunConflict(SemanticRunError):
    pass


class SemanticInputDenied(SemanticRunConflict):
    """A saved semantic dependency is no longer available to its principal."""


class SemanticQuestionInputsChanged(SemanticRunConflict):
    """Saved inputs remain authorized but their mutable current state changed."""


class SemanticJournalError(SemanticRunError):
    pass


class SemanticRunBusy(SemanticRunError):
    pass


class SemanticRunLeaseLost(SemanticRunError):
    pass


class SemanticModelPreflightError(SemanticRunError):
    """A model request was deterministically rejected before any provider call."""

    def __init__(self, error_code: str) -> None:
        if not error_code.strip():
            raise ValueError("semantic model preflight error code cannot be blank")
        self.error_code = error_code
        super().__init__(error_code)


class SemanticModelProtocolError(SemanticRunError):
    """A physical provider response failed the bounded transport contract."""

    failure_category = "protocol_schema_invalid"

    def __init__(self, issues: tuple[str, ...]) -> None:
        if not issues or len(issues) > 4:
            raise ValueError("protocol errors require one to four safe issue codes")
        if any(
            not issue.strip() or len(issue) > 160 or _SAFE_PROTOCOL_ISSUE.fullmatch(issue) is None
            for issue in issues
        ):
            raise ValueError("protocol issue codes must be bounded, nonempty and non-sensitive")
        self.issues = issues
        super().__init__(";".join(issues))


class LearningSourceReadError(SemanticAdmissionError):
    """Safe caller-correctable failures of the Learning source-read port."""

    def __init__(
        self,
        message: str,
        *,
        code: Literal[
            "invalid_source_reference",
            "ambiguous_source_reference",
            "source_unavailable_in_snapshot",
        ],
        field: Literal["source_reads", "source_locator", "questions"] | None = None,
    ) -> None:
        self.code = code
        self.field = field
        super().__init__(message)


class LearningSourceUnavailable(LearningSourceReadError):
    """The Learning read port cannot expose this source in its authorized snapshot."""

    def __init__(
        self,
        message: str,
        *,
        field: Literal["source_reads", "source_locator", "questions"] | None = None,
    ) -> None:
        super().__init__(message, code="source_unavailable_in_snapshot", field=field)
