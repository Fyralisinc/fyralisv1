"""Question receipts close over issued State entries within the current reader's scope."""

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import HandleKind, PrincipalId, RunId
from fyralis.providers.codex_cli import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    ObjectLocalStateFormationContext,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run


def test_mixed_state_receipt_preserves_authorized_entry_and_excludes_private_basis(
    connection_factory,
    tenant,
):
    public_statement = "Cedar packing verified the signed pallet count."
    private_statement = "Cedar packing has a private payroll review."

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            wire = turn.model_dump_json()
            private_handle = make_run_handle(
                tenant,
                turn.context.snapshot,
                HandleKind.EVIDENCE,
                str(private.evidence_id),
            )
            assert private_statement not in wire
            assert str(private.evidence_id) not in wire and private_handle.token not in wire
            prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
            assert private_statement not in prompt
            assert private_handle.token not in prompt and "cedar-payroll-v1" not in prompt
            entries = tuple(e for group in turn.object_local_states for e in group.entries)
            assert [(entry.entry_version_id, entry.statement) for entry in entries] == [
                ("cedar-count-v1", public_statement),
            ]
            (entry,) = entries
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=entry.statement,
                                factual=True,
                                state_entry_version_ids=(entry.entry_version_id,),
                                citation_handles=entry.supporting_evidence_handles,
                            ),
                        ),
                        coverage_statement="The signed pallet count.",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    finance = principal(tenant, "finance-only").model_copy(
        update={"principal_id": PrincipalId("finance")}
    )
    viewer = principal(tenant).model_copy(update={"principal_id": PrincipalId("ceo")})
    owner = register_object(app.objects, tenant, "Cedar packing", "cedar-packing")
    public = commit_evidence(
        app.evidence,
        tenant,
        source="packing",
        item="count",
        content=public_statement,
    )
    private = commit_evidence(
        app.evidence,
        tenant,
        source="finance",
        item="payroll",
        content=private_statement,
        compartments=frozenset({"finance-only"}),
    )
    for original in (public, private):
        bind_objects(app.objects, original, (owner,), finance)
    context = _start_run(app.retrieval, app.journal, tenant, finance, private, "cedar-finance-seed")
    target = app.object_states.load(tenant, finance, context.snapshot, (owner.object_id,)).targets[
        0
    ]
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=i,
            operation="add",
            dimension=dimension,
            entry_id=entry_id,
            entry_version=1,
            entry_version_id=entry_id + "-v1",
            statement=statement,
            basis_evidence_ids=(original.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for i, (dimension, entry_id, statement, original) in enumerate(
            (
                ("Cedar packing signed pallet count", "cedar-count", public_statement, public),
                (
                    "Cedar packing private payroll review",
                    "cedar-payroll",
                    private_statement,
                    private,
                ),
            ),
            start=1,
        )
    )
    app.object_states.apply_effects(
        tenant,
        context.snapshot.scope_id,
        finance,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(public.evidence_id, private.evidence_id),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(item.entry_version_id for item in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="a" * 64,
                    model_evidence_ids=(public.evidence_id, private.evidence_id),
                    trigger_evidence_ids=(private.evidence_id,),
                    search_evidence_ids=(public.evidence_id,),
                ),
            ),
        ),
    )
    assert app.evidence.get(tenant, private.evidence_id, finance) == private
    assert app.evidence.get(tenant, private.evidence_id, viewer) is None

    released = app.answering.ask_with_receipt(
        QuestionRequest(
            tenant_id=tenant,
            principal=viewer,
            question_run_id=RunId("cedar-public-count"),
            question="What did Cedar packing verify about the signed pallet count?",
            state_candidate_version_ids=tuple(item.entry_version_id for item in mutations),
            config=SemanticExecutionConfig(product_question=True, max_search_rounds=0),
        )
    )
    assert released.answer.segments[0].text == public_statement
    assert released.receipt.evidence_ids == (public.evidence_id,)
    assert released.receipt.inputs.state_entry_ids == ("cedar-count-v1",)
    app.answering.reauthorize_saved(viewer, released)
    cold = compose_runtime(connection_factory, provider).answering.ask_with_receipt(
        released.receipt.request,
    )
    assert cold.answer.segments == released.answer.segments and cold.answer.replayed
    assert provider.calls == 1
