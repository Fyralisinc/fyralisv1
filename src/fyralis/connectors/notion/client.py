import hashlib
import json
import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion.types import (
    NotionCaptureSummaryV1,
    NotionInstallationConfigV1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyConflict,
    TrialFileCustody,
)


class NotionAcquisitionError(Exception):
    """Safe Notion acquisition failure without credential or response content."""


class NotionAcquisitionUnavailable(NotionAcquisitionError):
    """A bounded Notion transport outage; current authority still controls retries."""

    def __init__(self, message: str, *, retry_after_seconds: float = 0) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class _BoundedCounter:
    def __init__(self, maximum: int, message: str) -> None:
        self._maximum = maximum
        self._message = message
        self._value = 0
        self._lock = threading.Lock()

    def add(self, amount: int) -> None:
        with self._lock:
            self._value += amount
            if self._value > self._maximum:
                raise NotionAcquisitionError(self._message)


_OBJECT_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value or len(value) > 4096:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return value


def _object_id(value: object, label: str) -> str:
    rendered = _string(value, label)
    if _OBJECT_ID.fullmatch(rendered) is None:
        raise NotionAcquisitionError(f"Notion returned malformed {label}")
    return rendered


def _closed_json(raw: bytes) -> dict[str, object]:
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


def verify_notion_bot_identity_v1(
    payload: dict[str, object],
    *,
    expected_workspace_id: str | None,
    authorized_bot_id: str | None,
) -> str:
    """Bind a provider bot to OAuth realm metadata, never to a mutable workspace name."""
    bot = _object(payload.get("bot"), "bot identity")
    actual_workspace = bot.get("workspace_id")
    if authorized_bot_id is not None:
        if (
            payload.get("object") != "user"
            or payload.get("type") != "bot"
            or payload.get("id") != authorized_bot_id
            or expected_workspace_id is None
            or (actual_workspace is not None and actual_workspace != expected_workspace_id)
        ):
            raise NotionAcquisitionError("Notion bot identity does not match its OAuth authority")
        return expected_workspace_id
    workspace = _string(actual_workspace, "workspace ID")
    if expected_workspace_id is not None and workspace != expected_workspace_id:
        raise NotionAcquisitionError("Notion workspace identity does not match authority")
    return workspace


