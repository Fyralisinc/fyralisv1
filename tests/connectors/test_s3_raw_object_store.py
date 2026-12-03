from __future__ import annotations

import hashlib
import io
import os
from types import SimpleNamespace
from typing import Any

import pytest
from botocore.exceptions import ClientError, ConnectTimeoutError
from pydantic import ValidationError

from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    RawCaptureCommandV1,
    RawCustodyConflict,
    RawCustodyError,
    RawObjectIntegrityError,
    RawObjectMissing,
    RawObjectPermissionDenied,
    RawObjectReceiptV3,
    RawObjectStoreUnavailable,
    S3CodeObjectStore,
    S3CodeObjectStoreConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    capture_raw_page_v1,
)

KEY = "raw/v1/" + "a" * 64
KEY_V3 = "raw/v3/" + "c" * 64
BODY = b'{"sanitized":"payload"}'
DIGEST = hashlib.sha256(BODY).hexdigest()


def _client_error(code: str, status: int, operation: str) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": "synthetic"},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },
        operation,
    )


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.failure: Exception | None = None

    def _fail(self) -> None:
        if self.failure is not None:
            raise self.failure

    def put_object(self, **values: Any) -> dict[str, object]:
        self.calls.append(("put", values))
        self._fail()
        key = values["Key"]
        if key in self.objects:
            raise _client_error("PreconditionFailed", 412, "PutObject")
        body = bytes(values["Body"])
        self.objects[key] = {
            "body": body,
            "ContentLength": len(body),
            "Metadata": dict(values["Metadata"]),
            "ServerSideEncryption": values.get("ServerSideEncryption"),
            "SSEKMSKeyId": values.get("SSEKMSKeyId"),
        }
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def head_object(self, **values: Any) -> dict[str, object]:
        self.calls.append(("head", values))
        self._fail()
        try:
            stored = self.objects[values["Key"]]
        except KeyError as error:
            raise _client_error("NoSuchKey", 404, "HeadObject") from error
        return {name: value for name, value in stored.items() if name != "body"}

    def get_object(self, **values: Any) -> dict[str, object]:
        self.calls.append(("get", values))
        self._fail()
        try:
            stored = self.objects[values["Key"]]
        except KeyError as error:
            raise _client_error("NoSuchKey", 404, "GetObject") from error
        return {
            "Body": io.BytesIO(stored["body"]),
            "ContentLength": stored["ContentLength"],
            "Metadata": stored["Metadata"],
        }

    def head_bucket(self, **values: Any) -> dict[str, object]:
        self.calls.append(("head-bucket", values))
        self._fail()
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}


def _configuration(**updates: object) -> S3RawObjectStoreConfig:
    values: dict[str, object] = {
        "bucket": "fyralis-v1-raw",
        "endpoint_url": "http://127.0.0.1:9000",
        "allow_insecure_http": True,
        "region": "us-east-1",
        "retention_class": "raw-30d",
        "max_object_bytes": 1024,
    }
    values.update(updates)
    return S3RawObjectStoreConfig.model_validate(values, strict=True)


def test_s3_configuration_is_strict_and_insecure_transport_requires_local_opt_in() -> None:
    with pytest.raises(ValidationError, match="insecure"):
        _configuration(allow_insecure_http=False)
    with pytest.raises(ValidationError):
        _configuration(unexpected=True)
    with pytest.raises(ValidationError, match="kms_key_id"):
        _configuration(server_side_encryption="aws:kms")
    with pytest.raises(ValidationError, match="only valid"):
        _configuration(server_side_encryption="AES256", kms_key_id="not-valid-here")


def test_readiness_checks_the_configured_bucket_without_leaking_provider_details() -> None:
    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(), client=client)

    store.check_ready()

    assert client.calls == [("head-bucket", {"Bucket": "fyralis-v1-raw"})]
    client.failure = RuntimeError("provider response contained synthetic-secret")
    with pytest.raises(RawCustodyError, match="raw object store request failed") as failed:
        store.check_ready()
    assert "synthetic-secret" not in str(failed.value)


def test_create_is_conditional_and_verifies_content_metadata_and_encryption() -> None:
    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(server_side_encryption="AES256"), client=client)

    receipt = store.put_if_absent(KEY, BODY, DIGEST)

    assert receipt.object_key == KEY
    assert receipt.content_digest == DIGEST
    assert receipt.content_length == len(BODY)
    operation, request = client.calls[0]
    assert operation == "put"
    assert request["IfNoneMatch"] == "*"
    assert request["ContentLength"] == len(BODY)
    assert request["ServerSideEncryption"] == "AES256"
    assert request["Metadata"] == {
        "fyralis-content-length": str(len(BODY)),
        "fyralis-content-sha256": DIGEST,
        "fyralis-data-class": "raw-ingestion-v1",
        "fyralis-encryption-class": "AES256",
        "fyralis-retention-class": "raw-30d",
    }
    assert request["Tagging"] == (
        "fyralis-data-class=raw-ingestion-v1&fyralis-retention-class=raw-30d"
    )
    assert [name for name, _ in client.calls] == ["put", "head"]


