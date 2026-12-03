"""Fresh whole-input authorization shares work without dropping uncited observations."""

import json
from unittest.mock import patch

import pytest

from fyralis.answering import QuestionNotAnswered
from fyralis.semantic_loop import SemanticRunConflict, learning_compat
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryRequest
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_capability_prefix_checks_unique_state_once_and_uncited_revocation_is_fresh(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel()
    model.seed_count = 2
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    ids = learning_compat.run_frontier_once(loop, frontier).seed_ids
    contexts = []
    for seed_id in ids:
        with connection_factory() as c:
            value = c.execute(
                "SELECT seed_json FROM semantic_runs.learning_seeds WHERE seed_id=%s",
                (seed_id,),
            ).fetchone()[0]
        from fyralis.semantic_loop.scientific_learning import LearningSeedProposal

        contexts.append(
            loop.prepare_question(
                request, seed_id, LearningSeedProposal.model_validate_json(json.dumps(value))
            )
        )
    with connection_factory() as c:
        value = c.execute(
            "SELECT model_request FROM semantic_runs.learning_batches WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
    discovery = LearningDiscoveryRequest.model_validate_json(json.dumps(value))
    expected = {
        e.entry_version_id for context in contexts for h in context.trajectories for e in h.entries
    } | {e.entry_version_id for e in discovery.frontier_entries}
    prefix = {"discovery": value, "questions": [contexts[0].model_dump(mode="json")]}

    def authorize():
        return loop._authorize_capability_basis(
            request.principal,
            request.model_dump(mode="json"),
            contexts[1].model_dump(mode="json"),
            prefix,
        )

    with patch.object(
        loop, "_check_learning_state_versions", wraps=loop._check_learning_state_versions
    ) as checks:
        authorize()
    assert checks.call_count == 1
    assert checks.call_args.args[1] == expected

    # There is no published claim citing this source. It was nevertheless observed and
    # must remain part of the original input closure, including on a subsequent operation.
    with connection_factory() as c:
        source, compartments = c.execute(
            "SELECT e.evidence_id,e.access_compartments FROM evidence.items e "
            "JOIN semantic_runs.object_local_state_entry_versions s ON s.tenant_id=e.tenant_id "
            "AND e.evidence_id=ANY(s.basis_evidence_ids) WHERE s.entry_version_id=%s LIMIT 1",
            (next(iter(expected)),),
        ).fetchone()
        c.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (["revoked-learning-input"], source),
        )
    with pytest.raises(SemanticRunConflict, match="no longer authorized"):
        authorize()
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (compartments, source),
        )
    authorize()


def test_failed_nested_boundary_discards_checked_inputs_and_success_cannot_leak():
    from fyralis.semantic_loop.capability_store import PostgresCapabilityStore

    store = PostgresCapabilityStore(lambda: None, lambda *args: None)
    with store.authorization_boundary() as checked:
        checked.add("learning-context:previous-check")
        with (
            pytest.raises(ValueError, match="fixture failure"),
            store.authorization_boundary() as nested,
        ):
            assert nested is checked
            nested.add("learning-context:tentative")
            raise ValueError("fixture failure")
        assert checked == set()
        checked.add("learning-context:restored-success")
    with store.authorization_boundary() as fresh:
        assert fresh == set()


