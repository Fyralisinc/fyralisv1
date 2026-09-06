import hashlib
import json
import stat

import pytest

from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyConflict,
    TrialFileCustody,
)


def authority(generation: int = 1) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=generation,
        configuration_digest="a" * 64,
    )


def test_capture_root_is_fenced_to_one_exact_installation_generation(tmp_path) -> None:
    custody = TrialFileCustody(tmp_path)
    custody.bind_authority(authority())
    custody.bind_authority(authority())

    with pytest.raises(TrialCustodyConflict, match="authority"):
        TrialFileCustody(tmp_path).bind_authority(authority(generation=2))

    rendered = (tmp_path / "authority.json").read_text()
    assert "tenant-synthetic" in rendered
    assert "installation_generation" in rendered
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700
    assert stat.S_IMODE((tmp_path / "authority.json").stat().st_mode) == 0o600


def test_raw_bytes_and_receipt_are_durable_before_cursor_advances(tmp_path) -> None:
    stages: list[str] = []

    def interrupt(stage: str) -> None:
        stages.append(stage)
        if stage == "receipt_durable":
            raise RuntimeError("synthetic interruption")

    raw = b'{"ok":true,"items":["caf\xc3\xa9"]}'
    custody = TrialFileCustody(tmp_path, after_stage=interrupt)
    with pytest.raises(RuntimeError, match="synthetic interruption"):
        custody.commit_page(
            source_type="slack",
            resource_id="history:C123",
            cursor_before=None,
            cursor_after="next-1",
            complete=False,
            raw_response=raw,
        )

    assert stages == ["raw_durable", "receipt_durable"]
    assert next(iter((tmp_path / "raw").glob("*.json"))).read_bytes() == raw
    assert TrialFileCustody(tmp_path).checkpoint("slack", "history:C123").sequence == 0

    resumed = TrialFileCustody(tmp_path).commit_page(
        source_type="slack",
        resource_id="history:C123",
        cursor_before=None,
        cursor_after="next-1",
        complete=False,
        raw_response=raw,
    )
    checkpoint = TrialFileCustody(tmp_path).checkpoint("slack", "history:C123")
    assert resumed.sequence == 1
    assert checkpoint.sequence == 1
    assert checkpoint.cursor == "next-1"
    assert checkpoint.complete is False


def test_duplicate_resume_is_idempotent_but_changed_bytes_conflict(tmp_path) -> None:
    custody = TrialFileCustody(tmp_path)
    arguments = {
        "source_type": "notion",
        "resource_id": "blocks:page-1",
        "cursor_before": None,
        "cursor_after": None,
        "complete": True,
        "raw_response": b'{"results":[]}',
    }
    first = custody.commit_page(**arguments)
    duplicate = custody.commit_page(**arguments)
    assert duplicate == first
    assert len(list((tmp_path / "raw").glob("*.json"))) == 1
    assert len(list((tmp_path / "receipts").rglob("*.json"))) == 1

    with pytest.raises(TrialCustodyConflict, match="different page"):
        custody.commit_page(**{**arguments, "raw_response": b'{"results":[{}]}'})


def test_receipts_are_content_free_and_resource_names_cannot_escape_root(tmp_path) -> None:
    raw = b'{"secret_content":"never copy into receipt"}'
    receipt = TrialFileCustody(tmp_path).commit_page(
        source_type="slack",
        resource_id="../../outside",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=raw,
    )
    receipt_bytes = next((tmp_path / "receipts").rglob("*.json")).read_bytes()
    assert b"secret_content" not in receipt_bytes
    assert receipt.raw_digest == hashlib.sha256(raw).hexdigest()
    assert json.loads(receipt_bytes)["raw_object_key"] == receipt.raw_object_key
    assert not (tmp_path.parent / "outside").exists()


def test_tampered_raw_object_or_receipt_chain_is_rejected(tmp_path) -> None:
    custody = TrialFileCustody(tmp_path)
    receipt = custody.commit_page(
        source_type="notion",
        resource_id="page:one",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=b'{"id":"one"}',
    )
    (tmp_path / receipt.raw_object_key).write_bytes(b'{"id":"tampered"}')
    with pytest.raises(TrialCustodyConflict, match="raw object"):
        custody.read_resource_pages("notion", "page:one")


def test_capture_seal_requires_complete_resources_and_detects_later_tamper(tmp_path) -> None:
    custody = TrialFileCustody(tmp_path)
    custody.bind_authority(authority())
    custody.commit_page(
        source_type="slack",
        resource_id="history:C1",
        cursor_before=None,
        cursor_after="next",
        complete=False,
        raw_response=b'{"messages":[]}',
    )
    with pytest.raises(TrialCustodyConflict, match="not complete"):
        custody.seal("slack", ("history:C1",))
    custody.commit_page(
        source_type="slack",
        resource_id="history:C1",
        cursor_before="next",
        cursor_after=None,
        complete=True,
        raw_response=b'{"messages":[]}',
    )
    manifest = custody.seal("slack", ("history:C1",))
    assert custody.verify_sealed() == manifest
    receipt = custody.read_resource_pages("slack", "history:C1")[0][0]
    (tmp_path / receipt.raw_object_key).write_bytes(b"tampered")
    with pytest.raises(TrialCustodyConflict, match="raw object"):
        custody.verify_sealed()
