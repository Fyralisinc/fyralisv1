import unicodedata
import uuid

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

from .client import NotionAcquisitionError, _list, _object, _object_id, _string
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


def _data_source_title(data_source: dict[str, object]) -> str:
    fragments = _list(data_source.get("title"), "data-source title")
    parts: list[str] = []
    for raw_fragment in fragments:
        fragment = _object(raw_fragment, "data-source title fragment")
        plain_text = fragment.get("plain_text")
        if type(plain_text) is not str:
            raise NotionAcquisitionError("Notion returned malformed data-source title")
        parts.append(plain_text)
    title = unicodedata.normalize("NFC", "".join(parts)).strip()
    return title[:1024] if title else "Untitled Notion data source"


class NotionDiscoveryClientV1:
    def __init__(
        self,
        configuration: NotionDiscoveryConfigV1,
        credential: SourceRuntimeCredentialV1,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            limits=configuration.http_limits,
            default_headers={"Notion-Version": configuration.notion_version},
            request_budget=configuration.max_search_pages + 1,
        )

    def discover(self) -> NotionDiscoveryResultV1:
        try:
            identity = self._http.get("/v1/users/me").payload
            bot = _object(identity.get("bot"), "bot identity")
            workspace_value = bot.get("workspace_id", bot.get("workspace_name"))
            workspace_identity = _string(workspace_value, "workspace identity")
            workspace_name_value = bot.get("workspace_name")
            workspace_name = (
                _string(workspace_name_value, "workspace name")
                if isinstance(workspace_name_value, str) and workspace_name_value.strip()
                else None
            )
            pages: dict[str, NotionDiscoveredPageV1] = {}
            data_sources: dict[str, NotionDiscoveredDataSourceV1] = {}
            cursor: str | None = None
            seen: set[str] = set()
            for _ in range(self._configuration.max_search_pages):
                request: dict[str, object] = {"page_size": self._configuration.page_size}
                if cursor is not None:
                    request["start_cursor"] = cursor
                payload = self._http.post_json("/v1/search", request).payload
                for raw in _list(payload.get("results"), "search results"):
                    item = _object(raw, "search result")
                    object_type = item.get("object")
                    if object_type not in {"page", "data_source"}:
                        continue
                    object_id = _canonical_page_id(item.get("id"))
                    if object_type == "page":
                        if object_id in pages:
                            raise NotionAcquisitionError("Notion repeated a page during discovery")
                        pages[object_id] = NotionDiscoveredPageV1(
                            page_id=object_id,
                            display_name=_page_title(item),
                            url=_string(item.get("url"), "page URL"),
                        )
                    else:
                        if object_id in data_sources:
                            raise NotionAcquisitionError(
                                "Notion repeated a data source during discovery"
                            )
                        data_sources[object_id] = NotionDiscoveredDataSourceV1(
                            data_source_id=object_id,
                            display_name=_data_source_title(item),
                            url=_string(item.get("url"), "data-source URL"),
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
                raise NotionAcquisitionError("Notion search page bound exceeded")
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise NotionAcquisitionError(str(error)) from error
        return NotionDiscoveryResultV1(
            workspace_identity=workspace_identity,
            workspace_name=workspace_name,
            pages=tuple(pages[key] for key in sorted(pages)),
            data_sources=tuple(data_sources[key] for key in sorted(data_sources)),
        )