def test_grouped_capability_readback_and_goal_inputs_recheck_uncited_sources(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from unittest.mock import Mock

    from fyralis.answering import QuestionAnsweringService, QuestionRequest
    from fyralis.foundation import RunId
    from fyralis.semantic_loop.capabilities import CapabilityReference
    from tests.semantic_loop.test_learning_publication_prerequisites import _publication

    class Grouped(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            publication = _publication(question.current())
            change = publication.changes[0]
            publication = publication.model_copy(
                update={
                    "changes": (
                        change,
                        change.model_copy(
                            update={
                                "key": "reported-scope",
                                "definition": change.definition.model_copy(
                                    update={
                                        "name": "Describe reported scope",
                                        "outcome": "Bounded scope",
                                    }
                                ),
                            }
                        ),
                    )
                }
            )
            question.explain("The recorded approval report supports only bounded descriptions.")
            question.publish_capabilities(publication.model_dump(mode="json"))
            question.submit(self.test_learning_hypothesis(question.current()))
            self.context = question.current()

    model = Grouped()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    assert loop.run_pass_with_tools(frontier, request).status == "completed"
    refs = model.context.capability_writes
    assert len(refs) == 2
    # Input preparation can be reused, but each fresh operation still authorizes
    # the exact complete basis; a grouped read checks the shared publication once.
    with patch.object(
        loop, "_authorize_learning_contexts", wraps=loop._authorize_learning_contexts
    ) as basis:
        serial = tuple(loop.capabilities.get(request.principal, ref) for ref in refs)
        assert basis.call_count == 2
        basis.reset_mock()
        grouped = loop.capabilities.get_many(request.principal, refs)
        assert grouped == serial
        assert basis.call_count == 1
    with loop.capabilities.authorization_boundary() as checked:
        loop.capabilities.get_many(request.principal, refs, review=False)
        assert checked and loop.capabilities._records.get()
        with pytest.raises(PermissionError):
            loop.capabilities.get(
                request.principal,
                CapabilityReference(
                    capability_id="missing-publication",
                    version=1,
                ),
            )
        assert not checked and not loop.capabilities._records.get()
        assert loop.capabilities.get_many(request.principal, refs) == grouped

    completed = loop.completed_input(frontier, request)
    observed = loop.observed_input(frontier, request)

    def authorize(principal, reference):
        if reference.purpose == "observed_context":
            loop.authorize_observed_input(principal, reference)
        else:
            loop.authorize_completed_input(principal, reference)

    answering = QuestionAnsweringService(
        loop._retrieval,
        Mock(),
        Mock(),
        evidence_ledger,
        capability_reader=loop.capabilities,
        learning_input_authorizer=authorize,
    )
    check = QuestionRequest(
        tenant_id=tenant,
        principal=request.principal,
        question_run_id=RunId("shared-input-read"),
        question="Authorize the overlapping completed and observed inputs.",
        learning_run_inputs=(completed, observed),
    )
    with patch.object(
        loop, "_check_learning_state_versions", wraps=loop._check_learning_state_versions
    ) as states:
        answering.reauthorize_feedback(check)
        assert states.call_count == 1
    uncited = model.context.trajectories[-1].entries[-1].entry_version_id
    with connection_factory() as c:
        source, compartments = c.execute(
            "SELECT e.evidence_id,e.access_compartments FROM evidence.items e "
            "JOIN semantic_runs.object_local_state_entry_versions s ON s.tenant_id=e.tenant_id "
            "AND e.evidence_id=ANY(s.basis_evidence_ids) WHERE s.entry_version_id=%s LIMIT 1",
            (uncited,),
        ).fetchone()
        c.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (["revoked-uncited-input"], source),
        )
    with pytest.raises(SemanticRunConflict, match="no longer authorized"):
        loop.capabilities.get_many(request.principal, refs)
    with pytest.raises(QuestionNotAnswered, match="no longer authorized"):
        answering.reauthorize_feedback(check)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (compartments, source),
        )
    assert loop.capabilities.get_many(request.principal, refs) == grouped
    answering.reauthorize_feedback(check)
    assert loop.run_pass_with_tools(frontier, request).replayed


def test_source_union_preserves_projected_scope_and_rejects_body_conflict(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from fyralis.foundation import EvidenceId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextBundle

    loop, _frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    with connection_factory() as c:
        evidence_id = c.execute("SELECT evidence_id FROM evidence.items LIMIT 1").fetchone()[0]
    context = loop._retrieval.bootstrap(
        tenant,
        request.principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=request.snapshot.scope_id,
            snapshot=request.snapshot,
            trigger_evidence_id=EvidenceId(evidence_id),
        ),
    )
    payload = context.model_dump(mode="json")
    first = payload["visible_evidence"][0]
    first["bound_object_handles"] = []
    first["references"] = []
    first["author_object_handle"] = None
    projected = ContextBundle.model_validate_json(json.dumps(payload))
    assert projected.visible_evidence[0] != context.visible_evidence[0]
    before = context.model_dump_json()
    with patch.object(loop._retrieval, "expose", wraps=loop._retrieval.expose) as expose:
        loop._authorize_source_contexts(request, (projected, context))
        assert expose.call_count == 1
        union = expose.call_args.args[2]
        assert ContextBundle.model_validate_json(union.model_dump_json()) == union
        assert union.visible_evidence[0] == context.visible_evidence[0]
    payload = context.model_dump(mode="json")
    payload["visible_evidence"][0]["content"] += " Tampered body."
    conflict = ContextBundle.model_validate_json(json.dumps(payload))
    with pytest.raises(SemanticRunConflict, match="handle changed content"):
        loop._authorize_source_contexts(request, (context, conflict))
    loop._authorize_source_contexts(request, (projected, context))
    assert context.model_dump_json() == before