def test_v3_key_uses_the_timestamped_receipt_without_changing_s3_custody() -> None:
    store = S3RawObjectStore(_configuration(), client=FakeS3Client())

    receipt = store.put_if_absent(KEY_V3, BODY, DIGEST)

    assert isinstance(receipt, RawObjectReceiptV3)
    assert store.read_verified(KEY_V3, expected_digest=DIGEST, expected_length=len(BODY)) == BODY


def test_duplicate_delivery_verifies_existing_bytes_and_conflicting_bytes_fail_closed() -> None:
    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(), client=client)
    first = store.put_if_absent(KEY, BODY, DIGEST)

    assert store.put_if_absent(KEY, BODY, DIGEST) == first
    assert [name for name, _ in client.calls].count("put") == 2
    assert [name for name, _ in client.calls].count("get") == 1

    changed = b"different sanitized payload"
    with pytest.raises(RawCustodyConflict, match="different bytes") as raised:
        store.put_if_absent(KEY, changed, hashlib.sha256(changed).hexdigest())
    assert KEY not in str(raised.value)
    assert changed.decode() not in str(raised.value)

    client.objects[KEY]["Metadata"]["fyralis-retention-class"] = "weaker-retention"
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        store.put_if_absent(KEY, BODY, DIGEST)


def test_invalid_digest_key_and_size_fail_before_any_remote_request() -> None:
    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(), client=client)

    with pytest.raises(RawObjectIntegrityError, match="digest"):
        store.put_if_absent(KEY, BODY, "0" * 64)
    bounded_store = S3RawObjectStore(_configuration(max_object_bytes=8), client=client)
    with pytest.raises(RawObjectIntegrityError, match="size"):
        bounded_store.put_if_absent(KEY, BODY, DIGEST)
    with pytest.raises(RawCustodyConflict, match="key"):
        store.put_if_absent("tenant-name/raw", b"ok", hashlib.sha256(b"ok").hexdigest())
    assert client.calls == []


def test_reads_are_bounded_and_verify_required_metadata_length_and_digest() -> None:
    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(), client=client)
    store.put_if_absent(KEY, BODY, DIGEST)

    assert store.read(KEY) == BODY
    assert store.read_verified(KEY, expected_digest=DIGEST, expected_length=len(BODY)) == BODY

    digest_metadata = client.objects[KEY]["Metadata"].pop("fyralis-content-sha256")
    with pytest.raises(RawObjectIntegrityError, match="metadata"):
        store.read(KEY)
    client.objects[KEY]["Metadata"]["fyralis-content-sha256"] = digest_metadata

    client.objects[KEY]["body"] = b"x" * len(BODY)
    with pytest.raises(RawObjectIntegrityError, match="content"):
        store.read_verified(KEY, expected_digest=DIGEST, expected_length=len(BODY))

    client.objects[KEY]["ContentLength"] = 2048
    with pytest.raises(RawObjectIntegrityError, match="size"):
        store.read_verified(KEY, expected_digest=DIGEST)


def test_missing_permissions_and_timeout_have_typed_content_free_failures() -> None:
    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(), client=client)

    with pytest.raises(RawObjectMissing) as missing:
        store.read(KEY)
    assert KEY not in str(missing.value)

    client.failure = _client_error("AccessDenied", 403, "HeadObject")
    with pytest.raises(RawObjectPermissionDenied) as denied:
        store.read(KEY)
    assert KEY not in str(denied.value)

    client.failure = ConnectTimeoutError(endpoint_url="https://synthetic.invalid")
    with pytest.raises(RawObjectStoreUnavailable) as unavailable:
        store.read(KEY)
    assert "synthetic.invalid" not in str(unavailable.value)

    client.failure = _client_error("XMinioStorageFull", 507, "PutObject")
    with pytest.raises(RawObjectStoreUnavailable, match="unavailable"):
        store.put_if_absent(KEY, BODY, DIGEST)


def test_closed_connection_is_transient_without_widening_unknown_errors() -> None:
    from botocore.exceptions import ConnectionClosedError

    client = FakeS3Client()
    store = S3RawObjectStore(_configuration(), client=client)
    client.failure = ConnectionClosedError(endpoint_url="https://synthetic.invalid")
    with pytest.raises(RawObjectStoreUnavailable):
        store.read(KEY)
    client.failure = RuntimeError("unknown private failure")
    with pytest.raises(RawCustodyError) as failure:
        store.read(KEY)
    assert not isinstance(failure.value, RawObjectStoreUnavailable)


