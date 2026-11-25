"""Every current identity resolver must honor the same complete readable merge path."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.foundation import HandleKind, ObjectId, PrincipalContext, RunHandle, TenantId
from fyralis.objects import ObjectAccessDenied, ObjectKind, SourceReferenceInput
from fyralis.objects import postgres as registry_module
from fyralis.objects.types import Object


@pytest.fixture
def resolution_world(monkeypatch):
    tenant = TenantId("resolution-paths")
    viewer = PrincipalContext(tenant_id=tenant, principal_id="reader", policy_version=1)
    origin, target = ObjectId("origin"), ObjectId("target")
    objects = {
        identifier: Object(
            object_id=identifier,
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name=name,
            aliases=(),
            object_version=7,
            created_at=datetime(2026, 10, 30, tzinfo=UTC),
        )
        for identifier, name in ((origin, "Origin"), (target, "Target"))
    }
    state = {"path_visible": True}
    calls = []

    class Cursor:
        def execute(self, *args, **kwargs):
            raise AssertionError("Pure resolver harness must not execute SQL")

    connection = SimpleNamespace(
        cursor=lambda **kwargs: nullcontext(Cursor()),
        transaction=nullcontext,
    )
    registry = registry_module.ObjectRegistry(lambda: nullcontext(connection), None)
    monkeypatch.setattr(registry_module, "_registry_lock", lambda *args, **kwargs: None)
    monkeypatch.setattr(registry_module, "_registry_version", lambda *args: 7)
    monkeypatch.setattr(registry_module, "_resolve_text_ids", lambda *args: (origin,))
    monkeypatch.setattr(registry_module, "_reference_visible", lambda *args: True)
    monkeypatch.setattr(registry_module, "_source_reference_object_id", lambda *args: origin)
    monkeypatch.setattr(registry_module, "_identity_visible", lambda *args: True)
    monkeypatch.setattr(registry_module, "_load_object", lambda _c, _t, oid: objects[oid])
    monkeypatch.setattr(registry_module, "_visible_aliases", lambda _c, obj, _p: obj)
    monkeypatch.setattr(registry_module, "_representative_id", lambda *args: target)

    def authorized(_cursor, requested_tenant, principal, requested, *args, **kwargs):
        assert requested_tenant == tenant and principal == viewer
        calls.append(tuple(requested))
        return {oid: target for oid in requested if state["path_visible"]}

    monkeypatch.setattr(registry_module, "visible_identity_representatives", authorized)
    return SimpleNamespace(
        tenant=tenant,
        viewer=viewer,
        origin=origin,
        target=target,
        objects=objects,
        registry=registry,
        state=state,
        calls=calls,
        reference=SourceReferenceInput(
            source_instance_id="instance",
            namespace="author",
            value="native-user",
        ),
    )


@pytest.mark.parametrize("boundary", ["name", "reference", "grounding"])
def test_current_resolvers_refuse_hidden_merge_path_then_recover_on_restoration(
    resolution_world,
    boundary,
):
    w = resolution_world
    w.state["path_visible"] = False
    if boundary == "name":
        denied = w.registry.resolve(w.tenant, "Origin", w.viewer)
        assert denied.object_handles == ()
    elif boundary == "reference":
        assert w.registry.resolve_source_reference(w.tenant, w.reference, w.viewer) is None
    else:
        with pytest.raises(ObjectAccessDenied):
            w.registry.ground(
                w.tenant,
                "Target",
                (RunHandle(kind=HandleKind.OBJECT, token=w.origin),),
                principal=w.viewer,
            )
    assert w.calls == [(w.origin,)]

    # No stored receipt or old endpoint visibility can substitute for current
    # complete-path authority. Restoration returns the actual representative.
    w.state["path_visible"] = True
    if boundary == "name":
        restored = w.registry.resolve(w.tenant, "Origin", w.viewer)
        assert tuple(handle.token for handle in restored.object_handles) == (w.target,)
    elif boundary == "reference":
        assert (
            w.registry.resolve_source_reference(
                w.tenant,
                w.reference,
                w.viewer,
            )
            == w.objects[w.target]
        )
    else:
        restored = w.registry.ground(
            w.tenant,
            "Target",
            (RunHandle(kind=HandleKind.OBJECT, token=w.origin),),
            principal=w.viewer,
        )
        assert restored.is_complete
        assert tuple(
            handle.token for item in restored.resolutions for handle in item.object_handles
        ) == (w.target,)
    assert w.calls == [(w.origin,), (w.origin,)]
