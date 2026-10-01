"""Native source reads use exact issued Evidence hydration, without unrelated State work."""

from datetime import UTC, datetime

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.foundation import HandleKind, SourceInstanceId
from fyralis.retrieval import RetrievalStaleSnapshot, make_run_handle
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def test_native_shared_read_is_wired_narrow_and_reauthorizes(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory, tenant, ("A source mentions ⟦citation⟧ literally.",)
    )
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement(str(viewer.principal_id)))),
        "initial-read-doc",
    )

    class Native:
        supports_atomic_joint_submission = True
        supports_narrow_evidence_reads = True
        supports_identity_selectors = True
        supports_source_key_identity = True

        def propose_atomic_joint_batch(
            self, request, sources, search, lookup, current, **callbacks
        ):
            reader = callbacks["read_evidence_contents"]
            handle = request.context.trigger.evidence_handles[0].token
            original = app.semantic_loop._preview_identity_state
            app.semantic_loop._preview_identity_state = lambda _: pytest.fail("State prepared")
            try:
                assert reader((handle,)) == {handle: "A source mentions \\⟦citation⟧ literally."}
                assert reader((handle,)) == {handle: "A source mentions \\⟦citation⟧ literally."}
                with pytest.raises(ValueError, match="unique issued handles"):
                    reader(("h_unissued",))
                ledger.append_document_entitlement(
                    tenant,
                    SourceInstanceId("knowledge-docs"),
                    "annual-plan",
                    _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
                    "revoke-read-document",
                )
                with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
                    reader((handle,))
            finally:
                app.semantic_loop._preview_identity_state = original
            raise RuntimeError("narrow native read verified")

    with pytest.raises(RuntimeError, match="narrow native read verified"):
        SharedIdentityBatchRunner(app, Native(), CONFIG).run(viewer, ids)


def test_handle_hydration_matches_id_hydration_and_rejects_other_scope(connection_factory, tenant):
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalHandleError

    app, ids, viewer = staged(connection_factory, tenant, ("One source for exact read.",))
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION, trigger_evidence_ids=ids, scope_id="read-scope"
        ),
    )
    handle = make_run_handle(tenant, context.snapshot, HandleKind.EVIDENCE, str(ids[0]))
    assert app.retrieval.hydrate_evidence_handles(
        tenant, viewer, context.snapshot, (handle,)
    ) == app.retrieval.hydrate_evidence(tenant, viewer, context.snapshot, ids)
    other = make_run_handle(
        tenant,
        context.snapshot.model_copy(update={"scope_id": "another-run"}),
        HandleKind.EVIDENCE,
        str(ids[0]),
    )
    with pytest.raises(RetrievalHandleError):
        app.retrieval.hydrate_evidence_handles(tenant, viewer, context.snapshot, (other,))
