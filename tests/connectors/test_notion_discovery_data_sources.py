"""2025 discovery uses exact parent metadata under the existing total HTTP budget."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion.client import NotionAcquisitionError
from fyralis.connectors.notion.discovery import (
    NotionDiscoveryAuthenticationError,
    NotionDiscoveryClientV1,
    NotionDiscoveryIncompleteError,
)
from fyralis.connectors.notion.types import NotionDiscoveryConfigV1, NotionDiscoveryResultV1

ME = {
    "object": "user",
    "id": "bot-a",
    "bot": {"workspace_id": "workspace-a", "workspace_name": "Company"},
}


def page(identifier="row-a", parent=None):
    return {
        "object": "page",
        "id": identifier,
        "url": f"https://notion.so/{identifier}",
        "parent": parent or {"type": "workspace", "workspace": True},
        "properties": {"title": {"type": "title", "title": [{"plain_text": "A page"}]}},
    }


def source(identifier="ds-a", database_id="database-a", **values):
    return {
        "object": "data_source",
        "id": identifier,
        "parent": {"type": "database_id", "database_id": database_id},
        **values,
    }


def database(identifier="database-a", sources=("ds-a", "ds-b")):
    return {
        "object": "database",
        "id": identifier,
        "title": [{"plain_text": "Projects"}],
        "data_sources": [{"id": item, "name": f"Table {item}"} for item in sources],
    }


def search(*results, more=False, cursor=None):
    return {"object": "list", "results": list(results), "has_more": more, "next_cursor": cursor}


@contextmanager
def api(responses):
    requests = []
    queue = list(responses)

    class Handler(BaseHTTPRequestHandler):
        def respond(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            requests.append(
                (
                    self.command,
                    self.path,
                    self.headers.get("Notion-Version"),
                    None if not body else json.loads(body),
                )
            )
            status, value = (
                queue.pop(0) if queue else (500, {"message": "unexpected extra request"})
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(value).encode())

        do_GET = respond
        do_POST = respond

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


def client(origin, *, maximum=4, version="2025-09-03", attempts=1):
    return NotionDiscoveryClientV1(
        NotionDiscoveryConfigV1(
            base_url=origin,
            notion_version=version,
            max_search_pages=maximum,
            http_limits=SourceHttpLimitsV1(max_attempts=attempts, max_retry_after_seconds=0),
        ),
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic-private-token")),
    )


def test_multiple_data_sources_share_one_database_lookup_and_resolve_search_page_parents():
    row = page(parent={"type": "data_source_id", "data_source_id": "ds-a"})
    first = search(
        source("ds-b"),
        row,
        page("standalone"),
        page("legacy-row", {"type": "database_id", "database_id": "database-a"}),
        more=True,
        cursor="next",
    )
    second = search(
        source("ds-a", url="https://notion.so/table-a"),
        page("nested", {"type": "page_id", "page_id": "standalone"}),
        page("block-parent", {"type": "block_id", "block_id": "block-a"}),
    )
    with api([(200, ME), (200, first), (200, second), (200, database())]) as (origin, requests):
        result = client(origin).discover()
    assert [item.data_source_id for item in result.data_sources] == ["ds-a", "ds-b"]
    assert [item.display_name for item in result.data_sources] == ["Table ds-a", "Table ds-b"]
    assert {item.database_display_name for item in result.data_sources} == {"Projects"}
    assert (
        result.data_sources[0].url == "https://notion.so/table-a"
        and result.data_sources[1].url is None
    )
    pages = {item.page_id: item for item in result.pages}
    assert (pages["row-a"].parent_data_source_id, pages["row-a"].database_id) == (
        "ds-a",
        "database-a",
    )
    assert pages["legacy-row"].database_id == "database-a"
    assert all(
        pages[key].parent_data_source_id is None for key in ("standalone", "nested", "block-parent")
    )
    assert [request[:2] for request in requests] == [
        ("GET", "/v1/users/me"),
        ("POST", "/v1/search"),
        ("POST", "/v1/search"),
        ("GET", "/v1/databases/database-a"),
    ]
    assert all(request[2] == "2025-09-03" for request in requests)
    assert requests[2][3] == {"page_size": 100, "start_cursor": "next"}
    assert "synthetic-private-token" not in result.model_dump_json()


def test_unknown_actual_row_parent_is_retrieved_once_without_querying_rows():
    rows = search(
        page("row-a", {"type": "data_source_id", "data_source_id": "ds-a"}),
        page("row-b", {"type": "data_source_id", "data_source_id": "ds-a"}),
    )
    with api([(200, ME), (200, rows), (200, source()), (200, database())]) as (origin, requests):
        result = client(origin, maximum=3).discover()
    assert len(result.data_sources) == 1
    assert all(item.database_id == "database-a" for item in result.pages)
    assert [request[1] for request in requests] == [
        "/v1/users/me",
        "/v1/search",
        "/v1/data_sources/ds-a",
        "/v1/databases/database-a",
    ]


def test_distinct_database_parents_each_have_one_lookup_and_names_come_from_current_metadata():
    with api(
        [
            (200, ME),
            (200, search(source(), source("ds-b", "database-b"))),
            (200, database()),
            (200, database("database-b", ("ds-b",))),
        ]
    ) as (origin, requests):
        result = client(origin, maximum=3).discover()
    assert [item.database_id for item in result.data_sources] == ["database-a", "database-b"]
    assert sum(request[1].startswith("/v1/databases/") for request in requests) == 2


@pytest.mark.parametrize(
    "fault", ("wrong_database", "missing_title", "missing_child", "duplicate_child", "missing_name")
)
def test_missing_or_conflicting_database_metadata_never_yields_a_completed_picker(fault):
    value = database()
    if fault == "wrong_database":
        value["id"] = "foreign-database"
    if fault == "missing_title":
        del value["title"]
    if fault == "missing_child":
        value["data_sources"] = []
    if fault == "duplicate_child":
        value["data_sources"].append(value["data_sources"][0])
    if fault == "missing_name":
        del value["data_sources"][0]["name"]
    with (
        api([(200, ME), (200, search(source())), (200, value)]) as (origin, requests),
        pytest.raises(NotionAcquisitionError),
    ):
        client(origin).discover()
    assert len(requests) == 3


def test_missing_parent_identity_rejects_without_speculative_lookups():
    value = source()
    del value["parent"]
    with (
        api([(200, ME), (200, search(value))]) as (origin, requests),
        pytest.raises(NotionAcquisitionError, match="parent"),
    ):
        client(origin).discover()
    assert len(requests) == 2


def test_row_parent_hint_cannot_override_the_actual_data_source_parent():
    row = page(
        parent={"type": "data_source_id", "data_source_id": "ds-a", "database_id": "foreign"}
    )
    with (
        api([(200, ME), (200, search(row, source()))]) as (origin, requests),
        pytest.raises(NotionAcquisitionError, match="parent changed"),
    ):
        client(origin).discover()
    assert len(requests) == 2


@pytest.mark.parametrize("attempts", (1, 2))
def test_metadata_lookups_and_transport_retries_share_existing_total_request_ceiling(attempts):
    responses = [(200, ME)]
    if attempts == 2:
        responses.append((500, {}))
    responses.append((200, search(source())))
    with (
        api(responses) as (origin, requests),
        pytest.raises(NotionDiscoveryIncompleteError, match="existing request/response"),
    ):
        client(origin, maximum=attempts, attempts=attempts).discover()
    assert len(requests) == attempts + 1
    assert not any(request[1].startswith("/v1/databases/") for request in requests)


def test_exhausted_search_pagination_never_spends_more_budget_on_parent_lookups():
    with (
        api(
            [
                (200, ME),
                (200, search(source(), more=True, cursor="a")),
                (200, search(source("ds-b"), more=True, cursor="b")),
            ]
        ) as (origin, requests),
        pytest.raises(NotionDiscoveryIncompleteError, match="search page bound"),
    ):
        client(origin, maximum=2).discover()
    assert len(requests) == 3


@pytest.mark.parametrize("status", (403, 404))
def test_inaccessible_database_metadata_is_uncertainty_without_body_or_secret_in_error(status):
    with (
        api(
            [(200, ME), (200, search(source())), (status, {"message": "provider-sensitive-body"})]
        ) as (origin, _requests),
        pytest.raises(NotionDiscoveryIncompleteError) as failure,
    ):
        client(origin).discover()
    assert "provider-sensitive-body" not in str(failure.value)
    assert "synthetic-private-token" not in str(failure.value)
    assert "authorization is retained" in str(failure.value)


def test_terminal_authentication_denial_keeps_existing_typed_reconnect_control():
    with (
        api([(401, {"message": "sensitive"})]) as (origin, requests),
        pytest.raises(NotionDiscoveryAuthenticationError),
    ):
        client(origin).discover()
    assert len(requests) == 1


def test_legacy_discovery_result_json_still_decodes_without_new_fields():
    result = NotionDiscoveryResultV1.model_validate(
        {
            "workspace_identity": "workspace-a",
            "workspace_name": None,
            "pages": (
                {"page_id": "legacy", "display_name": "Legacy", "url": "https://notion.so/legacy"},
            ),
        },
        strict=True,
    )
    assert result.data_sources == ()
    assert result.pages[0].database_id is None and result.pages[0].parent_data_source_id is None


def test_explicit_containing_database_for_nested_data_source_parent_needs_no_parent_source_get():
    value = source()
    value["parent"] = {
        "type": "data_source_id",
        "data_source_id": "external-parent",
        "database_id": "database-a",
    }
    with api([(200, ME), (200, search(value)), (200, database())]) as (origin, requests):
        result = client(origin).discover()
    assert result.data_sources[0].database_id == "database-a"
    assert not any(request[1].startswith("/v1/data_sources/") for request in requests)


@pytest.mark.parametrize("fault", ("repeated_cursor", "inconsistent_cursor", "oversized"))
def test_new_discovery_search_boundaries_fail_before_parent_expansion(fault):
    first = search(source(), more=True, cursor="next")
    responses = [(200, ME), (200, first)]
    if fault == "repeated_cursor":
        responses.append((200, search(source("ds-b"), more=True, cursor="next")))
    if fault == "inconsistent_cursor":
        first["next_cursor"] = None
    if fault == "oversized":
        first["results"] = [source(f"ds-{i}") for i in range(101)]
    with (
        api(responses) as (origin, requests),
        pytest.raises(NotionAcquisitionError),
    ):
        client(origin).discover()
    assert not any(request[1].startswith("/v1/databases/") for request in requests)


def test_explicit_fresh_discovery_can_correct_incomplete_window_with_same_sources_and_budget():
    with (
        api(
            [
                (200, ME),
                (200, search(source(), more=True, cursor="next")),
                (200, search(source("ds-b"))),
            ]
        ) as (origin, failed_requests),
        pytest.raises(NotionDiscoveryIncompleteError),
    ):
        client(origin, maximum=2).discover()
    # Search indexing/pagination can change. A fresh explicit refresh succeeds only when
    # its current window and required metadata fit the same ceiling; no old partial result wins.
    with api([(200, ME), (200, search(source(), source("ds-b"))), (200, database())]) as (
        origin,
        corrected_requests,
    ):
        corrected = client(origin, maximum=2).discover()
    assert len(failed_requests) == len(corrected_requests) == 3
    assert [item.data_source_id for item in corrected.data_sources] == ["ds-a", "ds-b"]


def test_uuid_forms_are_canonical_before_matching_actual_parent_and_database_child_ids():
    source_id = "123456781234123412341234567890ab"
    source_canonical = "12345678-1234-1234-1234-1234567890ab"
    database_id = "012345678901234567890123456789ab"
    database_canonical = "01234567-8901-2345-6789-0123456789ab"
    row = page(parent={"type": "data_source_id", "data_source_id": source_canonical})
    with api(
        [
            (200, ME),
            (200, search(source(source_id, database_id), row)),
            (200, database(database_id, (source_canonical,))),
        ]
    ) as (origin, requests):
        result = client(origin, maximum=2).discover()
    assert result.data_sources[0].data_source_id == source_canonical
    assert result.data_sources[0].database_id == result.pages[0].database_id == database_canonical
    assert requests[-1][1] == f"/v1/databases/{database_canonical}"
