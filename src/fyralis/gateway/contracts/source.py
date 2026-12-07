from dataclasses import dataclass
from typing import Literal

from .shared import InstallationIdentity


@dataclass(frozen=True)
class SourceOperation:
    installation: InstallationIdentity
    method: str
    profile: str
    native_operation: object
    trace_reference: str | None = None
    schema_version: Literal["gateway-source-operation-v1"] = "gateway-source-operation-v1"


@dataclass(frozen=True)
class SourceResult:
    """A bounded native page is not canonical publication or business coverage."""

    native_result: object
    stage: str = "bounded_read"
