"""Unsupported dependency families stop a merge before any registry publication."""

import json

import pytest
from psycopg.types.json import Jsonb

from fyralis.objects import MergeObjectsRequest, ObjectMergeConflict
from tests.support.objects_postgres_registry import _commit_evidence, _register


def _pair(registry, tenant):
    source = _register(registry, tenant, "Before", "merge-before").object
    target = _register(registry, tenant, "After", "merge-after").object
    return source, target


def _request(registry, tenant, source, target):
    return MergeObjectsRequest(
        tenant_id=tenant,
        source_object_id=source.object_id,
        target_object_id=target.object_id,
        expected_object_registry_version=registry.object_registry_version(tenant),
    )


def _operational_dependency(c, tenant, source, dependency, instant):
    """Minimal existing storage shapes; this gate does not parse operational models."""
    if dependency == "authority":
        c.execute(
            "INSERT INTO semantic_runs.authority_binding_versions "
            "(tenant_id,binding_id,version,subject_object_id,authority_scope,status,"
            "target_goal_ids,basis_evidence_ids,record) "
            "VALUES (%s,'authority',1,%s,'decision','active','{}','{}','{}')",
            (tenant, source),
        )
    elif dependency == "delegation":
        c.execute(
            "INSERT INTO semantic_runs.delegation_versions "
            "(tenant_id,delegation_id,version,parent_binding_id,delegator_object_id,"
            "delegate_object_id,delegation_status,target_goal_ids,record) "
            "VALUES (%s,'delegation',1,'authority',%s,%s,'accepted','{}','{}')",
            (tenant, source, source),
        )
    elif dependency == "scenario":
        c.execute(
            "INSERT INTO semantic_runs.scenario_versions "
            "(tenant_id,scenario_id,version,creator_object_id,scenario_status,"
            "target_goal_ids,record) "
            "VALUES (%s,'scenario',1,%s,'draft','{}','{}')",
            (tenant, source),
        )
    elif dependency == "decision":
        c.execute(
            "INSERT INTO semantic_runs.decision_versions "
            "(tenant_id,decision_id,version,authority_binding_id,decision_status,"
            "related_goal_ids,record) VALUES (%s,'decision',1,'authority','open','{}',%s)",
            (tenant, Jsonb({"requested_by_object_id": source})),
        )
    elif dependency == "capability":
        c.execute(
            "INSERT INTO semantic_runs.capability_publications VALUES "
            "(%s,%s,'publication',%s,%s,1,'{}','{}','[]','[]',%s)",
            (tenant, "a" * 64, "b" * 64, "c" * 64, instant),
        )
        c.execute(
            "INSERT INTO semantic_runs.capability_versions VALUES "
            "(%s,%s,'capability',1,'publication',%s)",
            (tenant, "a" * 64, Jsonb({"provider_object_id": source})),
        )
    elif dependency in {"request-provider", "request-resource"}:
        c.execute(
            "INSERT INTO semantic_runs.capability_request_versions "
            "(tenant_id,request_id,version,provider_object_id,origin_principal,principal_id,"
            "actor_object_id,command_id,command_digest,action,record,created_at) "
            "VALUES (%s,'request',1,%s,'{}','human','unrelated','command','digest','create',%s,%s)",
            (
                tenant,
                source if dependency == "request-provider" else "unrelated",
                Jsonb({"commitment": {"resources": [{"resource_object_id": source}]}})
                if dependency == "request-resource"
                else Jsonb({}),
                instant,
            ),
        )
    elif dependency == "execution-binding":
        c.execute(
            "INSERT INTO tool_execution.capability_bindings "
            "(tenant_id,principal_id,capability_id,capability_version,"
            "binding_version,payload_json) "
            "VALUES (%s,'human','capability',1,1,%s)",
            (tenant, json.dumps({"preparation": {"constants": {"actor_object_id": source}}})),
        )
    elif dependency == "execution-grant":
        c.execute(
            "INSERT INTO tool_execution.grants VALUES (%s,'human','tool',1,%s)",
            (tenant, json.dumps({"resource_ids": [source]})),
        )
    else:
        raise AssertionError(dependency)


