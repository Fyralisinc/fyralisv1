from __future__ import annotations

import hashlib
import re
from typing import Any, Literal, Self
from urllib.parse import urlencode, urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract

from .s3 import (
    RawObjectIntegrityError,
    RawObjectMissing,
    RawObjectPermissionDenied,
    RawObjectStoreUnavailable,
    create_s3_client,
)

_KEY = re.compile(r"^code/v1/gix_v1_[a-f0-9]{64}/[a-f0-9]{64}\.tar$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_MISSING = {"404", "NoSuchKey", "NotFound"}
_DENIED = {"401", "403", "AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch"}
_UNAVAILABLE = {
    "InternalError",
    "RequestTimeout",
    "ServiceUnavailable",
    "SlowDown",
    "XMinioStorageFull",
}


class S3CodeObjectStoreConfig(Contract):
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    endpoint_url: str | None = None
    allow_insecure_http: bool = False
    region: str = Field(min_length=1, pattern=r"\S")
    addressing_style: Literal["auto", "path", "virtual"] = "path"
    connect_timeout_seconds: int = Field(default=5, ge=1, le=300)
    read_timeout_seconds: int = Field(default=60, ge=1, le=600)
    max_attempts: int = Field(default=3, ge=1, le=10)
    max_object_bytes: int = Field(default=536_870_912, ge=1)
    retention_class: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    server_side_encryption: Literal["AES256", "aws:kms"] | None = None
    kms_key_id: str | None = Field(default=None, min_length=1)

    @field_validator("endpoint_url")
    @classmethod
    def endpoint_is_absolute_http(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("S3 endpoint_url must be an absolute HTTP(S) URL")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("S3 endpoint_url cannot contain credentials, query, or fragment")
        return value.rstrip("/")

    @model_validator(mode="after")
    def security_configuration_is_coherent(self) -> Self:
        if (
            self.endpoint_url is not None
            and urlsplit(self.endpoint_url).scheme == "http"
            and not self.allow_insecure_http
        ):
            raise ValueError("insecure S3 HTTP requires explicit local opt-in")
        if self.server_side_encryption == "aws:kms" and self.kms_key_id is None:
            raise ValueError("kms_key_id is required for aws:kms")
        if self.server_side_encryption != "aws:kms" and self.kms_key_id is not None:
            raise ValueError("kms_key_id is only valid with aws:kms")
        return self


class S3CodeObjectReceiptV1(Contract):
    schema_version: Literal["s3-code-object-receipt-v1"] = "s3-code-object-receipt-v1"
    object_key: str = Field(pattern=_KEY.pattern)
    content_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    content_length: int = Field(ge=1)


class S3CodeObjectStore:
    """Immutable rebuildable-code custody in a dedicated S3 bucket."""

    def __init__(
        self, configuration: S3CodeObjectStoreConfig, *, client: Any | None = None
    ) -> None:
        self._configuration = configuration
        self._owns_client = client is None
        self._client = client if client is not None else create_s3_client(configuration)

    def close(self) -> None:
        if self._owns_client:
            close = getattr(self._client, "close", None)
            if close is not None:
                close()

    def check_ready(self) -> None:
        try:
            self._client.head_bucket(Bucket=self._configuration.bucket)
        except Exception as error:
            raise self._public_error(error) from error

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> S3CodeObjectReceiptV1:
        self._validate(key, content, content_digest)
        metadata = self._metadata(content_digest, len(content))
        request: dict[str, object] = {
            "Bucket": self._configuration.bucket,
            "Key": key,
            "Body": content,
            "ContentLength": len(content),
            "ContentType": "application/x-tar",
            "IfNoneMatch": "*",
            "Metadata": metadata,
            "Tagging": urlencode(
                {
                    "fyralis-data-class": "code-snapshot-v1",
                    "fyralis-retention-class": self._configuration.retention_class,
                }
            ),
        }
        if self._configuration.server_side_encryption is not None:
            request["ServerSideEncryption"] = self._configuration.server_side_encryption
        if self._configuration.kms_key_id is not None:
            request["SSEKMSKeyId"] = self._configuration.kms_key_id
        try:
            self._client.put_object(**request)
        except Exception as error:
            if self._error_code(error) not in {"412", "PreconditionFailed"}:
                raise self._public_error(error) from error
            existing = self.read_verified(
                key, expected_digest=content_digest, expected_length=len(content)
            )
            if existing != content:
                raise RawObjectIntegrityError(
                    "code object identity contains different bytes"
                ) from error
        self._verify_head(
            self._head(key), expected_digest=content_digest, expected_length=len(content)
        )
        return S3CodeObjectReceiptV1(
            object_key=key, content_digest=content_digest, content_length=len(content)
        )

    def read_verified(
        self, key: str, *, expected_digest: str, expected_length: int | None = None
    ) -> bytes:
        self._validate_key(key)
        if _SHA256.fullmatch(expected_digest) is None:
            raise RawObjectIntegrityError("expected code object digest is invalid")
        head = self._head(key)
        self._verify_head(head, expected_digest=expected_digest, expected_length=expected_length)
        try:
            response = self._client.get_object(Bucket=self._configuration.bucket, Key=key)
            stream = response["Body"]
            try:
                body = stream.read(self._configuration.max_object_bytes + 1)
            finally:
                close = getattr(stream, "close", None)
                if close is not None:
                    close()
        except Exception as error:
            raise self._public_error(error) from error
        if type(body) is not bytes or len(body) > self._configuration.max_object_bytes:
            raise RawObjectIntegrityError("code object exceeds configured size bound")
        if hashlib.sha256(body).hexdigest() != expected_digest:
            raise RawObjectIntegrityError("code object content digest does not match receipt")
        if expected_length is not None and len(body) != expected_length:
            raise RawObjectIntegrityError("code object content length does not match receipt")
        return body

    def _metadata(self, digest: str, length: int) -> dict[str, str]:
        return {
            "fyralis-content-length": str(length),
            "fyralis-content-sha256": digest,
            "fyralis-data-class": "code-snapshot-v1",
            "fyralis-encryption-class": self._configuration.server_side_encryption or "none",
            "fyralis-retention-class": self._configuration.retention_class,
        }

    def _validate(self, key: str, content: bytes, digest: str) -> None:
        self._validate_key(key)
        if type(content) is not bytes:
            raise TypeError("code object content must be bytes")
        if not content or len(content) > self._configuration.max_object_bytes:
            raise RawObjectIntegrityError("code object exceeds configured size bound")
        if _SHA256.fullmatch(digest) is None or hashlib.sha256(content).hexdigest() != digest:
            raise RawObjectIntegrityError("code object digest does not match content")

    @staticmethod
    def _validate_key(key: str) -> None:
        if _KEY.fullmatch(key) is None:
            raise RawObjectIntegrityError("code object key is invalid")

    def _head(self, key: str) -> dict[str, Any]:
        try:
            value = self._client.head_object(Bucket=self._configuration.bucket, Key=key)
        except Exception as error:
            raise self._public_error(error) from error
        if not isinstance(value, dict):
            raise RawObjectIntegrityError("code object metadata response is invalid")
        return value

    def _verify_head(
        self, head: dict[str, Any], *, expected_digest: str, expected_length: int | None
    ) -> None:
        metadata = head.get("Metadata")
        if not isinstance(metadata, dict):
            raise RawObjectIntegrityError("code object required metadata is missing")
        try:
            length = int(head["ContentLength"])
        except (KeyError, TypeError, ValueError) as error:
            raise RawObjectIntegrityError("code object content length is invalid") from error
        if length < 1 or length > self._configuration.max_object_bytes:
            raise RawObjectIntegrityError("code object exceeds configured size bound")
        if expected_length is not None and length != expected_length:
            raise RawObjectIntegrityError("code object content length does not match receipt")
        required = self._metadata(expected_digest, length)
        if any(metadata.get(name) != value for name, value in required.items()):
            raise RawObjectIntegrityError("code object required metadata does not match receipt")
        expected_encryption = self._configuration.server_side_encryption or "none"
        actual_encryption = head.get("ServerSideEncryption") or "none"
        if actual_encryption != expected_encryption:
            raise RawObjectIntegrityError("code object encryption does not match policy")
        if self._configuration.kms_key_id is not None and head.get("SSEKMSKeyId") != (
            self._configuration.kms_key_id
        ):
            raise RawObjectIntegrityError("code object KMS key does not match policy")

    @staticmethod
    def _error_code(error: Exception) -> str | None:
        response = getattr(error, "response", None)
        if not isinstance(response, dict):
            return None
        details = response.get("Error")
        return str(details.get("Code")) if isinstance(details, dict) else None

    def _public_error(self, error: Exception) -> Exception:
        code = self._error_code(error)
        if code in _MISSING:
            return RawObjectMissing("code object is missing")
        if code in _DENIED:
            return RawObjectPermissionDenied("code object access denied")
        if code in _UNAVAILABLE or type(error).__name__ in {
            "ConnectTimeoutError",
            "EndpointConnectionError",
            "ReadTimeoutError",
        }:
            return RawObjectStoreUnavailable("code object store is unavailable")
        return RawObjectStoreUnavailable("code object store request failed")