def test_unchanged_native_capability_read_checks_cas_without_journaling_again(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.semantic_loop.errors import SemanticJournalError
    from tests.semantic_loop.test_learning_publication_prerequisites import _publication

    class Repeated(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **kwargs):
            seed_id = select(self.discover_learning(discovery))[0]
            question = prepare(seed_id)
            question.explain("Only the reported work is established; execution remains unknown.")
            question.publish_capabilities(_publication(question.current()).model_dump(mode="json"))

            def row():
                with connection_factory() as c:
                    return c.execute(
                        "SELECT xmin::text,issued_digest FROM semantic_runs.learning_conversations "
                        "WHERE seed_id=%s",
                        (seed_id,),
                    ).fetchone()

            before = row()
            first = question.read_capabilities({"limit": 8})
            assert first["capabilities"]
            assert row() == before
            assert question.read_capabilities({"limit": 8}) == first
            assert row() == before
            # A no-op must still reject a concurrently changed issued digest.
            with connection_factory() as c:
                c.execute(
                    "UPDATE semantic_runs.learning_conversations SET issued_digest=%s "
                    "WHERE seed_id=%s",
                    ("0" * 64, seed_id),
                )
            with pytest.raises(SemanticJournalError, match="read context changed"):
                question.read_capabilities({"limit": 8})
            with connection_factory() as c:
                c.execute(
                    "UPDATE semantic_runs.learning_conversations SET issued_digest=%s "
                    "WHERE seed_id=%s",
                    (before[1], seed_id),
                )
            question.submit(self.test_learning_hypothesis(question.current()))

    model = Repeated()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
    )
    assert loop.run_pass_with_tools(frontier, request).status == "completed"


def test_capability_read_owns_returned_authority_and_publication_keeps_full_uncited_input(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.foundation import RunId
    from tests.retrieval.conftest import commit_evidence
    from tests.semantic_loop.test_learning_publication_prerequisites import _publication

    late = commit_evidence(
        evidence_ledger,
        tenant,
        source="late-read",
        item="late",
        locator="jira://offline/LATE-READ",
        content="A later unrelated detail remains unknown.",
    )

    class ReadAfterPublication(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **kwargs):
            question = prepare(select(self.discover_learning(discovery))[0])
            publication = _publication(question.current()).model_dump(mode="json")
            question.explain("Describe reported work; execution and reliability remain unknown.")
            saved = question.publish_capabilities(publication)
            question.read_source("jira://offline/LATE-READ", 0)
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (["withdrawn-late-input"], late.evidence_id),
                )
            # Reading independently authorized records does not reconstruct unrelated inputs.
            with patch.object(
                loop,
                "_authorize_resumed_learning_context",
                side_effect=AssertionError("Read reopens the entire question"),
            ):
                assert question.read_capabilities({"limit": 8})["capabilities"]
            # Even exact publication replay must check the caller's full uncited input.
            with pytest.raises((PermissionError, SemanticRunConflict)):
                question.publish_capabilities(publication)
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    ([], late.evidence_id),
                )
            assert question.publish_capabilities(publication) == saved
            question.submit(self.test_learning_hypothesis(question.current()))

    model = ReadAfterPublication()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
    )
    seed = seed.model_copy(
        update={
            "snapshot": loop._retrieval.freeze_snapshot(
                tenant,
                seed.principal,
                RunId("late-read-snapshot"),
            )
        }
    )
    assert loop.run_pass_with_tools(frontier, seed).status == "completed"
