"""Composed native mechanics and bounded scale work; scripted transport, no model quality claim."""

import asyncio
import json
import subprocess
import time
from collections import Counter
from pathlib import Path

import jsonschema
import psycopg
import pytest

import fyralis.retrieval.postgres as retrieval_postgres
import fyralis.semantic_loop.object_states as object_states
import fyralis.semantic_loop.runtime as runtime_module
import fyralis.semantic_loop.state_entry_routing as state_routing
from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import HandleKind, RunId
from fyralis.objects import ObjectKind
from fyralis.objects.identity_context import IdentityContextReader
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.providers.identity_wire import reconciliation_belief_upserts
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import GoalOperation, RunCapability, reconciliation_request
from fyralis.semantic_loop.runtime import SemanticLoop
from tests.app.test_atomic_joint_validator import SOURCE as INITIAL_SOURCE
from tests.app.test_atomic_joint_validator import AtomicProposalModel
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.evidence.conftest import candidate
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, reference_choices, short_context
from tests.support.providers_shared_identity_core import final
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run


@pytest.mark.parametrize(
    "identity_mode",
    [
        "none",
        "match",
        "existing_match",
        "widen",
        "create_reads",
        "compact_search",
        "scale_search",
    ],
)
def test_native_stage_amend_publication_and_cold_replay_bound_total_work(
    connection_factory,
    tenant,
    monkeypatch,
    identity_mode,
    record_property,
    search_failure=None,
):
    scale_search = identity_mode == "scale_search"
    compact_search = identity_mode == "compact_search"
    has_search = scale_search or compact_search
    composed_reads = identity_mode in {"create_reads", "compact_search", "scale_search"}
    initial_entry_count = (
        3121 if scale_search else 43 if compact_search else 41 if composed_reads else 1
    )
    # Count primitive work rather than treating every preparation call as equally cheap.
    measured = [False]
    primitive_work = Counter()
    routing_projections = []
    identity_turn_scores = []
    score_token_work = []
    sparse_visits = []
    corpus_reads = []
    state_body_reads = []
    selected_body_hydrations = []
    corpus_depth = [0]
    delivered_state_versions = set()
    router_selected_versions = set()
    touched_state_predecessors = set()
    identity_surface_depth = [0]
    original_connect = connection_factory
    current_search = [None]
    search_body_reads = []
    search_failure_events = []
    old_search_replays = [()]
    current_lookup = [False]
    lookup_batches = []
    lookup_reader_operations = []

    if compact_search:
        original_search = _BatchSession.search
        original_candidate_load = retrieval_postgres._load_candidate_state

        def guarded_search(session, questions, **kwargs):
            assert current_search[0] is None
            current_search[0] = set()
            old_search_replays[0] = tuple(seed.replay for seed in session.searches)
            previous = (
                session.searches.copy(),
                session._context_preparation,
                session._prepared_request_inputs,
                session._delivered_turn,
                session.issued.copy(),
                session._issued_source_references.copy(),
                session._document_preparation,
            )
            try:
                result = original_search(session, questions, **kwargs)
            except BaseException:
                assert session.searches == previous[0]
                assert session._context_preparation is previous[1]
                assert session._prepared_request_inputs == previous[2]
                assert session._delivered_turn is previous[3]
                assert session.issued == previous[4]
                assert session._issued_source_references == previous[5]
                assert session._document_preparation is previous[6]
                with original_connect() as connection:
                    persisted = connection.execute(
                        "SELECT searches_json FROM workflow_assimilation.shared_identity_sessions "
                        "WHERE tenant_id=%s AND batch_id=%s",
                        (str(tenant), session.batch_id),
                    ).fetchone()[0]
                assert persisted == [seed.model_dump(mode="json") for seed in previous[0]]
                raise
            else:
                search_body_reads.append(tuple(sorted(current_search[0])))
                return result
            finally:
                current_search[0] = None
                old_search_replays[0] = ()

        def guarded_candidate_load(*args, **kwargs):
            identifiers = kwargs.get("evidence_ids")
            if current_search[0] is not None and identifiers:
                repeated = current_search[0].intersection(identifiers)
                assert not repeated, (
                    "Search reacquired fresh original bodies within one handoff",
                    sorted(repeated),
                )
                current_search[0].update(identifiers)
            return original_candidate_load(*args, **kwargs)

        monkeypatch.setattr(_BatchSession, "search", guarded_search)
        monkeypatch.setattr(retrieval_postgres, "_load_candidate_state", guarded_candidate_load)

    if compact_search:
        reader_many = IdentityContextReader.read_many

        def count_reader_many(reader, tenant_id, principal, reads, as_of_sequence):
            if current_lookup[0]:
                lookup_reader_operations.append(len(reads))
            return reader_many(reader, tenant_id, principal, reads, as_of_sequence)

        monkeypatch.setattr(IdentityContextReader, "read_many", count_reader_many)

    class CountingCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if measured[0]:
                text = query.as_string(self) if hasattr(query, "as_string") else str(query)
                primitive_work["sql"] += 1
                if "native_identity_display_name" in text and "question_ordinal" in text:
                    primitive_work["lexical_queries"] += 1
                    # Retain the exact failed query recipe even when the SQL deadline
                    # fires before the operation reaches its aggregate work receipt.
                    record_property(
                        "native_state_query",
                        json.dumps(
                            {"sql": text, "params": params},
                            default=str,
                        ),
                    )
                if "SELECT DISTINCT ON (effect.object_id,effect.access_scope_digest)" in " ".join(
                    text.split()
                ):
                    primitive_work["assimilation_corpus_queries"] += 1
                if text.startswith("SELECT * FROM semantic_runs.object_local_state_effects "):
                    primitive_work["full_state_owner_reads"] += len(params[-1])
                if "FROM semantic_runs.canonical_read_versions" in text:
                    primitive_work["revision_reads"] += 1
                if "string_agg" in text and "ctid" in text:
                    primitive_work["whole_history_stamps"] += 1
            return super().execute(query, params, **kwargs)

    def counted_connect():
        connection = original_connect()
        # A single statement cannot exceed the complete operation's 45-second budget.
        # Configure the fresh fixture connection before instrumenting runtime SQL.
        connection.execute("SET statement_timeout='45s'")
        connection.commit()
        connection.cursor_factory = CountingCursor
        return connection

    connection_factory = counted_connect
    source_text = (
        "Project Lantern's delivery milestone moved to August 9. "
        "Maya must review compatibility before this release. Owen reports the schedule. "
        "The auxiliary provides input."
    )
    if composed_reads:
        source_text += " Obscura supplies a private gateway for this release."
    answer = (
        "Project Lantern's delivery milestone is August 9; compatibility approval remains open."
    )
    outcome = "Review compatibility before Project Lantern's August 9 release."
    app, seed_ids, viewer = staged(
        connection_factory,
        tenant,
        (INITIAL_SOURCE,),
        write_capabilities=frozenset(
            {RunCapability.OBJECT_STATE, RunCapability.GOAL}
            | ({RunCapability.SEARCH} if composed_reads else set())
        ),
    )
    if compact_search:
        original_replay_hydration = app.retrieval._hydrate_search_replay_with_exposure

        def guarded_replay_hydration(tenant_id, principal, request, payload, **kwargs):
            assert current_search[0] is None or payload not in old_search_replays[0], (
                "Search reacquired an old receipt only to assemble new anchors",
            )
            return original_replay_hydration(tenant_id, principal, request, payload, **kwargs)

        monkeypatch.setattr(
            app.retrieval,
            "_hydrate_search_replay_with_exposure",
            guarded_replay_hydration,
        )

    if compact_search:
        preview_many = app.identities.preview_compact_many

        def count_preview_many(tenant_id, principal, lookups, **kwargs):
            if current_lookup[0]:
                lookup_batches.append(len(lookups))
            return preview_many(tenant_id, principal, lookups, **kwargs)

        monkeypatch.setattr(app.identities, "preview_compact_many", count_preview_many)

    seeded = SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, seed_ids)
    assert seeded.acknowledged
    project = app.objects.get(
        tenant, seeded.batch.terminal_outcome.object_state_receipt.updates[0].object_id, viewer
    )
    assert project is not None
    maya = register_object(app.objects, tenant, "Maya", "full-flow-maya", kind=ObjectKind.PERSON)
    owen = register_object(app.objects, tenant, "Owen", "full-flow-owen", kind=ObjectKind.PERSON)
    auxiliary = register_object(
        app.objects, tenant, "Project Lantern Auxiliary", "full-flow-auxiliary"
    )
    documents = []
    search_sources = []
    if composed_reads:
        auxiliary_source = commit_evidence(
            app.evidence,
            tenant,
            source="auxiliary-state",
            item="baseline",
            content="Project Lantern Auxiliary retains its verified baseline controls.",
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        )
        bind_objects(app.objects, auxiliary_source, (auxiliary,), viewer)
        _seed_state(app, tenant, viewer, auxiliary, auxiliary_source, 40)
        if has_search:
            # Keep 3,121 pre-existing entries while exposing the real dense-owner
            # shape: one later Search reaches 1,417 entries, rather than regular
            # 96-entry heads hiding eager whole-owner body loading.
            for n in range(32 if scale_search else 2):
                remote_name = ("Kestrel", "Tanager")[n] if n < 2 else f"Remote Control {n}"
                remote = register_object(app.objects, tenant, remote_name, f"scale-control-{n}")
                original = commit_evidence(
                    app.evidence,
                    tenant,
                    source="scale-controls",
                    item=str(n),
                    content=(
                        f"{remote_name} retains its verified operating boundary."
                        if n < 2
                        else (
                            f"{remote_name} retains its verified operating boundary "
                            "for Project Lantern."
                        )
                    ),
                    attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
                )
                participants = () if n < 2 else (project,)
                bind_objects(app.objects, original, (remote, *participants), viewer)
                _seed_state(
                    app,
                    tenant,
                    viewer,
                    remote,
                    original,
                    (1417 if n == 0 else 54 if n <= 20 else 53) if scale_search else 1,
                    participants=participants,
                )
                if n < 2:
                    search_sources.append((original.evidence_id, remote_name))
        ledger = _ledger(connection_factory, tenant)
        for n in range(6):
            text = (
                f"Project Lantern historical engineering record {n} retains its original scope."
                if n < 5
                else "Project Lantern current design section: Obscura supplies a private gateway."
            )
            occurrence = _occurrence(
                tenant,
                _entitlement(str(viewer.principal_id)),
                document_key=f"full-flow-reference-{n}",
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        native_block_id="scope",
                        text=text,
                    ),
                ),
            ).model_copy(
                update={
                    "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),),
                }
            )
            ledger.append_document_revision(normalize_document(occurrence), f"full-flow-doc-{n}")
            evidence_id = (
                ledger.document_manifest(
                    tenant,
                    occurrence.source_instance_id,
                    occurrence.document_key,
                    viewer,
                )
                .sections[0]
                .evidence_id
            )
            documents.append((evidence_id, text))
    incoming = candidate(tenant, "decisions", "full-flow-source", "1", order=2, content=source_text)
    incoming = incoming.model_copy(
        update={
            "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),),
        }
    )
    source = app.evidence.append_for_identity(incoming, "held:full-flow-source").evidence
    bind_objects(app.objects, source, (project, maya, owen), viewer)
    ids = (source.evidence_id,)
    if identity_mode == "existing_match":
        # Maya is already a selected root through S1. S2 has a genuine unbound Maya
        # mention, so matching it changes source grounding without creating/widening roots.
        incoming = candidate(
            tenant,
            "decisions",
            "existing-match-source",
            "1",
            order=3,
            content="Maya must review Project Lantern's compatibility before its August 9 release.",
        ).model_copy(
            update={
                "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),),
            }
        )
        matched_source = app.evidence.append_for_identity(incoming, "held:existing-match").evidence
        bind_objects(app.objects, matched_source, (project,), viewer)
        ids += (matched_source.evidence_id,)
    if scale_search or compact_search:
        extra_ids = []
        topics = (
            "cold-start sequencing",
            "durable checkpoint synchronization",
            "network partition diagnosis",
            "schema upgrade compatibility",
            "cross-region replication",
            "crash recovery ordering",
            "certificate rotation",
            "garbage collection safety",
            "query admission fairness",
            "backpressure propagation",
            "disk compaction scheduling",
            "snapshot retention ownership",
            "transaction conflict handling",
            "dependency rollout criteria",
            "release artifact provenance",
            "observability cardinality limits",
            "degraded-mode availability",
            "resource reservation accounting",
            "failover readiness evidence",
            "retry idempotency requirements",
            "routing-table reconciliation",
            "audit record completeness",
            "deadline cancellation behavior",
            "operator escalation scope",
            "binary format compatibility",
            "restoration verification evidence",
            "load-shedding thresholds",
            "draining shutdown guarantees",
        )
        for n in range(1, 30 if scale_search else 2):
            text = (
                "Project Lantern requires Maya's compatibility review before the August 9 release."
                if compact_search
                else "Project Lantern uses Lumen for its diagnostic feed."
                if n == 1
                else (
                    f"Project Lantern retains release note {n} about {topics[n - 2]}. "
                    "This historical checkpoint describes the recorded investigation scope, "
                    "its operating assumptions and the verification still expected from a "
                    "future engineering handoff. No changed answer, completed approval or "
                    "new commitment is established by this note."
                )
            )
            record = candidate(
                tenant, "decisions", f"scale-source-{n}", "1", order=n + 2, content=text
            ).model_copy(
                update={
                    "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),),
                }
            )
            evidence = app.evidence.append_for_identity(record, f"held:scale-source-{n}").evidence
            bind_objects(app.objects, evidence, (project,), viewer)
            extra_ids.append(evidence.evidence_id)
        ids += tuple(extra_ids)
    routes = None
    if scale_search:
        with connection_factory() as c:
            rows = c.execute(
                "UPDATE evidence.route_outbox SET identity_ready=true "
                "WHERE tenant_id=%s AND evidence_id=ANY(%s) RETURNING evidence_id,event_id",
                (str(tenant), list(ids)),
            ).fetchall()
        by_evidence = dict(rows)
        routes = tuple(by_evidence[str(evidence_id)] for evidence_id in ids)
        assert len(routes) == 30
    if composed_reads:
        reference_context = _start_run(
            app.retrieval, app.journal, tenant, viewer, source, "full-flow-reference-seed"
        )
        app.goals.apply(
            tenant,
            RunId("full-flow-reference-seed"),
            viewer,
            (
                GoalOperation(
                    goal_id="design-manual",
                    operation="add",
                    ordinal=1,
                    expected_version=0,
                    owner_object_id=project.object_id,
                    desired_state="Deliver Project Lantern's engineering design manual.",
                    grounded_object_ids=(project.object_id,),
                    operation_evidence_ids=(*ids, *(eid for eid, _ in documents)),
                    supporting_evidence_ids=(*ids, *(eid for eid, _ in documents)),
                    reason=(
                        "An existing manual-delivery pursuit retains original engineering records."
                    ),
                    access_scope_digest=reference_context.snapshot.access_scope_digest,
                ),
            ),
            expected_publication_sequence=1,
        )
    prior_snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("full-flow-before"))
    prior_goals = app.goals.load(
        tenant,
        viewer,
        prior_snapshot,
        object_ids=(project.object_id,),
    ).goals
    with connection_factory() as c:
        original_state_rows = c.execute(
            "SELECT to_jsonb(t) FROM semantic_runs.object_local_state_entry_versions t "
            "ORDER BY to_jsonb(t)::text"
        ).fetchall()
        original_bindings = c.execute(
            "SELECT to_jsonb(t) FROM objects.evidence_binding_decisions t "
            "WHERE evidence_id=%s ORDER BY to_jsonb(t)::text",
            (str(source.evidence_id),),
        ).fetchall()
        if scale_search:
            density = c.execute(
                "SELECT max(cardinality(active_entry_version_ids)),"
                "sum(cardinality(active_entry_version_ids)) FROM ("
                "SELECT DISTINCT ON (object_id,access_scope_digest) active_entry_version_ids "
                "FROM semantic_runs.object_local_state_effects WHERE tenant_id=%s "
                "ORDER BY object_id,access_scope_digest,state_version DESC) current_heads",
                (str(tenant),),
            ).fetchone()
            assert density == (1417, 3121)
            record_property("native_scale_head_density", json.dumps(density))
    version_by_belief = {
        row[0]["entry_id"]: row[0]["entry_version_id"] for row in original_state_rows
    }

    def observe_tool_result(event):
        def inspect_packet(value):
            if not isinstance(value, dict):
                return
            delta = value.get("context_delta", {})
            for owner in delta.get("objects", {}).get("upsert", []):
                for belief in reconciliation_belief_upserts(owner):
                    if (version := version_by_belief.get(belief["belief"])) is not None:
                        delivered_state_versions.add(version)
            for child in value.values():
                if isinstance(child, dict):
                    inspect_packet(child)

        inspect_packet(event)

    preparations = []
    identity_reads = []
    identity_context_work = []
    tool_work = []
    staging_work = []
    work = Counter()
    publication = SharedIdentityBatchRunner._admit_atomic_native
    identity_apply = _BatchSession.apply
    identity_writer = type(app.identities).apply_prepared
    state_writer = type(app.object_states).apply_effects
    request_builder = _BatchSession.request
    prepare_current = _BatchSession._prepare_current_context
    canonical_stamp = type(app.database_scope).canonical_read_stamp

    def count_request(*args, **kwargs):
        primitive_work["request_builds"] += 1
        return request_builder(*args, **kwargs)

    def count_current(session, **kwargs):
        cached = session._context_preparation
        same_recipe = (
            cached is not None and session._prepared_request_inputs == session._request_inputs()
        )
        before = primitive_work["request_builds"]
        result = prepare_current(session, **kwargs)
        if same_recipe and result[0] == cached[0]:
            primitive_work["unchanged_request_rebuilds"] += (
                primitive_work["request_builds"] - before
            )
        return result

    def count_stamp(*args, **kwargs):
        primitive_work["canonical_stamps"] += 1
        return canonical_stamp(*args, **kwargs)

    def count_publication(*args, **kwargs):
        work["canonical_publication"] += 1
        return publication(*args, **kwargs)

    def count_identity_apply(*args, **kwargs):
        work["identity_apply"] += 1
        return identity_apply(*args, **kwargs)

    def count_identity_writer(*args, **kwargs):
        work["identity_writer"] += 1
        return identity_writer(*args, **kwargs)

    def count_state_writer(*args, **kwargs):
        work["state_writer"] += 1
        effects = kwargs.get("effects", args[4] if len(args) > 4 else ())
        touched_state_predecessors.update(
            mutation.predecessor_version_id
            for effect in effects
            for mutation in effect.entry_mutations
            if mutation.predecessor_version_id is not None
        )
        return state_writer(*args, **kwargs)

    def assert_no_writers():
        for field in ("canonical_publication", "identity_apply", "identity_writer", "state_writer"):
            assert work[field] == 0, (field, dict(work))

    monkeypatch.setattr(SharedIdentityBatchRunner, "_admit_atomic_native", count_publication)
    monkeypatch.setattr(_BatchSession, "apply", count_identity_apply)
    monkeypatch.setattr(type(app.identities), "apply_prepared", count_identity_writer)
    monkeypatch.setattr(type(app.object_states), "apply_effects", count_state_writer)
    monkeypatch.setattr(_BatchSession, "request", count_request)
    monkeypatch.setattr(_BatchSession, "_prepare_current_context", count_current)
    monkeypatch.setattr(type(app.database_scope), "canonical_read_stamp", count_stamp)
    preview = app.semantic_loop._preview_identity_state
    context_objects = object_states._state_context_objects

    def prepare(request):
        preparations.append(request)
        return preview(request)

    def identities(*args, **kwargs):
        needed = (
            set(object_states._state_context_object_ids(args[3]))
            | set(kwargs.get("extra_object_ids", ()))
            | {
                oid
                for entry in kwargs.get("extra_entries", ())
                for oid in (*entry.grounded_object_ids, *entry.contextual_object_ids)
            }
        )
        requested = tuple(sorted(needed - set(kwargs.get("exclude_object_ids", ())), key=str))
        result = context_objects(*args, **kwargs)
        identity_context_work.append(
            {
                "needed_ids": len(needed),
                "requested_ids": len(requested),
                "returned_ids": len(result),
            }
        )
        if requested:
            identity_reads.append(requested)
        return result

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", prepare)
    monkeypatch.setattr(object_states, "_state_context_objects", identities)

    # Count actual scoring and tokenization, not only successful context advancement.
    # The second retained-entry pack must consume the same scores, and retaining the
    # just-delivered entries must not perform another scoring pass over all State.
    score_entries = state_routing._score_active_state_entries
    pack_entries = state_routing._pack_scored_state_entries
    tokenize = state_routing._tokens
    project_state = runtime_module._object_local_state_contexts
    identity_turn = SemanticLoop._identity_turn
    match_entries = state_routing._matching_state_entries
    score_signal = state_routing._score_state_signal
    index_entries = state_routing._index_state_entries
    identity_surface_terms = state_routing._identity_surface_terms

    def count_matches(signal, terms, semantic, owner, index):
        matched = match_entries(signal, terms, semantic, owner, index)
        if measured[0]:
            eligible = len(index.inputs) if owner is None else len(index.owners.get(owner, ()))
            primitive_work["routing_visited_pairs"] += len(matched)
            primitive_work["routing_dense_pairs"] += eligible
            sparse_visits.append((len(matched), eligible))
        return matched

    def count_signal(*args, **kwargs):
        if measured[0]:
            primitive_work["routing_changed_signals"] += 1
        return score_signal(*args, **kwargs)

    def count_index(*args, **kwargs):
        if measured[0]:
            primitive_work["routing_text_indexes"] += 1
        return index_entries(*args, **kwargs)

    def count_tokens(text, *args, **kwargs):
        if measured[0]:
            primitive_work["routing_tokenized_texts"] += 1
            primitive_work["routing_tokenized_characters"] += len(text)
            primitive_work[
                "identity_surface_tokenized_texts"
                if identity_surface_depth[0]
                else "routing_fact_signal_tokenized_texts"
            ] += 1
            if identity_surface_depth[0]:
                primitive_work["identity_surface_tokenized_characters"] += len(text)
        return tokenize(text, *args, **kwargs)

    def count_identity_surface(*args, **kwargs):
        identity_surface_depth[0] += 1
        try:
            return identity_surface_terms(*args, **kwargs)
        finally:
            identity_surface_depth[0] -= 1

    def count_scores(candidates, *args, **kwargs):
        before_tokens = primitive_work["routing_fact_signal_tokenized_texts"]
        if measured[0]:
            signals = kwargs["signals"]
            primitive_work["routing_score_passes"] += 1
            primitive_work["routing_scored_pairs"] += len(candidates) * len(signals)
            field = (
                "routing_scoped_score_passes"
                if kwargs.get("requested_owner_scopes")
                else "routing_primary_score_passes"
            )
            primitive_work[field] += 1
        result = score_entries(candidates, *args, **kwargs)
        if measured[0]:
            score_token_work.append(
                (
                    primitive_work["routing_fact_signal_tokenized_texts"] - before_tokens,
                    2 * len(candidates) + len(kwargs["signals"]),
                )
            )
        return result

    def count_packs(*args, **kwargs):
        result = pack_entries(*args, **kwargs)
        if measured[0]:
            primitive_work["routing_pack_passes"] += 1
            router_selected_versions.update(result.detailed_entry_version_ids)
        return result

    def count_projection(*args, **kwargs):
        before_primary = primitive_work["routing_primary_score_passes"]
        before_scoped = primitive_work["routing_scoped_score_passes"]
        result = project_state(*args, **kwargs)
        if measured[0]:
            router_selected_versions.update(
                entry.entry_version_id
                for owner in result
                for entry in owner.entries
                if entry.entry_version_id is not None
            )
            primitive_work["routing_projections"] += 1
            routing_projections.append(
                (
                    primitive_work["routing_primary_score_passes"] - before_primary,
                    primitive_work["routing_scoped_score_passes"] - before_scoped,
                )
            )
        return result

    def count_identity_turn(*args, **kwargs):
        before_primary = primitive_work["routing_primary_score_passes"]
        result = identity_turn(*args, **kwargs)
        if measured[0]:
            primitive_work["routing_identity_turns"] += 1
            identity_turn_scores.append(
                primitive_work["routing_primary_score_passes"] - before_primary
            )
        return result

    monkeypatch.setattr(state_routing, "_tokens", count_tokens)
    monkeypatch.setattr(state_routing, "_identity_surface_terms", count_identity_surface)
    monkeypatch.setattr(state_routing, "_matching_state_entries", count_matches)
    monkeypatch.setattr(state_routing, "_score_state_signal", count_signal)
    monkeypatch.setattr(state_routing, "_index_state_entries", count_index)
    for name, original, replacement in (
        ("_score_active_state_entries", score_entries, count_scores),
        ("_pack_scored_state_entries", pack_entries, count_packs),
    ):
        monkeypatch.setattr(state_routing, name, replacement)
        if getattr(runtime_module, name, None) is original:
            monkeypatch.setattr(runtime_module, name, replacement)
    monkeypatch.setattr(runtime_module, "_object_local_state_contexts", count_projection)
    monkeypatch.setattr(SemanticLoop, "_identity_turn", count_identity_turn)
    if composed_reads:
        loop_type = type(app.semantic_loop)
        store_type = type(app.object_states)
        cold_state = loop_type._read_initial_object_state
        full_preparation = loop_type._preview_identity_state
        discovery = store_type.discover_referenced_active
        created_identity = loop_type._prepare_changed_identity_context
        state_load = store_type.load
        draft_check = SharedIdentityBatchRunner._check_atomic_native
        lexical_prepare = store_type._prepare_lexical_search_many
        lexical_nomination = object_states._lexical_candidate_rows
        assimilation_prepare = store_type.prepare_assimilation_state
        assimilation_hydrate = store_type.hydrate_assimilation_state
        selected_load = store_type.load_selected
        active_rows = object_states._active_entry_rows

        def count_preparation(loop, request):
            preparations.append(request)
            return full_preparation(loop, request)

        def count_cold(*args, **kwargs):
            work[
                "incremental_state" if kwargs.get("previous_snapshot") is not None else "cold_state"
            ] += 1
            return cold_state(*args, **kwargs)

        def count_discovery(*args, **kwargs):
            work["discovery"] += 1
            return discovery(*args, **kwargs)

        def count_created_identity(*args, **kwargs):
            prepared = created_identity(*args, **kwargs)
            if prepared is not None:
                work["created_identity_revalidations"] += 1
            return prepared

        def count_canonical(*args, **kwargs):
            work["draft_check"] += 1
            return draft_check(*args, **kwargs)

        def count_state_load(store, tenant_id, principal, snapshot, object_ids, *args, **kwargs):
            primitive_work["state_owner_loads"] += len(object_ids)
            return state_load(store, tenant_id, principal, snapshot, object_ids, *args, **kwargs)

        def count_lexical(*args, **kwargs):
            work["lexical_preparation"] += 1
            work["lexical_extensions"] += kwargs.get("previous") is not None
            return lexical_prepare(*args, **kwargs)

        def count_assimilation(*args, **kwargs):
            previous = kwargs.get("previous")
            work["assimilation_preparation"] += 1
            work[
                "assimilation_corpus_builds" if previous is None else "assimilation_extensions"
            ] += 1
            corpus_depth[0] += 1
            before_bodies = len(state_body_reads)
            try:
                result, prepared = assimilation_prepare(*args, **kwargs)
            finally:
                corpus_depth[0] -= 1
            corpus_reads.append(
                {
                    "fresh": previous is None,
                    "compact_rows": len(prepared.rows),
                    "loaded_versions": len(prepared.loaded_versions),
                    "authorized_routing_candidates": len(prepared.entries),
                    "body_requests": sum(
                        len(versions) for versions in state_body_reads[before_bodies:]
                    ),
                    "repeated_body_requests": sum(
                        len(set(versions) & previous.loaded_versions)
                        for versions in state_body_reads[before_bodies:]
                    )
                    if previous is not None
                    else 0,
                }
            )
            return result, prepared

        def count_hydration(store, tenant_id, principal, snapshot, versions, **kwargs):
            before_bodies = len(state_body_reads)
            prior = set(kwargs["previous"].full_entries)
            result = assimilation_hydrate(
                store,
                tenant_id,
                principal,
                snapshot,
                versions,
                **kwargs,
            )
            selected_body_hydrations.append(
                {
                    "selected_versions": len(versions),
                    "body_requests": sum(len(ids) for ids in state_body_reads[before_bodies:]),
                    "repeated_body_requests": sum(
                        len(set(ids) & prior) for ids in state_body_reads[before_bodies:]
                    ),
                }
            )
            return result

        def count_selected(store, tenant_id, principal, snapshot, object_ids, **kwargs):
            work["selected_owner_reads"] += len(object_ids)
            primitive_work["selected_body_requests"] += len(kwargs["entry_version_ids"])
            return selected_load(store, tenant_id, principal, snapshot, object_ids, **kwargs)

        def count_active_rows(cursor, tenant_id, versions, **kwargs):
            if measured[0]:
                if kwargs.get("include_content", True):
                    if compact_search:
                        assert set(versions) <= (
                            router_selected_versions
                            | delivered_state_versions
                            | touched_state_predecessors
                        ), "State read hydrated unselected untouched bodies"
                    primitive_work["full_state_body_rows"] += len(versions)
                    state_body_reads.append(tuple(versions))
                elif corpus_depth[0] and kwargs.get("include_statement", False):
                    primitive_work["compact_corpus_rows"] += len(versions)
                    primitive_work["compact_corpus_reads"] += 1
                else:
                    primitive_work["compact_support_rows"] += len(versions)
            return active_rows(cursor, tenant_id, versions, **kwargs)

        def count_nomination(*args, **kwargs):
            work[
                "targeted_nomination"
                if kwargs.get("owner_object_ids") is not None
                else "global_nomination"
            ] += 1
            return lexical_nomination(*args, **kwargs)

        monkeypatch.delattr(app.semantic_loop, "_preview_identity_state")
        monkeypatch.setattr(loop_type, "_preview_identity_state", count_preparation)
        monkeypatch.setattr(loop_type, "_read_initial_object_state", count_cold)
        monkeypatch.setattr(store_type, "discover_referenced_active", count_discovery)
        monkeypatch.setattr(store_type, "load", count_state_load)
        monkeypatch.setattr(store_type, "_prepare_lexical_search_many", count_lexical)
        monkeypatch.setattr(store_type, "prepare_assimilation_state", count_assimilation)
        monkeypatch.setattr(store_type, "hydrate_assimilation_state", count_hydration)
        monkeypatch.setattr(store_type, "load_selected", count_selected)
        monkeypatch.setattr(object_states, "_active_entry_rows", count_active_rows)
        monkeypatch.setattr(object_states, "_lexical_candidate_rows", count_nomination)
        monkeypatch.setattr(loop_type, "_prepare_changed_identity_context", count_created_identity)
        monkeypatch.setattr(SharedIdentityBatchRunner, "_check_atomic_native", count_canonical)

    if search_failure is not None:
        assert compact_search
        advance_search = app.semantic_loop.advance_identity_context

        def fail_acquired_search_once(request, prepared, **kwargs):
            if kwargs.get("acquired_searches") and not search_failure_events:
                search_failure_events.append(search_failure)
                if search_failure == "rollback":
                    raise RuntimeError("injected acquired Search transaction failure")
                assert search_failure == "pair_mismatch"
                result, exposure = kwargs["acquired_searches"][0]
                assert exposure.evidence
                kwargs["acquired_searches"] = (
                    (
                        result,
                        exposure.model_copy(update={"evidence": ()}),
                    ),
                )
            return advance_search(request, prepared, **kwargs)

        monkeypatch.setattr(
            app.semantic_loop,
            "advance_identity_context",
            fail_acquired_search_once,
        )

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(
                CodexCliConfig(),
                tool_runner=self.transport,
                runner=lambda c, p, w, t: self.transport(c, p, w, t, {}),
                mcp_tool_result_sink=observe_tool_result,
            )
            self.contacts = []

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            projected = reconciliation_request(request, identity_pending=True)
            delivered_state_versions.update(
                entry.entry_version_id
                for owner in request.object_local_states
                for entry in owner.entries
                if entry.entry_version_id is not None
            )
            self.references = reference_choices(projected, sources)
            self.context = short_context(projected, sources)
            self.source_cards = self.references.display(sources)
            self.snapshot = request.context.snapshot
            return super().propose_atomic_joint_batch(request, sources, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
                self.contacts.append("author")
                names = {
                    item.canonical_name: item.object.token for item in self.context.object_catalog
                }
                owner = names["Project Lantern"]
                old = next(item for item in self.context.objects if item.object.token == owner)
                # A delivered Evidence reference still is not an issued State owner.
                proposal = {
                    "identity_batch": None,
                    **final(self.context.trigger_evidence_handles[0].token),
                }
                if identity_mode in {"match", "existing_match"}:
                    card = self.source_cards[1 if identity_mode == "existing_match" else 0]
                    matched_owner = names["Maya"] if identity_mode == "existing_match" else owner
                    link = next(
                        item
                        for item in card["candidate_links"]
                        if item.get("object") == matched_owner
                    )
                    proposal["identity_batch"] = {
                        "sources": [
                            {
                                "source": "S2" if identity_mode == "existing_match" else "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "match",
                                            "mention": {
                                                "text": "Maya"
                                                if identity_mode == "existing_match"
                                                else "Project Lantern",
                                                "passage": card["passages"][0]["handle"],
                                            },
                                            "targets": [link["selector"]],
                                            "support": [],
                                            "reason": "Same continuing reviewer."
                                            if identity_mode == "existing_match"
                                            else "Same continuing project.",
                                            "author_fallback": False,
                                        }
                                    ]
                                },
                            }
                        ],
                    }
                response = proposal["response"]
                response.pop("investigation_assessment")
                response.pop("no_change_evidence_handles")
                row = response["objects"][0]["beliefs"][0]
                row.update(
                    belief=old.beliefs[0].belief.token,
                    current_answer=answer,
                    basis_evidence_handles=[self.context.trigger_evidence_handles[0].token],
                    contextual_objects=[names["Maya"]],
                )
                row.pop("stable_question")
                response["goal_updates"] = [
                    {
                        "operation": "add",
                        "owner": owner,
                        "desired_state": outcome,
                        "standing": "inferred",
                        "grounded_objects": [owner],
                        "contextual_objects": [names["Maya"]],
                        "basis_evidence": [self.context.trigger_evidence_handles[0].token],
                        "reason": "The source assigns the compatibility review to Maya.",
                    }
                ]
                if compact_search or identity_mode == "existing_match":
                    assert len(self.source_cards) == 2
                    response["goal_updates"][0]["basis_evidence"] = [
                        handle.token for handle in self.context.trigger_evidence_handles
                    ]
                if composed_reads:
                    proposal["identity_batch"] = {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "create",
                                            "mention": {
                                                "text": "Obscura",
                                                "passage": self.source_cards[0]["passages"][0][
                                                    "handle"
                                                ],
                                            },
                                            "distinct_from": [],
                                            "local_id": "N1",
                                            "name": "Obscura",
                                            "kind": "organization",
                                            "support": [],
                                            "reason": (
                                                "The source identifies the "
                                                "continuing gateway provider."
                                            ),
                                            "author_fallback": False,
                                        }
                                    ]
                                },
                            }
                        ],
                    }
                    newest = make_run_handle(
                        tenant, self.snapshot, HandleKind.EVIDENCE, str(documents[-1][0])
                    ).token
                    newest = self.references.display({"evidence": newest})["evidence"]
                    response["objects"].append(
                        {
                            "object": "S1/N1",
                            "beliefs": [
                                {
                                    "decision": "current",
                                    "stable_question": "What service does Obscura supply?",
                                    "current_answer": (
                                        "Obscura supplies a private gateway "
                                        "for Project Lantern's release."
                                    ),
                                    "admission_path": "direct_durable",
                                    "consequence": (
                                        "Identifies the release's gateway provider "
                                        "without a capacity claim."
                                    ),
                                    "basis_evidence_handles": [
                                        self.context.trigger_evidence_handles[0].token,
                                        newest,
                                    ],
                                    "contextual_objects": [],
                                }
                            ],
                            "remove": [],
                        }
                    )
                    if scale_search:
                        pursuit = next(
                            goal
                            for goal in self.context.goals
                            if goal.desired_state
                            == "Deliver Project Lantern's engineering design manual."
                        )
                        response["goal_updates"][0].update(
                            operation="revise",
                            goal=pursuit.handle.token,
                            inherit_prior_support=True,
                            standing=pursuit.standing,
                        )
                        response["goal_updates"][0].pop("owner")
                        proposal["identity_batch"]["sources"].append(
                            {
                                "source": "S2",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "create",
                                            "mention": {
                                                "text": "Lumen",
                                                "passage": self.source_cards[1]["passages"][0][
                                                    "handle"
                                                ],
                                            },
                                            "distinct_from": [],
                                            "local_id": "N1",
                                            "name": "Lumen",
                                            "kind": "organization",
                                            "support": [],
                                            "reason": "The source names the provider.",
                                            "author_fallback": False,
                                        }
                                    ]
                                },
                            }
                        )
                        response["objects"].append(
                            {
                                "object": "S2/N1",
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "What does Lumen supply?",
                                        "current_answer": (
                                            "Lumen supplies Project Lantern's diagnostic feed."
                                        ),
                                        "admission_path": "direct_durable",
                                        "consequence": "Retains the named provider.",
                                        "basis_evidence_handles": [
                                            self.context.trigger_evidence_handles[1].token
                                        ],
                                        "contextual_objects": [],
                                    }
                                ],
                                "remove": [],
                            }
                        )

                async def author():
                    async with client(command, environment) as sdk:
                        if has_search:
                            for _evidence_id, remote_name in search_sources:
                                before_work = dict(work)
                                searched = await sdk.call_tool(
                                    "search_memory",
                                    {"questions": [remote_name]},
                                )
                                if search_failure is not None and len(search_failure_events) == 1:
                                    assert searched.is_error or (
                                        searched.structured_content or {}
                                    ).get("error"), searched
                                    assert len(search_body_reads) == 0
                                    search_failure_events.append("explicit_retry")
                                    searched = await sdk.call_tool(
                                        "search_memory",
                                        {"questions": [remote_name]},
                                    )
                                assert not searched.is_error, searched
                                assert remote_name in json.dumps(searched.structured_content)
                                tool_work.append(("search_new_root", dict(work), before_work))
                        if composed_reads:
                            before_work = dict(work)
                            lookup_sources = [
                                {
                                    "source": "S1",
                                    "names": ["Project Lantern Auxiliary"],
                                }
                            ]
                            if compact_search:
                                lookup_sources[0]["names"] += [
                                    f"Unmatched lookup label {index}" for index in range(8)
                                ]
                                lookup_sources.append(
                                    {
                                        "source": "S2",
                                        "names": [
                                            f"Independent absent label {index}"
                                            for index in range(8)
                                        ],
                                    }
                                )
                            current_lookup[0] = compact_search
                            try:
                                looked = await sdk.call_tool(
                                    "lookup_objects",
                                    {"lookup": {"sources": lookup_sources}},
                                )
                            finally:
                                current_lookup[0] = False
                            assert not looked.is_error, looked
                            (state_read,) = looked.structured_content["state_reads"]
                            assert state_read["status"] == "nonempty"
                            assert state_read["total_entries"] == 40
                            assert (
                                0 < state_read["selected_entries"] <= 32
                                and not state_read["complete"]
                            )
                            read = await sdk.call_tool(
                                "read_evidence",
                                {"reads": [{"evidence": newest, "part": "full"}]},
                            )
                            assert not read.is_error, read
                            assert documents[-1][1] in str(read.structured_content)
                            tool_work.append(("lookup_new_section", dict(work), before_work))
                            for evidence_id, text in reversed(documents[3:5]):
                                before_work = dict(work)
                                handle = make_run_handle(
                                    tenant, self.snapshot, HandleKind.EVIDENCE, str(evidence_id)
                                ).token
                                handle = self.references.display({"evidence": handle})["evidence"]
                                historical = await sdk.call_tool(
                                    "read_evidence",
                                    {"reads": [{"evidence": handle, "part": "full"}]},
                                )
                                assert not historical.is_error, historical
                                assert text in str(historical.structured_content)
                                tool_work.append(("author_older_original", dict(work), before_work))
                            # Acquire the same supporting originals in the existing author
                            # contact; publication/replay must retain all acquired authority.
                            for evidence_id, text in reversed(documents[1:3]):
                                before_work = dict(work)
                                handle = make_run_handle(
                                    tenant, self.snapshot, HandleKind.EVIDENCE, str(evidence_id)
                                ).token
                                handle = self.references.display({"evidence": handle})["evidence"]
                                read = await sdk.call_tool(
                                    "read_evidence",
                                    {"reads": [{"evidence": handle, "part": "full"}]},
                                )
                                assert not read.is_error, read
                                assert text in str(read.structured_content)
                                tool_work.append(("author_prior_original", dict(work), before_work))
                            before_work = dict(work)
                            repeated = await sdk.call_tool(
                                "read_evidence",
                                {"reads": [{"evidence": handle, "part": "full"}]},
                            )
                            assert not repeated.is_error, repeated
                            assert repeated.structured_content["reads"][0]["already_read"]
                            tool_work.append(("author_repeat", dict(work), before_work))
                        if identity_mode == "widen":
                            assert "Project Lantern Auxiliary" not in names
                            looked_up = await sdk.call_tool(
                                "lookup_objects",
                                {
                                    "lookup": {
                                        "sources": [{"source": "S1", "names": ["Lantern"]}],
                                    }
                                },
                            )
                            assert not looked_up.is_error
                            choice = next(
                                item
                                for item in looked_up.structured_content["sources"][0]["candidates"]
                                if item["name"] == "Project Lantern Auxiliary"
                            )
                            proposal["identity_batch"] = {
                                "sources": [
                                    {
                                        "source": "S1",
                                        "decisions": {
                                            "proposals": [
                                                {
                                                    "action": "match",
                                                    "mention": {
                                                        "text": "auxiliary",
                                                        "passage": self.source_cards[0]["passages"][
                                                            0
                                                        ]["handle"],
                                                    },
                                                    "targets": [choice["selector"]],
                                                    "support": [],
                                                    "reason": "The continuing auxiliary.",
                                                    "author_fallback": False,
                                                }
                                            ]
                                        },
                                    }
                                ],
                            }
                        before = len(preparations), len(identity_reads)
                        before_work = dict(work)
                        rejected = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": proposal}),
                        )
                        assert not rejected.is_error, json.dumps(rejected.structured_content)
                        rejection = rejected.structured_content
                        assert not rejection["settled"]
                        feedback = rejection["canonical_feedback"]
                        assert feedback["targets"] == [
                            {
                                "path": "/response/objects/0/object",
                                "kind": "object_owner",
                            }
                        ]
                        assert rejection["edit_targets"]
                        assert_no_writers()
                        tool_work.append(
                            (
                                "stage",
                                len(preparations) - before[0],
                                len(identity_reads) - before[1],
                            )
                        )
                        if composed_reads:
                            staging_work.append(
                                (
                                    "stage",
                                    {
                                        **{
                                            field: work[field] - before_work.get(field, 0)
                                            for field in (
                                                "cold_state",
                                                "discovery",
                                                "created_identity_revalidations",
                                            )
                                        },
                                        "cold_preparations": len(preparations) - before[0],
                                    },
                                )
                            )
                        before = len(preparations), len(identity_reads)
                        before_work = dict(work)
                        corrected = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "removals": [
                                            draft_choice(
                                                rejection,
                                                fields=("beliefs", "remove"),
                                                owner=proposal["response"]["objects"][0]["object"],
                                            )
                                        ],
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    rejection,
                                                    kind="collection",
                                                    label="objects",
                                                ),
                                                "value": {
                                                    **proposal["response"]["objects"][0],
                                                    "object": owner,
                                                },
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                        assert not corrected.is_error
                        receipt = corrected.structured_content
                        assert receipt["settled"], json.dumps(receipt)
                        assert_no_writers()
                        tool_work.append(
                            (
                                "amend",
                                len(preparations) - before[0],
                                len(identity_reads) - before[1],
                            )
                        )
                        if composed_reads:
                            staging_work.append(
                                (
                                    "amend",
                                    {
                                        **{
                                            field: work[field] - before_work.get(field, 0)
                                            for field in (
                                                "cold_state",
                                                "discovery",
                                                "created_identity_revalidations",
                                            )
                                        },
                                        "cold_preparations": len(preparations) - before[0],
                                    },
                                )
                            )
                        if scale_search:
                            # Change only Goal rationale after a settled two-creation draft.
                            # The identity/State proposal is byte-for-byte unchanged.
                            before_work = dict(work)
                            amended = await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "amend_state_changes",
                                    {
                                        "amendment": {
                                            "updates": [
                                                {
                                                    "target": draft_choice(
                                                        receipt,
                                                        fields=("reason", "desired_state"),
                                                    ),
                                                    "fields": {
                                                        "reason": (
                                                            "The original pursuit continues; "
                                                            "Maya owns the compatibility step."
                                                        )
                                                    },
                                                }
                                            ],
                                        }
                                    },
                                ),
                            )
                            assert not amended.is_error, amended
                            receipt = amended.structured_content
                            assert receipt["settled"], receipt
                            assert_no_writers()
                            tool_work.append(("goal_only_amend", dict(work), before_work))
                        if composed_reads:
                            # A new original after accepted staging leaves the unchanged
                            # proposal acknowledgement valid without another amendment.
                            evidence_id, text = documents[0]
                            handle = make_run_handle(
                                tenant, self.snapshot, HandleKind.EVIDENCE, str(evidence_id)
                            ).token
                            handle = self.references.display({"evidence": handle})["evidence"]
                            before_work = dict(work)
                            late = await sdk.call_tool(
                                "read_evidence",
                                {"reads": [{"evidence": handle, "part": "full"}]},
                            )
                            assert not late.is_error, late
                            assert text in str(late.structured_content)
                            assert_no_writers()
                            tool_work.append(("author_late_original", dict(work), before_work))
                        with connection_factory() as c:
                            assert c.execute(
                                "SELECT count(*) FROM "
                                "semantic_runs.object_local_state_entry_versions"
                            ).fetchone() == (initial_entry_count,)
                            assert c.execute(
                                "SELECT count(*) FROM semantic_runs.goal_versions"
                            ).fetchone() == (2 if composed_reads else 1,)
                            assert (
                                c.execute(
                                    "SELECT to_jsonb(t) FROM objects.evidence_binding_decisions t "
                                    "WHERE evidence_id=%s ORDER BY to_jsonb(t)::text",
                                    (str(source.evidence_id),),
                                ).fetchall()
                                == original_bindings
                            )
                            if composed_reads:
                                assert c.execute(
                                    "SELECT count(*) FROM objects.objects "
                                    "WHERE tenant_id=%s AND canonical_name='Obscura'",
                                    (str(tenant),),
                                ).fetchone() == (0,)
                        return {"result": {"done": True}}

                result = asyncio.run(author())
            else:
                raise AssertionError("Author-only assimilation dispatched an independent reviewer")
            jsonschema.validate(result, schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()
    measured[0] = True
    started = time.perf_counter()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids, route_event_ids=routes)
    publication_seconds = time.perf_counter() - started
    assert result.acknowledged
    assert work["canonical_publication"] == 1
    assert work["identity_apply"] == 1
    assert work["identity_writer"] == len(ids)
    assert work["state_writer"] == 1
    published_work = {
        key: work[key]
        for key in ("canonical_publication", "identity_apply", "identity_writer", "state_writer")
    }
    if composed_reads:
        print(
            "COMPOSED_PUBLISHED_WORK="
            + json.dumps(
                {
                    **dict(work),
                    "cold_preparations": len(preparations),
                    "phases": tool_work,
                }
            )
        )
    assert model.contacts == ["author"]
    if not composed_reads:
        assert [item[0] for item in tool_work] == ["stage", "amend"]
        assert all(builds == reads == 0 for _, builds, reads in tool_work)
        assert len(preparations) <= 2
        assert len(identity_reads) <= 2 * len(preparations)
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("full-flow-final-read"))
    goals = app.goals.load(tenant, viewer, snapshot, object_ids=(project.object_id,)).goals
    added = next(goal for goal in goals if goal.desired_state == outcome)
    assert added.desired_state == outcome
    if scale_search:
        original = next(
            g
            for g in prior_goals
            if g.desired_state == "Deliver Project Lantern's engineering design manual."
        )
        assert added.goal_id == original.goal_id and added.version == original.version + 1
        assert tuple(g for g in goals if g.goal_id != added.goal_id) == tuple(
            g for g in prior_goals if g.goal_id != added.goal_id
        )
    else:
        assert tuple(goal for goal in goals if goal.goal_id != added.goal_id) == prior_goals
    assert added.contextual_object_ids == (maya.object_id,)
    assert owen.object_id not in added.contextual_object_ids
    if scale_search:
        assert set(added.supporting_evidence_ids) == set(ids) | {eid for eid, _ in documents}
    else:
        assert set(added.supporting_evidence_ids) == set(ids)
    with connection_factory() as c:
        rows = c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
        if scale_search:
            assert len(rows) == 3124 and rows[-1] == (answer,)
        else:
            assert len(rows) == (initial_entry_count + 2 if composed_reads else 2) and rows[-1] == (
                answer,
            )
        if composed_reads:
            current_rows = c.execute(
                "SELECT to_jsonb(t) FROM semantic_runs.object_local_state_entry_versions t "
                "ORDER BY to_jsonb(t)::text"
            ).fetchall()
            assert all(row in current_rows for row in original_state_rows)
            assert (
                rows.count(("Obscura supplies a private gateway for Project Lantern's release.",))
                == 1
            )
            assert c.execute(
                "SELECT count(*) FROM objects.objects "
                "WHERE tenant_id=%s AND canonical_name='Obscura'",
                (str(tenant),),
            ).fetchone() == (1,)
            support = c.execute(
                "SELECT basis_evidence_ids FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND statement=%s",
                (str(tenant), "Obscura supplies a private gateway for Project Lantern's release."),
            ).fetchone()[0]
            assert set(support) == {str(source.evidence_id), str(documents[-1][0])}
            canonical_before_replay = {
                table: c.execute(
                    f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
                ).fetchall()
                for table in (
                    "semantic_runs.object_local_state_entry_versions",
                    "semantic_runs.object_local_state_effects",
                    "objects.objects",
                    "objects.evidence_binding_decisions",
                )
            }
        before = c.execute(
            "SELECT to_jsonb(t) FROM semantic_runs.goal_versions t ORDER BY to_jsonb(t)::text"
        ).fetchall()

    def forbidden(*args, **kwargs):
        raise AssertionError("Published native replay cannot invoke a provider")

    cold_app = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        normal_write_capabilities=frozenset(
            {RunCapability.OBJECT_STATE, RunCapability.GOAL}
            | ({RunCapability.SEARCH} if composed_reads else set())
        ),
    )
    cold_model = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    cold = SharedIdentityBatchRunner(cold_app, cold_model, CONFIG)
    replay_started = time.perf_counter()
    assert cold.run(viewer, ids, route_event_ids=routes).replayed
    assert cold.run(viewer, ids, route_event_ids=routes).replayed
    replay_seconds = time.perf_counter() - replay_started
    assert {key: work[key] for key in published_work} == published_work
    assert model.contacts == ["author"]
    if identity_mode == "existing_match":
        assert len(preparations) == 1, "existing binding repeated cold preparation"
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT to_jsonb(t) FROM semantic_runs.goal_versions t ORDER BY to_jsonb(t)::text"
            ).fetchall()
            == before
        )
        if composed_reads:
            assert {
                table: c.execute(
                    f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
                ).fetchall()
                for table in canonical_before_replay
            } == canonical_before_replay
    if composed_reads:
        totals = {
            **dict(work),
            "cold_preparations": len(preparations),
            "identity_family_reads": len(identity_reads),
            "identity_context_work": identity_context_work,
            "phases": tool_work,
            "identity_staging": staging_work,
            "primitive_work": dict(primitive_work),
            "routing_projection_score_counts": routing_projections,
            "routing_identity_turn_score_counts": identity_turn_scores,
            "routing_score_token_work": score_token_work,
            "routing_sparse_visits": sparse_visits,
            "assimilation_corpus_reads": corpus_reads,
            "selected_body_hydrations": selected_body_hydrations,
            "state_body_read_sizes": [len(versions) for versions in state_body_reads],
            "search_original_body_ids": search_body_reads,
            "search_failure_events": search_failure_events,
            "lookup_batch_sizes": lookup_batches,
            "lookup_reader_operations": lookup_reader_operations,
            "unique_state_body_rows": len({v for versions in state_body_reads for v in versions}),
            "delivered_state_versions": sorted(delivered_state_versions),
            "router_selected_versions": sorted(router_selected_versions),
            "touched_state_predecessors": sorted(touched_state_predecessors),
            "publication_seconds": publication_seconds,
            "cold_replay_seconds": replay_seconds,
        }
        record_property("composed_native_total_work", json.dumps(totals))
        print("COMPOSED_NATIVE_TOTAL_WORK=" + json.dumps(totals))
        assert work["cold_state"] == 1, "aggregate cold State work exceeded: " + json.dumps(totals)
        if not has_search:
            assert work["discovery"] <= 2, totals
        assert len(preparations) == 1, totals
        assert primitive_work["unchanged_request_rebuilds"] == 0, (
            "unchanged batch recipe rehydrated exact originals: " + json.dumps(totals)
        )
        assert primitive_work["whole_history_stamps"] == 0, totals
        assert primitive_work["revision_reads"] == primitive_work["canonical_stamps"] > 0, totals
        assert primitive_work["routing_score_passes"] > 0, totals
        assert all(primary <= 1 and scoped <= 1 for primary, scoped in routing_projections), (
            "duplicate State scoring inside one projection: " + json.dumps(totals)
        )
        assert all(count <= 1 for count in identity_turn_scores), (
            "retaining delivered State repeated primary scoring: " + json.dumps(totals)
        )
        assert all(actual <= maximum for actual, maximum in score_token_work), (
            "State scoring repeated fact/signal text tokenization: " + json.dumps(totals)
        )
        assert primitive_work["routing_changed_signals"] > 0, totals
        assert all(actual <= eligible for actual, eligible in sparse_visits), totals
        if scale_search:
            assert len(search_sources) == 2 and len(ids) == 30
            assert (
                primitive_work["routing_visited_pairs"] < primitive_work["routing_dense_pairs"]
            ), "sparse State matching scanned every eligible entry: " + json.dumps(totals)
            # Enforce the measured complete provider-free operation, not just helper counts.
            assert publication_seconds < 45, totals
            assert primitive_work["sql"] <= 5500, totals
            assert work["lexical_preparation"] == 0, totals
            assert primitive_work["lexical_queries"] == 0, totals
            assert work["assimilation_corpus_builds"] == 1, totals
            assert primitive_work["assimilation_corpus_queries"] == 1, totals
            assert primitive_work["compact_corpus_reads"] == 1, totals
            assert primitive_work["compact_corpus_rows"] == 3121, totals
            assert all(item["compact_rows"] == 3121 for item in corpus_reads), totals
            assert all(item["body_requests"] == 0 for item in corpus_reads), (
                "candidate nomination hydrated unselected full bodies: " + json.dumps(totals)
            )
            assert all(item["repeated_body_requests"] == 0 for item in corpus_reads), totals
            assert selected_body_hydrations, totals
            assert all(item["repeated_body_requests"] == 0 for item in selected_body_hydrations), (
                totals
            )
            assert max(map(len, state_body_reads), default=0) < 1417, (
                "dense owner was fully hydrated before selection: " + json.dumps(totals)
            )
            assert {v for versions in state_body_reads for v in versions} <= (
                delivered_state_versions | touched_state_predecessors
            ), "undelivered untouched State bodies were hydrated: " + json.dumps(totals)
            assert work["assimilation_extensions"] >= 2, totals
            # Two Search roots, the auxiliary lookup and each new original extend
            # one compact corpus. Original text/provenance is a real routing need.
            assert work["incremental_state"] == 3 + len(documents), totals
            assert work["discovery"] <= 9, totals  # Two graph frontiers per reached-root recipe.
            assert work["global_nomination"] <= 2, totals
            assert work["selected_owner_reads"] >= 1, totals
            assert sum(phase == "search_new_root" for phase, *_ in tool_work) == 2
            assert sum(phase == "goal_only_amend" for phase, *_ in tool_work) == 1
            assert work["created_identity_revalidations"] == 1, totals
            # A Goal-only amendment cannot restart nomination or cold State preparation.
            goal_work = next(
                (after, before) for phase, after, before in tool_work if phase == "goal_only_amend"
            )
            for field in ("cold_state", "discovery"):
                assert goal_work[0].get(field, 0) == goal_work[1].get(field, 0), totals
            assert work["draft_check"] == 2, totals
            return
        assert work["created_identity_revalidations"] == 1, totals
        assert len(identity_reads) <= (
            2 * len(preparations) + work["created_identity_revalidations"]
        ), totals
        assert staging_work == [
            (
                phase,
                {
                    "cold_state": 0,
                    "discovery": 0,
                    "created_identity_revalidations": 0,
                    "cold_preparations": 0,
                },
            )
            for phase in ("stage", "amend")
        ], totals
        assert [phase for phase, _, _ in tool_work] == [
            *(["search_new_root"] * 2 if compact_search else []),
            "lookup_new_section",
            "author_older_original",
            "author_older_original",
            "author_prior_original",
            "author_prior_original",
            "author_repeat",
            "stage",
            "amend",
            "author_late_original",
        ]
        for phase, after, before in tool_work:
            if phase in {
                "author_older_original",
                "author_prior_original",
                "author_late_original",
            }:
                assert after == {
                    **before,
                    **{
                        field: before.get(field, 0) + 1
                        for field in (
                            "incremental_state",
                            "assimilation_preparation",
                            "assimilation_extensions",
                        )
                    },
                }, (phase, totals)
            elif phase == "author_repeat":
                assert after == before, (phase, totals)
        assert work["incremental_state"] == (3 if compact_search else 1) + len(documents), totals
        if compact_search:
            assert lookup_batches == [17], totals
            assert lookup_reader_operations == [17], totals
            assert len(search_body_reads) == 2, totals
            assert search_failure_events == (
                [search_failure, "explicit_retry"] if search_failure is not None else []
            ), totals
            assert all(search_body_reads), totals
            assert primitive_work["compact_corpus_rows"] == 43, totals
            assert work["discovery"] <= 9, totals
        assert work["draft_check"] == 1, totals


