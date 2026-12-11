from __future__ import annotations

import hashlib
import re
from typing import Any, Literal, Protocol, Self
from urllib.parse import urlencode, urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.runtime.custody import (
    RawCustodyConflict,
    RawCustodyError,
)
from fyralis.connectors.runtime.types import (
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
)
from fyralis.foundation import Contract

_RAW_KEY = re.compile(r"^raw/v[123]/[a-f0-9]{64}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_MISSING_CODES = {"404", "NoSuchKey", "NotFound"}
_PERMISSION_CODES = {"401", "403", "AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch"}
_TIMEOUT_NAMES = {
    "ConnectTimeoutError",
    "EndpointConnectionError",
    "ReadTimeoutError",
    "ConnectionClosedError",
}
_UNAVAILABLE_CODES = {
    "InternalError",
    "RequestTimeout",
    "ServiceUnavailable",
    "SlowDown",
    "XMinioStorageFull",
}


class S3ClientConfiguration(Protocol):
    @property
    def endpoint_url(self) -> str | None: ...

    @property
    def region(self) -> str: ...

    @property
    def addressing_style(self) -> str: ...

    @property
    def connect_timeout_seconds(self) -> int: ...

    @property
    def read_timeout_seconds(self) -> int: ...

    @property
    def max_attempts(self) -> int: ...


def create_s3_client(
    configuration: S3ClientConfiguration,
    *,
    sdk_defaults: bool = False,
) -> Any:
    import boto3  # type: ignore[import-untyped]
    from botocore.config import Config  # type: ignore[import-untyped]

    return boto3.client(
        "s3",
        endpoint_url=configuration.endpoint_url,
        region_name=configuration.region,
        config=Config(
            s3={"addressing_style": configuration.addressing_style},
            **(
                {}
                if sdk_defaults
                else {
                    "connect_timeout": configuration.connect_timeout_seconds,
                    "read_timeout": configuration.read_timeout_seconds,
                    "retries": {
                        "mode": "standard",
                        "total_max_attempts": configuration.max_attempts,
                    },
                }
            ),
        ),
    )


class RawObjectIntegrityError(RawCustodyError):
    pass


class RawObjectMissing(RawCustodyError, KeyError):
    pass


class RawObjectPermissionDenied(RawCustodyError):
    pass


class RawObjectStoreUnavailable(RawCustodyError):
    pass


class S3RawObjectStoreConfig(Contract):
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    endpoint_url: str | None = None
    allow_insecure_http: bool = False
    region: str = Field(min_length=1, pattern=r"\S")
    addressing_style: Literal["auto", "path", "virtual"] = "path"
    connect_timeout_seconds: int = Field(default=5, ge=1, le=300)
    read_timeout_seconds: int = Field(default=30, ge=1, le=300)
    max_attempts: int = Field(default=3, ge=1, le=10)
    max_object_bytes: int = Field(default=268_435_456, ge=1)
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
        if self.endpoint_url is not None:
            scheme = urlsplit(self.endpoint_url).scheme
            if scheme == "http" and not self.allow_insecure_http:
                raise ValueError("insecure S3 HTTP requires explicit local opt-in")
        if self.server_side_encryption == "aws:kms" and self.kms_key_id is None:
            raise ValueError("kms_key_id is required for aws:kms")
        if self.server_side_encryption != "aws:kms" and self.kms_key_id is not None:
            raise ValueError("kms_key_id is only valid with aws:kms")
        return self


class S3RawObjectStore:
    """Synchronous immutable raw custody over the S3 API.

    Credentials are resolved by the standard SDK credential chain and never enter this config.
    Public failures deliberately omit bucket, endpoint, key, content, and provider response text.
    """

    def __init__(self, configuration: S3RawObjectStoreConfig, *, client: Any | None = None) -> None:
        self._configuration = configuration
        self._owns_client = client is None
        self._client = client if client is not None else self._create_client(configuration)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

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

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        self._validate_identity(key, content, content_digest)
        metadata = self._metadata(content_digest, len(content))
        request: dict[str, object] = {
            "Bucket": self._configuration.bucket,
            "Key": key,
            "Body": content,
            "ContentLength": len(content),
            "ContentType": "application/octet-stream",
            "IfNoneMatch": "*",
            "Metadata": metadata,
            "Tagging": urlencode(
                {
                    "fyralis-data-class": "raw-ingestion-v1",
                    "fyralis-retention-class": self._configuration.retention_class,
                }
            ),
        }
        if self._configuration.server_side_encryption is not None:
            request["ServerSideEncryption"] = self._configuration.server_side_encryption
        if self._configuration.kms_key_id is not None:
            request["SSEKMSKeyId"] = self._configuration.kms_key_id

        duplicate = False
        try:
            self._client.put_object(**request)
        except Exception as error:
            if self._error_code(error) in {"412", "PreconditionFailed"}:
                duplicate = True
            else:
                raise self._public_error(error) from error

        if duplicate:
            try:
                self.read_verified(
                    key,
                    expected_digest=content_digest,
                    expected_length=len(content),
                )
                head = self._head(key)
                self._verify_head(
                    head,
                    expected_digest=content_digest,
                    expected_length=len(content),
                    expected_retention=self._configuration.retention_class,
                    expected_encryption=self._encryption_class,
                    expected_kms_key_id=self._configuration.kms_key_id,
                )
            except (RawObjectIntegrityError, RawObjectMissing) as error:
                raise RawCustodyConflict(
                    "capture identity already contains different bytes"
                ) from error
        else:
            head = self._head(key)
            self._verify_head(
                head,
                expected_digest=content_digest,
                expected_length=len(content),
                expected_retention=self._configuration.retention_class,
                expected_encryption=self._encryption_class,
                expected_kms_key_id=self._configuration.kms_key_id,
            )

        if key.startswith("raw/v1/"):
            return RawObjectReceiptV1(
                object_key=key, content_digest=content_digest, content_length=len(content)
            )
        if key.startswith("raw/v2/"):
            return RawObjectReceiptV2(
                object_key=key, content_digest=content_digest, content_length=len(content)
            )
        return RawObjectReceiptV3(
            object_key=key, content_digest=content_digest, content_length=len(content)
        )

    def read(self, key: str) -> bytes:
        self._validate_key(key)
        head = self._head(key)
        digest, length = self._identity_from_head(head)
        return self._read_body(key, expected_digest=digest, expected_length=length)

    def read_verified(
        self,
        key: str,
        *,
        expected_digest: str,
        expected_length: int | None = None,
    ) -> bytes:
        self._validate_key(key)
        if _SHA256.fullmatch(expected_digest) is None:
            raise RawObjectIntegrityError("expected raw object digest is invalid")
        head = self._head(key)
        self._verify_head(
            head,
            expected_digest=expected_digest,
            expected_length=expected_length,
        )
        length = int(head["ContentLength"])
        return self._read_body(key, expected_digest=expected_digest, expected_length=length)

    @property
    def _encryption_class(self) -> str:
        return self._configuration.server_side_encryption or "none"

    def _metadata(self, digest: str, length: int) -> dict[str, str]:
        return {
            "fyralis-content-length": str(length),
            "fyralis-content-sha256": digest,
            "fyralis-data-class": "raw-ingestion-v1",
            "fyralis-encryption-class": self._encryption_class,
            "fyralis-retention-class": self._configuration.retention_class,
        }

    def _validate_identity(self, key: str, content: bytes, digest: str) -> None:
        self._validate_key(key)
        if not isinstance(content, bytes):
            raise TypeError("raw object content must be bytes")
        if len(content) > self._configuration.max_object_bytes:
            raise RawObjectIntegrityError("raw object exceeds configured size bound")
        if _SHA256.fullmatch(digest) is None or hashlib.sha256(content).hexdigest() != digest:
            raise RawObjectIntegrityError("raw object digest does not match content")

    @staticmethod
    def _validate_key(key: str) -> None:
        if _RAW_KEY.fullmatch(key) is None:
            raise RawCustodyConflict("raw object key is invalid")

    def _head(self, key: str) -> dict[str, Any]:
        try:
            value = self._client.head_object(Bucket=self._configuration.bucket, Key=key)
        except Exception as error:
            raise self._public_error(error) from error
        if not isinstance(value, dict):
            raise RawObjectIntegrityError("raw object metadata response is invalid")
        return value

    def _identity_from_head(self, head: dict[str, Any]) -> tuple[str, int]:
        metadata = head.get("Metadata")
        if not isinstance(metadata, dict):
            raise RawObjectIntegrityError("raw object required metadata is missing")
        digest = metadata.get("fyralis-content-sha256")
        length_text = metadata.get("fyralis-content-length")
        if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
            raise RawObjectIntegrityError("raw object digest metadata is invalid")
        try:
            if not isinstance(length_text, str):
                raise ValueError
            length = int(length_text)
        except ValueError as error:
            raise RawObjectIntegrityError("raw object length metadata is invalid") from error
        self._verify_head(head, expected_digest=digest, expected_length=length)
        return digest, length

    def _verify_head(
        self,
        head: dict[str, Any],
        *,
        expected_digest: str,
        expected_length: int | None,
        expected_retention: str | None = None,
        expected_encryption: str | None = None,
        expected_kms_key_id: str | None = None,
    ) -> None:
        metadata = head.get("Metadata")
        if not isinstance(metadata, dict):
            raise RawObjectIntegrityError("raw object required metadata is missing")
        try:
            actual_length = int(head["ContentLength"])
        except (KeyError, TypeError, ValueError) as error:
            raise RawObjectIntegrityError("raw object content length is invalid") from error
        if actual_length < 0 or actual_length > self._configuration.max_object_bytes:
            raise RawObjectIntegrityError("raw object exceeds configured size bound")
        if expected_length is not None and actual_length != expected_length:
            raise RawObjectIntegrityError("raw object content length does not match receipt")
        required = {
            "fyralis-content-length": str(actual_length),
            "fyralis-content-sha256": expected_digest,
            "fyralis-data-class": "raw-ingestion-v1",
        }
        if expected_retention is not None:
            required["fyralis-retention-class"] = expected_retention
        if expected_encryption is not None:
            required["fyralis-encryption-class"] = expected_encryption
        if any(metadata.get(name) != value for name, value in required.items()):
            raise RawObjectIntegrityError("raw object required metadata does not match receipt")
        metadata_encryption = metadata.get("fyralis-encryption-class")
        metadata_retention = metadata.get("fyralis-retention-class")
        if (
            not isinstance(metadata_retention, str)
            or re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", metadata_retention) is None
        ):
            raise RawObjectIntegrityError("raw object retention metadata is invalid")
        actual_encryption = head.get("ServerSideEncryption") or "none"
        if metadata_encryption not in {"none", "AES256", "aws:kms"}:
            raise RawObjectIntegrityError("raw object encryption metadata is invalid")
        if metadata_encryption != actual_encryption:
            raise RawObjectIntegrityError("raw object encryption metadata does not match storage")
        if expected_kms_key_id is not None and head.get("SSEKMSKeyId") != expected_kms_key_id:
            raise RawObjectIntegrityError("raw object KMS metadata does not match storage")

    def _read_body(self, key: str, *, expected_digest: str, expected_length: int) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._configuration.bucket, Key=key)
            if not isinstance(response, dict):
                raise RawObjectIntegrityError("raw object response is invalid")
            stream = response["Body"]
            try:
                declared_length = int(response.get("ContentLength", -1))
                if declared_length != expected_length:
                    raise RawObjectIntegrityError(
                        "raw object response length does not match metadata"
                    )
                content = stream.read(self._configuration.max_object_bytes + 1)
            finally:
                close = getattr(stream, "close", None)
                if close is not None:
                    close()
        except RawCustodyError:
            raise
        except Exception as error:
            raise self._public_error(error) from error
        if not isinstance(content, bytes):
            raise RawObjectIntegrityError("raw object body did not return bytes")
        if len(content) > self._configuration.max_object_bytes:
            raise RawObjectIntegrityError("raw object exceeds configured size bound")
        if (
            len(content) != expected_length
            or hashlib.sha256(content).hexdigest() != expected_digest
        ):
            raise RawObjectIntegrityError("raw object content does not match receipt")
        return content

    @staticmethod
    def _error_code(error: Exception) -> str:
        response = getattr(error, "response", None)
        if not isinstance(response, dict):
            return ""
        error_record = response.get("Error")
        if isinstance(error_record, dict):
            code = error_record.get("Code")
            if isinstance(code, str):
                return code
        metadata = response.get("ResponseMetadata")
        if isinstance(metadata, dict) and isinstance(metadata.get("HTTPStatusCode"), int):
            return str(metadata["HTTPStatusCode"])
        return ""

    @classmethod
    def _public_error(cls, error: Exception) -> RawCustodyError:
        code = cls._error_code(error)
        if code in _MISSING_CODES:
            return RawObjectMissing("raw object is missing")
        if code in _PERMISSION_CODES:
            return RawObjectPermissionDenied("raw object store denied the request")
        status = int(code) if code.isdecimal() else 0
        if (
            code in _UNAVAILABLE_CODES
            or error.__class__.__name__ in _TIMEOUT_NAMES
            or status == 429
            or status >= 500
        ):
            return RawObjectStoreUnavailable("raw object store is unavailable")
        return RawCustodyError("raw object store request failed")

    @staticmethod
    def _create_client(configuration: S3RawObjectStoreConfig) -> Any:
        return create_s3_client(configuration)


__all__ = [
    "RawObjectIntegrityError",
    "RawObjectMissing",
    "RawObjectPermissionDenied",
    "RawObjectStoreUnavailable",
    "S3RawObjectStore",
    "S3RawObjectStoreConfig",
    "create_s3_client",
]
