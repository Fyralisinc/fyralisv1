"""Native checks on the employee's current instruction before admitting Work."""

import re
from datetime import datetime

_PREFIX = (
    r"^(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    "(?:(?:i\\s+(?:want|need)\\s+you\\s+to|i(?:['\u2019]d|\\s+would)\\s+like\\s+you\\s+to)\\s+)?"
)
_MESSAGE = r"send|post|text|message|dm|ping|slack"
_VERBS = (
    rf"(?:{_MESSAGE}|complete|finish|start|execute|run|do|go|take|prepare|create|build|make|write|draft|"
    r"produce|generate|publish|collect|find|fix|resolve|learn|maintain|"
    r"ask|help|get|update|read|review|reconcile|compare|inspect|verify|check|investigate)"
)


def _unquoted(text: str) -> str:
    return re.sub(
        r'"[^"\n]*"|“[^”\n]*”|(?<!\w)[\x27][^\x27\n]*[\x27](?!\w)|'
        "\u2018[^\u2019\\n]*\u2019|`[^`\\n]*`|^[ \\t]*>[^\\n]*",
        " ",
        text,
        flags=re.M,
    )


def work_timing_blocker(message: str) -> str | None:
    """Fail closed on an explicit start restriction until a trigger is supported."""
    text = _unquoted(message)
    if re.search(
        "\\b(?:do not|don['\u2019]t|never)\\s+(?:start|begin|run|pursue|execute)\\b"
        r"|\b(?:hold off|not yet)\b|(?:^|[.!?\n])\s*(?:please\s+)?wait (?:until|for)\b"
        r"|\b(?:start|begin|resume|continue)\b[^.!?,;\n]*"
        r"\b(?:after|until|when|if|unless|tomorrow|later|next (?:week|month))\b"
        r"|\b(?:complete|finish|pursue|start|begin) (?:this|the) goal\b"
        r"(?:\s+(?:tomorrow|later|next (?:week|month))\b|"
        r"[^.!?,;\n]*\b(?:if|unless|once|until|after|when)\b)",
        text,
        re.I,
    ) or re.match(
        _PREFIX + r"(?:keep|maintain)\b[^.!?,;\n]*"
        r"\b(?:after|when|if|unless|tomorrow|later|next (?:week|month))\b",
        text.lstrip(),
        re.I,
    ):
        return "This request has a start condition. Ask again when Work can begin."
    return None


def assessment_only(message: str) -> bool:
    return (
        re.search(
            "\\b(?:assessment[ -]only|(?:do not|don['\u2019]t) (?:create|start) (?:any )?work|without creating work)\\b",
            _unquoted(message),
            re.I,
        )
        is not None
    )


def work_requested(message: str, passage: str, *, maintenance: bool = False) -> bool:
    """A proposal may use only a leading, directly authored instruction."""
    return (
        message.lstrip().startswith(passage)
        and re.match(
            _PREFIX + (rf"(?:{_VERBS}|keep)" if maintenance else _VERBS) + r"\b",
            passage.lstrip(),
            re.I,
        )
        is not None
    )


def maintenance_end_specified(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False


def slack_sending_requested(passage: str) -> bool:
    text = _unquoted(passage.lstrip())
    return (
        re.match(_PREFIX + rf"(?:{_MESSAGE})\b", text, re.I) is not None
        and re.search(r"\bslack\b", text, re.I) is not None
    )
