import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from psycopg import Connection

from fyralis.app.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    _worker_principal_from_state,
)
from fyralis.app.companyyear_bundle import CorpusExecutionJournal, iter_execution_events
from fyralis.evaluation.corpus import CorpusPartition
from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.evaluation.long_horizon import (
    LongHorizonEntity,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonSignal,
    LongHorizonSource,
    OracleOperation,
)
from fyralis.evaluation.native_sources import NativeSourceRecord, emit_native_record
from fyralis.evidence import EvidenceKind, RevisionCapability
from fyralis.foundation import SourceInstanceId
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningProposal,
    LearningSeedProposal,
    RunCapability,
)
from tests.evaluation.test_corpus_executor import (
    _corpus,
    _tiny_checkpoint,
    _tiny_oracle,
    _tiny_signal,
    _write_models,
)


class AutomaticLifecycleModel:
    def __init__(self) -> None:
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        source_ids = tuple(item.entry_version_id for item in request.frontier_entries)
        if request.active_synthesized_entries:
            target = request.active_synthesized_entries[0]
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=(
                            "Later Project status changes may narrow the active company belief."
                        ),
                        why_useful="The active expectation should reflect the later cases.",
                        focus_object_ids=(target.owner_object_id,),
                        source_entry_version_ids=source_ids,
                        target_entry_version_id=target.entry_version_id,
                    ),
                )
            )
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis="Blocked Project status may persist across the reviewed cohort.",
                    why_useful="A cohort-level expectation could improve later interpretation.",
                    focus_object_ids=tuple(item.object_id for item in request.frontier_entries[:2]),
                    source_entry_version_ids=source_ids,
                ),
            )
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        grounding = request.trajectories[:2]
        # The same observed histories test the scripted status expectation; no third
        # history is guaranteed in the targeted revision packet.
        falsification = grounding
        target = request.target_entry_version_id
        return fixture_output(
            request,
            decision="learned_belief",
            basis_entry_version_ids=tuple(
                sorted({entry.entry_version_id for case in grounding for entry in case.entries})
            ),
            grounding_trajectory_ids=tuple(item.trajectory_id for item in grounding),
            falsification_trajectory_ids=tuple(item.trajectory_id for item in falsification),
            proposal=LearningProposal(
                dimension="cross-project execution status pattern",
                text=(
                    "Across the reviewed Projects, blocked status was an initial condition only; "
                    "later in-review status narrows the earlier expectation."
                    if target is not None
                    else (
                        "Across the initial reviewed Projects, blocked status recurred; this is a "
                        "bounded observation rather than a durable or causal rule."
                    )
                ),
                target_entry_version_id=target,
            ),
            reason=(
                "Later independent Project histories narrow the earlier company-level belief."
                if target is not None
                else "Two independent Project histories support a narrow initial observation."
            ),
        )