@pytest.mark.parametrize(
    "kind,fault",
    [
        (kind, fault)
        for kind in ("raw", "code")
        for fault in ("success", "read", "oversize", "digest")
    ]
    + [("raw", "length"), ("raw", "invalid_length")],
)
def test_response_stream_closes_before_correction_or_return(kind, fault):
    client = FakeS3Client()
    if kind == "raw":
        store = S3RawObjectStore(_configuration(), client=client)
        key = KEY_V3
    else:
        store = S3CodeObjectStore(
            S3CodeObjectStoreConfig(
                bucket="synthetic-code",
                endpoint_url="http://127.0.0.1:9000",
                allow_insecure_http=True,
                region="us-east-1",
                retention_class="code-rebuildable",
                max_object_bytes=1024,
            ),
            client=client,
        )
        key = "code/v1/gix_v1_" + "a" * 64 + "/" + DIGEST + ".tar"
    store.put_if_absent(key, BODY, DIGEST)
    original = client.get_object
    active_fault = [fault]
    streams = []

    class Body(io.BytesIO):
        def __init__(self, content):
            super().__init__(content)
            self.closes = 0

        def read(self, size=-1):
            if active_fault[0] == "read":
                raise OSError("synthetic interrupted stream")
            return super().read(size)

        def close(self):
            self.closes += 1
            super().close()

    def get(**values):
        response = original(**values)
        response["Body"].close()
        content = (
            b"x" * 1025
            if active_fault[0] == "oversize"
            else b"x" * len(BODY)
            if active_fault[0] == "digest"
            else BODY
        )
        stream = Body(content)
        streams.append(stream)
        response["Body"] = stream
        if active_fault[0] == "length":
            response["ContentLength"] = len(BODY) + 1
        if active_fault[0] == "invalid_length":
            response["ContentLength"] = "invalid"
        return response

    client.get_object = get
    if fault == "success":
        assert store.read_verified(key, expected_digest=DIGEST) == BODY
    else:
        with pytest.raises(RawCustodyError):
            store.read_verified(key, expected_digest=DIGEST)
    assert streams[-1].closed and streams[-1].closes == 1
    active_fault[0] = "success"
    assert store.read_verified(key, expected_digest=DIGEST) == BODY
    assert streams[-1].closed and streams[-1].closes == 1
    # The store owns the response, not a supplied SDK client.
    borrowed_closed = []
    client.close = lambda: borrowed_closed.append(True)
    store.close()
    assert borrowed_closed == []


@pytest.mark.skipif(
    os.environ.get("FYRALIS_S3_INTEGRATION") != "1",
    reason="set FYRALIS_S3_INTEGRATION=1 with the disposable local stack",
)
def test_disposable_s3_create_duplicate_conflict_and_verified_read() -> None:
    import boto3

    client = boto3.client("s3", endpoint_url="http://127.0.0.1:9000", region_name="us-east-1")
    assert client.get_bucket_versioning(Bucket="fyralis-v1-raw")["Status"] == "Enabled"
    store = S3RawObjectStore(_configuration())
    try:
        store.check_ready()
        receipt = store.put_if_absent(KEY, BODY, DIGEST)
        assert receipt.content_digest == DIGEST
        assert store.put_if_absent(KEY, BODY, DIGEST) == receipt
        v3_receipt = store.put_if_absent(KEY_V3, BODY, DIGEST)
        assert isinstance(v3_receipt, RawObjectReceiptV3)
        assert store.put_if_absent(KEY_V3, BODY, DIGEST) == v3_receipt
        assert store.read_verified(KEY, expected_digest=DIGEST, expected_length=len(BODY)) == BODY
        assert (
            store.read_verified(KEY_V3, expected_digest=DIGEST, expected_length=len(BODY)) == BODY
        )

        changed = b"different live local bytes"
        with pytest.raises(RawCustodyConflict, match="different bytes"):
            store.put_if_absent(KEY, changed, hashlib.sha256(changed).hexdigest())

        command = RawCaptureCommandV1(
            tenant_id="tenant-synthetic",
            source_instance_id="jira:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=1,
            capture_id="0123456789abcdef0123456789abcdef",
            ingress_kind="jira_poll",
            stream_name="fyralis.v1.raw.jira",
        )
        page = SimpleNamespace(
            installation_generation=1,
            raw_response=BODY,
            raw_digest=DIGEST,
        )
        broker = InMemoryRawBroker()
        custody = capture_raw_page_v1(command, page, objects=store, broker=broker)
        assert store.read(custody.object_receipt.object_key) == BODY
        assert capture_raw_page_v1(command, page, objects=store, broker=broker) == custody
        for key in (KEY, KEY_V3, custody.object_receipt.object_key):
            versions = client.list_object_versions(Bucket="fyralis-v1-raw", Prefix=key)
            assert len(versions["Versions"]) == 1
            assert versions["Versions"][0]["VersionId"] not in ("", "null")
            assert versions["Versions"][0]["IsLatest"]
    finally:
        store.close()
        client.close()
