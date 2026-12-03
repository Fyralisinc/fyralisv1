"""Persisted later-cycle native edits preserve inherited support and cold authority.

Every writable target is the existing fresh-empty test database fixture. The
injected transport uses the real local MCP SDK, never an inference provider.
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import psycopg
import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectKind, SourceReferenceInput
from fyralis.objects.native_identity import NativeIdentityClaim, admit_native_identity
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    CapabilityReference,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.semantic_loop.conftest import evidence_ledger, object_registry  # noqa: F401
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.capability_authoring import authored_capability_publication
from tests.support.native_mcp import client
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _later_observations(connect, instant, ledger, objects, seed, states):
    """New disconnected owners keep earlier support out of the later question."""
    from fyralis.foundation import FrozenClock

    retrieval = PostgresRetrieval(connect)
    journal = PostgresRunJournal(connect, clock=FrozenClock(instant))
    snapshot = None
    for number in (1, 2):
        owner = register_object(
            objects, seed.tenant_id, f"Later review {number}", f"cross-cycle-later-{number}"
        )
        evidence = commit_evidence(
            ledger,
            seed.tenant_id,
            source=f"cross-cycle-later-{number}",
            item="reported-progress",
            content=f"Later review {number} reports a completed test; acceptance remains unknown.",
        )
        bind_objects(objects, evidence, (owner,), seed.principal)
        run_id = RunId(f"cross-cycle-later-observed-{number}")
        context = retrieval.bootstrap(
            seed.tenant_id,
            seed.principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=seed.tenant_id,
                semantic_run_id=run_id,
                principal=seed.principal,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension="reported validation progress",
            entry_id=f"cross-cycle-later-entry-{number}",
            entry_version=1,
            entry_version_id=f"cross-cycle-later-entry-{number}-v1",
            statement=evidence.candidate.content,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=owner.object_version,
            expected_state_version=0,
            expected_prior_effect_digest=None,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=str(number) * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        states.apply_effects(seed.tenant_id, run_id, seed.principal, (effect,))
        snapshot = context.snapshot
    assert snapshot is not None
    return seed.model_copy(
        update={
            "snapshot": retrieval.freeze_snapshot(
                seed.tenant_id,
                seed.principal,
                RunId("cross-cycle-later-snapshot"),
            )
        }
    )


def _provider_observation(
    connect, instant, ledger, objects, seed, states, owner, key, text, *, grounded=()
):
    """Issue a small real State record; discovery and Search retain their normal owners."""
    evidence = commit_evidence(ledger, seed.tenant_id, source=key, item="report", content=text)
    subjects = (owner, *grounded)
    bind_objects(objects, evidence, subjects, seed.principal)
    run_id = RunId("provider-continuity:" + key)
    retrieval = PostgresRetrieval(connect)
    context = retrieval.bootstrap(
        seed.tenant_id,
        seed.principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    PostgresRunJournal(connect, clock=FrozenClock(instant)).begin_or_load(
        SemanticRunRequest(
            tenant_id=seed.tenant_id,
            semantic_run_id=run_id,
            principal=seed.principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="reported validation procedure",
        entry_id=key,
        entry_version=1,
        entry_version_id=key + "-v1",
        statement=text,
        basis_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=tuple(o.object_id for o in subjects),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=owner.object_id,
        expected_object_version=owner.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=tuple(o.object_id for o in subjects),
        entry_mutations=(mutation,),
        active_entry_version_ids=(mutation.entry_version_id,),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="7" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    states.apply_effects(seed.tenant_id, run_id, seed.principal, (effect,))
    return evidence


def test_nonfallback_provider_survives_native_search_reranking_and_cold(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
    tmp_path,
    record_property,
):
    """A retrieval shortlist must not revoke an earlier question-scoped provider."""
    model = ScientificModel()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=False,
    )
    identity_proof = commit_evidence(
        evidence_ledger,
        tenant,
        source="provider-native-proof",
        item="system",
        content="Cerulean Renderer is the source-defined approval workflow system.",
    )
    native_provider = admit_native_identity(
        object_registry,
        identity_proof,
        seed.principal,
        NativeIdentityClaim(
            kind=ObjectKind.SYSTEM,
            canonical_name="Cerulean Renderer",
            source_reference=SourceReferenceInput(
                source_instance_id=identity_proof.candidate.source_instance_id,
                namespace="synthetic.system",
                value="cerulean-renderer",
            ),
        ),
        "provider-continuity-native",
        source_proof=identity_proof.candidate,
    ).object
    provider = object_registry.get(tenant, native_provider.object_id, seed.principal)
    focus = register_object(object_registry, tenant, "Approval demand", "provider-focus")
    _provider_observation(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        seed,
        loop._object_states,
        provider,
        "provider-operating-report",
        "Cerulean Renderer reports the procedure for Approval demand; acceptance is unknown.",
        grounded=(focus,),
    )
    focus_evidence = _provider_observation(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        seed,
        loop._object_states,
        focus,
        "provider-focus-report",
        "Approval demand used the Cerulean Renderer procedure; acceptance remains unknown.",
        grounded=(provider,),
    )
    # Use governed registry identities. Select enough lower IDs to make eviction
    # deterministic, independent of random registry UUID ordering.
    search_subjects = []
    for number in range(512):
        candidate = register_object(
            object_registry,
            tenant,
            f"Quartz subject {number}",
            f"quartz-subject-{number}",
        )
        if str(candidate.object_id) < str(provider.object_id):
            search_subjects.append(candidate)
        if len(search_subjects) == 10:
            break
    assert len(search_subjects) == 10
    for number, owner in enumerate(search_subjects):
        _provider_observation(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            seed,
            loop._object_states,
            owner,
            f"quartz-report-{number}",
            f"Quartz redundancy validation is reported for {owner.canonical_name}.",
        )
    wrong_question_owner = register_object(
        object_registry,
        tenant,
        "Unrelated ledger",
        "wrong-question-provider",
    )
    _provider_observation(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        seed,
        loop._object_states,
        wrong_question_owner,
        "unrelated-ledger-report",
        "Unrelated ledger records an audited shipment.",
    )
    seed = seed.model_copy(
        update={
            "snapshot": PostgresRetrieval(connection_factory).freeze_snapshot(
                tenant,
                seed.principal,
                RunId("provider-rerank-snapshot"),
            )
        }
    )
    frontier = frontier.model_copy(update={"learning_run_id": "provider-rerank-frontier"})
    handles = LearningHandles()
    discovery = question = None
    report = {"driver_completed": False}
    records = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        async def run():
            async with client(command, environment) as sdk:
                discovered = model.discover_learning(discovery)
                chosen = discovered.model_copy(
                    update={
                        "seeds": (
                            discovered.seeds[0].model_copy(
                                update={
                                    "focus_object_ids": (focus.object_id,),
                                    "source_entry_version_ids": ("provider-focus-report-v1",),
                                }
                            ),
                        )
                    }
                )
                selected = await sdk.call_tool(
                    "select_learning_questions",
                    {
                        "result": handles.issue(
                            chosen.model_dump(
                                mode="json",
                                exclude={"seeds": {"__all__": {"ordinal"}}},
                            )
                        ),
                    },
                )
                assert not selected.is_error, selected
                seed_id = selected.structured_content["seed_ids"][0]
                initial = question.current()
                assert provider.object_id in {o.object_id for o in initial.owner_candidates}
                assert provider.object_id != focus.object_id
                assert not seed.fallback_owner_object_id
                assert wrong_question_owner.object_id not in {
                    o.object_id for o in initial.owner_candidates
                }
                canonical = _publication(initial)
                canonical = canonical.model_copy(
                    update={
                        "changes": tuple(
                            c.model_copy(update={"provider_object_id": provider.object_id})
                            for c in canonical.changes
                        )
                    }
                )
                original = handles.display(authored_capability_publication(canonical))
                original_json = json.dumps(original, sort_keys=True)
                before_subjects = {e.object_id for h in initial.trajectories for e in h.entries}
                searched = await sdk.call_tool(
                    "search_state_history",
                    {
                        "seed_id": seed_id,
                        "questions": ["quartz redundancy validation"],
                        "expand": True,
                    },
                )
                assert not searched.is_error, searched
                current = question.current()
                current_owners = {o.object_id for o in current.owner_candidates}
                new_subjects = {e.object_id for h in current.trajectories for e in h.entries}
                assert len(new_subjects - before_subjects) >= 9
                assert provider.object_id not in current_owners
                # The original supported proposal is unchanged and succeeds on its first call.
                published = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "publication": original,
                        "explanation": "Preserve the selected system's bounded reported procedure.",
                    },
                )
                record_property(
                    "provider_continuity_first_publication",
                    json.dumps(published.structured_content),
                )
                assert published.structured_content["status"] == "published", published
                assert provider.object_id in current.capability_provider_object_ids
                assert wrong_question_owner.object_id not in current.capability_provider_object_ids
                assert json.dumps(original, sort_keys=True) == original_json
                original_record = published.structured_content["capabilities"][0]["record"]
                assert (
                    original_record["provider_object_id"]
                    == handles.display(
                        {
                            "provider_object_id": provider.object_id,
                        }
                    )["provider_object_id"]
                )
                original_ref = CapabilityReference(
                    capability_id=original_record["capability_id"],
                    version=1,
                )
                original_choice = next(
                    choice
                    for choice, reference in published.structured_content[
                        "capability_choices"
                    ].items()
                    if reference == original_ref.model_dump(mode="json")
                )
                exact = await sdk.call_tool(
                    "read_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "query": {"references": [original_choice]},
                    },
                )
                assert exact.structured_content["capabilities"][0]["record"]["capability_id"] == (
                    original_ref.capability_id
                )
                catalog = await sdk.call_tool(
                    "read_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "query": {"query": "approval"},
                    },
                )
                assert catalog.structured_content["capability_context_update"] == "reuse"
                assert original_choice in catalog.structured_content["capability_references"]
                assert catalog.structured_content["capabilities"] == []
                # A global Discovery handle does not become this question's provider.
                bad = json.loads(original_json)
                bad["changes"][0]["key"] = "explicit-owner-correction"
                bad["changes"][0]["provider_object_id"] = handles.display(
                    {
                        "provider_object_id": wrong_question_owner.object_id,
                    }
                )["provider_object_id"]
                rejected = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "publication": bad,
                    },
                )
                assert rejected.structured_content["status"] == "rejected", rejected
                corrected = json.loads(json.dumps(bad))
                corrected["changes"][0]["provider_object_id"] = original["changes"][0][
                    "provider_object_id"
                ]
                accepted = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "publication": corrected,
                    },
                )
                assert accepted.structured_content["status"] == "published", accepted
                # Revoke only native identity proof: State support remains readable.
                with connection_factory() as connection:
                    connection.execute(
                        "UPDATE evidence.items SET "
                        "access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
                        (identity_proof.evidence_id,),
                    )
                assert not object_registry.visible_ids(
                    tenant, (provider.object_id,), seed.principal
                )
                assert evidence_ledger.visible_ids(
                    tenant,
                    (focus_evidence.evidence_id,),
                    seed.principal,
                ) == {focus_evidence.evidence_id}
                with pytest.raises((PermissionError, SemanticRunConflict)):
                    question.read_capabilities({"references": [original_ref.model_dump()]})
                with pytest.raises((PermissionError, SemanticRunConflict)):
                    question.publish_capabilities(handles.decode(original))
                with connection_factory() as connection:
                    connection.execute(
                        "UPDATE evidence.items SET "
                        "access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
                        (identity_proof.evidence_id,),
                    )
                replayed = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "publication": original,
                    },
                )
                assert replayed.structured_content["status"] == "published", replayed
                assert replayed.structured_content["capabilities"][0]["record"]["version"] == 1
                final = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": seed_id,
                        "result": {
                            "decision": "no_candidate",
                            "reason": "Keep the bounded procedure; recurrence remains unproven.",
                        },
                    },
                )
                assert final.structured_content["status"] == "accepted", final
                report.update(
                    driver_completed=True,
                    nonfallback_provider=True,
                    new_search_subjects=len(new_subjects - before_subjects),
                    ranked_provider_evicted=True,
                    unchanged_first_attempt_publication=True,
                    exact_read=True,
                    catalog_read=True,
                    wrong_question_rejected=True,
                    explicit_owner_correction=True,
                    identity_withdrawal_rejected=True,
                    restored_command_replay=True,
                )

        asyncio.run(run())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    native = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery, question
        discovery = discovery_request

        def capture(seed_id):
            nonlocal question
            question = prepare(seed_id)
            return question

        return native.run_learning_pass_with_tools(discovery_request, select, capture)

    with (
        patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
        patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
    ):
        outcome = loop.run_pass_with_tools(frontier, seed)
    assert report["driver_completed"], report
    assert outcome.status == "completed"
    record_property("provider_continuity_native", json.dumps(report))
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (2,)
        database = connection.info.dbname
        oid = connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()[0]
    references = outcome.outcomes[0].capability_writes
    records = [
        v.record.model_dump(mode="json")
        for v in loop.capabilities.get_many(
            seed.principal,
            references,
            review=False,
        )
    ]
    data = {
        "database": database,
        "oid": oid,
        "instant": instant.isoformat(),
        "cycles": [
            {
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcomes": [r.model_dump(mode="json") for r in outcome.outcomes],
            }
        ],
        "records": records,
    }
    inputs = tmp_path / "provider-continuity-cold.json"

    def cold(*, withdrawn):
        inputs.write_text(json.dumps({**data, "expect_withdrawal": withdrawn}))
        response = subprocess.run(
            [sys.executable, "-m", "tests.support.learning_cross_cycle_cold", str(inputs)],
            text=True,
            capture_output=True,
            check=False,
            timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
        )
        assert response.returncode == 0, response.stdout + response.stderr
        return json.loads(response.stdout.splitlines()[-1])

    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (identity_proof.evidence_id,),
        )
    denied = cold(withdrawn=True)
    assert denied["withdrawal_rejected"] and denied["provider_calls"] == 0
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (identity_proof.evidence_id,),
        )
    proof = cold(withdrawn=False)
    assert proof["passed"] and proof["provider_calls"] == 0
    record_property("synthetic_database", json.dumps({"database": database, "oid": oid}))
    record_property("provider_continuity_native", json.dumps(report))
    record_property("provider_continuity_cold", json.dumps(proof))
    record_property("provider_continuity_cold_withdrawal", json.dumps(denied))


def test_cross_cycle_capability_updates_correct_finalize_and_cold_replay(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
    tmp_path,
    record_property,
):
    model = ScientificModel()
    loop, first_frontier, first_seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    handles = question = discovery = None
    cycle = 0
    reports = []
    capability_id = old_support = uncited_old_evidence = None

    def counts():
        with connection_factory() as connection:
            return tuple(
                connection.execute(query).fetchone()[0]
                for query in (
                    "SELECT count(*) FROM semantic_runs.capability_publications",
                    "SELECT count(*) FROM semantic_runs.capability_versions",
                    "SELECT count(*) FROM semantic_runs.goal_gap_changes "
                    "WHERE event_kind='learning_capability'",
                )
            )

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal capability_id, old_support, uncited_old_evidence
        report = {"cycle": cycle, "driver_completed": False}
        reports.append(report)

        async def run():
            nonlocal capability_id, old_support, uncited_old_evidence
            async with client(command, environment) as sdk:
                chosen = model.discover_learning(discovery)
                if cycle == 2:
                    source = next(
                        e
                        for e in discovery.frontier_entries
                        if e.entry_version_id == "cross-cycle-later-entry-1-v1"
                    )
                    chosen = chosen.model_copy(
                        update={
                            "seeds": (
                                chosen.seeds[0].model_copy(
                                    update={
                                        "focus_object_ids": (source.object_id,),
                                        "source_entry_version_ids": (source.entry_version_id,),
                                    }
                                ),
                            )
                        }
                    )
                selection = await sdk.call_tool(
                    "select_learning_questions",
                    {
                        "result": handles.issue(
                            chosen.model_dump(
                                mode="json",
                                exclude={"seeds": {"__all__": {"ordinal"}}},
                            )
                        ),
                    },
                )
                assert not selection.is_error, selection
                seed_id = selection.structured_content["seed_ids"][0]
                if cycle == 1:
                    context = question.current()
                    old_entry = context.trajectories[0].entries[0]
                    old_support = old_entry.entry_version_id
                    other = next(
                        e.entry_version_id
                        for h in context.trajectories
                        for e in h.entries
                        if e.source_lineage_ids
                        and not set(e.source_lineage_ids) & set(old_entry.source_lineage_ids)
                    )
                    with connection_factory() as connection:
                        uncited_old_evidence = connection.execute(
                            "SELECT basis_evidence_ids[1] FROM "
                            "semantic_runs.object_local_state_entry_versions "
                            "WHERE entry_version_id=%s",
                            (other,),
                        ).fetchone()[0]
                    assert uncited_old_evidence not in old_entry.source_lineage_ids
                    canonical = _publication(context)
                    canonical = canonical.model_copy(
                        update={
                            "changes": tuple(
                                change.model_copy(
                                    update={
                                        "provider_object_id": first_seed.fallback_owner_object_id,
                                    }
                                )
                                for change in canonical.changes
                            )
                        }
                    )
                    publication = handles.display(authored_capability_publication(canonical))
                    created = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": publication,
                            "explanation": "Keep reported procedure and reliability limits.",
                        },
                    )
                    assert created.structured_content["status"] == "published", created
                    capability_id = created.structured_content["capabilities"][0]["record"][
                        "capability_id"
                    ]
                else:
                    current_ids = {
                        e.entry_version_id
                        for h in question.current().trajectories
                        for e in h.entries
                    }
                    assert old_support not in current_ids
                    # Read a Discovery-known record without a separate support-binding command.
                    outside = "cross-cycle-later-entry-2-v1"
                    assert outside not in current_ids
                    bound = await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": seed_id,
                            "entry_version_ids": handles.display(
                                {
                                    "entry_version_ids": [outside],
                                }
                            )["entry_version_ids"],
                        },
                    )
                    assert not bound.is_error, bound
                    decoded = handles.decode(bound.structured_content)
                    assert any(e["entry_version_id"] == outside for e in decoded["entries"])
                    assert outside not in {
                        e.entry_version_id
                        for h in question.current().trajectories
                        for e in h.entries
                    }
                    assert not question.current().search_rounds
                    assert old_support not in {
                        e.entry_version_id
                        for h in question.current().trajectories
                        for e in h.entries
                    }
                    restored = await sdk.call_tool(
                        "prepare_learning_question",
                        {
                            "seed_id": seed_id,
                            "view": "restore",
                        },
                    )
                    assert restored.structured_content["index_update"] == "replace"
                    assert "submission_schema" in restored.structured_content
                    target = CapabilityReference(capability_id=capability_id, version=1)
                    loaded = await sdk.call_tool(
                        "read_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "query": {
                                "references": [
                                    next(
                                        choice
                                        for choice, reference in restored.structured_content[
                                            "capability_choices"
                                        ].items()
                                        if reference == target.model_dump(mode="json")
                                    )
                                ]
                            },
                        },
                    )
                    assert not loaded.is_error, loaded
                    entry = next(e for e in decoded["entries"] if e["entry_version_id"] == outside)

                    def edit(version, operation, **fields):
                        return handles.display(
                            {
                                "changes": [
                                    {
                                        "key": "later-" + operation,
                                        "operation": operation,
                                        "target": {
                                            "capability_id": capability_id,
                                            "version": version,
                                        },
                                        **fields,
                                    }
                                ]
                            }
                        )

                    episode = {
                        "key": "later-progress",
                        "summary": entry["statement"],
                        "step_status": {"report": "reported_done"},
                        "support": [{"entry_version_id": entry["entry_version_id"]}],
                    }
                    wrong = json.loads(json.dumps(edit(1, "episode", episode=episode)))
                    wrong["changes"][0]["episode"]["support"][0]["quote"] = (
                        "This sentence is absent from the selected State."
                    )
                    rejected = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": wrong,
                            "explanation": "Keep the prior procedure and new bounded progress.",
                        },
                    )
                    assert rejected.structured_content["status"] == "rejected", rejected
                    assert rejected.structured_content["issues"][0]["code"] == (
                        "capability_support_view_mismatch"
                    )
                    # Publication selected this completely read observed record; the host
                    # attached it with native authorization before rejecting the bad quote.
                    assert outside in {
                        e.entry_version_id
                        for h in question.current().trajectories
                        for e in h.entries
                    }
                    assert counts() == (1, 1, 1)
                    # Exercise canonical atomic rollback before retrying through native SDK.
                    with connection_factory() as connection:
                        connection.execute("""CREATE FUNCTION public.cross_cycle_fail_version()
                            RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
                            RAISE EXCEPTION 'cross-cycle rollback'; END; $$""")
                        connection.execute("""CREATE TRIGGER cross_cycle_fail_version
                            BEFORE INSERT ON semantic_runs.capability_versions FOR EACH ROW
                            EXECUTE FUNCTION public.cross_cycle_fail_version()""")
                    with pytest.raises(psycopg.errors.RaiseException, match="cross-cycle rollback"):
                        question.publish_capabilities(
                            handles.decode(edit(1, "episode", episode=episode))
                        )
                    assert counts() == (1, 1, 1)
                    assert not question.current().capability_writes
                    with connection_factory() as connection:
                        connection.execute(
                            "DROP TRIGGER cross_cycle_fail_version "
                            "ON semantic_runs.capability_versions"
                        )
                        connection.execute("DROP FUNCTION public.cross_cycle_fail_version()")
                    publication = edit(1, "episode", episode=episode)
                    published = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": publication,
                        },
                    )
                    assert published.structured_content["status"] == "published", published
                    again = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": publication,
                        },
                    )
                    assert again.structured_content["status"] == "published", again
                    assert counts() == (2, 2, 2)
                    assessment = {
                        "basis": "reported_action",
                        "scope": "Later reported validation",
                        "observations": [{"entry_version_id": outside}],
                        "limits": ["Acceptance and recurrence remain unverified."],
                    }
                    stale = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": edit(1, "revise", assessment=assessment),
                        },
                    )
                    assert stale.structured_content["status"] == "rejected", stale
                    assert counts() == (2, 2, 2)
                    revised = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": edit(2, "revise", assessment=assessment),
                        },
                    )
                    assert revised.structured_content["status"] == "published", revised
                    retired = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": edit(3, "retire"),
                        },
                    )
                    assert retired.structured_content["status"] == "published", retired
                    assert counts() == (4, 4, 4)
                    report.update(
                        old_support_absent=True,
                        exact_bind_without_search=True,
                        explicit_restore=True,
                        quote_correction=True,
                        version_correction=True,
                        atomic_rollback=True,
                        command_replay=True,
                    )
                final = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": seed_id,
                        "result": {
                            "decision": "no_candidate",
                            "reason": (
                                "Preserve the committed capability changes; these observations "
                                "do not establish a recurrent scientific conclusion."
                            ),
                        },
                    },
                )
                assert final.structured_content["status"] == "accepted", final
                report["driver_completed"] = True

        asyncio.run(run())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery, question
        discovery = discovery_request

        def capture(seed_id):
            nonlocal question
            question = prepare(seed_id)
            return question

        return provider.run_learning_pass_with_tools(
            discovery_request, select, capture, resume_seed_ids=resume_seed_ids
        )

    frozen = []
    for cycle in (1, 2):
        handles = LearningHandles()
        if cycle == 1:
            frontier, seed = first_frontier, first_seed
        else:
            frontier = first_frontier.model_copy(update={"learning_run_id": "cross-cycle-2"})
            seed = _later_observations(
                connection_factory,
                instant,
                evidence_ledger,
                object_registry,
                first_seed,
                loop._object_states,
            )
        with (
            patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
            patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
        ):
            result = loop.run_pass_with_tools(frontier, seed)
        assert reports[-1]["driver_completed"], reports
        assert result.status == "completed"
        frozen.append(
            {
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcomes": [r.model_dump(mode="json") for r in result.outcomes],
            }
        )

    references = tuple(
        CapabilityReference(capability_id=capability_id, version=v) for v in range(1, 5)
    )
    records = [
        v.record.model_dump(mode="json")
        for v in loop.capabilities.get_many(
            first_seed.principal,
            references,
            review=False,
        )
    ]
    assert records[0]["definition"] == records[1]["definition"] == records[2]["definition"]
    assert records[-1]["status"] == "retired"
    with connection_factory() as connection:
        database = connection.info.dbname
        oid = connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()[0]
    record_property("synthetic_database", json.dumps({"database": database, "oid": oid}))
    data = {
        "database": database,
        "oid": oid,
        "instant": instant.isoformat(),
        "cycles": frozen,
        "records": records,
    }
    inputs = tmp_path / "cross-cycle-cold.json"

    def cold_replay(*, expect_withdrawal=False):
        inputs.write_text(json.dumps({**data, "expect_withdrawal": expect_withdrawal}))
        cold = subprocess.run(
            [sys.executable, "-m", "tests.support.learning_cross_cycle_cold", str(inputs)],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
        )
        proof = json.loads(cold.stdout.splitlines()[-1])
        assert proof["passed"] and proof["provider_calls"] == 0
        assert proof["withdrawal_rejected"] == expect_withdrawal
        return proof

    # A contextual original absent from the authored definition still gates derived records.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (uncited_old_evidence,),
        )
    with pytest.raises((PermissionError, SemanticRunConflict)):
        loop.capabilities.get_many(first_seed.principal, references, review=False)
    record_property("cross_cycle_cold_withdrawal", json.dumps(cold_replay(expect_withdrawal=True)))
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (uncited_old_evidence,),
        )
    assert [
        v.record.model_dump(mode="json")
        for v in loop.capabilities.get_many(
            first_seed.principal,
            references,
            review=False,
        )
    ] == records
    record_property("cross_cycle_cold", json.dumps(cold_replay()))
    record_property("cross_cycle_native", json.dumps(reports))