def test_native_existing_match_gate_detects_disabled_reuse_after_publication_and_replay(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
):
    prepare = SemanticLoop._prepare_changed_identity_context

    def creation_only(loop, request, previous, created_object_ids=()):
        if not created_object_ids:
            return None
        return prepare(loop, request, previous, created_object_ids)

    monkeypatch.setattr(SemanticLoop, "_prepare_changed_identity_context", creation_only)
    with pytest.raises(AssertionError, match="existing binding repeated cold preparation"):
        test_native_stage_amend_publication_and_cold_replay_bound_total_work(
            connection_factory,
            tenant,
            monkeypatch,
            "existing_match",
            record_property,
        )


@pytest.mark.parametrize("failure", ["rollback", "pair_mismatch"])
def test_native_search_handoff_failure_rolls_back_then_explicit_retry_publishes_and_replays(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
    failure,
):
    captured = []

    def capture(name, value):
        record_property(name, value)
        if name == "composed_native_total_work":
            captured.append(json.loads(value))

    test_native_stage_amend_publication_and_cold_replay_bound_total_work(
        connection_factory,
        tenant,
        monkeypatch,
        "compact_search",
        capture,
        search_failure=failure,
    )
    assert len(captured) == 1
    assert captured[0]["canonical_publication"] == 1
    assert captured[0]["search_failure_events"] == [failure, "explicit_retry"]
    assert len(captured[0]["search_original_body_ids"]) == 2
    assert captured[0]["cold_preparations"] == 1


