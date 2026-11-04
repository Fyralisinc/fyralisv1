"""Issued wire references carry correction facts independently of their wording."""

from typing import Literal

from fyralis.foundation import RunHandle

ReferenceKind = Literal["Evidence", "Object", "Person"]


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
) -> tuple[RunHandle, ...]:
    if not isinstance(value, list) or any(
        not isinstance(token, str) or token not in issued for token in value
    ):
        raise IssuedReferenceError(field, kind, value, tuple(issued))
    return tuple(issued[token] for token in value)
