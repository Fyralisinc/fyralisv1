"""Honest managed query coverage: the original inventory plus complete rows and UNKNOWN facts."""

from dataclasses import InitVar, dataclass

from fyralis.connectors.runtime import (
    RawCaptureMessageV3,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)

from .coverage import NotionUnsupportedCoverage
from .data_source_inventory import (
    NotionDataSourceCaptureInventoryV1,
    NotionPreparedDataSourceCaptureV1,
)
from .managed_types import ManagedNotionAuthorityV2, managed_notion_data_source_view_v2
from .replay import (
    NotionPreparedDataSourceRowV1,
    _NotionPreparedDataSourceRows,
    _NotionUnavailableRowPoint,
    _NotionUnsupportedRowPoint,
    _prepare_data_source_rows_from_v3,
)

_MANAGED_WINDOW_TOKEN = object()


@dataclass(frozen=True, slots=True)
class ManagedNotionPreparedDataSourceWindowV2:
    """Does not claim that unavailable returned rows have complete body/property capture."""

    _prepared: _NotionPreparedDataSourceRows
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _MANAGED_WINDOW_TOKEN:
            raise TypeError("managed Notion row coverage must be created by its verifier")
        returned = set(self.inventory.row_page_ids)
        positive = set(self._prepared.rows)
        unknown = {point.row_id for point in self.unavailable_points} & returned
        unsupported = {point.row_id for point in self.unsupported_points}
        if (
            positive & unknown
            or positive & unsupported
            or unknown & unsupported
            or positive | unknown | unsupported != returned
        ):
            raise ValueError("managed Notion coverage must account for every actual returned row")

    @property
    def inventory(self) -> NotionDataSourceCaptureInventoryV1:
        return self._prepared.query.inventory

    @property
    def query(self) -> NotionPreparedDataSourceCaptureV1:
        return self._prepared.query

    @property
    def unavailable_points(self) -> tuple[_NotionUnavailableRowPoint, ...]:
        return self._prepared.unavailable_points

    @property
    def unsupported_points(self) -> tuple[_NotionUnsupportedRowPoint, ...]:
        return self._prepared.unsupported_points

    @property
    def schema_coverage(self) -> tuple[NotionUnsupportedCoverage, ...]:
        return self._prepared.schema_coverage

    @property
    def available_row_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._prepared.rows))

    def row_capture(self, row_id: str) -> NotionPreparedDataSourceRowV1:
        try:
            return self._prepared.rows[row_id]
        except KeyError as error:
            raise ValueError("Notion row lacks complete positive capture coverage") from error


def prepare_managed_notion_data_source_capture_from_v3_v2(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
    *,
    authority: ManagedNotionAuthorityV2,
    data_source_id: str,
    max_depth: int = 32,
) -> ManagedNotionPreparedDataSourceWindowV2:
    view = managed_notion_data_source_view_v2(authority)
    if view is None:
        raise ValueError("Notion managed capture requires its selected data-source authority")
    return ManagedNotionPreparedDataSourceWindowV2(
        _prepare_data_source_rows_from_v3(
            captures,
            authority=view,
            data_source_id=data_source_id,
            max_depth=max_depth,
            managed_authority=authority,
        ),
        _token=_MANAGED_WINDOW_TOKEN,
    )


@dataclass(frozen=True, slots=True)
class ManagedNotionPreparedRowObservationV1:
    """Full actual query membership plus exactly one independently complete row.

    Unobserved peers are neither positive, unsupported nor UNKNOWN. This contract does not
    attest table completeness or authorize membership-absence reconciliation.
    """

    _prepared: _NotionPreparedDataSourceRows
    row_id: str
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _MANAGED_WINDOW_TOKEN:
            raise TypeError("Notion row observation must be created by its verifier")
        accounted = (
            set(self._prepared.rows)
            | {p.row_id for p in self.unavailable_points}
            | {p.row_id for p in self.unsupported_points}
        )
        if accounted != {self.row_id} or self.row_id not in self.inventory.row_page_ids:
            raise ValueError("Notion row observation must account for exactly its requested row")

    @property
    def inventory(self) -> NotionDataSourceCaptureInventoryV1:
        return self._prepared.query.inventory

    @property
    def query(self) -> NotionPreparedDataSourceCaptureV1:
        return self._prepared.query

    @property
    def unavailable_points(self) -> tuple[_NotionUnavailableRowPoint, ...]:
        return self._prepared.unavailable_points

    @property
    def unsupported_points(self) -> tuple[_NotionUnsupportedRowPoint, ...]:
        return self._prepared.unsupported_points

    @property
    def schema_coverage(self) -> tuple[NotionUnsupportedCoverage, ...]:
        return self._prepared.schema_coverage

    @property
    def available_row_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._prepared.rows))

    def row_capture(self, row_id: str) -> NotionPreparedDataSourceRowV1:
        if row_id != self.row_id:
            raise ValueError("Notion row observation cannot supply an unrelated row")
        return self._prepared.rows[row_id]


def prepare_managed_notion_row_observation_from_v3_v1(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
    *,
    authority: ManagedNotionAuthorityV2,
    data_source_id: str,
    row_id: str,
    max_depth: int = 32,
) -> ManagedNotionPreparedRowObservationV1:
    view = managed_notion_data_source_view_v2(authority)
    if view is None:
        raise ValueError("Notion row observation lacks selected data-source authority")
    if not any(
        # The common verifier validates its exact resource/parent and complete payload.
        isinstance(
            message := deserialize_raw_capture_message(delivery.message), RawCaptureMessageV3
        )
        and message.resource_kind == "notion_data_source_schema"
        for delivery, _ in captures
    ):
        raise ValueError("Notion row observation requires captured current schema")
    return ManagedNotionPreparedRowObservationV1(
        _prepare_data_source_rows_from_v3(
            captures,
            authority=view,
            data_source_id=data_source_id,
            max_depth=max_depth,
            managed_authority=authority,
            observed_row_ids=frozenset({row_id}),
        ),
        row_id=row_id,
        _token=_MANAGED_WINDOW_TOKEN,
    )