def test_explicit_learning_checkpoints_write_and_revise_without_inline_ingestion_calls(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    corpus, company = _automatic_lifecycle_corpus(tmp_path)
    model = AutomaticLifecycleModel()
    journal_path = tmp_path / "automatic-lifecycle-events.jsonl"
    state_path = tmp_path / "automatic-lifecycle-state.json"
    executor = CompanyYearCorpusExecutor.compose(
        connection_factory,
        config=CorpusExecutionConfig(assimilation_batch_size=3),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )
    execution = {
        "runtime_digest": "e" * 64,
        "database_identity": hashlib.sha256(postgres_database_url.encode()).hexdigest(),
        "state_path": state_path,
        "execution_id": "automatic-companyyear-lifecycle-proof",
        "journal_path": journal_path,
    }

    partial = executor.execute_runtime(tmp_path, corpus, company, (), max_records=3, **execution)
    assert partial.next_ordinal == 4
    assert not model.discovery_requests and not model.hypothesis_requests

    def checkpoint(state):
        with connection_factory() as c:
            owner = c.execute(
                "SELECT object_id FROM objects.objects "
                "WHERE tenant_id=%s AND object_kind='organization'",
                (str(state.tenant_id),),
            ).fetchone()
        executor.run_learning_checkpoint(
            state,
            _worker_principal_from_state(state),
            CorpusExecutionJournal(journal_path, state.execution_id),
            fallback_owner_object_id=owner[0],
            through_ordinal=state.next_ordinal - 1,
        )

    checkpoint(partial)
    calls_before_recovery = (len(model.discovery_requests), len(model.hypothesis_requests))
    recovered = executor.execute_runtime(tmp_path, corpus, company, (), max_records=0, **execution)
    assert recovered.next_ordinal == 4
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls_before_recovery
    with connection_factory() as connection:
        counts = connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batch_members WHERE tenant_id=%s",
            (str(recovered.tenant_id),),
        ).fetchone()
        assert counts == (3,)
    completed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)
    checkpoint(completed)
    calls_after_completion = (
        len(model.discovery_requests),
        len(model.hypothesis_requests),
    )
    replayed = executor.execute_runtime(tmp_path, corpus, company, (), **execution)

    assert completed.completed_at is not None
    assert replayed.next_ordinal == completed.next_ordinal == 7
    assert calls_after_completion == (2, 2)
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls_after_completion
    assert not model.discovery_requests[0].active_synthesized_entries
    assert len(model.discovery_requests[1].active_synthesized_entries) == 1
    target = model.discovery_requests[1].active_synthesized_entries[0]
    assert model.hypothesis_requests[1].target_entry_version_id == target.entry_version_id

    events = tuple(iter_execution_events(journal_path))
    checkpoints = tuple(
        item for item in events if item.event_type == "automatic_learning_checkpoint"
    )
    assert [item.ordinal for item in checkpoints] == [3, 6]
    assert all(item.status == "completed" for item in checkpoints)
    assert all(item.details["frontier"]["disposition"] == "queued" for item in checkpoints)
    assert all(
        item.details["seed_outcomes"][0]["disposition"] == "learned_belief" for item in checkpoints
    )
    event_types = [item.event_type for item in events]
    for checkpoint in checkpoints:
        checkpoint_index = events.index(checkpoint)
        assert "worker_drain" in event_types[:checkpoint_index]

    with connection_factory() as connection:
        synthesized = connection.execute(
            """
            SELECT entry_id, entry_version_id, entry_version, predecessor_version_id,
                   object_id, statement
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            ORDER BY entry_version
            """,
            (str(completed.tenant_id),),
        ).fetchall()
        active = connection.execute(
            """
            SELECT active_entry_version_ids
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id=%s AND object_id=%s
            ORDER BY state_version DESC LIMIT 1
            """,
            (str(completed.tenant_id), synthesized[0][4]),
        ).fetchone()
        owner = connection.execute(
            """
            SELECT object_kind FROM objects.objects
            WHERE tenant_id=%s AND object_id=%s
            """,
            (str(completed.tenant_id), synthesized[0][4]),
        ).fetchone()
        investigations = connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s",
            (str(completed.tenant_id),),
        ).fetchone()

    assert len(synthesized) == 2
    assert synthesized[0][0] == synthesized[1][0]
    assert int(synthesized[1][2]) == int(synthesized[0][2]) + 1
    assert synthesized[1][3] == synthesized[0][1]
    assert synthesized[0][4] == synthesized[1][4]
    assert "narrows the earlier expectation" in str(synthesized[1][5])
    assert active is not None
    assert active == ([synthesized[1][1]],)
    assert owner == ("organization",)
    assert investigations == (0,)


