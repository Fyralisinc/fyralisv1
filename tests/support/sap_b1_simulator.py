"""Independent, fabricated SAP B1 Service Layer HTTPS protocol witness.

Based on SAP's Working with SAP Business One Service Layer v1.29 sections
3.1 and 3.6. This is not an SAP implementation or engine certification.
No production connector or normalizer is imported here.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import ssl
import threading
import time
from contextlib import suppress
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

FIXTURE_ROOT = Path(__file__).parents[1] / "connectors/fixtures/sap_b1/v1"
COMPANIES = ("FIXTURE_ALPHA", "FIXTURE_BETA")
RESOURCE_KEYS = {
    "Items": "ItemCode",
    "BusinessPartners": "CardCode",
    "Orders": "DocEntry",
    "Invoices": "DocEntry",
}
FAULTS = {
    None,
    "expired",
    "denied",
    "rate_limit",
    "outage",
    "timeout",
    "malformed",
    "oversize",
    "foreign_nextlink",
    "schema",
    "mutable_paging",
    "redirect",
    "duplicate_json",
    "nonfinite",
    "compressed",
    "logout_failure",
}


def fixture_records(company_db: str, resource: str) -> list[dict]:
    return json.loads((FIXTURE_ROOT / "records.json").read_bytes())[company_db][resource]


def fixture_credentials(company_db: str = COMPANIES[0]) -> dict[str, str]:
    if company_db not in COMPANIES:
        raise ValueError("unknown fabricated company")
    return {
        "CompanyDB": company_db,
        "UserName": "fixture_reader",
        "Password": f"fabricated-only-{company_db}",
    }


def encode_page(
    records: list[dict],
    resource: str,
    service_path: str,
    skip: int,
    page_size: int,
    top: int | None = None,
) -> bytes:
    """Independent stable wire producer; $top is an optional total-result limit."""
    end = min(len(records), top) if top is not None else len(records)
    selected = records[skip : min(skip + page_size, end)]
    body: dict = {"value": selected}
    if skip + len(selected) < end:
        query = {"$orderby": RESOURCE_KEYS[resource], "$skip": str(skip + len(selected))}
        if top is not None:
            query["$top"] = str(top)
        annotation = "@odata.nextLink" if service_path.endswith("/v2") else "odata.nextLink"
        body[annotation] = f"{resource}?{urlencode(query)}"
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


class SapB1Simulator:
    """Strict loopback TLS server; SSLContext and trust are owned by the caller.

    Set ``fault`` before a request, then clear it for explicit correction. Contacts
    retain only method, known operation, status and ordinal, never payload/cookies.
    Optional ``max_contacts`` bounds retained history; ``contact_count`` stays cumulative.
    """

    def __init__(
        self,
        ssl_context: ssl.SSLContext,
        *,
        service_path: str = "/proxy/b1s/v1",
        fault: str | None = None,
        route_cookie: bool = True,
        timeout_seconds: float = 2.2,
        session_limit: int = 8,
        logout_failure: bool = False,
        max_contacts: int | None = None,
    ):
        if not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)*/b1s/v[12]", service_path):
            raise ValueError("invalid Service Layer path")
        if fault not in FAULTS:
            raise ValueError("unknown simulator fault")
        if not 1 <= session_limit <= 64:
            raise ValueError("invalid finite session limit")
        if max_contacts is not None and max_contacts < 1:
            raise ValueError("invalid contact history limit")
        self.session_limit = session_limit
        self._session_sequence = 0
        self.ssl_context = ssl_context
        self.service_path = service_path
        self.fault = fault
        self.logout_failure = logout_failure
        self.route_cookie = route_cookie
        self.timeout_seconds = timeout_seconds
        self.contacts: list[dict] = []
        self.contact_count = 0
        self.max_contacts = max_contacts
        self._contact_lock = threading.Lock()
        self._sessions: dict[str, str] = {}
        self._server = None
        self._thread = None
        self.service_root = ""
        self.endpoint = ""
        self._records = {c: {r: fixture_records(c, r) for r in RESOURCE_KEYS} for c in COMPANIES}

    @property
    def active_sessions(self) -> int:
        return len(self._sessions)

    @staticmethod
    def credentials(company_db: str = COMPANIES[0]) -> dict[str, str]:
        return fixture_credentials(company_db)

    def records(self, company_db: str, resource: str) -> list[dict]:
        return copy.deepcopy(self._records[company_db][resource])

    def replace_records(self, company_db: str, resource: str, records: list[dict]) -> None:
        """Explicit local fixture mutation between bounded scans; never a SAP write API."""
        if company_db not in COMPANIES or resource not in RESOURCE_KEYS:
            raise ValueError("unknown fabricated resource")
        key = RESOURCE_KEYS[resource]
        if any(key not in row for row in records):
            raise ValueError("fabricated records require their resource key")
        if len({row[key] for row in records}) != len(records):
            raise ValueError("duplicate fabricated resource key")
        json.dumps(records, allow_nan=False)
        self._records[company_db][resource] = copy.deepcopy(
            sorted(records, key=lambda row: row[key])
        )

    def expected_page(
        self,
        company_db: str,
        resource: str,
        *,
        skip: int = 0,
        page_size: int = 8,
        top: int | None = None,
    ) -> bytes:
        return encode_page(
            self.records(company_db, resource), resource, self.service_path, skip, page_size, top
        )

    def expected_digest(self, company_db: str, resource: str, **kwargs) -> str:
        return hashlib.sha256(self.expected_page(company_db, resource, **kwargs)).hexdigest()

    def __enter__(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):
                pass

            def reply(self, status, body=b"", headers=()):
                with owner._contact_lock:
                    owner.contact_count += 1
                    owner.contacts.append(
                        {
                            "ordinal": owner.contact_count,
                            "method": self.command,
                            "operation": self.operation,
                            "status": status,
                        }
                    )
                    if owner.max_contacts is not None:
                        del owner.contacts[: -owner.max_contacts]
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                for key, value in headers:
                    self.send_header(key, value)
                self.end_headers()
                with suppress(BrokenPipeError, ConnectionResetError, ssl.SSLError):
                    self.wfile.write(body)

            def dispatch(self):
                parsed = urlsplit(self.path)
                tail = parsed.path.removeprefix(owner.service_path + "/")
                self.operation = (
                    tail if tail in {*RESOURCE_KEYS, "Login", "Logout"} else "unsupported"
                )
                if (
                    parsed.path != owner.service_path + "/" + tail
                    or self.operation == "unsupported"
                ):
                    self.reply(404)
                    return
                if self.command == "POST" and tail == "Login" and not parsed.query:
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if not 1 <= length <= 4096:
                            raise ValueError

                        def unique(pairs):
                            result = {}
                            for k, v in pairs:
                                if k in result:
                                    raise ValueError
                                result[k] = v
                            return result

                        value = json.loads(self.rfile.read(length), object_pairs_hook=unique)
                        if (
                            not isinstance(value, dict)
                            or set(value) != {"CompanyDB", "UserName", "Password"}
                            or value != fixture_credentials(value.get("CompanyDB"))
                        ):
                            raise ValueError
                    except (ValueError, TypeError, KeyError):
                        self.reply(401)
                        return
                    if len(owner._sessions) >= owner.session_limit:
                        self.reply(503)
                        return
                    owner._session_sequence += 1
                    token = f"fabricated-session-{owner._session_sequence}"
                    owner._sessions[token] = value["CompanyDB"]
                    headers = [
                        (
                            "Set-Cookie",
                            f"B1SESSION={token}; HttpOnly; Secure; Path={owner.service_path}",
                        )
                    ]
                    if owner.route_cookie:
                        headers.append(
                            ("Set-Cookie", f"ROUTEID=.fixture; Secure; Path={owner.service_path}")
                        )
                    self.reply(
                        200,
                        json.dumps(
                            {"SessionId": token, "Version": "1000110", "SessionTimeout": 30}
                        ).encode(),
                        headers,
                    )
                    return
                cookie = SimpleCookie()
                try:
                    cookie.load(self.headers.get("Cookie", ""))
                    token = cookie["B1SESSION"].value
                    company = owner._sessions[token]
                except (KeyError, ValueError):
                    self.reply(401)
                    return
                if owner.route_cookie and (
                    "ROUTEID" not in cookie or cookie["ROUTEID"].value != ".fixture"
                ):
                    self.reply(401)
                    return
                if self.command == "POST" and tail == "Logout" and not parsed.query:
                    if owner.fault == "logout_failure" or owner.logout_failure:
                        self.reply(503)
                        return
                    del owner._sessions[token]
                    self.reply(204)
                    return
                if self.command != "GET" or tail not in RESOURCE_KEYS:
                    self.reply(405)
                    return
                try:
                    pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
                    query = dict(pairs)
                    if (
                        len(query) != len(pairs)
                        or not set(query) <= {"$orderby", "$skip", "$top"}
                        or query.get("$orderby") != RESOURCE_KEYS[tail]
                    ):
                        raise ValueError
                    for key in ("$skip", "$top"):
                        if key in query and not re.fullmatch(r"0|[1-9][0-9]*", query[key]):
                            raise ValueError
                    skip = int(query.get("$skip", "0"))
                    top = int(query["$top"]) if "$top" in query else None
                    if top is not None and not 1 <= top <= 8:
                        raise ValueError
                    prefer = re.fullmatch(
                        r"odata.maxpagesize=([1-8])", self.headers.get("Prefer", "")
                    )
                    if prefer is None:
                        raise ValueError
                    size = int(prefer[1])
                except ValueError:
                    self.reply(400)
                    return
                fault = owner.fault
                status = {"expired": 401, "denied": 403, "rate_limit": 429, "outage": 503}.get(
                    fault
                )
                if status:
                    self.reply(status, b"", [("Retry-After", "3")] if status == 429 else ())
                    return
                if fault == "timeout":
                    time.sleep(owner.timeout_seconds)
                if fault == "redirect":
                    self.reply(
                        302, headers=[("Location", "https://unapproved.invalid/b1s/v1/Items")]
                    )
                    return
                records = owner.records(company, tail)
                if fault == "mutable_paging" and skip:
                    records.pop(0)
                body = encode_page(records, tail, owner.service_path, skip, size, top)
                if fault == "malformed":
                    body = b"{"
                elif fault == "oversize":
                    body = b" " * 65537
                elif fault == "schema":
                    body = b'{"value":[{"unexpected":"fabricated"}]}'
                elif fault == "duplicate_json":
                    body = b'{"value":[],"value":[]}'
                elif fault == "nonfinite":
                    body = b'{"value":[{"DocEntry":NaN}]}'
                elif fault == "foreign_nextlink":
                    value = json.loads(body)
                    annotation = (
                        "@odata.nextLink"
                        if owner.service_path.endswith("/v2")
                        else "odata.nextLink"
                    )
                    value[annotation] = "https://unapproved.invalid/b1s/v1/" + tail + "?$skip=1"
                    body = json.dumps(value, separators=(",", ":")).encode()
                headers = [("Preference-Applied", f"odata.maxpagesize={size}")]
                if fault == "compressed":
                    import gzip

                    body = gzip.compress(body)
                    headers.append(("Content-Encoding", "gzip"))
                self.reply(200, body, headers)

            do_GET = dispatch
            do_POST = dispatch
            do_PATCH = dispatch
            do_DELETE = dispatch
            do_PUT = dispatch

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._server.socket = self.ssl_context.wrap_socket(self._server.socket, server_side=True)
        self.service_root = f"https://127.0.0.1:{self._server.server_port}{self.service_path}"
        self.endpoint = self.service_root
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_args):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=3)