@pytest.mark.parametrize(
    "regression",
    ["reacquire_fresh", "rehydrate_prior", "hydrate_all_state"],
)
def test_compact_native_gate_rejects_redundant_search_work_before_publication(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
    caplog,
    regression,
):
    if regression == "reacquire_fresh":
        search = retrieval_postgres.PostgresRetrieval._search_with_replay_and_exposure

        def reacquire(self, tenant_id, principal, request, **kwargs):
            result = search(self, tenant_id, principal, request, **kwargs)
            self._hydrate_search_replay_with_exposure(tenant_id, principal, request, result[2])
            return result

        monkeypatch.setattr(
            retrieval_postgres.PostgresRetrieval,
            "_search_with_replay_and_exposure",
            reacquire,
        )
        expected = "Search reacquired fresh original bodies within one handoff"
    elif regression == "rehydrate_prior":
        search = _BatchSession.search

        def reacquire(session, questions, **kwargs):
            if session.searches:
                previous = session.searches[-1]
                session.app.retrieval._hydrate_search_replay_with_exposure(
                    session.tenant,
                    session.principal,
                    previous.request,
                    previous.replay,
                )
            return search(session, questions, **kwargs)

        monkeypatch.setattr(_BatchSession, "search", reacquire)
        expected = "Search reacquired an old receipt only to assemble new anchors"
    else:
        hydrate = object_states.PostgresObjectLocalStateStore.hydrate_assimilation_state

        def reacquire(store, tenant_id, principal, snapshot, versions, *, previous, **kwargs):
            return hydrate(
                store,
                tenant_id,
                principal,
                snapshot,
                tuple(previous.entries),
                previous=previous,
                **kwargs,
            )

        monkeypatch.setattr(
            object_states.PostgresObjectLocalStateStore,
            "hydrate_assimilation_state",
            reacquire,
        )
        expected = "State read hydrated unselected untouched bodies"
    if regression == "hydrate_all_state":
        with pytest.raises(AssertionError, match=expected):
            test_native_stage_amend_publication_and_cold_replay_bound_total_work(
                connection_factory,
                tenant,
                monkeypatch,
                "compact_search",
                record_property,
            )
    else:
        with pytest.raises(BaseExceptionGroup):
            test_native_stage_amend_publication_and_cold_replay_bound_total_work(
                connection_factory,
                tenant,
                monkeypatch,
                "compact_search",
                record_property,
            )
        assert expected in caplog.text
    # The deliberately expensive handoff is caught before canonical publication.
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions",
        ).fetchone() == (43,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions",
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batches WHERE status='complete'",
        ).fetchone() == (1,)


