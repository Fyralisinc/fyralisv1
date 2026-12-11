"""One login, one read and one explicit logout, with no redirects, refreshes or implicit retries.

Protocol facts: SAP Service Layer guide 1.29 (2026-07-27), sections 3.1,
3.6 and 5: B1SESSION required, ROUTEID optional; v1/v2 are OData v3/v4;
Prefer odata.maxpagesize=0 disables paging (never used here). ETags are
opaque concurrency tokens, not ordered watermarks. SQL support starts at
10.0 PL01; HANA/SQL configuration here is API-shaped, not release certification.
https://help.sap.com/doc/fc2f5477516c404c8bf9ad1315a17238/10.0/en-US/Working_with_SAP_Business_One_Service_Layer.pdf

Only ordered resource snapshots are supported. No deletion, access history or
stable completeness under concurrent source mutation is inferred.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import ssl
import time
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal, DecimalException
from http.cookies import CookieError, SimpleCookie
from typing import Any, cast
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from .resource_catalog import resource_key_values, resource_spec
from .types import (
    FINAL_CURSOR,
    SapB1BoundsV1,
    SapB1ConfigV1,
    SapB1CredentialsV1,
    SapB1Failure,
    SapB1PageV1,
)

_DEFAULT_BOUNDS = SapB1BoundsV1()
_PAYMENT_FIELDS = (
    "DocEntry",
    "DocNum",
    "CardCode",
    "DocDate",
    "DocCurrency",
    "Cancelled",
    "PaymentInvoices",
)
_PAYMENT_SELECT = ",".join(_PAYMENT_FIELDS)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _constant(_: str) -> Any:
    raise ValueError()


def _float(value: str) -> Decimal:
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError()
    return result


def _json(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_constant,
            parse_float=_float,
        )
    except (ValueError, UnicodeError, RecursionError, DecimalException):
        raise SapB1Failure("malformed_response") from None


def _url(config: SapB1ConfigV1, cursor: str, bounds: SapB1BoundsV1) -> str:
    root = config.service_root
    spec = resource_spec(config.resource)
    if not spec.service_layer_collection:
        raise SapB1Failure("resource_collection_unsupported")
    key = spec.order_by
    query_scope = {"$orderby": key}
    if config.resource == "IncomingPayments":
        # Read invoice applications without retrieving account, check, or card details.
        query_scope["$select"] = _PAYMENT_SELECT
    if cursor == "":
        return root + "/" + config.resource + "?" + urlencode(query_scope)
    if (
        len(cursor) > 4096
        or cursor == FINAL_CURSOR
        or "#" in cursor
        or "\\" in cursor
        or any(ord(c) <= 32 or ord(c) == 127 for c in cursor)
    ):
        raise SapB1Failure("invalid_continuation")
    original = urlsplit(cursor)
    # Reject encoded paths and dot segments before urljoin can erase traversal.
    if (
        "%" in original.path
        or any(p in (".", "..") for p in original.path.split("/"))
        or original.username is not None
        or original.password is not None
        or original.fragment
    ):
        raise SapB1Failure("invalid_continuation")
    target = urlsplit(urljoin(root + "/", cursor))
    approved = urlsplit(root)
    if (
        target.scheme != approved.scheme
        or target.netloc != approved.netloc
        or target.path != approved.path + "/" + config.resource
        or target.fragment
    ):
        raise SapB1Failure("invalid_continuation")
    try:
        pairs = parse_qsl(target.query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise SapB1Failure("invalid_continuation") from None
    query = dict(pairs)
    if (
        len(query) != len(pairs)
        or set(query) - (query_scope.keys() | {"$skip", "$top"})
        or any(query.get(name) != value for name, value in query_scope.items())
        or "$skip" not in query
        or not query["$skip"].isascii()
        or not query["$skip"].isdigit()
        or len(query["$skip"]) > 12
        or (
            "$top" in query
            and (
                not query["$top"].isascii()
                or not query["$top"].isdigit()
                or not 1 <= int(query["$top"]) <= bounds.max_records
            )
        )
    ):
        raise SapB1Failure("invalid_continuation")
    return urlunsplit(target)


def decode_page(
    config: SapB1ConfigV1,
    raw_response: bytes,
    bounds: SapB1BoundsV1 = _DEFAULT_BOUNDS,
    *,
    physical_contacts: int = 0,
    login_contacts: int = 0,
    read_contacts: int = 0,
    logout_contacts: int = 0,
) -> SapB1PageV1:
    """Credential-free exact-byte decoding for raw replay."""
    if len(raw_response) > bounds.max_response_bytes:
        raise SapB1Failure("payload_limit")
    body = _json(raw_response)
    if not isinstance(body, dict) or not isinstance(body.get("value"), list):
        raise SapB1Failure("malformed_response")
    records = body["value"]
    if len(records) > bounds.max_records:
        raise SapB1Failure("record_limit")
    spec = resource_spec(config.resource)
    if not spec.service_layer_collection:
        raise SapB1Failure("resource_collection_unsupported")
    previous: tuple[str | int, ...] | None = None
    for record in records:
        if not isinstance(record, dict):
            raise SapB1Failure("malformed_response")
        if config.resource == "IncomingPayments":
            applications = record.get("PaymentInvoices")
            if (
                not isinstance(applications, list)
                or any(not isinstance(application, dict) for application in applications)
                or any(
                    field not in _PAYMENT_FIELDS and not field.startswith(("odata.", "@odata."))
                    for field in record
                )
            ):
                raise SapB1Failure("malformed_response")
        try:
            identifier = resource_key_values(config.resource, record)
        except ValueError:
            raise SapB1Failure("invalid_record_order") from None
        if previous is not None and identifier <= previous:
            raise SapB1Failure("invalid_record_order")
        previous = identifier
    next_key = "@odata.nextLink" if config.service_root.endswith("/v2") else "odata.nextLink"
    other_key = "odata.nextLink" if next_key.startswith("@") else "@odata.nextLink"
    if other_key in body:
        raise SapB1Failure("malformed_response")
    if next_key in body:
        link = body[next_key]
        if not isinstance(link, str) or not link or not records:
            raise SapB1Failure("invalid_continuation")
        cursor = _url(config, link, bounds)
    else:
        cursor = FINAL_CURSOR
    return SapB1PageV1(
        raw_response,
        hashlib.sha256(raw_response).hexdigest(),
        tuple(records),
        cursor,
        cursor == FINAL_CURSOR,
        physical_contacts,
        login_contacts,
        read_contacts,
        logout_contacts,
    )


def _request(
    url: str,
    method: str,
    payload: bytes | None,
    headers: dict[str, str],
    connection: http.client.HTTPSConnection,
    bounds: SapB1BoundsV1,
    *,
    logout: bool = False,
    binary: bool = False,
) -> tuple[bytes, list[tuple[str, str]]]:
    parsed = urlsplit(url)
    started = time.monotonic()
    try:
        connection.timeout = bounds.timeout_seconds
        if connection.sock is not None:
            connection.sock.settimeout(bounds.timeout_seconds)
        connection.request(
            method,
            parsed.path + ("?" + parsed.query if parsed.query else ""),
            body=payload,
            headers=headers,
        )
        response = connection.getresponse()
        length = response.getheader("Content-Length")
        if length is not None and (not length.isdigit() or int(length) > bounds.max_response_bytes):
            connection.close()
            raise SapB1Failure("payload_limit")
        chunks: list[bytes] = []
        total = 0
        while total <= bounds.max_response_bytes:
            remaining = bounds.timeout_seconds - (time.monotonic() - started)
            if remaining <= 0:
                connection.close()
                raise SapB1Failure("timeout")
            if connection.sock is not None:
                connection.sock.settimeout(remaining)
            chunk = response.read1(min(8192, bounds.max_response_bytes + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        raw = b"".join(chunks)
        if len(raw) > bounds.max_response_bytes:
            connection.close()
            raise SapB1Failure("payload_limit")
        if response.status in (401, 403):
            raise SapB1Failure(
                "session_expired"
                if method == "GET" and response.status == 401
                else "authorization_denied"
            )
        if response.status == 429:
            delay = response.getheader("Retry-After", "")
            retry = (
                min(int(delay), 86400)
                if delay.isascii() and delay.isdigit() and len(delay) <= 8
                else None
            )
            raise SapB1Failure("rate_limited", retry)
        if response.status >= 500:
            raise SapB1Failure("unavailable")
        if response.status != (204 if logout else 200):
            raise SapB1Failure(
                "redirect_denied" if 300 <= response.status < 400 else "request_denied"
            )
        if response.getheader("Content-Encoding", "identity").lower() != "identity":
            raise SapB1Failure("compression_unsupported")
        if (
            not logout
            and not binary
            and response.getheader("Content-Type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            raise SapB1Failure("malformed_response")
        if logout and raw:
            raise SapB1Failure("malformed_response")
        return raw, response.getheaders()
    except SapB1Failure:
        raise
    except TimeoutError:
        connection.close()
        raise SapB1Failure("timeout") from None
    except (OSError, http.client.HTTPException, ValueError):
        connection.close()
        raise SapB1Failure("transport_failure") from None


def _no_authority_check() -> None:
    pass


def _authenticated_read(
    config: SapB1ConfigV1,
    cursor_before: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    ssl_context: ssl.SSLContext,
    bounds: SapB1BoundsV1 = _DEFAULT_BOUNDS,
    *,
    check_authority: Callable[[], None],
    url: str,
    decode: Callable[[bytes], Any],
    binary: bool = False,
) -> Any:
    """One authenticated bounded same-root operation; targets are constructed by callers."""
    if ssl_context.verify_mode != ssl.CERT_REQUIRED or not ssl_context.check_hostname:
        raise SapB1Failure("tls_verification_required")
    if bounds.max_physical_contacts < 3:
        raise SapB1Failure("contact_budget")
    check_authority()
    try:
        credentials = resolve_credential(config.credential_ref)
    except Exception:
        raise SapB1Failure("credential_unavailable") from None
    check_authority()
    if (
        not isinstance(credentials, SapB1CredentialsV1)
        or credentials.company_db != config.company_db
        or not credentials.user_name
        or not credentials.password
    ):
        raise SapB1Failure("credential_scope_mismatch")
    payload = json.dumps(
        {
            "CompanyDB": credentials.company_db,
            "UserName": credentials.user_name,
            "Password": credentials.password,
        },
        ensure_ascii=True,
    ).encode()
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "identity",
        "Content-Type": "application/json",
    }
    root = urlsplit(config.service_root)
    connection = http.client.HTTPSConnection(
        cast(str, root.hostname),
        root.port or 443,
        context=ssl_context,
        timeout=bounds.timeout_seconds,
    )
    session_headers: dict[str, str] | None = None
    failure: Exception | None = None
    page: SapB1PageV1 | None = None
    cleanup_required = False
    login_contacts = read_contacts = logout_contacts = 0
    try:
        check_authority()
        login_contacts += 1
        raw_login, response_headers = _request(
            config.service_root + "/Login", "POST", payload, headers, connection, bounds
        )
        cookies: dict[str, str] = {}
        try:
            for name, value in response_headers:
                if name.lower() == "set-cookie":
                    parsed: SimpleCookie = SimpleCookie()
                    parsed.load(value)
                    for cookie_name in ("B1SESSION", "ROUTEID"):
                        if cookie_name in parsed:
                            if cookie_name in cookies:
                                raise SapB1Failure("invalid_session")
                            cookie_value = parsed[cookie_name].value
                            if not cookie_value or any(
                                c
                                not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
                                for c in cookie_value
                            ):
                                raise SapB1Failure("invalid_session")
                            cookies[cookie_name] = cookie_value
        except CookieError:
            raise SapB1Failure("invalid_session") from None
        if "B1SESSION" not in cookies:
            raise SapB1Failure("invalid_session")
        session_headers = {**headers, "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items())}
        _json(raw_login)
        check_authority()
        read_contacts += 1
        raw, _ = _request(
            url,
            "GET",
            None,
            (
                {**session_headers, "Accept": "*/*"}
                if binary
                else {**session_headers, "Prefer": f"odata.maxpagesize={bounds.max_records}"}
            ),
            connection,
            bounds,
            **({"binary": True} if binary else {}),
        )
        page = decode(raw)
        if not binary:
            _validate_page_progress(url, page)
        if binary:
            check_authority()
        # Original bytes require post-read authorization before returning content.
    except Exception as error:
        failure = error
        raise
    finally:
        try:
            if session_headers is not None:
                try:
                    check_authority()
                    logout_contacts += 1
                    _request(
                        config.service_root + "/Logout",
                        "POST",
                        None,
                        session_headers,
                        connection,
                        bounds,
                        logout=True,
                    )
                except Exception:
                    if failure is None:
                        cleanup_required = True
        finally:
            connection.close()

    assert page is not None
    return replace(
        page,
        session_cleanup_required=cleanup_required,
        physical_contacts=login_contacts + read_contacts + logout_contacts,
        login_contacts=login_contacts,
        read_contacts=read_contacts,
        logout_contacts=logout_contacts,
    )


def _validate_page_progress(url: str, page: SapB1PageV1) -> None:
    before_skip = int(dict(parse_qsl(urlsplit(url).query)).get("$skip", "0"))
    after_skip = (
        int(dict(parse_qsl(urlsplit(page.cursor_after).query)).get("$skip", "0"))
        if not page.cycle_complete
        else None
    )
    if after_skip is not None and after_skip != before_skip + len(page.records):
        raise SapB1Failure("invalid_continuation")


def read_page(
    config: SapB1ConfigV1,
    cursor_before: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    ssl_context: ssl.SSLContext,
    bounds: SapB1BoundsV1 = _DEFAULT_BOUNDS,
    *,
    check_authority: Callable[[], None] = _no_authority_check,
) -> SapB1PageV1:
    """Perform exactly one CompanyDB login and at most one resource GET."""
    return cast(
        SapB1PageV1,
        _authenticated_read(
            config,
            cursor_before,
            resolve_credential,
            ssl_context,
            bounds,
            check_authority=check_authority,
            url=_url(config, cursor_before, bounds),
            decode=lambda raw: decode_page(config, raw, bounds),
        ),
    )
