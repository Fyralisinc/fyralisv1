"""New operational publications require current Objects; original authority stays explicit."""

import pytest

from fyralis.foundation import RunId
from fyralis.objects import MergeObjectsRequest, ObjectKind
from fyralis.semantic_loop.authority import AuthorityBinding
from fyralis.semantic_loop.authority_store import (
    AuthorityBindingConflict,
    PostgresAuthorityBindingStore,
)
from fyralis.semantic_loop.capability_operations import (
    CapabilityRequestConflict,
    CreateCapabilityRequest,
)
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import register_object


def _merge(registry, tenant, source, target):
    return registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=source.object_id,
            target_object_id=target.object_id,
            expected_object_registry_version=registry.object_registry_version(tenant),
        ),
        "merge-before-operational-publication",
    )


def test_new_authority_for_merged_subject_rejects_then_explicit_current_subject_succeeds(
    scenario,
    connection_factory,
):
    tenant, viewer, sources, context, goals, run, op, _, registry, _ = scenario
    source = register_object(registry, tenant, "Maya old", "old-maya", kind=ObjectKind.PERSON)
    target = register_object(registry, tenant, "Maya", "current-maya", kind=ObjectKind.PERSON)
    run("authority-goal")
    goals.apply(
        tenant,
        RunId("authority-goal"),
        viewer,
        (op(goal_id="goal-atlas"),),
        expected_publication_sequence=0,
    )
    _merge(registry, tenant, source, target)
    store = PostgresAuthorityBindingStore(connection_factory)
    binding = AuthorityBinding(
        binding_id="reviewed-approval",
        subject_object_id=source.object_id,
        scope="approval",
        target_goal_ids=("goal-atlas",),
        rationale="Explicit reviewed approval responsibility.",
        basis_evidence_ids=(sources[0].evidence_id,),
    )
    with pytest.raises(AuthorityBindingConflict, match="already merged"):
        store.write(
            tenant,
            viewer,
            context.snapshot,
            command_id="approve",
            binding=binding,
            expected_version=0,
        )
    corrected = binding.model_copy(update={"subject_object_id": target.object_id})
    accepted = store.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="approve",
        binding=corrected,
        expected_version=0,
    )
    assert accepted.subject_object_id == target.object_id
    assert (
        store.write(
            tenant,
            viewer,
            context.snapshot,
            command_id="approve",
            binding=corrected,
            expected_version=0,
        )
        == accepted
    )
    with connection_factory() as c:
        assert c.execute(
            "SELECT subject_object_id FROM semantic_runs.authority_binding_versions"
        ).fetchall() == [(str(target.object_id),)]


def test_request_merged_requester_rejection_rolls_back_its_native_author_and_human_evidence(
    operations_env,
):
    env = operations_env
    source = env.actors["customer"]
    target = register_object(
        env.app.objects,
        env.tenant,
        "Current customer",
        "current-customer",
        kind=ObjectKind.PERSON,
    )
    _merge(env.app.objects, env.tenant, source, target)

    def state():
        with env.connection_factory() as c:
            return tuple(
                c.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in (
                    "objects.object_source_refs",
                    "objects.object_command_receipts",
                    "evidence.items",
                    "evidence.append_receipts",
                    "semantic_runs.capability_request_versions",
                )
            )

    before = state()
    version = env.app.objects.object_registry_version(env.tenant)
    command = CreateCapabilityRequest(command_id="request-after-merge", terms=env.terms)
    with pytest.raises(CapabilityRequestConflict, match="already merged"):
        env.app.capability_requests.create(env.origin, command)
    assert state() == before
    assert env.app.objects.object_registry_version(env.tenant) == version
    assert env.grants[str(env.origin.principal_id)].actor_object_id == source.object_id

    # Host approval is explicit: replacing the configured actor is a separate
    # correction, rather than transferring it through the identity merge.
    grant = env.grants[str(env.origin.principal_id)]
    env.grants[str(env.origin.principal_id)] = grant.model_copy(
        update={"actor_object_id": target.object_id}
    )
    accepted = env.app.capability_requests.create(env.origin, command)
    assert accepted.request.requester_object_id == target.object_id
    assert env.app.capability_requests.create(env.origin, command).replayed
