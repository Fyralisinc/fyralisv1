from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, Protocol
from urllib.parse import urlsplit

from pydantic import Field

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
    SourceUnauthenticatedDownloadClient,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.connectors.runtime.types import raw_object_key_v3
from fyralis.foundation import Contract

from .client import (
    NotionAcquisitionError,
    NotionAcquisitionUnavailable,
    verify_notion_bot_identity_v1,
)
from .types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionRuntimeCredentialV1,
    canonical_notion_object_id,
)
from .visibility import NotionAccessObservationV1, NotionResourceAccessUnknown

NonBlank = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
_NOTION_VERSION = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_NOTION_PROPERTY_ID = re.compile(r"(?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2})+")
_PAGINATED_PROPERTY_TYPES = frozenset({"people", "relation", "rich_text", "rollup", "title"})


class NotionRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class NotionGovernedResourceClient(Protocol):
    @property
    def max_pages(self) -> int: ...

    @property
    def max_depth(self) -> int: ...

    @property
    def max_response_bytes(self) -> int: ...

    def assert_current_authority(self) -> None: ...

    def fetch(
        self, resource: AcquisitionResourceV1, *, cursor: str | None
    ) -> NotionResourcePageV1: ...


@dataclass(frozen=True)
class NotionProviderFreeAcquisitionConfigV1:
    authority: NotionInstallationAuthorityV1
    base_url: str
    notion_version: str
    http_limits: SourceHttpLimitsV1
    expected_bot_id: str | None = None
    page_size: int = 100
    max_pages_per_resource: int = 10_000
    max_blocks_per_page: int = 100
    max_depth: int = 32

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        production_origin = (
            parsed.scheme == "https"
            and parsed.hostname == "api.notion.com"
            and parsed.port is None
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
        if not production_origin and (
            parsed.scheme != "http"
            or parsed.hostname is None
            or parsed.port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("provider-free Notion base URL must be a literal loopback HTTP origin")
        if not production_origin:
            assert parsed.hostname is not None
            try:
                address = ipaddress.ip_address(parsed.hostname)
            except ValueError as error:
                raise ValueError(
                    "provider-free Notion base URL must use a literal loopback IP"
                ) from error
            if not address.is_loopback:
                raise ValueError("provider-free Notion base URL must use a literal loopback IP")
        if not 1 <= self.page_size <= 100 or not 1 <= self.max_blocks_per_page <= 100:
            raise ValueError("Notion page bounds must be between 1 and 100")
        if not 1 <= self.max_pages_per_resource <= 100_000:
            raise ValueError("Notion page count bound is invalid")
        if not 1 <= self.max_depth <= 100:
            raise ValueError("Notion block depth bound is invalid")
        if _NOTION_VERSION.fullmatch(self.notion_version) is None:
            raise ValueError("Notion version must be an ISO date")
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))


class NotionResourcePageV1(Contract):
    installation_generation: int = Field(ge=1)
    resource_kind: NonBlank
    resource_id: NonBlank
    request_cursor: str | None
    next_cursor: str | None
    complete: bool
    raw_response: bytes
    raw_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    delivery_partition: int | None = Field(default=None, ge=0)
    delivery_order: int | None = Field(default=None, ge=0)
    delivery_authority_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


@dataclass(frozen=True)
class NotionProviderFreeDataSourceConfigV1:
    authority: NotionDataSourceAuthorityV1
    base_url: str
    notion_version: str
    http_limits: SourceHttpLimitsV1
    expected_bot_id: str | None = None
    page_size: int = 100
    max_pages_per_resource: int = 10_000
    max_blocks_per_page: int = 100
    max_depth: int = 32

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        production_origin = (
            parsed.scheme == "https"
            and parsed.hostname == "api.notion.com"
            and parsed.port is None
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
        if not production_origin and (
            parsed.scheme != "http"
            or parsed.hostname is None
            or parsed.port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("provider-free Notion base URL must be a literal loopback HTTP origin")
        if not production_origin:
            assert parsed.hostname is not None
            try:
                address = ipaddress.ip_address(parsed.hostname)
            except ValueError as error:
                raise ValueError(
                    "provider-free Notion base URL must use a literal loopback IP"
                ) from error
            if not address.is_loopback:
                raise ValueError("provider-free Notion base URL must use a literal loopback IP")
        if not 1 <= self.page_size <= 100 or not 1 <= self.max_blocks_per_page <= 100:
            raise ValueError("Notion page bounds must be between 1 and 100")
        if not 1 <= self.max_pages_per_resource <= 100_000:
            raise ValueError("Notion page count bound is invalid")
        if not 1 <= self.max_depth <= 100:
            raise ValueError("Notion block depth bound is invalid")
        if _NOTION_VERSION.fullmatch(self.notion_version) is None:
            raise ValueError("Notion version must be an ISO date")
        if self.notion_version != "2025-09-03":
            raise ValueError("Notion data-source acquisition requires version 2025-09-03")
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))


