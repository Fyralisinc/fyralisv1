from typing import Protocol

from fyralis.evidence import EvidenceCandidate


class SourceConnector(Protocol):
    def poll(self, cursor: str | None) -> tuple[tuple[EvidenceCandidate, ...], str | None]: ...
