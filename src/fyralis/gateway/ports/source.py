from collections.abc import Callable
from typing import Protocol

from fyralis.gateway.contracts.source import SourceOperation, SourceResult


class SourcePort(Protocol):
    plugin_id: str
    contract_version: str
    method: str
    profile: str

    def read(
        self, operation: SourceOperation, check_authority: Callable[[], None]
    ) -> SourceResult: ...