class NotionDataSourceResourceClientV1:
    def __init__(
        self,
        configuration: NotionProviderFreeDataSourceConfigV1,
        credential: NotionRuntimeCredentialV1,
        *,
        current_authority: Callable[[], NotionDataSourceAuthorityV1],
        sleep: Callable[[float], None] = time.sleep,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        http_client: SourceHttpClient | None = None,
    ) -> None:
        self._configuration = configuration
        self._current_authority = current_authority
        self._workspace_verified = False
        self._sleep = sleep
        self._http = http_client or SourceHttpClient(
            base_url=configuration.base_url,
            credential=SourceRuntimeCredentialV1(secret=credential.secret),
            limits=configuration.http_limits,
            default_headers={"Notion-Version": configuration.notion_version},
            sleep=sleep,
            credential_refresh=credential_refresh,
        )

    @property
    def max_pages(self) -> int:
        return self._configuration.max_pages_per_resource

    @property
    def max_depth(self) -> int:
        return self._configuration.max_depth

    @property
    def max_response_bytes(self) -> int:
        return self._configuration.http_limits.max_response_bytes

    def assert_current_authority(self) -> None:
        if self._current_authority() != self._configuration.authority:
            raise NotionAcquisitionError("Notion data-source authority changed during acquisition")

    def fetch(self, resource: AcquisitionResourceV1, *, cursor: str | None) -> NotionResourcePageV1:
        authority = self._configuration.authority
        if not authority.enabled:
            raise NotionAcquisitionError("Notion connector is disabled")
        if (
            resource.tenant_id != authority.tenant_id
            or resource.source_instance_id != authority.source_instance_id
            or resource.connector_installation_id != authority.connector_installation_id
            or resource.installation_generation != authority.installation_generation
            or resource.lane is not AcquisitionLaneV1.LIVE
            or resource.range_start is not None
            or resource.range_end is not None
        ):
            raise NotionAcquisitionError("Notion resource authority does not match configuration")
        (
            data_source_id,
            page_id,
            depth,
            block_id,
            action,
            property_type,
            property_id,
        ) = _parse_data_source_resource(resource.resource_id)
        if data_source_id not in {item.data_source_id for item in authority.selected_data_sources}:
            raise NotionAcquisitionError(
                "Notion resource is outside selected data-source authority"
            )
        if depth is not None and depth > self.max_depth:
            raise NotionAcquisitionError("Notion block depth bound exceeded")
        self.assert_current_authority()
        self._assert_workspace()
        try:
            if action == "query":
                body: dict[str, object] = {"page_size": self._configuration.page_size}
                if cursor is not None:
                    body["start_cursor"] = cursor
                response = self._http.post_json(f"/v1/data_sources/{data_source_id}/query", body)
                results = _list(response.payload.get("results"), "data-source results")
                if len(results) > self._configuration.page_size:
                    raise NotionAcquisitionError("Notion returned an oversized data-source page")
                for raw in results:
                    row = _object(raw, "data-source row")
                    if row.get("object") != "page":
                        raise NotionAcquisitionError("Notion returned a non-page data-source row")
                    _object_id(row.get("id"), "row page ID")
                    parent = _object(row.get("parent"), "row parent")
                    if (
                        parent.get("type") != "data_source_id"
                        or _object_id(parent.get("data_source_id"), "row data-source ID")
                        != data_source_id
                    ):
                        raise NotionAcquisitionError(
                            "Notion returned a row from a different data source"
                        )
                    _paginated_property_items(row)
                next_cursor, complete = _pagination(response.payload)
                if next_cursor is not None and next_cursor == cursor:
                    raise NotionAcquisitionError("Notion pagination made no progress")
                result = _page(
                    authority.installation_generation,
                    "notion_data_source_query",
                    resource.resource_id,
                    cursor,
                    next_cursor,
                    complete,
                    response.raw,
                )
            elif action == "schema":
                if cursor is not None:
                    raise NotionAcquisitionError("Notion data-source schema cannot be paginated")
                response = self._http.get(f"/v1/data_sources/{data_source_id}")
                if (
                    response.payload.get("object") != "data_source"
                    or _object_id(response.payload.get("id"), "data-source ID") != data_source_id
                ):
                    raise NotionAcquisitionError(
                        "Notion returned a different data-source schema than requested"
                    )
                _object(response.payload.get("properties"), "data-source properties")
                result = _page(
                    authority.installation_generation,
                    "notion_data_source_schema",
                    resource.resource_id,
                    None,
                    None,
                    True,
                    response.raw,
                )
            elif action == "property":
                assert page_id is not None and property_type is not None and property_id is not None
                property_query: dict[str, str | int] = {"page_size": self._configuration.page_size}
                if cursor is not None:
                    property_query["start_cursor"] = cursor
                response = self._http.get(
                    f"/v1/pages/{page_id}/properties/{property_id}", query=property_query
                )
                if response.payload.get("object") != "list":
                    raise NotionAcquisitionError(
                        "Notion returned malformed paginated property items"
                    )
                results = _list(response.payload.get("results"), "property-item results")
                if len(results) > self._configuration.page_size:
                    raise NotionAcquisitionError("Notion returned an oversized property-item page")
                for raw in results:
                    item = _object(raw, "property item")
                    if item.get("object") != "property_item":
                        raise NotionAcquisitionError("Notion returned a non-property item")
                    item_id = _property_id(item.get("id"), "property-item ID")
                    item_type = _string(item.get("type"), "property-item type")
                    if property_type != "rollup" and (
                        item_id != property_id or item_type != property_type
                    ):
                        raise NotionAcquisitionError(
                            "Notion returned a different property item than requested"
                        )
                metadata = _object(response.payload.get("property_item"), "property metadata")
                if (
                    _property_id(metadata.get("id"), "property metadata ID") != property_id
                    or _string(metadata.get("type"), "property metadata type") != property_type
                ):
                    raise NotionAcquisitionError(
                        "Notion returned different property metadata than requested"
                    )
                next_cursor, complete = _pagination(response.payload)
                if next_cursor is not None and next_cursor == cursor:
                    raise NotionAcquisitionError("Notion pagination made no progress")
                next_url = metadata.get("next_url")
                if next_cursor is None and next_url is not None:
                    raise NotionAcquisitionError("Notion returned inconsistent property pagination")
                if next_cursor is not None:
                    _string(next_url, "property next URL")
                result = _page(
                    authority.installation_generation,
                    "notion_data_source_property_items",
                    resource.resource_id,
                    cursor,
                    next_cursor,
                    complete,
                    response.raw,
                )
            elif action == "attachment":
                assert page_id is not None and block_id is not None
                if cursor is not None:
                    raise NotionAcquisitionError("Notion attachment resource cannot be paginated")
                result = _fetch_notion_hosted_attachment(
                    http=self._http,
                    base_url=self._configuration.base_url,
                    http_limits=self._configuration.http_limits,
                    sleep=self._sleep,
                    assert_current=self.assert_current_authority,
                    installation_generation=authority.installation_generation,
                    resource=resource,
                    block_id=block_id,
                )
            elif action == "metadata":
                assert page_id is not None
                if cursor is not None:
                    raise NotionAcquisitionError("Notion row metadata cannot be paginated")
                response = self._http.get(f"/v1/pages/{page_id}")
                if (
                    response.payload.get("object") != "page"
                    or _object_id(response.payload.get("id"), "row page ID") != page_id
                ):
                    raise NotionAcquisitionError("Notion returned a different row than requested")
                parent_changed = notion_row_parent_changed_v1(response.payload, data_source_id)
                result = _page(
                    authority.installation_generation,
                    "notion_data_source_parent_observation"
                    if parent_changed
                    else "notion_data_source_page_metadata",
                    resource.resource_id,
                    None,
                    None,
                    True,
                    response.raw,
                )
            else:
                assert action == "blocks" and depth is not None and block_id is not None
                query: dict[str, str | int] = {"page_size": self._configuration.max_blocks_per_page}
                if cursor is not None:
                    query["start_cursor"] = cursor
                response = self._http.get(f"/v1/blocks/{block_id}/children", query=query)
                results = _list(response.payload.get("results"), "block results")
                if len(results) > self._configuration.max_blocks_per_page:
                    raise NotionAcquisitionError("Notion returned an oversized block page")
                for raw in results:
                    block = _object(raw, "block")
                    _object_id(block.get("id"), "block ID")
                    if type(block.get("has_children")) is not bool:
                        raise NotionAcquisitionError("Notion returned malformed child marker")
                next_cursor, complete = _pagination(response.payload)
                if next_cursor is not None and next_cursor == cursor:
                    raise NotionAcquisitionError("Notion pagination made no progress")
                result = _page(
                    authority.installation_generation,
                    "notion_data_source_block_children",
                    resource.resource_id,
                    cursor,
                    next_cursor,
                    complete,
                    response.raw,
                )
        except SourceAccessOrExistenceUnknown as error:
            raise NotionResourceAccessUnknown(
                status_code=error.status_code, resource_id=resource.resource_id
            ) from error
        except SourceAuthenticationError as error:
            raise NotionAcquisitionError("Notion authentication failed") from error
        except SourceHttpUnavailable as error:
            raise NotionAcquisitionUnavailable(
                "Notion transport is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise NotionAcquisitionError(str(error)) from error
        self.assert_current_authority()
        return result

    def _assert_workspace(self) -> None:
        if self._workspace_verified:
            return
        try:
            response = self._http.get("/v1/users/me")
        except SourceAuthenticationError as error:
            raise NotionAcquisitionError("Notion authentication failed") from error
        except SourceHttpUnavailable as error:
            raise NotionAcquisitionUnavailable(
                "Notion transport is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise NotionAcquisitionError(str(error)) from error
        if response.payload.get("object") != "user" or response.payload.get("type") != "bot":
            raise NotionAcquisitionError("Notion returned malformed bot identity")
        verify_notion_bot_identity_v1(
            response.payload,
            expected_workspace_id=self._configuration.authority.workspace_id,
            authorized_bot_id=self._configuration.expected_bot_id,
        )
        self.assert_current_authority()
        self._workspace_verified = True


class NotionResourceClientV1:
    def __init__(
        self,
        configuration: NotionProviderFreeAcquisitionConfigV1,
        credential: NotionRuntimeCredentialV1,
        *,
        current_authority: Callable[[], NotionInstallationAuthorityV1],
        sleep: Callable[[float], None] = time.sleep,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        http_client: SourceHttpClient | None = None,
    ) -> None:
        self._configuration = configuration
        self._current_authority = current_authority
        self._workspace_verified = False
        self._sleep = sleep
        self._http = http_client or SourceHttpClient(
            base_url=configuration.base_url,
            credential=SourceRuntimeCredentialV1(secret=credential.secret),
            limits=configuration.http_limits,
            default_headers={"Notion-Version": configuration.notion_version},
            sleep=sleep,
            credential_refresh=credential_refresh,
        )

    @property
    def max_pages(self) -> int:
        return self._configuration.max_pages_per_resource

    @property
    def max_depth(self) -> int:
        return self._configuration.max_depth

    @property
    def max_response_bytes(self) -> int:
        return self._configuration.http_limits.max_response_bytes

    def assert_current_authority(self) -> None:
        if self._current_authority() != self._configuration.authority:
            raise NotionAcquisitionError("Notion installation authority changed during acquisition")

    def fetch(self, resource: AcquisitionResourceV1, *, cursor: str | None) -> NotionResourcePageV1:
        authority = self._configuration.authority
        if not authority.enabled:
            raise NotionAcquisitionError("Notion connector is disabled")
        if (
            resource.tenant_id != authority.tenant_id
            or resource.source_instance_id != authority.source_instance_id
            or resource.connector_installation_id != authority.connector_installation_id
            or resource.installation_generation != authority.installation_generation
            or resource.lane is not AcquisitionLaneV1.LIVE
            or resource.range_start is not None
            or resource.range_end is not None
        ):
            raise NotionAcquisitionError("Notion resource authority does not match configuration")
        page_id, depth, block_id = _parse_resource(resource.resource_id)
        if page_id not in {item.page_id for item in authority.selected_pages}:
            raise NotionAcquisitionError("Notion resource is outside selected page authority")
        if depth is not None and depth > self._configuration.max_depth:
            raise NotionAcquisitionError("Notion block depth bound exceeded")
        self.assert_current_authority()
        self._assert_workspace()
        try:
            if depth == 0:
                assert block_id is not None
                if cursor is not None:
                    raise NotionAcquisitionError("Notion attachment resource cannot be paginated")
                result = self._fetch_attachment(resource, page_id=page_id, block_id=block_id)
            elif depth is None:
                if cursor is not None:
                    raise NotionAcquisitionError("Notion page metadata cannot be paginated")
                response = self._http.get(f"/v1/pages/{page_id}")
                returned = _object_id(response.payload.get("id"), "page ID")
                if response.payload.get("object") != "page" or returned != page_id:
                    raise NotionAcquisitionError("Notion returned a different page than requested")
                result = _page(
                    authority.installation_generation,
                    "notion_page_metadata",
                    resource.resource_id,
                    None,
                    None,
                    True,
                    response.raw,
                )
            else:
                assert block_id is not None
                query: dict[str, str | int] = {"page_size": self._configuration.page_size}
                if cursor is not None:
                    query["start_cursor"] = cursor
                response = self._http.get(f"/v1/blocks/{block_id}/children", query=query)
                results = _list(response.payload.get("results"), "block results")
                if len(results) > self._configuration.max_blocks_per_page:
                    raise NotionAcquisitionError("Notion returned an oversized block page")
                for raw in results:
                    block = _object(raw, "block")
                    _object_id(block.get("id"), "block ID")
                    if type(block.get("has_children")) is not bool:
                        raise NotionAcquisitionError("Notion returned malformed child marker")
                next_cursor, complete = _pagination(response.payload)
                if next_cursor is not None and next_cursor == cursor:
                    raise NotionAcquisitionError("Notion pagination made no progress")
                result = _page(
                    authority.installation_generation,
                    "notion_block_children",
                    resource.resource_id,
                    cursor,
                    next_cursor,
                    complete,
                    response.raw,
                )
        except SourceAccessOrExistenceUnknown as error:
            raise NotionResourceAccessUnknown(
                status_code=error.status_code, resource_id=resource.resource_id
            ) from error
        except SourceAuthenticationError as error:
            raise NotionAcquisitionError("Notion authentication failed") from error
        except SourceHttpUnavailable as error:
            raise NotionAcquisitionUnavailable(
                "Notion transport is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise NotionAcquisitionError(str(error)) from error
        self.assert_current_authority()
        return result

    def _fetch_attachment(
        self, resource: AcquisitionResourceV1, *, page_id: str, block_id: str
    ) -> NotionResourcePageV1:
        return _fetch_notion_hosted_attachment(
            http=self._http,
            base_url=self._configuration.base_url,
            http_limits=self._configuration.http_limits,
            sleep=self._sleep,
            assert_current=self.assert_current_authority,
            installation_generation=self._configuration.authority.installation_generation,
            resource=resource,
            block_id=block_id,
        )

    def _assert_workspace(self) -> None:
        if self._workspace_verified:
            return
        try:
            response = self._http.get("/v1/users/me")
        except SourceAuthenticationError as error:
            raise NotionAcquisitionError("Notion authentication failed") from error
        except SourceHttpUnavailable as error:
            raise NotionAcquisitionUnavailable(
                "Notion transport is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise NotionAcquisitionError(str(error)) from error
        if response.payload.get("object") != "user" or response.payload.get("type") != "bot":
            raise NotionAcquisitionError("Notion returned malformed bot identity")
        verify_notion_bot_identity_v1(
            response.payload,
            expected_workspace_id=self._configuration.authority.workspace_id,
            authorized_bot_id=self._configuration.expected_bot_id,
        )
        self.assert_current_authority()
        self._workspace_verified = True


def _fetch_notion_hosted_attachment(
    *,
    http: SourceHttpClient,
    base_url: str,
    http_limits: SourceHttpLimitsV1,
    sleep: Callable[[float], None],
    assert_current: Callable[[], None],
    installation_generation: int,
    resource: AcquisitionResourceV1,
    block_id: str,
) -> NotionResourcePageV1:
    try:
        response = http.get(f"/v1/blocks/{block_id}")
    except SourceAccessOrExistenceUnknown as error:
        raise NotionAcquisitionError("Notion attachment access or existence is unknown") from error
    except SourceAuthenticationError as error:
        raise NotionAcquisitionError("Notion authentication failed") from error
    except SourceHttpUnavailable as error:
        raise NotionAcquisitionUnavailable(
            "Notion transport is temporarily unavailable",
            retry_after_seconds=error.retry_after_seconds,
        ) from error
    except (SourceHttpError, SourceMalformedResponse) as error:
        raise NotionAcquisitionError(str(error)) from error
    if (
        response.payload.get("object") != "block"
        or _object_id(response.payload.get("id"), "attachment block ID") != block_id
        or response.payload.get("type") != "file"
    ):
        raise NotionAcquisitionError("Notion returned different attachment metadata")
    payload = _object(response.payload.get("file"), "attachment metadata")
    if payload.get("type") != "file":
        raise NotionAcquisitionError("Notion attachment source is unsupported")
    hosted = _object(payload.get("file"), "hosted attachment metadata")
    url = _string(hosted.get("url"), "attachment URL")
    parsed = urlsplit(url)
    base = urlsplit(base_url)
    test_download = base.scheme == "http" and (parsed.scheme, parsed.hostname, parsed.port) == (
        base.scheme,
        base.hostname,
        base.port,
    )
    documented_s3_download = (
        parsed.scheme == "https"
        and parsed.hostname == "s3.us-west-2.amazonaws.com"
        and parsed.port is None
        and parsed.path.startswith("/secure.notion-static.com/")
    )
    production_bucket_download = (
        parsed.scheme == "https"
        and parsed.hostname == "prod-files-secure.s3.us-west-2.amazonaws.com"
        and parsed.port is None
    )
    if (
        not (test_download or documented_s3_download or production_bucket_download)
        or parsed.username is not None
        or parsed.password is not None
        or not parsed.path.startswith("/")
        or (not test_download and not parsed.query)
        or parsed.fragment
    ):
        raise NotionAcquisitionError("Notion attachment download origin is not trusted")
    try:
        downloaded = SourceUnauthenticatedDownloadClient(
            url=url,
            limits=http_limits,
            sleep=sleep,
        ).get()
    except SourceAccessOrExistenceUnknown as error:
        raise NotionAcquisitionError("Notion attachment access or existence is unknown") from error
    except SourceAuthenticationError as error:
        raise NotionAcquisitionError("Notion authentication failed") from error
    except SourceHttpUnavailable as error:
        raise NotionAcquisitionUnavailable(
            "Notion transport is temporarily unavailable",
            retry_after_seconds=error.retry_after_seconds,
        ) from error
    except (SourceHttpError, SourceMalformedResponse) as error:
        raise NotionAcquisitionError(str(error)) from error
    assert_current()
    return _page(
        installation_generation,
        notion_resource_kind_v1(resource.resource_id),
        resource.resource_id,
        None,
        None,
        True,
        downloaded.raw,
    )


class _NotionChildDeferred(Exception):
    """A stale registered child was deferred without a provider request."""


@dataclass
class NotionGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    client: NotionGovernedResourceClient
    objects: NotionRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        # A deferred child moves into the future and releases its lease. Drain
        # eligible peers so None continues to mean there is no current work.
        while True:
            try:
                return self._process_one(now=now)
            except _NotionChildDeferred:
                continue

    def _process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        try:
            lease = self.state.acquire_next_lease(
                self.installation, owner_id=self.owner_id, now=now, ttl=self.lease_ttl
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            self.client.assert_current_authority()
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            if self.state.cycle_page_count(self.installation, resource) >= self.client.max_pages:
                raise NotionAcquisitionError("Notion resource page bound exceeded")
            capture_id = _capture_id(
                self.installation, resource, cursor.cursor_value, cursor.cursor_version
            )
            try:
                prior_attempt = self.state.capture_attempt(self.installation, capture_id)
                prior_command = self.state.capture_command(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                prior_attempt = None
                captured_at = now
                if not self._current_child(resource):
                    self.client.assert_current_authority()
                    self.state.defer_leased_resource(
                        self.installation,
                        lease,
                        next_eligible_at=now + self.live_poll_interval,
                        now=now,
                    )
                    raise _NotionChildDeferred from None
                wait_until = self._metadata_wait_until(resource, now=now)
                if wait_until is not None:
                    self.client.assert_current_authority()
                    self.state.defer_leased_resource(
                        self.installation, lease, next_eligible_at=wait_until, now=now
                    )
                    raise _NotionChildDeferred from None
            else:
                if not isinstance(prior_command, RawCaptureCommandV3):
                    raise NotionAcquisitionError(
                        "current Notion capture cannot resume a pre-V3 prepared attempt"
                    )
                captured_at = prior_command.captured_at
            resumed = self._resume_page(resource, capture_id)
            if (
                resumed is None
                and prior_attempt is not None
                and isinstance(prior_command, RawCaptureCommandV3)
                and prior_command.resource_kind == "notion_resource_access_observation"
            ):
                # This finite source fact is reconstructible from its durable prepared digest.
                # A provider permission change during restart must not rewrite the old observation.
                statuses: tuple[Literal[403, 404], ...] = (403, 404)
                candidates = tuple(
                    _access_observation_page(
                        self.installation.installation_generation,
                        resource,
                        cursor.cursor_value,
                        status,
                    )
                    for status in statuses
                )
                matching = tuple(
                    page for page in candidates if page.raw_digest == prior_attempt.page_digest
                )
                if len(matching) != 1:
                    raise NotionAcquisitionError(
                        "prepared Notion access observation failed integrity verification"
                    )
                resumed = (matching[0], prior_attempt.next_eligible_at)
            if resumed is None:
                try:
                    page = self.client.fetch(resource, cursor=cursor.cursor_value)
                except NotionResourceAccessUnknown as error:
                    if error.resource_id != resource.resource_id:
                        raise NotionAcquisitionError(
                            "Notion access fact has a different resource"
                        ) from error
                    self.client.assert_current_authority()
                    page = _access_observation_page(
                        self.installation.installation_generation,
                        resource,
                        cursor.cursor_value,
                        error.status_code,
                    )
                    if len(page.raw_response) > self.client.max_response_bytes:
                        raise NotionAcquisitionError(
                            "Notion access fact exceeds the configured byte bound"
                        ) from error
                next_eligible = (
                    prior_attempt.next_eligible_at
                    if prior_attempt is not None
                    else (
                        now + timedelta(microseconds=1)
                        if not page.complete
                        else now + self.live_poll_interval
                    )
                )
            else:
                page, next_eligible = resumed
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=captured_at,
                ingress_kind="notion_poll",
                resource_kind=page.resource_kind,
                resource_id=page.resource_id,
                stream_name="fyralis.v1.raw.notion",
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=page.raw_digest,
                cursor_after=page.next_cursor,
                cycle_complete=page.complete,
                next_eligible_at=next_eligible,
                now=now,
                staged_response=page.raw_response,
            )
            if self.after_stage is not None:
                self.after_stage("capture_prepared")
            if attempt.receipt is None:
                receipt = capture_raw_page_v3(
                    command,
                    page,
                    objects=self.objects,
                    broker=self.broker,
                    partition_key=_partition_key(self.installation, resource),
                )
                self.state.record_custody(self.installation, lease, command, receipt, now=now)
            if self.after_stage is not None:
                self.after_stage("custody_recorded")
            if page.resource_kind not in {
                "notion_resource_access_observation",
                "notion_data_source_parent_observation",
            }:
                self._register_children(resource, page.raw_response, now=now)
            self.client.assert_current_authority()
            return self.state.advance_cursor(self.installation, lease, command.capture_id, now=now)
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _resume_page(
        self, resource: AcquisitionResourceV1, capture_id: str
    ) -> tuple[NotionResourcePageV1, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            command = self.state.capture_command(self.installation, capture_id)
            if not isinstance(command, RawCaptureCommandV3):
                raise NotionAcquisitionError("Notion recovery requires its original V3 command")
            raw = self.state.notion_staged_response(self.installation, capture_id)
            if raw is None:
                try:
                    raw = self.objects.read(raw_object_key_v3(command))
                except KeyError as error:
                    if command.resource_kind == "notion_resource_access_observation":
                        return None
                    raise NotionAcquisitionError(
                        "legacy prepared Notion capture lacks original bytes; reconnect required"
                    ) from error
            if (
                len(raw) > self.client.max_response_bytes
                or hashlib.sha256(raw).hexdigest() != attempt.page_digest
            ):
                raise NotionAcquisitionError("prepared Notion raw failed integrity verification")
            return (
                _page(
                    self.installation.installation_generation,
                    command.resource_kind,
                    resource.resource_id,
                    attempt.cursor_before,
                    attempt.cursor_after,
                    attempt.cycle_complete,
                    raw,
                ),
                attempt.next_eligible_at,
            )
        if not isinstance(attempt.receipt, RawCustodyReceiptV3):
            raise NotionAcquisitionError("current Notion capture cannot resume pre-V3 custody")
        raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        if (
            hashlib.sha256(raw).hexdigest() != attempt.page_digest
            or len(raw) != attempt.receipt.object_receipt.content_length
        ):
            raise NotionAcquisitionError("durable Notion raw custody failed integrity verification")
        resource_kind = (
            attempt.receipt.resource_kind
            if attempt.receipt.resource_kind
            in {"notion_resource_access_observation", "notion_data_source_parent_observation"}
            else notion_resource_kind_v1(resource.resource_id)
        )
        return (
            _page(
                self.installation.installation_generation,
                resource_kind,
                resource.resource_id,
                attempt.cursor_before,
                attempt.cursor_after,
                attempt.cycle_complete,
                raw,
            ),
            attempt.next_eligible_at,
        )

    def _metadata_wait_until(
        self, resource: AcquisitionResourceV1, *, now: datetime
    ) -> datetime | None:
        """Close metadata after its actual current paginated children, never before them.

        Accepted attempts resume before this check. A standalone page's first metadata
        capture opens its family; a query already opens a database row's family.
        """
        identity = resource.resource_id
        if not identity.endswith("/metadata"):
            return None
        if identity.startswith("data_source/"):
            ds, page, _depth, _block, action, _kind, _prop = _parse_data_source_resource(identity)
            if action != "metadata" or page is None:
                return None
            opening_id = f"data_source/{ds}/query"
            prefix = f"data_source/{ds}/page/{page}/"
        else:
            page, depth, _block = _parse_resource(identity)
            if depth is not None:
                return None
            opening_id, prefix = identity, f"page/{page}/"
            if self.state.cursor(self.installation, resource).cursor_version == 0:
                return None
        opening_resource = self.state.registered_resource(
            self.installation, resource_id=opening_id, lane=AcquisitionLaneV1.LIVE
        )
        if opening_resource is None:
            raise NotionAcquisitionError("Notion metadata lacks its registered opening resource")
        opening_attempts = self.state.completed_cycle_attempts(self.installation, opening_resource)
        if (
            not opening_attempts
            or len(opening_attempts) > self.client.max_pages
            or any(
                not isinstance(attempt.receipt, RawCustodyReceiptV3) for attempt in opening_attempts
            )
        ):
            raise NotionAcquisitionError("Notion metadata opening page bound exceeded")
        opening = max(
            attempt.receipt.captured_at
            for attempt in opening_attempts
            if isinstance(attempt.receipt, RawCustodyReceiptV3)
        )
        pending = []
        for child in self.state.registered_resources(self.installation):
            if (
                child.resource_id == identity
                or not child.enabled
                or child.lane is not AcquisitionLaneV1.LIVE
                or not child.resource_id.startswith(prefix)
                or not self._current_child(child)
            ):
                continue
            cursor = self.state.cursor(self.installation, child)
            if not cursor.cycle_complete:
                pending.append(cursor.next_eligible_at)
                continue
            attempts = self.state.completed_cycle_attempts(self.installation, child)
            if len(attempts) > self.client.max_pages:
                raise NotionAcquisitionError("Notion metadata child page bound exceeded")
            if any(
                not isinstance(attempt.receipt, RawCustodyReceiptV3)
                or attempt.receipt.captured_at < opening
                for attempt in attempts
            ):
                pending.append(cursor.next_eligible_at)
        return max(now, min(pending)) + timedelta(microseconds=1) if pending else None

    def _current_payloads(self, resource_id: str) -> tuple[dict[str, Any], ...]:
        resource = self.state.registered_resource(
            self.installation, resource_id=resource_id, lane=AcquisitionLaneV1.LIVE
        )
        if resource is None:
            return ()
        try:
            attempts = self.state.completed_cycle_attempts(self.installation, resource)
        except AcquisitionStateConflict as error:
            if str(error) == "resource has no complete cycle":
                return ()
            raise
        if len(attempts) > self.client.max_pages:
            raise NotionAcquisitionError("Notion current parent page bound exceeded")
        payloads = []
        for attempt in attempts:
            if not isinstance(attempt.receipt, RawCustodyReceiptV3):
                raise NotionAcquisitionError("Notion current parent requires V3 custody")
            raw = self.objects.read(attempt.receipt.object_receipt.object_key)
            if (
                len(raw) != attempt.receipt.object_receipt.content_length
                or hashlib.sha256(raw).hexdigest() != attempt.page_digest
            ):
                raise NotionAcquisitionError("Notion current parent custody failed integrity")
            if attempt.receipt.resource_kind in {
                "notion_resource_access_observation",
                "notion_data_source_parent_observation",
            }:
                return ()
            payloads.append(_closed_object(raw))
        return tuple(payloads)

    def _current_child(self, resource: AcquisitionResourceV1) -> bool:
        """Current captured parent membership; historical registrations are not authority.

        Invoked only when this cursor has no accepted PREPARED capture to resume.
        No provider I/O, deletion, fabricated response or cursor advancement.
        """
        identity = resource.resource_id
        if identity.startswith("data_source/"):
            ds, page, depth, block, action, prop_type, prop_id = _parse_data_source_resource(
                identity
            )
            if action in {"query", "schema"}:
                return True
            rows = tuple(
                row
                for payload in self._current_payloads(f"data_source/{ds}/query")
                for row in _list(payload.get("results"), "data-source results")
            )
            current_rows = tuple(
                _object(row, "row")
                for row in rows
                if _object_id(_object(row, "row").get("id"), "row ID") == page
            )
            if not current_rows:
                return False
            if action == "metadata" or (action == "blocks" and depth == 1):
                return True
            if action == "property":
                # Child issuance belongs to exact current complete query row
                # declarations. Canonical publication separately requires its
                # closing metadata window; older metadata cannot veto new fields.
                return any(
                    (prop_type, prop_id) in _paginated_property_items(row) for row in current_rows
                )
            prefix = f"data_source/{ds}/page/{page}/depth/"
            attachment = action == "attachment"
        else:
            page, depth, block = _parse_resource(identity)
            if depth is None or depth == 1:
                return True
            prefix = f"page/{page}/depth/"
            attachment = depth == 0
        for parent in self.state.registered_resources(self.installation):
            if not parent.resource_id.startswith(prefix):
                continue
            parent_depth = int(parent.resource_id.split("/depth/", 1)[1].split("/", 1)[0])
            if not attachment and (depth is None or parent_depth != depth - 1):
                continue
            if not self._current_child(parent):
                continue
            for payload in self._current_payloads(parent.resource_id):
                for raw in _list(payload.get("results"), "block results"):
                    candidate = _object(raw, "block")
                    if _object_id(candidate.get("id"), "block ID") != block:
                        continue
                    if attachment:
                        if candidate.get("type") != "file":
                            return False
                        source = _object(candidate.get("file"), "file").get("type")
                        if source not in {"file", "external", "file_upload"}:
                            raise NotionAcquisitionError(
                                "Notion attachment source type is malformed"
                            )
                        return source == "file"
                    if candidate.get("has_children") is True:
                        return True
        return False

    def _register_children(
        self, parent: AcquisitionResourceV1, raw_page: bytes, *, now: datetime
    ) -> None:
        if parent.resource_id.startswith("data_source/"):
            self._register_data_source_children(parent, raw_page, now=now)
            return
        page_id, depth, _block_id = _parse_resource(parent.resource_id)
        if depth == 0:
            return
        if depth is None:
            self._register_block(parent, page_id=page_id, block_id=page_id, depth=1, now=now)
            return
        payload = _closed_object(raw_page)
        for raw in _list(payload.get("results"), "block results"):
            block = _object(raw, "block")
            if block.get("type") == "file":
                attachment = _object(block.get("file"), "attachment metadata")
                if attachment.get("type") not in {"file", "external", "file_upload"}:
                    raise NotionAcquisitionError("Notion attachment source type is malformed")
                if attachment.get("type") == "file":
                    self._register_attachment(
                        parent,
                        page_id=page_id,
                        block_id=_object_id(block.get("id"), "attachment block ID"),
                        now=now,
                    )
            if block.get("has_children") is not True:
                continue
            if depth >= self.client.max_depth:
                raise NotionAcquisitionError("Notion block depth bound exceeded")
            self._register_block(
                parent,
                page_id=page_id,
                block_id=_object_id(block.get("id"), "block ID"),
                depth=depth + 1,
                now=now,
            )

    def _register_data_source_children(
        self, parent: AcquisitionResourceV1, raw_page: bytes, *, now: datetime
    ) -> None:
        (
            data_source_id,
            page_id,
            depth,
            _block_id,
            action,
            _property_type,
            _property_id_value,
        ) = _parse_data_source_resource(parent.resource_id)
        if action in {"schema", "property", "attachment"}:
            return
        payload = _closed_object(raw_page)
        if action == "query":
            for raw in _list(payload.get("results"), "data-source results"):
                row = _object(raw, "data-source row")
                row_id = _object_id(row.get("id"), "row page ID")
                self.state.register_resource(
                    AcquisitionResourceV1(
                        tenant_id=parent.tenant_id,
                        source_instance_id=parent.source_instance_id,
                        connector_installation_id=parent.connector_installation_id,
                        installation_generation=parent.installation_generation,
                        resource_id=(
                            f"data_source/{data_source_id}/page/{row_id}/depth/1/block/{row_id}"
                        ),
                        lane=AcquisitionLaneV1.LIVE,
                    ),
                    now=now + timedelta(microseconds=1),
                )
                self.state.register_resource(
                    AcquisitionResourceV1(
                        tenant_id=parent.tenant_id,
                        source_instance_id=parent.source_instance_id,
                        connector_installation_id=parent.connector_installation_id,
                        installation_generation=parent.installation_generation,
                        resource_id=(f"data_source/{data_source_id}/page/{row_id}/metadata"),
                        lane=AcquisitionLaneV1.LIVE,
                    ),
                    now=now + timedelta(microseconds=1),
                )
                for property_type, property_id in _paginated_property_items(row):
                    self.state.register_resource(
                        AcquisitionResourceV1(
                            tenant_id=parent.tenant_id,
                            source_instance_id=parent.source_instance_id,
                            connector_installation_id=parent.connector_installation_id,
                            installation_generation=parent.installation_generation,
                            resource_id=(
                                f"data_source/{data_source_id}/page/{row_id}/item/"
                                f"{property_type}/{property_id}"
                            ),
                            lane=AcquisitionLaneV1.LIVE,
                        ),
                        now=now + timedelta(microseconds=1),
                    )
            return
        if action == "metadata":
            return
        assert action == "blocks" and page_id is not None and depth is not None
        for raw in _list(payload.get("results"), "block results"):
            block = _object(raw, "block")
            if block.get("type") == "file":
                file = _object(block.get("file"), "attachment metadata")
                if file.get("type") not in {"file", "external", "file_upload"}:
                    raise NotionAcquisitionError("Notion attachment source type is malformed")
                if file.get("type") == "file":
                    block_id = _object_id(block.get("id"), "attachment block ID")
                    self.state.register_resource(
                        AcquisitionResourceV1(
                            tenant_id=parent.tenant_id,
                            source_instance_id=parent.source_instance_id,
                            connector_installation_id=parent.connector_installation_id,
                            installation_generation=parent.installation_generation,
                            resource_id=(
                                f"data_source/{data_source_id}/page/{page_id}/attachment/{block_id}"
                            ),
                            lane=AcquisitionLaneV1.LIVE,
                        ),
                        now=now + timedelta(microseconds=1),
                    )
            if block.get("has_children") is not True:
                continue
            if depth >= self.client.max_depth:
                raise NotionAcquisitionError("Notion block depth bound exceeded")
            block_id = _object_id(block.get("id"), "block ID")
            self.state.register_resource(
                AcquisitionResourceV1(
                    tenant_id=parent.tenant_id,
                    source_instance_id=parent.source_instance_id,
                    connector_installation_id=parent.connector_installation_id,
                    installation_generation=parent.installation_generation,
                    resource_id=(
                        f"data_source/{data_source_id}/page/{page_id}/depth/{depth + 1}"
                        f"/block/{block_id}"
                    ),
                    lane=AcquisitionLaneV1.LIVE,
                ),
                now=now + timedelta(microseconds=1),
            )

    def _register_block(
        self,
        parent: AcquisitionResourceV1,
        *,
        page_id: str,
        block_id: str,
        depth: int,
        now: datetime,
    ) -> None:
        self.state.register_resource(
            AcquisitionResourceV1(
                tenant_id=parent.tenant_id,
                source_instance_id=parent.source_instance_id,
                connector_installation_id=parent.connector_installation_id,
                installation_generation=parent.installation_generation,
                resource_id=f"page/{page_id}/depth/{depth}/block/{block_id}",
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=now + timedelta(microseconds=1),
        )

    def _register_attachment(
        self,
        parent: AcquisitionResourceV1,
        *,
        page_id: str,
        block_id: str,
        now: datetime,
    ) -> None:
        self.state.register_resource(
            AcquisitionResourceV1(
                tenant_id=parent.tenant_id,
                source_instance_id=parent.source_instance_id,
                connector_installation_id=parent.connector_installation_id,
                installation_generation=parent.installation_generation,
                resource_id=f"page/{page_id}/attachment/{block_id}",
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=now + timedelta(microseconds=1),
        )


def notion_acquisition_installation_v1(
    authority: NotionInstallationAuthorityV1,
    *,
    authority_digest: str,
    credential_reference: str,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="notion",
        authority_digest=authority_digest,
        credential_reference=credential_reference,
        enabled=authority.enabled,
    )


def notion_data_source_acquisition_installation_v1(
    authority: NotionDataSourceAuthorityV1,
    *,
    authority_digest: str,
    credential_reference: str,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="notion",
        authority_digest=authority_digest,
        credential_reference=credential_reference,
        enabled=authority.enabled,
    )


def notion_selected_page_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: NotionInstallationAuthorityV1,
) -> tuple[AcquisitionResourceV1, ...]:
    if (
        installation.source_type != "notion"
        or installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Notion installation authority does not match acquisition installation")
    return tuple(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=f"page/{page.page_id}/metadata",
            lane=AcquisitionLaneV1.LIVE,
        )
        for page in authority.selected_pages
    )


def notion_selected_data_source_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: NotionDataSourceAuthorityV1,
) -> tuple[AcquisitionResourceV1, ...]:
    if (
        installation.source_type != "notion"
        or installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Notion data-source authority does not match acquisition installation")
    return tuple(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=f"data_source/{item.data_source_id}/{action}",
            lane=AcquisitionLaneV1.LIVE,
        )
        for item in authority.selected_data_sources
        for action in ("query", "schema")
    )


def _page(
    generation: int,
    kind: str,
    resource_id: str,
    request_cursor: str | None,
    next_cursor: str | None,
    complete: bool,
    raw: bytes,
) -> NotionResourcePageV1:
    return NotionResourcePageV1(
        installation_generation=generation,
        resource_kind=kind,
        resource_id=resource_id,
        request_cursor=request_cursor,
        next_cursor=next_cursor,
        complete=complete,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def _capture_id(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    cursor_version: int,
) -> str:
    basis = json.dumps(
        {
            "connector_installation_id": installation.connector_installation_id,
            "cursor": cursor,
            "cursor_version": cursor_version,
            "generation": installation.installation_generation,
            "lane": resource.lane.value,
            "resource_id": resource.resource_id,
            "source_instance_id": installation.source_instance_id,
            "tenant_id": installation.tenant_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(basis).hexdigest()[:32]


def _partition_key(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
) -> str:
    if resource.resource_id.startswith("data_source/"):
        aggregate_kind = "data_source"
        aggregate_id = _parse_data_source_resource(resource.resource_id)[0]
    else:
        aggregate_kind = "page"
        aggregate_id = _parse_resource(resource.resource_id)[0]
    basis = json.dumps(
        {
            "aggregate_id": aggregate_id,
            "aggregate_kind": aggregate_kind,
            "connector_installation_id": installation.connector_installation_id,
            "generation": installation.installation_generation,
            "source_instance_id": installation.source_instance_id,
            "tenant_id": installation.tenant_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(basis).hexdigest()


def _access_observation_page(
    generation: int,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    status: Literal[403, 404],
) -> NotionResourcePageV1:
    fact = NotionAccessObservationV1(
        status_code=status,
        resource_id=resource.resource_id,
        requested_resource_kind=notion_resource_kind_v1(resource.resource_id),
    )
    return _page(
        generation,
        "notion_resource_access_observation",
        resource.resource_id,
        cursor,
        None,
        True,
        fact.model_dump_json().encode(),
    )


def notion_row_parent_changed_v1(metadata: dict[str, object], data_source_id: str) -> bool:
    parent = _object(metadata.get("parent"), "row parent")
    kind = parent.get("type")
    if kind in {"data_source_id", "database_id", "page_id"}:
        actual = _object_id(parent.get(kind), "row parent ID")
        return kind != "data_source_id" or actual != data_source_id
    if kind == "workspace" and parent.get("workspace") is True:
        return True
    raise NotionAcquisitionError("Notion returned malformed row parent metadata")


def notion_resource_kind_v1(resource_id: str) -> str:
    if resource_id.startswith("data_source/"):
        _ds, _page_id, _depth, _block, action, _property_type, _property_id = (
            _parse_data_source_resource(resource_id)
        )
        return {
            "query": "notion_data_source_query",
            "schema": "notion_data_source_schema",
            "property": "notion_data_source_property_items",
            "metadata": "notion_data_source_page_metadata",
            "blocks": "notion_data_source_block_children",
            "attachment": "notion_data_source_block_attachment",
        }[action]
    _page_id, depth, _block_id = _parse_resource(resource_id)
    return (
        "notion_page_metadata"
        if depth is None
        else "notion_block_attachment"
        if depth == 0
        else "notion_block_children"
    )


def _parse_resource(value: str) -> tuple[str, int | None, str | None]:
    parts = value.split("/")
    if len(parts) == 3 and parts[0] == "page" and parts[2] == "metadata":
        return _object_id(parts[1], "page ID"), None, None
    if (
        len(parts) == 6
        and parts[0] == "page"
        and parts[2] == "depth"
        and parts[4] == "block"
        and parts[3].isascii()
        and parts[3].isdigit()
        and not parts[3].startswith("0")
    ):
        return (
            _object_id(parts[1], "page ID"),
            int(parts[3]),
            _object_id(parts[5], "block ID"),
        )
    if len(parts) == 4 and parts[0] == "page" and parts[2] == "attachment":
        return (
            _object_id(parts[1], "page ID"),
            0,
            _object_id(parts[3], "attachment block ID"),
        )
    raise NotionAcquisitionError("malformed Notion resource identity")


def _parse_data_source_resource(
    value: str,
) -> tuple[
    str,
    str | None,
    int | None,
    str | None,
    Literal["query", "schema", "property", "metadata", "blocks", "attachment"],
    str | None,
    str | None,
]:
    parts = value.split("/")
    if (
        len(parts) == 6
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "attachment"
    ):
        return (
            _object_id(parts[1], "data-source ID"),
            _object_id(parts[3], "row page ID"),
            None,
            _object_id(parts[5], "attachment block ID"),
            "attachment",
            None,
            None,
        )
    if len(parts) == 3 and parts[0] == "data_source" and parts[2] == "query":
        return _object_id(parts[1], "data-source ID"), None, None, None, "query", None, None
    if len(parts) == 3 and parts[0] == "data_source" and parts[2] == "schema":
        return _object_id(parts[1], "data-source ID"), None, None, None, "schema", None, None
    if (
        len(parts) == 5
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "metadata"
    ):
        return (
            _object_id(parts[1], "data-source ID"),
            _object_id(parts[3], "row page ID"),
            None,
            None,
            "metadata",
            None,
            None,
        )
    if (
        len(parts) == 7
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "item"
        and parts[5] in _PAGINATED_PROPERTY_TYPES
    ):
        return (
            _object_id(parts[1], "data-source ID"),
            _object_id(parts[3], "row page ID"),
            None,
            None,
            "property",
            parts[5],
            _property_id(parts[6], "property ID"),
        )
    if (
        len(parts) == 8
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "depth"
        and parts[6] == "block"
        and parts[5].isascii()
        and parts[5].isdigit()
        and not parts[5].startswith("0")
    ):
        return (
            _object_id(parts[1], "data-source ID"),
            _object_id(parts[3], "row page ID"),
            int(parts[5]),
            _object_id(parts[7], "block ID"),
            "blocks",
            None,
            None,
        )
    raise NotionAcquisitionError("malformed Notion data-source resource identity")


def _closed_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise NotionAcquisitionError("Notion returned malformed JSON") from error
    if type(value) is not dict:
        raise NotionAcquisitionError("Notion returned malformed JSON object")
    return value


def _pagination(payload: dict[str, object]) -> tuple[str | None, bool]:
    has_more = payload.get("has_more")
    if type(has_more) is not bool:
        raise NotionAcquisitionError("Notion returned malformed pagination")
    cursor = payload.get("next_cursor")
    if cursor is not None:
        cursor = _string(cursor, "pagination cursor")
    if has_more != (cursor is not None):
        raise NotionAcquisitionError("Notion returned inconsistent pagination")
    return cursor, not has_more


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return value


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value or len(value) > 4096:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return value


def _object_id(value: object, label: str) -> str:
    rendered = _string(value, label)
    if (
        len(rendered) > 128
        or not rendered.isascii()
        or not all(character.isalnum() or character in "_-" for character in rendered)
    ):
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return canonical_notion_object_id(rendered)


def _property_id(value: object, label: str) -> str:
    rendered = _string(value, label)
    if (
        len(rendered) > 256
        or not rendered.isascii()
        or _NOTION_PROPERTY_ID.fullmatch(rendered) is None
    ):
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return rendered


def _paginated_property_items(row: dict[str, object]) -> tuple[tuple[str, str], ...]:
    properties = _object(row.get("properties"), "row properties")
    discovered: dict[str, str] = {}
    for raw in properties.values():
        property_value = _object(raw, "row property")
        property_type = _string(property_value.get("type"), "row property type")
        if property_type in _PAGINATED_PROPERTY_TYPES:
            property_id = _property_id(property_value.get("id"), "row property ID")
            previous = discovered.setdefault(property_id, property_type)
            if previous != property_type:
                raise NotionAcquisitionError("Notion returned conflicting row property identity")
    return tuple(
        sorted((property_type, property_id) for property_id, property_type in discovered.items())
    )
