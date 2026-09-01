from fyralis.evidence import EvidenceCandidate


class SyntheticConnector:
    def __init__(self, pages: tuple[tuple[EvidenceCandidate, ...], ...]) -> None:
        self._pages = pages

    def poll(self, cursor: str | None) -> tuple[tuple[EvidenceCandidate, ...], str | None]:
        index = 0 if cursor is None else int(cursor)
        if index >= len(self._pages):
            return (), None
        next_cursor = str(index + 1) if index + 1 < len(self._pages) else None
        return self._pages[index], next_cursor
