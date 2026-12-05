import base64
import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.connectors.erp_synthetic.assignment import (
    ErpAcknowledgementV1,
    ErpAssignmentV1,
    ErpCompletionV1,
)
from fyralis.connectors.erp_synthetic.spool import EncryptedErpSpool, SpoolFull


def assignment(index=1):
    return ErpAssignmentV1(
        tenant_id="synthetic_company_a",
        source_instance_id="erp_synthetic:synthetic_company_a",
        connector_installation_id="fabricated-a",
        installation_generation=1,
        resource_kind="parties",
        resource_id="parties",
        lane="live",
        cursor_before=f"opaque:{index}",
        capture_id=f"{index:032x}",
        captured_at=datetime(2026, 11, 25, tzinfo=UTC),
        fencing_token=1,
        lease_owner_id="edge",
        lease_proof="a" * 64,
        expires_at=datetime.now(UTC) + timedelta(seconds=60),
        configuration_reference="synthetic://synthetic_company_a/semantic",
    )


def completion(a):
    raw = b"SENTINEL_FABRICATED_PRIVATE_RESPONSE"
    return ErpCompletionV1(
        assignment=a,
        raw_base64=base64.b64encode(raw).decode(),
        raw_digest=hashlib.sha256(raw).hexdigest(),
        raw_length=len(raw),
        cursor_after="opaque:next",
        cycle_complete=False,
    )


def acknowledgement(c):
    return ErpAcknowledgementV1(
        assignment_digest=c.assignment.identity_digest(),
        capture_id=c.assignment.capture_id,
        raw_digest=c.raw_digest,
        raw_length=c.raw_length,
        resource_id=c.assignment.resource_id,
        lane=c.assignment.lane,
        cycle_complete=c.cycle_complete,
        installation_generation=c.assignment.installation_generation,
        lease_fencing_token=c.assignment.fencing_token,
        receipt_digest="b" * 64,
        object_key="raw/v3/" + "c" * 64,
        message_digest="d" * 64,
    )


def test_encrypted_fsynced_restart_and_matching_ack(tmp_path, monkeypatch):
    import os

    syncs = []
    original = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (syncs.append(fd), original(fd))[1])
    spool = EncryptedErpSpool(tmp_path, b"k" * 32)
    a = assignment()
    c = completion(a)
    spool.reserve(a)
    spool.store(c)
    assert len(syncs) >= 5
    for path in tmp_path.glob("*.spool"):
        sealed = path.read_bytes()
        assert c.exact_bytes() not in sealed and a.lease_proof.encode() not in sealed
        assert path.stat().st_mode & 0o777 == 0o600
    spool.close()
    recovered = EncryptedErpSpool(tmp_path, b"k" * 32)
    assert recovered.pending() == [(a, c)]
    with pytest.raises(ValueError, match="does not match"):
        recovered.acknowledge(c, acknowledgement(c).model_copy(update={"raw_digest": "f" * 64}))
    assert recovered.health()["items"] == 1
    recovered.acknowledge(c, acknowledgement(c))
    assert recovered.health() == {"items": 0, "bytes": 0, "oldest_item_age_seconds": 0.0}
    recovered.close()


def test_capacity_reserved_before_read_and_single_owner(tmp_path):
    spool = EncryptedErpSpool(tmp_path, b"k" * 32, max_items=1)
    spool.reserve(assignment())
    with pytest.raises(SpoolFull):
        spool.reserve(assignment(2))
    with pytest.raises(ValueError, match="active owner"):
        EncryptedErpSpool(tmp_path, b"k" * 32)
    assert spool.pending()[0][1] is None
    spool.close()


def test_wrong_key_tamper_and_identity_conflict_preserve_ciphertext(tmp_path):
    spool = EncryptedErpSpool(tmp_path, b"k" * 32)
    a = assignment()
    c = completion(a)
    spool.reserve(a)
    spool.store(c)
    with pytest.raises(ValueError, match="identity conflict"):
        spool.store(c.model_copy(update={"cursor_after": "different"}))
    spool.close()
    wrong = EncryptedErpSpool(tmp_path, b"x" * 32)
    with pytest.raises(ValueError, match="authentication"):
        wrong.pending()
    assert list(tmp_path.glob("*.spool"))
    wrong.close()


def test_parallel_spool_admission_respects_shared_sixteen_item_bound(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    spool = EncryptedErpSpool(tmp_path, b"k" * 32)

    def capture(index):
        a = assignment(index)
        spool.reserve(a)
        spool.store(completion(a))

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(capture, range(1, 17)))
    assert spool.health()["items"] == 16 and spool.health()["bytes"] <= 1048576
    assert spool.health()["oldest_item_age_seconds"] >= 0
    with pytest.raises(SpoolFull):
        spool.reserve(assignment(17))
    assert len(spool.pending()) == 16
    spool.close()