@pytest.mark.parametrize("identity_mode", ["create_reads", "scale_search"])
def test_composed_native_gate_detects_disabled_prepared_advancement_after_publication(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
    identity_mode,
):
    """One lost compatible read still publishes; the complete-work gate rejects it."""
    advance = SemanticLoop.advance_identity_context
    discarded = []

    def lose_one_read_advancement(loop, request, prepared, **kwargs):
        advanced = advance(loop, request, prepared, **kwargs)
        if (
            advanced is not None
            and not discarded
            and not kwargs.get("acquired_searches")
            and set(prepared.request.document_read_evidence_handles)
            < set(request.document_read_evidence_handles)
        ):
            # A missing mandatory fresh-Search handoff is a host defect, not a
            # permitted cold fallback. Lose only one proved compatible ordinary
            # read result, leaving native acquisition and its authority checks real.
            discarded.append(request.document_read_evidence_handles)
            return None
        return advanced

    monkeypatch.setattr(SemanticLoop, "advance_identity_context", lose_one_read_advancement)
    with pytest.raises(AssertionError, match="aggregate cold State work exceeded") as rejected:
        test_native_stage_amend_publication_and_cold_replay_bound_total_work(
            connection_factory,
            tenant,
            monkeypatch,
            identity_mode,
            record_property,
        )
    totals = json.loads(str(rejected.value).splitlines()[0].split(": ", 1)[1])
    assert len(discarded) == 1
    assert totals["cold_state"] > 1
    assert totals["canonical_publication"] == 1
    assert totals["draft_check"] == (2 if identity_mode == "scale_search" else 1)


