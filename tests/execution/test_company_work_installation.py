import base64
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.foundation import AccessLabel, EvidenceId, FrozenClock, PrincipalId, TenantId
from fyralis.product.artifacts import ArtifactUpload
from fyralis.tools import ToolRef, ToolRejected
from tests.retrieval.conftest import principal


class NoModel:
    def deliberate(self, request):
        raise AssertionError("Local custody must not invoke a semantic model")

    def next(self, context):
        raise AssertionError("Local custody must not invoke a work model")


def test_normal_install_upload_journal_replay_read_authority_and_restart(
    connection_factory, tmp_path
):
    tenant = TenantId("company-install")
    p = principal(tenant)
    clock = FrozenClock(datetime(2026, 10, 29, tzinfo=UTC))

    def installed():
        host = CompanyWorkInstallation(
            connection_factory,
            tenant_id=tenant,
            model=NoModel(),
            workspaces={"company-files": (tmp_path, AccessLabel(tenant_id=tenant))},
            authority=lambda p, c: None,
            references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
            reference_authorized=lambda p, r: False,
            authorize_binding=lambda p, b: False,
            can_manage=lambda p, t: p.tenant_id == t,
            clock=clock,
        )
        runtime = compose_runtime(
            connection_factory, NoModel(), clock=clock, company_work_installation=host
        )
        assert runtime.work_installation is host and runtime.work is host.work
        return host

    host = installed()
    raw = b"order_id,received_quantity\nPO100,80\n"
    args = ArtifactUpload(
        command_id="upload-1",
        resource_id="company-files",
        artifact_id="receipts.csv",
        media_type="text/csv",
        data_base64=base64.b64encode(raw).decode(),
    )
    with pytest.raises(ToolRejected):
        host.upload(p, args, raw)
    host.grant_local_tools(p, (p,), valid_until=clock.now() + timedelta(days=2))
    ref = host.upload(p, args, raw)
    assert host.artifacts.read(p, ref) == raw
    assert host.upload(p, args, raw) == ref
    annotated = host.capture(p, ref)
    assert host.artifacts.read(p, annotated) == raw
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.actions "
            "WHERE tenant_id=%s AND command_id='upload-1'",
            (str(tenant),),
        ).fetchall() == [("confirmed",)]
    restarted = installed()
    assert restarted.upload(p, args, raw) == ref
    assert restarted.capture(p, ref) == annotated
    assert restarted.read_action(p, "upload-1").status == "completed"
    viewer = p.model_copy(update={"principal_id": PrincipalId("authorized-collaborator")})
    restarted.grant_local_tools(p, (viewer,), valid_until=clock.now() + timedelta(days=2))
    item = restarted.evidence.get(tenant, EvidenceId(annotated.evidence_id), viewer)
    assert restarted.artifacts.is_current(viewer, annotated)
    import json

    body = json.loads(item.candidate.content)
    assert body.get("native_principal") == str(p.principal_id), body
    assert restarted._shared_output_current(viewer, item, body["native_command"], annotated)
    assert restarted._source_current(viewer, item)
    assert restarted.artifacts.read(viewer, annotated) == raw
    write_ref = ToolRef(tool_id="artifact.upload", version=1)
    viewer_upload = restarted.authority.grant(viewer, write_ref)
    restarted.authority.put_grant(
        p, viewer_upload.model_copy(update={"revoked": True}), expected=viewer_upload
    )
    assert restarted._source_current(viewer, item)
    assert not restarted._shared_output_current(viewer, item, "absent-receipt", annotated)
    outsider = viewer.model_copy(update={"tenant_id": TenantId("foreign-company")})
    assert not restarted._source_current(outsider, item)

    replacement = raw.replace(b"80", b"85")
    next_ref = restarted.upload(
        p,
        args.model_copy(
            update={"command_id": "upload-2", "expected_revision": ref.logical_revision}
        ),
        replacement,
    )
    next_item = restarted.evidence.get(tenant, EvidenceId(next_ref.evidence_id), viewer)
    assert not restarted._source_current(viewer, item)
    assert restarted._source_current(viewer, next_item)
    preview = restarted.authority.grant(viewer, ToolRef(tool_id="artifact.preview", version=1))
    restarted.authority.put_grant(p, preview.model_copy(update={"revoked": True}), expected=preview)
    assert not restarted._source_current(viewer, next_item)
    grant = restarted.authority.grant(p, write_ref)
    restarted.authority.put_grant(p, grant.model_copy(update={"revoked": True}), expected=grant)
    with pytest.raises(ToolRejected):
        restarted.upload(
            p,
            args.model_copy(update={"command_id": "upload-denied", "artifact_id": "new.csv"}),
            raw,
        )
    assert restarted.artifacts.read(p, ref) == raw
    assert restarted.artifacts.head(p, "company-files", "new.csv") is None