def _automatic_lifecycle_corpus(
    output_dir: Path,
    *,
    revise_sources: bool = True,
) -> tuple[LongHorizonMaterializedCorpus, LongHorizonMaterializedCompany]:
    base = _corpus()
    base_company = next(
        item for item in base.companies if item.company.partition == CorpusPartition.OPEN
    )
    source = LongHorizonSource(
        source_key="monitoring",
        provider_name="Datadog",
        category="operations",
        evidence_kind=EvidenceKind.DOCUMENT,
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        semantic_role="authoritative project status record",
        authority_notes="authoritative for the current Project execution status",
        freshness_notes="provider revision stream",
    )
    author = LongHorizonEntity(
        entity_id="person-author",
        entity_type="person",
        canonical_name="Jordan Lee",
        aliases=("J. Lee",),
    )
    project_tokens = ("AAAAAA", "BBBBBB", "CCCCCC")
    vendor_names = ("Vendor Amber", "Vendor Blue", "Vendor Coral")
    projects = tuple(
        LongHorizonEntity(
            entity_id=f"project-{token.lower()}",
            entity_type="project",
            canonical_name=f"Project {token}",
        )
        for token in project_tokens
    )
    vendors = tuple(
        LongHorizonEntity(
            entity_id=f"vendor-{index}",
            entity_type="vendor",
            canonical_name=name,
        )
        for index, name in enumerate(vendor_names, start=1)
    )
    entities = (author, *projects, *vendors)
    first_at = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    initial: list[LongHorizonSignal] = []
    later: list[LongHorizonSignal] = []
    for index, (project, vendor) in enumerate(zip(projects, vendors, strict=True), start=1):
        initial_signal = _tiny_signal(
            index,
            f"status-{index}-r1",
            "r1",
            first_at + timedelta(minutes=index),
            (
                f"Jordan Lee reports {project.canonical_name} is blocked. "
                f"{vendor.canonical_name} owns its review workflow."
            ),
            entity_ids=(author.entity_id, project.entity_id, vendor.entity_id),
        ).model_copy(
            update={
                "source_item_key": f"{project.entity_id}-status",
                "source_key": "monitoring",
                "source_instance_id": SourceInstanceId("automatic-lifecycle-monitoring"),
                "source_locator": f"https://confluence.example/{project.entity_id}/v1",
                "narrative_arc_id": f"{project.entity_id}-status",
            }
        )
        later_signal = _tiny_signal(
            index + 3,
            f"status-{index}-r2",
            "r2",
            first_at + timedelta(days=1, minutes=index),
            (
                f"Jordan Lee reports {project.canonical_name} is in review. "
                f"{vendor.canonical_name} still owns its review workflow."
            ),
            predecessor=initial_signal.revision_key if revise_sources else None,
            supersedes=initial_signal.signal_id if revise_sources else None,
            entity_ids=(author.entity_id, project.entity_id, vendor.entity_id),
        ).model_copy(
            update={
                "source_item_key": (
                    initial_signal.source_item_key
                    if revise_sources
                    else f"{project.entity_id}-later-status"
                ),
                "source_key": initial_signal.source_key,
                "source_instance_id": initial_signal.source_instance_id,
                "source_locator": f"https://confluence.example/{project.entity_id}/v2",
                "narrative_arc_id": initial_signal.narrative_arc_id,
            }
        )
        initial.append(initial_signal)
        later.append(later_signal)
    signals = (*initial, *later)
    records_by_id: dict[str, NativeSourceRecord] = {}
    records: list[NativeSourceRecord] = []
    for signal in signals:
        record = emit_native_record(signal.native_intent(), records_by_id)
        records_by_id[signal.signal_id] = record
        records.append(record)

    fact = LongHorizonFact(
        fact_key="project-aaaaaa:status",
        subject_id="project-aaaaaa",
        predicate="execution_status",
        meaning=signals[0].content,
        basis_signal_ids=(signals[0].signal_id,),
        version=1,
    )
    oracle = (_tiny_oracle(signals[0], fact, OracleOperation.REMEMBER),)
    checkpoints = (_tiny_checkpoint("status-checkpoint", signals[0], fact, "blocked", ()),)
    paths = {
        "sources": _write_models(output_dir / "runtime/sources.jsonl.gz", (source,)),
        "entities": _write_models(output_dir / "runtime/entities.jsonl.gz", entities),
        "native_records": _write_models(
            output_dir / "runtime/native-records.jsonl.gz", tuple(records)
        ),
        "signals": _write_models(output_dir / "runtime/signals.jsonl.gz", signals),
        "oracle": _write_models(output_dir / "oracle/oracle.jsonl.gz", oracle),
        "checkpoints": _write_models(output_dir / "oracle/checkpoints.jsonl.gz", checkpoints),
    }
    records_by_name = {
        "sources": (source,),
        "entities": entities,
        "native_records": tuple(records),
        "signals": signals,
        "oracle": oracle,
        "checkpoints": checkpoints,
    }
    files = {
        name: getattr(base_company, name).model_copy(
            update={"path": path, "record_count": len(records_by_name[name])}
        )
        for name, path in paths.items()
    }
    metrics = base_company.metrics.model_copy(
        update={
            "company_id": "automatic-lifecycle",
            "signal_count": 6,
            "native_record_count": 6,
            "source_channel_count": 1,
            "entity_count": len(entities),
            "semantic_event_count": 6,
            "checkpoint_count": 1,
            "question_count": 1,
            "revision_count": 3 if revise_sources else 0,
        }
    )
    company = base_company.model_copy(
        update={
            "company": base_company.company.model_copy(
                update={"company_id": "automatic-lifecycle"}
            ),
            "metrics": metrics,
            **files,
        }
    )
    return (
        base.model_copy(
            update={
                "companies": (company,),
                "total_signals": 6,
                "total_native_records": 6,
                "total_semantic_events": 6,
                "total_questions": 1,
                "corpus_digest": "f" * 64,
            }
        ),
        company,
    )
