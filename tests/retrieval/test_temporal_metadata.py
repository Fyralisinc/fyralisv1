from dataclasses import dataclass
from datetime import UTC, datetime

from fyralis.retrieval.temporal import TemporalExtent, derive_temporal_metadata


@dataclass(frozen=True)
class _BasisTime:
    recorded_at: datetime
    source_created_at: datetime | None
    source_updated_at: datetime | None


def test_temporal_metadata_is_rebuildable_from_meaning_and_basis_times() -> None:
    first = _BasisTime(
        recorded_at=datetime(2026, 8, 2, tzinfo=UTC),
        source_created_at=datetime(2026, 7, 31, tzinfo=UTC),
        source_updated_at=None,
    )
    second = _BasisTime(
        recorded_at=datetime(2026, 8, 4, tzinfo=UTC),
        source_created_at=datetime(2026, 8, 1, tzinfo=UTC),
        source_updated_at=datetime(2026, 8, 3, tzinfo=UTC),
    )

    metadata = derive_temporal_metadata(
        "Atlas moved from 2026-08-09 to 2026-08-16; 2026-08-09 is historical.",
        (first, second),
    )

    assert metadata.explicit_iso_literals == ("2026-08-09", "2026-08-16")
    assert metadata.basis_recorded == TemporalExtent(
        earliest=first.recorded_at,
        latest=second.recorded_at,
    )
    assert metadata.basis_source_created == TemporalExtent(
        earliest=first.source_created_at,
        latest=second.source_created_at,
    )
    assert metadata.basis_source_updated == TemporalExtent(
        earliest=second.source_updated_at,
        latest=second.source_updated_at,
    )
