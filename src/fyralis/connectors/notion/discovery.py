import unicodedata
import uuid
from collections.abc import Callable

from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

from .client import (
    NotionAcquisitionError,
    _list,
    _object,
    _object_id,
    _string,
    verify_notion_bot_identity_v1,
)
from .types import (
    NotionDiscoveredDataSourceV1,
    NotionDiscoveredPageV1,
    NotionDiscoveryConfigV1,
    NotionDiscoveryResultV1,
)


def _canonical_page_id(value: object) -> str:
    page_id = _object_id(value, "page ID")
    compact = page_id.replace("-", "")
    if len(compact) == 32:
        try:
            return str(uuid.UUID(hex=compact))
        except ValueError:
            pass
    return page_id


def _page_title(page: dict[str, object]) -> str:
    properties = page.get("properties", {})
    if type(properties) is not dict:
        raise NotionAcquisitionError("Notion returned malformed page properties")
    for raw_property in properties.values():
        if type(raw_property) is not dict or raw_property.get("type") != "title":
            continue
        fragments = _list(raw_property.get("title"), "page title")
        parts: list[str] = []
        for raw_fragment in fragments:
            fragment = _object(raw_fragment, "page title fragment")
            plain_text = fragment.get("plain_text")
            if type(plain_text) is not str:
                raise NotionAcquisitionError("Notion returned malformed page title")
            parts.append(plain_text)
        title = unicodedata.normalize("NFC", "".join(parts)).strip()
        if title:
            return title[:1024]
    return "Untitled Notion page"


def _rich_title(value: object) -> str:
    parts = []
    for item in _list(value, "database title"):
        text = _object(item, "database title fragment").get("plain_text")
        if type(text) is not str:
            raise NotionAcquisitionError("Notion returned malformed database title")
        parts.append(text)
    return unicodedata.normalize("NFC", "".join(parts)).strip()[:1024] or "Untitled Notion database"


def _page_parent(page: dict[str, object]) -> tuple[str | None, str | None]:
    parent = _object(page.get("parent"), "page parent")
    kind = parent.get("type")
    if kind == "data_source_id":
        source_id = _canonical_page_id(parent.get("data_source_id"))
        database_id = parent.get("database_id")
        return source_id, None if database_id is None else _canonical_page_id(database_id)
    if kind == "database_id":
        return None, _canonical_page_id(parent.get("database_id"))
    if kind in {"page_id", "block_id"}:
        _canonical_page_id(parent.get(kind))
        return None, None
    if kind == "workspace" and parent.get("workspace") is True:
        return None, None
    raise NotionAcquisitionError("Notion page parent is unavailable; refresh discovery")


def _data_source_database(item: dict[str, object]) -> str:
    parent = _object(item.get("parent"), "data-source parent")
    if parent.get("type") not in {"database_id", "data_source_id"}:
        raise NotionAcquisitionError("Notion data-source database parent is unavailable")
    if parent.get("type") == "data_source_id":
        _canonical_page_id(parent.get("data_source_id"))
    return _canonical_page_id(parent.get("database_id"))


class NotionDiscoveryIncompleteError(NotionAcquisitionError):
    """No complete picker result was produced inside the existing transport/request bounds."""


class NotionDiscoveryAuthenticationError(NotionAcquisitionError):
    """A terminal HTTP credential denial, without provider body or token material."""


