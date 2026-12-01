"""Issued wire references carry correction facts independently of their wording."""

from typing import Literal

from fyralis.foundation import RunHandle

ReferenceKind = Literal["Evidence", "Object", "Person", "State"]


class IssuedReferenceError(ValueError):
    def __init__(
        self,
        field: str,
        kind: ReferenceKind,
        supplied: object,
        eligible: tuple[str, ...],
    ) -> None:
        self.field = field
        self.kind = kind
        self.supplied = supplied
        self.eligible = eligible
        super().__init__(
            f"{field} must use current issued {kind} handle strings; invalid: {supplied!r}"
        )


def resolve_handles(
    value: object,
    issued: dict[str, RunHandle],
    *,
    field: str,
    kind: ReferenceKind,
    aliases: dict[str, RunHandle] | None = None,
) -> tuple[RunHandle, ...]:
    permitted_aliases = {
        token: handle
        for token, handle in (aliases or {}).items()
        if issued.get(handle.token) == handle
    }
    if not isinstance(value, list) or any(
        not isinstance(token, str) or (token not in issued and token not in permitted_aliases)
        for token in value
    ):
        raise IssuedReferenceError(field, kind, value, tuple(issued))
    return tuple(issued[token] if token in issued else permitted_aliases[token] for token in value)
