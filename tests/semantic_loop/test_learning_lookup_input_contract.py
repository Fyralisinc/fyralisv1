"""Ordinary native Inquiry reads must remain in Learning's full-input closure."""

from fyralis.foundation import FrozenClock, RunId
from fyralis.semantic_loop import PostgresRunJournal, SemanticRunConflict
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _lookup_input_contract(
    connection_factory, instant, evidence_ledger, object_registry, tenant, *, late
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Lookup-only project", "lookup-only-project")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="lookup-input",
        item="independent-note",
        content="Lookup-only project still needs a bounded retention confirmation.",
    )
    bind_objects(object_registry, source, (owner,), viewer)
    question_text = "What is the lookup-only project's retention confirmation?"
    resolution = "The independently recorded retention confirmation for lookup-only project."

    class LookupModel(ScientificModel):
        denied = False
        inquiry_id = None

        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            initial = question.current()
            if late:
                # The source predates the frozen cutoff, but this canonical Inquiry
                # did not exist when either initial input index was delivered.
                assert question_text not in discovery.open_investigation_questions
                assert not initial.open_inquiry_candidates
                open_inquiry()
            else:
                assert question_text in discovery.open_investigation_questions
            assert initial.capability_need is None
            assert initial.capability_inquiry_reads == ()
            assert not initial.search_rounds
            assert initial.goal_context is None
            assert str(source.evidence_id) not in initial.model_dump_json()
            assert str(source.evidence_id) not in discovery.model_dump_json()
            assert source.evidence_sequence <= request.snapshot.evidence_cutoff_sequence

            page = question.lookup_investigations(
                {
                    "question": question_text,
                    "resolution_need": resolution,
                    "limit": 20,
                }
            )
            assert any(
                i["investigation_id"] == self.inquiry_id and i["question"] == question_text
                for i in page["items"]
            )
            assert question.current().capability_inquiry_reads == ()
            assert question.current().inquiry_lookup_deliveries[-1].investigation_ids == (
                self.inquiry_id,
            )
            publication = _publication(question.current())
            # The publication cites existing State, never this Inquiry or its source.
            assert str(source.evidence_id) not in publication.model_dump_json()
            question.explain("The observed approval reports support only bounded descriptions.")
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['lookup-private'] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (str(tenant), str(source.evidence_id)),
                )
            try:
                published = question.publish_capabilities(publication.model_dump(mode="json"))
            except (SemanticRunConflict, PermissionError):
                self.denied = True
            finally:
                with connection_factory() as connection:
                    connection.execute(
                        "UPDATE evidence.items SET access_compartments='{}' "
                        "WHERE tenant_id=%s AND evidence_id=%s",
                        (str(tenant), str(source.evidence_id)),
                    )
            if self.denied:
                published = question.publish_capabilities(publication.model_dump(mode="json"))
            assert published["status"] == "published"
            question.submit(self.test_learning_hypothesis(question.current()))
            self.context = question.current()

    model = LookupModel()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    def open_inquiry():
        context = _run(
            loop._retrieval,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
            tenant,
            viewer,
            source,
            "lookup-only-inquiry-open",
        )
        receipt = loop._investigations.apply_effects(
            tenant,
            RunId("lookup-only-inquiry-open"),
            (
                _open_effect(
                    question=question_text,
                    resolution_need=resolution,
                    focus_object_ids=(owner.object_id,),
                    seed_evidence_ids=(source.evidence_id,),
                ),
            ),
            (),
            principal=viewer,
            snapshot=context.snapshot,
            max_open=1_000,
            inactivity_window=10_000,
        )
        assert len(receipt.opened_investigation_ids) == 1
        model.inquiry_id = receipt.opened_investigation_ids[0]

    if not late:
        open_inquiry()
    result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed"
    assert len(model.context.capability_writes) == 1
    published = loop.capabilities.get_many(request.principal, model.context.capability_writes)
    assert len(published) == 1

    class ColdModel(ScientificModel):
        def run_learning_pass_with_tools(self, *args, **kwargs):
            raise AssertionError("Cold completed replay must not invoke a provider session")

    cold_model = ColdModel()
    cold = restart(loop, cold_model)
    replay = cold.run_pass_with_tools(frontier, request)
    assert replay.replayed
    assert replay.status == "completed"
    # provider_sessions describes the saved original pass, not calls made by replay.
    assert not cold_model.discovery_requests and not cold_model.hypothesis_requests
    assert (
        cold.capabilities.get_many(request.principal, model.context.capability_writes) == published
    )
    assert model.denied, (
        "An ordinary native Inquiry lookup exposed question text, but revoking its sole "
        "source did not prevent uncited capability publication. Lookup-only deliveries "
        "must remain in full-input authorization after acquisition."
    )
    return {"denied": model.denied, "published": len(published), "cold_replayed": replay.replayed}


def test_initial_inquiry_input_revocation_denies_then_restores_publication_and_cold_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    _lookup_input_contract(
        connection_factory, instant, evidence_ledger, object_registry, tenant, late=False
    )


def test_lookup_only_inquiry_input_revocation_denies_then_restores_publication_and_cold_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    receipt = _lookup_input_contract(
        connection_factory, instant, evidence_ledger, object_registry, tenant, late=True
    )
    assert receipt == {"denied": True, "published": 1, "cold_replayed": True}


def test_native_discovery_excludes_inquiry_supported_only_after_the_seed_snapshot(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    text = "What is the newly arrived release approval?"

    class SnapshotModel(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            assert text not in discovery.open_investigation_questions
            assert all(i.question != text for i in discovery.resumable_investigations)
            super().run_learning_pass_with_tools(discovery, select, prepare, **options)

    model = SnapshotModel()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="post-snapshot-inquiry",
        item="later-note",
        content="A new release approval arrived after this Learning snapshot was frozen.",
    )
    assert source.evidence_sequence > request.snapshot.evidence_cutoff_sequence
    with connection_factory() as connection:
        owner = connection.execute(
            "SELECT object_id FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s ORDER BY learning_sequence LIMIT 1",
            (str(tenant),),
        ).fetchone()[0]
    context = _run(
        loop._retrieval,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        request.principal,
        source,
        "post-snapshot-inquiry-open",
    )
    opened = loop._investigations.apply_effects(
        tenant,
        RunId("post-snapshot-inquiry-open"),
        (
            _open_effect(
                question=text,
                resolution_need="Find the newly arrived release approval.",
                focus_object_ids=(owner,),
                seed_evidence_ids=(source.evidence_id,),
            ),
        ),
        (),
        principal=request.principal,
        snapshot=context.snapshot,
        max_open=1_000,
        inactivity_window=10_000,
    )
    assert len(opened.opened_investigation_ids) == 1
    assert loop.run_pass_with_tools(frontier, request).status == "completed"
    cold = restart(loop, ScientificModel())
    assert cold.run_pass_with_tools(frontier, request).replayed
