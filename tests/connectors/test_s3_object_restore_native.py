"""Explicit local S3 proof using only nonce-owned versioned buckets and fictional content."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from pathlib import Path

import pytest

from fyralis.app.github_code_custody import GitHubCodeSnapshotCustodyV1, S3CodeSnapshotResolverV1
from fyralis.connectors.runtime import (
    RawCustodyConflict,
    RawObjectIntegrityError,
    RawObjectStoreUnavailable,
    S3CodeObjectStore,
    S3CodeObjectStoreConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from tests.app.test_github_code_snapshot_custody import _authority, _identity, _receipt, _repository


def test_native_raw_and_code_restore_closes_streams_and_materializes(tmp_path: Path) -> None:
    if os.environ.get("FYRALIS_OBJECT_RESTORE_INTEGRATION") != "1":
        pytest.skip("explicitly configure the existing local object store for owned-bucket proof")
    import boto3

    endpoint = os.environ["FYRALIS_TEST_OBJECT_ENDPOINT"]
    assert endpoint.startswith("http://127.0.0.1:")
    client = boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1")
    cold = boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1")
    prefix = "fyralis-object-proof-" + uuid.uuid4().hex[:20]
    buckets = {role: prefix + "-" + role for role in ("raw-src", "raw-dst", "code-src", "code-dst")}
    before = {b["Name"] for b in client.list_buckets()["Buckets"]}
    assert not before & set(buckets.values())
    owned = []
    opened = []
    fault = [None]

    def trace(sdk):
        get = sdk.get_object

        def traced(**values):
            response = get(**values)
            stream = response["Body"]
            count = {"closes": 0}
            close = stream.close

            def closed():
                count["closes"] += 1
                close()

            stream.close = closed
            opened.append(count)
            if fault[0] == "length":
                response["ContentLength"] += 1
            if fault[0] == "read":

                def interrupted(*args):
                    raise OSError("synthetic interrupted native body")

                stream.read = interrupted
            return response

        sdk.get_object = traced

    trace(client)
    trace(cold)

    def raw(bucket, sdk):
        return S3RawObjectStore(
            S3RawObjectStoreConfig(
                bucket=bucket,
                endpoint_url=endpoint,
                allow_insecure_http=True,
                region="us-east-1",
                retention_class="raw-30d",
            ),
            client=sdk,
        )

    def code(bucket, sdk):
        return S3CodeObjectStore(
            S3CodeObjectStoreConfig(
                bucket=bucket,
                endpoint_url=endpoint,
                allow_insecure_http=True,
                region="us-east-1",
                retention_class="code-rebuildable",
            ),
            client=sdk,
        )

    source = tmp_path / "repository"
    cache = tmp_path / "cache"
    try:
        for bucket in buckets.values():
            client.create_bucket(Bucket=bucket)
            owned.append(bucket)
            client.put_bucket_versioning(
                Bucket=bucket, VersioningConfiguration={"Status": "Enabled"}
            )
        rs, rd = raw(buckets["raw-src"], client), raw(buckets["raw-dst"], client)
        cs, cd = code(buckets["code-src"], client), code(buckets["code-dst"], client)
        body = b'{"synthetic":"recovered page"}'
        digest = hashlib.sha256(body).hexdigest()
        key = "raw/v3/" + hashlib.sha256(prefix.encode()).hexdigest()
        original = rs.put_if_absent(key, body, digest)
        repository = _repository(tmp_path)
        custody = GitHubCodeSnapshotCustodyV1(
            cs, authority_reader=_authority, maximum_files=10, maximum_bytes=100_000
        )
        snapshot = custody.capture(
            repository, identity=_identity(), source_receipt=_receipt(repository, _identity())
        )
        fault[0] = "length"
        with pytest.raises(RawObjectIntegrityError):
            rs.read_verified(key, expected_digest=digest)
        assert opened[-1]["closes"] == 1
        fault[0] = "read"
        with pytest.raises(RawObjectStoreUnavailable):
            cs.read_verified(snapshot.custody_key, expected_digest=snapshot.custody_digest)
        assert opened[-1]["closes"] == 1
        fault[0] = None
        restored = rd.put_if_absent(key, rs.read_verified(key, expected_digest=digest), digest)
        assert restored == original
        archive = cs.read_verified(snapshot.custody_key, expected_digest=snapshot.custody_digest)
        cr = cd.put_if_absent(snapshot.custody_key, archive, snapshot.custody_digest)
        assert rd.put_if_absent(key, body, digest) == restored
        assert cd.put_if_absent(snapshot.custody_key, archive, snapshot.custody_digest) == cr
        changed = b"different synthetic bytes"
        with pytest.raises(RawCustodyConflict):
            rd.put_if_absent(key, changed, hashlib.sha256(changed).hexdigest())
        with pytest.raises(RawObjectIntegrityError):
            cd.put_if_absent(snapshot.custody_key, changed, hashlib.sha256(changed).hexdigest())
        assert raw(buckets["raw-dst"], cold).read_verified(key, expected_digest=digest) == body
        cache.mkdir(mode=0o700)
        materialized = S3CodeSnapshotResolverV1(
            code(buckets["code-dst"], cold), cache_root=cache
        ).resolve(snapshot)
        assert (
            materialized / "src/worker.py"
        ).read_text() == "def durable_checkpoint():\n    return 'captured'\n"
        for bucket, objkey in [
            (buckets["raw-src"], key),
            (buckets["raw-dst"], key),
            (buckets["code-src"], snapshot.custody_key),
            (buckets["code-dst"], snapshot.custody_key),
        ]:
            versions = client.list_object_versions(Bucket=bucket)["Versions"]
            assert len(versions) == 1 and versions[0]["Key"] == objkey
            assert versions[0]["VersionId"] not in ("", "null")
        assert opened and all(item["closes"] == 1 for item in opened)
        (tmp_path / "native-receipt.json").write_text(
            json.dumps(
                {
                    "scope": "synthetic local S3 raw/code custody only",
                    "objects": 4,
                    "streams_opened_and_explicitly_closed_once": len(opened),
                    "raw_receipt_preserved": True,
                    "code_snapshot": snapshot.model_dump(mode="json"),
                    "cold_raw_and_code_materialization": True,
                    "duplicate_and_conflict_controls": True,
                    "version_ids_preserved": False,
                    "buckets": buckets,
                    "retention_markers_not_lifecycle_qualification": True,
                },
                indent=2,
            )
            + "\n"
        )
    finally:
        for bucket in owned:
            listing = client.list_object_versions(Bucket=bucket)
            objects = [
                {"Key": v["Key"], "VersionId": v["VersionId"]}
                for name in ("Versions", "DeleteMarkers")
                for v in listing.get(name, [])
            ]
            if objects:
                result = client.delete_objects(Bucket=bucket, Delete={"Objects": objects})
                assert not result.get("Errors")
            client.delete_bucket(Bucket=bucket)
        after = {b["Name"] for b in client.list_buckets()["Buckets"]}
        assert not after & set(buckets.values()) and before <= after
        for directory in (source, cache):
            if directory.exists():
                for p in [directory, *directory.rglob("*")]:
                    p.chmod(0o700 if p.is_dir() else 0o600)
                shutil.rmtree(directory)
        (tmp_path / "cleanup.json").write_text(
            json.dumps(
                {
                    "owned_buckets_and_versions_absent": True,
                    "owned_workspaces_retired": True,
                    "existing_buckets_preserved": True,
                    "owned": owned,
                }
            )
            + "\n"
        )
        client.close()
        cold.close()
