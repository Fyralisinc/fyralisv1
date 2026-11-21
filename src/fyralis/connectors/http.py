import ipaddress
import json
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Annotated, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import Field, SecretStr

from fyralis.foundation import Contract


class SourceHttpError(Exception):
    """Safe source failure; messages never contain credentials or response bodies."""


class SourceHttpUnavailable(SourceHttpError):
    """Existing bounded retries exhausted a provider/transport outage."""

    def __init__(self, message: str, *, retry_after_seconds: float = 0) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


def validated_retry_after_seconds(value: str | None, *, maximum: int) -> int:
    """Accept only a bounded integer without converting arbitrary-size provider input."""
    digits = (value or "").lstrip("0") or "0"
    if (
        not value
        or not value.isascii()
        or not value.isdigit()
        or len(digits) > len(str(maximum))
        or int(digits) > maximum
    ):
        raise SourceHttpError("source Retry-After is invalid or exceeds bound")
    return int(digits)


class SourceAuthenticationError(SourceHttpError):
    pass


class SourceRateLimited(SourceHttpError):
    retry_after_seconds: int | None = None


class SourceTemporarilyUnavailable(SourceHttpError):
    retry_after_seconds: int | None = None


class _ExhaustedRateLimit(SourceHttpUnavailable, SourceRateLimited):
    pass


class _ExhaustedOutage(SourceHttpUnavailable, SourceTemporarilyUnavailable):
    pass


class SourceAccessOrExistenceUnknown(SourceHttpError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"source access or existence unknown (HTTP {status_code})")


class SourceMalformedResponse(SourceHttpError):
    pass


class SourceResourceGone(SourceHttpError):
    """The provider returned HTTP 410 without exposing its response body."""

    status_code = 410


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class EnvironmentSecretReferenceV1(Contract):
    variable_name: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{2,127}$")]


class SourceRuntimeCredentialV1(Contract):
    secret: SecretStr


class SourceHttpLimitsV1(Contract):
    request_timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 30
    max_attempts: Annotated[int, Field(ge=1, le=5)] = 3
    max_retry_after_seconds: Annotated[int, Field(ge=0, le=300)] = 60
    max_response_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 8_388_608
    minimum_request_interval_milliseconds: Annotated[int, Field(ge=0, le=60_000)] = 0


class SourceJsonResponseV1(Contract):
    raw: bytes
    payload: dict[str, object]


class SourceJsonArrayResponseV1(Contract):
    raw: bytes
    payload: list[object]


class SourceBinaryResponseV1(Contract):
    raw: bytes
    content_type: Annotated[str, Field(min_length=1, pattern=r"\S")]


def validate_trial_base_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("source base URL must be an unambiguous HTTP(S) origin")
    if parsed.scheme == "http":
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError as error:
            raise ValueError("plain HTTP source base URL must use a literal loopback IP") from error
        if not address.is_loopback or parsed.port is None:
            raise ValueError("plain HTTP source base URL must use a literal loopback IP and port")
    return value.rstrip("/")


def _closed_json_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SourceMalformedResponse("source returned malformed JSON") from error
    if type(value) is not dict:
        raise SourceMalformedResponse("source returned a non-object JSON response")
    return value