class NotionDiscoveryClientV1:
    def __init__(
        self,
        configuration: NotionDiscoveryConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
            default_headers={"Notion-Version": configuration.notion_version},
            request_budget=configuration.max_search_pages + 1,
        )

    def discover(self) -> NotionDiscoveryResultV1:
        try:
            identity = self._http.get("/v1/users/me").payload
            bot = _object(identity.get("bot"), "bot identity")
            workspace_identity = verify_notion_bot_identity_v1(
                identity,
                expected_workspace_id=self._configuration.expected_workspace_id,
                authorized_bot_id=self._configuration.authorized_bot_id,
            )
            workspace_name_value = bot.get("workspace_name")
            workspace_name = (
                _string(workspace_name_value, "workspace name")
                if isinstance(workspace_name_value, str) and workspace_name_value.strip()
                else None
            )
            pages: dict[str, NotionDiscoveredPageV1] = {}
            data_source_payloads: dict[str, dict[str, object]] = {}
            expanded = self._configuration.notion_version == "2025-09-03"
            cursor: str | None = None
            seen: set[str] = set()
            for _ in range(self._configuration.max_search_pages):
                request: dict[str, object] = {"page_size": self._configuration.page_size}
                if cursor is not None:
                    request["start_cursor"] = cursor
                payload = self._http.post_json("/v1/search", request).payload
                results = _list(payload.get("results"), "search results")
                if expanded and (
                    payload.get("object") != "list" or len(results) > self._configuration.page_size
                ):
                    raise NotionAcquisitionError(
                        "Notion returned an invalid or oversized search page"
                    )
                for raw in results:
                    item = _object(raw, "search result")
                    if expanded and item.get("object") == "data_source":
                        source_id = _canonical_page_id(item.get("id"))
                        if source_id in data_source_payloads:
                            raise NotionAcquisitionError(
                                "Notion repeated a data source during discovery"
                            )
                        _data_source_database(item)
                        data_source_payloads[source_id] = item
                        continue
                    if item.get("object") != "page":
                        continue
                    page_id = _canonical_page_id(item.get("id"))
                    if page_id in pages:
                        raise NotionAcquisitionError("Notion repeated a page during discovery")
                    parent_source, database_id = _page_parent(item) if expanded else (None, None)
                    pages[page_id] = NotionDiscoveredPageV1(
                        page_id=page_id,
                        display_name=_page_title(item),
                        url=_string(item.get("url"), "page URL"),
                        parent_data_source_id=parent_source,
                        database_id=database_id,
                    )
                has_more = payload.get("has_more")
                if type(has_more) is not bool:
                    raise NotionAcquisitionError("Notion returned malformed pagination")
                raw_cursor = payload.get("next_cursor")
                cursor = None if raw_cursor is None else _string(raw_cursor, "pagination cursor")
                if has_more != (cursor is not None):
                    raise NotionAcquisitionError("Notion returned inconsistent pagination")
                if cursor is None:
                    break
                if cursor in seen:
                    raise NotionAcquisitionError("Notion repeated a pagination cursor")
                seen.add(cursor)
            else:
                if not expanded:
                    raise NotionAcquisitionError("Notion search page bound exceeded")
                raise NotionDiscoveryIncompleteError(
                    "Notion discovery reached its search page bound. Narrow the shared resources "
                    "and refresh discovery; no complete picker result was produced."
                )
            data_sources = (
                self._expand_data_sources(pages, data_source_payloads) if expanded else ()
            )
        except SourceAuthenticationError as error:
            raise NotionDiscoveryAuthenticationError(
                "Notion credential requires administrator reconnect"
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            if self._configuration.notion_version == "2025-09-03":
                raise NotionDiscoveryIncompleteError(
                    "Notion discovery did not complete within the existing request/response "
                    "limits or the parent metadata was unavailable. Check sharing, narrow the "
                    "resources and refresh discovery; authorization is retained."
                ) from error
            raise NotionAcquisitionError(str(error)) from error
        return NotionDiscoveryResultV1(
            authorized_bot_id=self._configuration.authorized_bot_id,
            workspace_identity=workspace_identity,
            workspace_name=workspace_name,
            pages=tuple(pages[key] for key in sorted(pages)),
            data_sources=data_sources,
        )

    def _expand_data_sources(
        self,
        pages: dict[str, NotionDiscoveredPageV1],
        sources: dict[str, dict[str, object]],
    ) -> tuple[NotionDiscoveredDataSourceV1, ...]:
        # Search can omit a row's parent. Resolve only such actual referenced parents;
        # never issue a row query or treat a database ID as an interchangeable source ID.
        for page_id, page in tuple(pages.items()):
            source_id = page.parent_data_source_id
            if source_id is None:
                continue
            if source_id not in sources:
                item = self._http.get(f"/v1/data_sources/{source_id}").payload
                if (
                    item.get("object") != "data_source"
                    or _canonical_page_id(item.get("id")) != source_id
                ):
                    raise NotionAcquisitionError(
                        "Notion returned a different row parent data source"
                    )
                sources[source_id] = item
            database_id = _data_source_database(sources[source_id])
            if page.database_id is not None and page.database_id != database_id:
                raise NotionAcquisitionError(
                    "Notion row database parent changed; refresh discovery"
                )
            pages[page_id] = page.model_copy(update={"database_id": database_id})

        databases: dict[str, tuple[str, dict[str, str]]] = {}
        result = []
        for source_id in sorted(sources):
            item = sources[source_id]
            database_id = _data_source_database(item)
            if database_id not in databases:
                database = self._http.get(f"/v1/databases/{database_id}").payload
                if (
                    database.get("object") != "database"
                    or _canonical_page_id(database.get("id")) != database_id
                ):
                    raise NotionAcquisitionError("Notion returned a different parent database")
                names = {}
                for child in _list(database.get("data_sources"), "database data sources"):
                    value = _object(child, "database data source")
                    child_id = _canonical_page_id(value.get("id"))
                    if child_id in names:
                        raise NotionAcquisitionError("Notion repeated a database child data source")
                    names[child_id] = unicodedata.normalize(
                        "NFC", _string(value.get("name"), "data-source name")
                    )[:1024]
                databases[database_id] = _rich_title(database.get("title")), names
            title, names = databases[database_id]
            if source_id not in names:
                raise NotionAcquisitionError(
                    "Notion database no longer lists this data source; refresh discovery"
                )
            url = item.get("url")
            result.append(
                NotionDiscoveredDataSourceV1(
                    data_source_id=source_id,
                    database_id=database_id,
                    database_display_name=title,
                    display_name=names[source_id],
                    url=None if url is None else _string(url, "data-source URL"),
                )
            )
        return tuple(result)
