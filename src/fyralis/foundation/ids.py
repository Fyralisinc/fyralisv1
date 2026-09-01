from enum import StrEnum
from typing import Annotated, NewType

from pydantic import Field

from fyralis.foundation.contract import Contract

TenantId = NewType("TenantId", str)
PrincipalId = NewType("PrincipalId", str)
EvidenceId = NewType("EvidenceId", str)
ObjectId = NewType("ObjectId", str)
PropositionId = NewType("PropositionId", str)
SourceInstanceId = NewType("SourceInstanceId", str)
RunId = NewType("RunId", str)
CommandId = NewType("CommandId", str)
NonEmptyToken = Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")]


class HandleKind(StrEnum):
    EVIDENCE = "evidence"
    OBJECT = "object"
    PROPOSITION = "proposition"
    SOURCE_INSTANCE = "source_instance"


class RunHandle(Contract):
    """An opaque run-local reference issued to the semantic model."""

    kind: HandleKind
    token: NonEmptyToken

    def __str__(self) -> str:
        return f"{self.kind.value}:{self.token}"
