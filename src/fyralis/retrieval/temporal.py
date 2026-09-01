"""Rebuildable temporal diagnostics derived from Proposition meaning and basis Evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

_ISO_DATE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?\b"
)


class BasisEvidenceTime(Protocol):
    recorded_at: datetime
    source_created_at: datetime | None
    source_updated_at: datetime | None


@dataclass(frozen=True)
class TemporalExtent:
    earliest: datetime
    latest: datetime


@dataclass(frozen=True)
class DerivedTemporalMetadata:
    explicit_iso_literals: tuple[str, ...]
    basis_recorded: TemporalExtent | None
    basis_source_created: TemporalExtent | None
    basis_source_updated: TemporalExtent | None


def derive_temporal_metadata(
    meaning: str,
    basis_evidence: tuple[BasisEvidenceTime, ...],
) -> DerivedTemporalMetadata:
    """Derive diagnostics only; this metadata is never canonical or admission authority."""

    return DerivedTemporalMetadata(
        explicit_iso_literals=tuple(dict.fromkeys(_ISO_DATE.findall(meaning))),
        basis_recorded=_extent(tuple(item.recorded_at for item in basis_evidence)),
        basis_source_created=_extent(
            tuple(
                item.source_created_at
                for item in basis_evidence
                if item.source_created_at is not None
            )
        ),
        basis_source_updated=_extent(
            tuple(
                item.source_updated_at
                for item in basis_evidence
                if item.source_updated_at is not None
            )
        ),
    )


def _extent(values: tuple[datetime, ...]) -> TemporalExtent | None:
    if not values:
        return None
    return TemporalExtent(earliest=min(values), latest=max(values))
