"""Business cutoff attested on the exact accepted Collections originals."""

from datetime import datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BeforeValidator

from fyralis.connectors import read_table_with_rows
from fyralis.foundation import PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore

KATHMANDU = ZoneInfo("Asia/Kathmandu")
REPORTING_CUTOFF_COLUMN = "reporting_cutoff"


def _local_time(value: object) -> object:
    local = time.fromisoformat(value) if isinstance(value, str) else value
    if isinstance(local, time) and local.tzinfo is not None:
        raise ValueError("Configure the cutoff as a local Kathmandu time.")
    return local


CollectionsCutoff = Annotated[time, BeforeValidator(_local_time)]


def latest_collections_cutoff(now: datetime, cutoff: time) -> datetime:
    local = now.astimezone(KATHMANDU)
    expected = datetime.combine(local.date(), cutoff, KATHMANDU)
    return expected if expected <= local else expected - timedelta(days=1)


def approved_collections_cutoff(
    store: ArtifactStore,
    principal: PrincipalContext,
    refs: tuple[ArtifactRef, ...],
    cutoff: time,
    now: datetime,
) -> datetime:
    expected = latest_collections_cutoff(now, cutoff)
    if any(
        timestamp != expected for timestamp in collections_source_cutoffs(store, principal, refs)
    ):
        raise ValueError("Both Collections originals must cover the current business cutoff.")
    return expected


def collections_source_cutoffs(
    store: ArtifactStore,
    principal: PrincipalContext,
    refs: tuple[ArtifactRef, ...],
) -> tuple[datetime, datetime]:
    if len(refs) != 2 or any(not ref.evidence_id for ref in refs):
        raise ValueError("Collections requires two accepted originals at the current cutoff.")

    def reported_cutoff(ref: ArtifactRef) -> datetime:
        rows = read_table_with_rows(store.read(principal, ref), ref.media_type)
        reported = {str(row.get(REPORTING_CUTOFF_COLUMN, "")) for _, row in rows}
        if len(reported) != 1:
            raise ValueError("Each Collections original must cover one business cutoff.")
        (token,) = reported
        try:
            timestamp = datetime.fromisoformat(token)
        except ValueError:
            raise ValueError("Use a timestamp for the Collections business cutoff.") from None
        if timestamp.utcoffset() is None:
            raise ValueError("Both Collections originals must cover the current business cutoff.")
        return timestamp

    aging, bank = refs
    return reported_cutoff(aging), reported_cutoff(bank)