def test_composed_native_gate_detects_repeated_scoring_after_successful_publication(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
):
    """Equivalent repeated pure work still publishes; the primitive-work gate rejects it."""
    project = runtime_module._object_local_state_contexts

    def repeated_projection(*args, **kwargs):
        # Repeating a compatible projection now correctly reuses its pure results.
        # Force the actual lost-reuse failure, so this mutation repeats text/signal work.
        args[1].state_routing = None
        project(*args, **kwargs)
        args[1].state_routing = None
        return project(*args, **kwargs)

    monkeypatch.setattr(runtime_module, "_object_local_state_contexts", repeated_projection)
    with pytest.raises(
        AssertionError, match="duplicate State scoring inside one projection"
    ) as rejected:
        test_native_stage_amend_publication_and_cold_replay_bound_total_work(
            connection_factory, tenant, monkeypatch, "create_reads", record_property
        )
    totals = json.loads(str(rejected.value).splitlines()[0].split(": ", 1)[1])
    assert totals["canonical_publication"] == 1
    assert totals["draft_check"] == 1
    assert any(primary > 1 for primary, _ in totals["routing_projection_score_counts"])


def test_composed_native_gate_detects_rehydration_of_unchanged_batch_after_publication(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
):
    """An exact successful operation must not hide repeated original-source hydration."""
    prepare = _BatchSession._prepare_current_context

    def repeated_request(session, **kwargs):
        session.request()
        return prepare(session, **kwargs)

    monkeypatch.setattr(_BatchSession, "_prepare_current_context", repeated_request)
    with pytest.raises(
        AssertionError, match="unchanged batch recipe rehydrated exact originals"
    ) as rejected:
        test_native_stage_amend_publication_and_cold_replay_bound_total_work(
            connection_factory,
            tenant,
            monkeypatch,
            "create_reads",
            record_property,
        )
    totals = json.loads(str(rejected.value).splitlines()[0].split(": ", 1)[1])
    assert totals["canonical_publication"] == 1
    assert totals["draft_check"] == 1
    assert totals["primitive_work"]["unchanged_request_rebuilds"] > 0


def test_composed_native_gate_detects_dense_matching_after_successful_publication(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
):
    """Scanning zero-strength entries preserves results but must fail the work bound."""

    def dense_matches(signal, terms, semantic, owner, index):
        return set(index.inputs) if owner is None else set(index.owners.get(owner, ()))

    monkeypatch.setattr(state_routing, "_matching_state_entries", dense_matches)
    with pytest.raises(
        AssertionError, match="sparse State matching scanned every eligible entry"
    ) as rejected:
        test_native_stage_amend_publication_and_cold_replay_bound_total_work(
            connection_factory,
            tenant,
            monkeypatch,
            "scale_search",
            record_property,
        )
    totals = json.loads(str(rejected.value).splitlines()[0].split(": ", 1)[1])
    assert totals["canonical_publication"] == 1
    assert totals["draft_check"] == 2
    assert (
        totals["primitive_work"]["routing_visited_pairs"]
        == totals["primitive_work"]["routing_dense_pairs"]
    )