@pytest.mark.parametrize(
    "dependency",
    [
        "authority",
        "delegation",
        "scenario",
        "decision",
        "capability",
        "request-provider",
        "request-resource",
        "execution-binding",
        "execution-grant",
    ],
)
def test_unsupported_dependency_rejects_without_merge_version_receipt_or_event(
    dependency,
    connection_factory,
    object_registry,
    tenant,
    instant,
):
    source, target = _pair(object_registry, tenant)
    with connection_factory() as c:
        _operational_dependency(c, tenant, str(source.object_id), dependency, instant)
    request = _request(object_registry, tenant, source, target)
    with pytest.raises(ObjectMergeConflict, match="cannot transfer"):
        object_registry.merge(request, "unsupported-merge")
    assert (
        object_registry.object_registry_version(tenant) == request.expected_object_registry_version
    )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.object_merges").fetchone() == (0,)
        assert c.execute(
            "SELECT count(*) FROM objects.object_command_receipts "
            "WHERE command_id='unsupported-merge'"
        ).fetchone() == (0,)
        assert c.execute(
            "SELECT count(*) FROM objects.object_outbox WHERE event_kind='object_merged'"
        ).fetchone() == (0,)


def _state_head(c, tenant, source, evidence_id, instant, *, contract, version=1):
    if version == 1:
        c.execute(
            "INSERT INTO semantic_runs.runs "
            "(tenant_id,semantic_run_id,mode,request_digest,context_digest,config_digest,"
            "provider_id,model_version,prompt_version,protocol_version,retrieval_version,"
            "visible_handles,status,created_at,updated_at) "
            "VALUES (%s,'state-run','assimilate',%s,%s,%s,'p','m','p','p','r','{}','active',%s,%s)",
            (tenant, "a" * 64, "b" * 64, "c" * 64, instant, instant),
        )
    c.execute(
        "INSERT INTO semantic_runs.object_local_state_effects "
        "(tenant_id,semantic_run_id,effect_ordinal,effect_id,object_id,access_scope_digest,"
        "state_version,prior_state_version,object_version,summary,supporting_evidence_ids,"
        "prior_effect_digest,effect_digest,created_at,state_contract_version,"
        "active_entry_version_ids,active_entry_set_digest) "
        "VALUES (%s,'state-run',%s,%s,%s,%s,%s,%s,1,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            tenant,
            version,
            f"state-{version}",
            source,
            "d" * 64,
            version,
            version - 1,
            "Legacy summary" if contract == 1 else None,
            [evidence_id],
            None if version == 1 else "e" * 64,
            "e" * 64,
            instant,
            contract,
            None if contract == 1 else [],
            None if contract == 1 else "f" * 64,
        ),
    )


def test_legacy_source_state_head_rejects_then_current_v2_allows_merge_and_replay(
    connection_factory,
    object_registry,
    evidence_ledger,
    tenant,
    instant,
):
    source, target = _pair(object_registry, tenant)
    evidence = _commit_evidence(
        evidence_ledger, tenant, "Before is being corrected.", "merge-state"
    )
    with connection_factory() as c:
        _state_head(c, tenant, source.object_id, evidence.evidence_id, instant, contract=1)
    request = _request(object_registry, tenant, source, target)
    with pytest.raises(ObjectMergeConflict, match="legacy State contract-1"):
        object_registry.merge(request, "state-merge")
    assert (
        object_registry.object_registry_version(tenant) == request.expected_object_registry_version
    )
    with connection_factory() as c:
        _state_head(
            c, tenant, source.object_id, evidence.evidence_id, instant, contract=2, version=2
        )
    result = object_registry.merge(request, "state-merge")
    assert result.representative.object_id == target.object_id
    assert object_registry.merge(request, "state-merge") == result
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.object_merges").fetchone() == (1,)
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects"
        ).fetchone() == (2,)


def test_dependency_on_source_ancestor_is_guarded_and_target_only_dependency_is_preserved(
    connection_factory,
    object_registry,
    tenant,
    instant,
):
    original, middle = _pair(object_registry, tenant)
    final = _register(object_registry, tenant, "Final", "merge-final").object
    object_registry.merge(_request(object_registry, tenant, original, middle), "first-merge")
    with connection_factory() as c:
        _operational_dependency(c, tenant, str(original.object_id), "authority", instant)
    with pytest.raises(ObjectMergeConflict, match="cannot transfer existing authority"):
        object_registry.merge(_request(object_registry, tenant, middle, final), "family-merge")
    # A dependency already owned by the unchanged representative is not transferred.
    clean = _register(object_registry, tenant, "Clean", "merge-clean").object
    result = object_registry.merge(_request(object_registry, tenant, clean, middle), "target-merge")
    assert result.representative.object_id == middle.object_id