class NotionClientV1:
    def __init__(
        self,
        configuration: NotionInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
            default_headers={"Notion-Version": configuration.notion_version},
            request_budget=configuration.limits.max_requests,
            sleep=sleep,
        )

    def _get(self, path: str, query: Mapping[str, str | int] | None = None) -> SourceJsonResponseV1:
        try:
            return self._http.get(path, query=query)
        except SourceAccessOrExistenceUnknown as error:
            raise NotionAcquisitionError(
                f"Notion access or existence unknown (HTTP {error.status_code})"
            ) from error
        except SourceHttpUnavailable as error:
            raise NotionAcquisitionUnavailable(
                "Notion provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise NotionAcquisitionError(str(error)) from error

    def probe_disabled_selection(self, *, item_limit: int) -> int:
        """Verify one selected page without enabling or persisting acquisition.

        The onboarding canary performs three logical provider operations (each retaining the shared
        bounded retry policy): workspace identity, the first selected page, and one bounded
        child-block page. Recursive and paginated ingestion remains owned by ``capture``.
        """

        if self._configuration.enabled:
            raise NotionAcquisitionError("Notion onboarding probe requires a disabled connector")
        if type(item_limit) is not int or not 1 <= item_limit <= 100:
            raise NotionAcquisitionError("Notion onboarding probe item bound is invalid")

        identity = self._get("/v1/users/me").payload
        workspace_identity = verify_notion_bot_identity_v1(
            identity,
            expected_workspace_id=self._configuration.expected_workspace_identity,
            authorized_bot_id=self._configuration.authorized_bot_id,
        )
        if workspace_identity != self._configuration.expected_workspace_identity:
            raise NotionAcquisitionError("Notion workspace identity does not match configuration")

        selected_id = min(self._configuration.allowed_page_ids)
        page = self._get(f"/v1/pages/{selected_id}").payload
        returned_id = _object_id(page.get("id"), "page ID")
        if returned_id != selected_id:
            raise NotionAcquisitionError("Notion returned a different page than requested")

        blocks = self._get(
            f"/v1/blocks/{selected_id}/children",
            {"page_size": item_limit},
        ).payload
        _pagination(blocks)
        results = _list(blocks.get("results"), "block results")
        if len(results) > item_limit:
            raise NotionAcquisitionError("Notion onboarding probe exceeded its item bound")
        return len(results)

    def _stored_payloads(
        self, custody: TrialFileCustody, resource_id: str
    ) -> Iterator[dict[str, object]]:
        for _, raw in custody.iter_resource_pages("notion", resource_id):
            yield _closed_json(raw)

    def _capture_blocks(
        self, custody: TrialFileCustody, *, block_id: str
    ) -> tuple[int, Iterator[dict[str, object]]]:
        resource_id = f"blocks:{block_id}"
        checkpoint = custody.checkpoint("notion", resource_id)
        cursor = checkpoint.cursor
        seen = {cursor} if cursor else set()
        while not checkpoint.complete:
            if checkpoint.sequence >= self._configuration.limits.max_block_pages:
                raise NotionAcquisitionError("Notion block-page bound exceeded")
            query: dict[str, str | int] = {"page_size": self._configuration.limits.page_size}
            if cursor is not None:
                query["start_cursor"] = cursor
            response = self._get(f"/v1/blocks/{block_id}/children", query)
            next_cursor, complete = _pagination(response.payload)
            if next_cursor is not None and next_cursor in seen:
                raise NotionAcquisitionError("Notion repeated a pagination cursor")
            custody.commit_page(
                source_type="notion",
                resource_id=resource_id,
                cursor_before=cursor,
                cursor_after=next_cursor,
                complete=complete,
                raw_response=response.raw,
            )
            cursor = next_cursor
            if cursor is not None:
                seen.add(cursor)
            checkpoint = custody.checkpoint("notion", resource_id)
        return checkpoint.sequence, self._stored_payloads(custody, resource_id)

    def capture(self, custody: TrialFileCustody) -> NotionCaptureSummaryV1:
        if not self._configuration.enabled:
            raise NotionAcquisitionError("Notion connector is disabled")
        try:
            custody.bind_authority(
                TrialCaptureAuthorityV1(
                    tenant_id=self._configuration.tenant_id,
                    source_instance_id=self._configuration.source_instance_id,
                    connector_installation_id=self._configuration.connector_installation_id,
                    installation_generation=self._configuration.installation_generation,
                    configuration_digest=notion_configuration_digest_v1(self._configuration),
                )
            )
        except TrialCustodyConflict as error:
            raise NotionAcquisitionError("Notion capture authority does not match") from error
        identity_response = self._get("/v1/users/me")
        identity = identity_response.payload
        workspace_identity = verify_notion_bot_identity_v1(
            identity,
            expected_workspace_id=self._configuration.expected_workspace_identity,
            authorized_bot_id=self._configuration.authorized_bot_id,
        )
        if workspace_identity != self._configuration.expected_workspace_identity:
            raise NotionAcquisitionError("Notion workspace identity does not match configuration")
        custody.commit_page(
            source_type="notion",
            resource_id="identity",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=identity_response.raw,
        )
        sealed_resources = ["identity"]

        page_ids = sorted(self._configuration.allowed_page_ids)
        if len(page_ids) > self._configuration.limits.max_pages:
            raise NotionAcquisitionError("Notion page bound exceeded")
        block_page_budget = _BoundedCounter(
            self._configuration.limits.max_block_pages,
            "Notion block-page bound exceeded",
        )
        block_budget = _BoundedCounter(
            self._configuration.limits.max_blocks,
            "Notion block bound exceeded",
        )
        claimed_blocks: set[str] = set()
        claim_lock = threading.Lock()

        def capture_page(page_id: str) -> tuple[int, int, tuple[str, ...]]:
            page_response = self._get(f"/v1/pages/{page_id}")
            returned_id = _object_id(page_response.payload.get("id"), "page ID")
            if returned_id != page_id:
                raise NotionAcquisitionError("Notion returned a different page than requested")
            archived = page_response.payload.get("archived", False)
            in_trash = page_response.payload.get("in_trash", False)
            if type(archived) is not bool or type(in_trash) is not bool:
                raise NotionAcquisitionError("Notion returned malformed page lifecycle state")
            custody.commit_page(
                source_type="notion",
                resource_id=f"page:{page_id}",
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=page_response.raw,
            )
            resources = [f"page:{page_id}"]
            if archived or in_trash:
                # Archive metadata is authoritative even when block access has gone.
                # Seal its custody without fetching obsolete/inaccessible bodies.
                return 0, 0, tuple(resources)
            page_block_pages = 0
            page_blocks = 0

            pending: list[tuple[str, int]] = [(page_id, 1)]
            visited: set[str] = set()
            while pending:
                block_id, depth = pending.pop(0)
                if block_id in visited:
                    raise NotionAcquisitionError("Notion block graph contains a cycle")
                visited.add(block_id)
                with claim_lock:
                    if block_id in claimed_blocks:
                        continue
                    claimed_blocks.add(block_id)
                resources.append(f"blocks:{block_id}")
                page_total, pages = self._capture_blocks(custody, block_id=block_id)
                block_page_budget.add(page_total)
                page_block_pages += page_total
                for page in pages:
                    for raw_block in _list(page.get("results"), "block results"):
                        block = _object(raw_block, "block")
                        block_budget.add(1)
                        page_blocks += 1
                        has_children = block.get("has_children")
                        if type(has_children) is not bool:
                            raise NotionAcquisitionError("Notion returned malformed child marker")
                        if has_children:
                            if depth >= self._configuration.limits.max_depth:
                                raise NotionAcquisitionError("Notion block depth bound exceeded")
                            pending.append((_object_id(block.get("id"), "block ID"), depth + 1))
            return page_block_pages, page_blocks, tuple(resources)

        with ThreadPoolExecutor(
            max_workers=min(self._configuration.limits.acquisition_workers, len(page_ids)),
            thread_name_prefix="notion-acquisition",
        ) as pool:
            results = tuple(pool.map(capture_page, page_ids))
        page_count = len(page_ids)
        block_page_count = sum(item[0] for item in results)
        block_count = sum(item[1] for item in results)
        for _, _, resources in results:
            sealed_resources.extend(resources)

        summary = NotionCaptureSummaryV1(
            workspace_identity=workspace_identity,
            pages=page_count,
            block_pages=block_page_count,
            blocks_seen=block_count,
        )
        custody.seal("notion", tuple(sealed_resources))
        return summary


def notion_configuration_digest_v1(configuration: NotionInstallationConfigV1) -> str:
    value = configuration.model_dump(mode="json", exclude={"enabled"})
    if configuration.authorized_bot_id is None:
        value.pop("authorized_bot_id")
    if configuration.limits.acquisition_workers == 1:
        value["limits"].pop("acquisition_workers")
    if configuration.http_limits.minimum_request_interval_milliseconds == 0:
        value["http_limits"].pop("minimum_request_interval_milliseconds")
    value["allowed_page_ids"] = sorted(configuration.allowed_page_ids)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()