def _closed_json_array(raw: bytes) -> list[object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SourceMalformedResponse("source returned malformed JSON") from error
    if type(value) is not list:
        raise SourceMalformedResponse("source returned a non-array JSON response")
    return value


class SourceHttpClient:
    def __init__(
        self,
        *,
        base_url: str,
        credential: SourceRuntimeCredentialV1,
        limits: SourceHttpLimitsV1,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        default_headers: Mapping[str, str] | None = None,
        authorization_scheme: Literal["Bearer", "Basic"] = "Bearer",
        request_budget: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._base_url = validate_trial_base_url(base_url)
        self._credential = credential
        self._credential_refresh = credential_refresh
        self._limits = limits
        self._default_headers = dict(default_headers or {})
        if authorization_scheme not in {"Bearer", "Basic"}:
            raise ValueError("source authorization scheme is unsupported")
        self._authorization_scheme = authorization_scheme
        if request_budget is not None and request_budget < 1:
            raise ValueError("source request budget must be positive")
        self._request_budget = request_budget
        self._requests = 0
        self._request_lock = threading.Lock()
        self._sleep = sleep
        self._monotonic = monotonic
        self._next_request_at: float | None = None
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def __repr__(self) -> str:
        return f"SourceHttpClient(base_url={self._base_url!r}, credential=**********)"

    def refresh_credential(self) -> bool:
        """Invoke the existing guarded refresh callback; report when none is configured."""
        if self._credential_refresh is None:
            return False
        self._credential = self._credential_refresh()
        return True

    def get(
        self,
        path: str,
        *,
        query: Mapping[str, str | int | Sequence[str | int]] | None = None,
        refresh_on_authentication_failure: bool = True,
    ) -> SourceJsonResponseV1:
        return self._request(
            "GET",
            path,
            query=query,
            refresh_on_authentication_failure=refresh_on_authentication_failure,
        )

    def get_bytes(
        self,
        path: str,
        *,
        query: Mapping[str, str | int | Sequence[str | int]] | None = None,
    ) -> SourceBinaryResponseV1:
        return self._request_raw("GET", path, query=query, accept="application/octet-stream")

    def get_array(
        self,
        path: str,
        *,
        query: Mapping[str, str | int | Sequence[str | int]] | None = None,
    ) -> SourceJsonArrayResponseV1:
        response = self._request_raw("GET", path, query=query, accept="application/json")
        return SourceJsonArrayResponseV1(
            raw=response.raw,
            payload=_closed_json_array(response.raw),
        )

    def post_json(
        self,
        path: str,
        payload: Mapping[str, object],
    ) -> SourceJsonResponseV1:
        body = json.dumps(dict(payload), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return self._request(
            "POST",
            path,
            body=body,
            extra_headers={"Content-Type": "application/json"},
        )

    def post_json_bytes(
        self,
        path: str,
        payload: Mapping[str, object],
    ) -> SourceBinaryResponseV1:
        """Return exact bounded response bytes so callers can custody before parsing."""
        body = json.dumps(dict(payload), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return self._request_raw(
            "POST",
            path,
            body=body,
            extra_headers={"Content-Type": "application/json"},
            accept="application/json",
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, str | int | Sequence[str | int]] | None = None,
        body: bytes | None = None,
        extra_headers: Mapping[str, str] | None = None,
        refresh_on_authentication_failure: bool = True,
    ) -> SourceJsonResponseV1:
        response = self._request_raw(
            method,
            path,
            query=query,
            body=body,
            extra_headers=extra_headers,
            accept="application/json",
            refresh_on_authentication_failure=refresh_on_authentication_failure,
        )
        return SourceJsonResponseV1(raw=response.raw, payload=_closed_json_object(response.raw))

    def _request_raw(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, str | int | Sequence[str | int]] | None = None,
        body: bytes | None = None,
        extra_headers: Mapping[str, str] | None = None,
        accept: str,
        refresh_on_authentication_failure: bool = True,
    ) -> SourceBinaryResponseV1:
        if not path.startswith("/") or "?" in path or "#" in path:
            raise ValueError("source path must be absolute and query-free")
        url = f"{self._base_url}{path}"
        if query:
            url = f"{url}?{urlencode(query, doseq=True)}"
        attempt = 1
        authentication_refreshed = False
        while True:
            headers = {
                "Accept": accept,
                "Authorization": (
                    f"{self._authorization_scheme} {self._credential.secret.get_secret_value()}"
                ),
                **self._default_headers,
                **dict(extra_headers or {}),
            }
            request = Request(url, data=body, method=method, headers=headers)
            with self._request_lock:
                if self._request_budget is not None and self._requests >= self._request_budget:
                    raise SourceHttpError("source request budget exhausted")
                self._requests += 1
                interval = self._limits.minimum_request_interval_milliseconds / 1000
                if interval:
                    now = self._monotonic()
                    if self._next_request_at is not None and now < self._next_request_at:
                        self._sleep(self._next_request_at - now)
                    self._next_request_at = self._monotonic() + interval
            try:
                with self._opener.open(
                    request, timeout=self._limits.request_timeout_seconds
                ) as response:
                    raw = response.read(self._limits.max_response_bytes + 1)
                    if len(raw) > self._limits.max_response_bytes:
                        raise SourceMalformedResponse(
                            "source response exceeded the configured byte bound"
                        )
                    response_headers = getattr(response, "headers", {})
                    content_type = response_headers.get("Content-Type", "application/octet-stream")
                    normalized_content_type = content_type.split(";", 1)[0].strip().casefold()
                    return SourceBinaryResponseV1(
                        raw=raw,
                        content_type=normalized_content_type or "application/octet-stream",
                    )
            except HTTPError as error:
                if error.code == 401:
                    if (
                        refresh_on_authentication_failure
                        and not authentication_refreshed
                        and self.refresh_credential()
                    ):
                        authentication_refreshed = True
                        continue
                    raise SourceAuthenticationError("source authentication failed") from error
                if error.code in {403, 404}:
                    raise SourceAccessOrExistenceUnknown(error.code) from error
                if error.code == 410:
                    raise SourceResourceGone(
                        "source resource or cursor is gone (HTTP 410)"
                    ) from error
                retry_after = error.headers.get("Retry-After")
                if error.code == 429 or (error.code == 503 and retry_after is not None):
                    failure = (
                        SourceRateLimited if error.code == 429 else SourceTemporarilyUnavailable
                    )
                    try:
                        delay = validated_retry_after_seconds(
                            retry_after, maximum=self._limits.max_retry_after_seconds
                        )
                    except SourceHttpError as invalid:
                        raise failure(str(invalid)) from error
                    if attempt == self._limits.max_attempts:
                        exhausted = _ExhaustedRateLimit if error.code == 429 else _ExhaustedOutage
                        raise exhausted(
                            "source HTTP retry limit exhausted", retry_after_seconds=delay
                        ) from error
                elif 500 <= error.code <= 599:
                    delay = min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                    if attempt == self._limits.max_attempts:
                        raise _ExhaustedOutage(
                            "source transport retry limit exhausted", retry_after_seconds=delay
                        ) from error
                else:
                    raise SourceHttpError(f"source request failed (HTTP {error.code})") from error
            except (OSError, URLError) as error:
                delay = min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                if attempt == self._limits.max_attempts:
                    raise _ExhaustedOutage(
                        "source transport retry limit exhausted", retry_after_seconds=delay
                    ) from error
            self._sleep(delay)
            attempt += 1


class SourceUnauthenticatedDownloadClient:
    """Fetch one pre-authorized URL without forwarding a source credential."""

    def __init__(
        self,
        *,
        url: str,
        limits: SourceHttpLimitsV1,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        parsed = urlsplit(url)
        if (
            parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or not parsed.path.startswith("/")
            or len(url) > 16_384
        ):
            raise ValueError("source download URL is malformed")
        origin = f"{parsed.scheme}://{parsed.hostname}"
        if parsed.port is not None:
            origin = f"{origin}:{parsed.port}"
        validate_trial_base_url(origin)
        self._url = url
        self._limits = limits
        self._sleep = sleep
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def get(self) -> SourceBinaryResponseV1:
        attempt = 1
        while True:
            request = Request(
                self._url,
                method="GET",
                headers={"Accept": "application/octet-stream"},
            )
            try:
                with self._opener.open(
                    request, timeout=self._limits.request_timeout_seconds
                ) as response:
                    raw = response.read(self._limits.max_response_bytes + 1)
                    if len(raw) > self._limits.max_response_bytes:
                        raise SourceMalformedResponse(
                            "source response exceeded the configured byte bound"
                        )
                    response_headers = getattr(response, "headers", {})
                    content_type = response_headers.get(
                        "Content-Type", "application/octet-stream"
                    )
                    normalized = content_type.split(";", 1)[0].strip().casefold()
                    return SourceBinaryResponseV1(
                        raw=raw,
                        content_type=normalized or "application/octet-stream",
                    )
            except HTTPError as error:
                if error.code in {401, 403, 404}:
                    raise SourceAccessOrExistenceUnknown(error.code) from error
                if error.code == 429:
                    delay = validated_retry_after_seconds(
                        error.headers.get("Retry-After"),
                        maximum=self._limits.max_retry_after_seconds,
                    )
                elif 500 <= error.code <= 599:
                    delay = float(
                        min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                    )
                else:
                    raise SourceHttpError(
                        f"source request failed (HTTP {error.code})"
                    ) from error
            except (TimeoutError, URLError) as error:
                if attempt == self._limits.max_attempts:
                    raise SourceHttpUnavailable(
                        "source transport retry limit exhausted",
                        retry_after_seconds=float(
                            min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                        ),
                    ) from error
                delay = float(
                    min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                )
            if attempt == self._limits.max_attempts:
                raise SourceHttpUnavailable(
                    "source HTTP retry limit exhausted", retry_after_seconds=delay
                )
            self._sleep(delay)
            attempt += 1
