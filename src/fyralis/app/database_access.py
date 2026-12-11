from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from psycopg import Connection, sql
    from psycopg.abc import QueryNoTemplate

DATABASE_ROLE_NAMES = (
    "migrator",
    "backup",
    "grafana-runtime",
    "evidence-coordinator",
    "notion-aggregate",
    "document-projection",
    "identity-repair-redrive",
    "assimilation",
    "reconciliation",
    "code-index",
    "source-runtime",
)
_EXPECTED_POLICY_DIGEST = "b484fd88a6db4625ff4edbfe9db607e26950b6f131fd376516ac476e3f185a2f"
_POLICY_FIELDS = {"schema_version", "schemas", "objects", "functions", "principals"}
_PRINCIPAL_FIELDS = {
    "database",
    "tables",
    "table_overrides",
    "sequences",
    "functions",
    "search_path",
}
_DATABASE_PRIVILEGES = {"CONNECT", "CREATE"}
_TABLE_PRIVILEGES = {"SELECT", "INSERT", "UPDATE", "DELETE"}
_SEQUENCE_PRIVILEGES = {"SELECT", "USAGE"}
_FUNCTION_PRIVILEGES = {"EXECUTE"}
_ALL_TABLE_PRIVILEGES = (
    "SELECT",
    "INSERT",
    "UPDATE",
    "DELETE",
    "TRUNCATE",
    "REFERENCES",
    "TRIGGER",
)
_ALL_SEQUENCE_PRIVILEGES = ("SELECT", "USAGE", "UPDATE")


def bind_tenant_session(connection: Connection[tuple[object, ...]], tenant_id: str) -> None:
    """Bind one idle process-role session to a tenant before runtime SQL is issued."""

    if not tenant_id or tenant_id != tenant_id.strip():
        raise ValueError("tenant session identity must be non-blank and normalized")
    if connection.info.transaction_status.name != "IDLE":
        raise RuntimeError("tenant session binding requires an idle database connection")
    with connection.transaction():
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, false)", (tenant_id,))


def _policy_bytes(path: Path | None) -> bytes:
    if path is not None:
        return path.read_bytes()
    packaged = files("fyralis").joinpath("release", "database-access-v1.json")
    if packaged.is_file():
        return packaged.read_bytes()
    source = Path(__file__).resolve().parents[3] / "deploy" / "release" / "database-access-v1.json"
    if source.is_file():
        return source.read_bytes()
    raise RuntimeError("the Fyralis database access policy is not installed")


def _object(value: object, *, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return cast(dict[str, Any], value)


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _privilege_map(
    value: object,
    *,
    allowed: set[str],
    context: str,
) -> dict[str, list[str]]:
    mapping = _object(value, context=context)
    for owner, privileges in mapping.items():
        if not isinstance(owner, str) or not owner:
            raise ValueError(f"{context} keys must be non-empty strings")
        if (
            not isinstance(privileges, list)
            or not privileges
            or len(privileges) != len(set(privileges))
            or set(privileges) - allowed
        ):
            raise ValueError(f"{context} contains unsupported privileges")
    return cast(dict[str, list[str]], mapping)


def load_database_access_policy(path: Path | None = None) -> dict[str, Any]:
    raw = _policy_bytes(path)
    try:
        policy = _object(
            json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object),
            context="database access policy",
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("database access policy must be UTF-8 JSON") from error
    if set(policy) != _POLICY_FIELDS:
        raise ValueError("database access policy fields are not exact")
    if policy["schema_version"] != "fyralis-database-access-policy-v1":
        raise ValueError("unsupported database access policy version")

    schemas = policy["schemas"]
    if (
        not isinstance(schemas, list)
        or not schemas
        or schemas != sorted(schemas)
        or len(schemas) != len(set(schemas))
    ):
        raise ValueError("database access policy schemas must be sorted and unique")
    objects = policy["objects"]
    if not isinstance(objects, list) or not objects:
        raise ValueError("database access policy objects must be a non-empty array")
    inventory: list[tuple[str, str, str]] = []
    for raw_object in objects:
        item = _object(raw_object, context="database object")
        if set(item) != {"schema", "name", "kind"}:
            raise ValueError("database object fields are not exact")
        if item["schema"] not in schemas or item["kind"] not in {"table", "sequence"}:
            raise ValueError("database object is outside the approved inventory")
        if not isinstance(item["name"], str) or not item["name"]:
            raise ValueError("database object name must be non-empty")
        inventory.append((item["schema"], item["name"], item["kind"]))
    if inventory != sorted(inventory) or len(inventory) != len(set(inventory)):
        raise ValueError("database object inventory must be sorted and unique")

    functions = policy["functions"]
    if not isinstance(functions, list) or not functions:
        raise ValueError("database function inventory must be a non-empty array")
    function_inventory: list[tuple[str, str, str]] = []
    for raw_function in functions:
        item = _object(raw_function, context="database function")
        if set(item) not in (
            {"schema", "name", "arguments"},
            {"schema", "name", "arguments", "security_definer_sha256"},
        ):
            raise ValueError("database function fields are not exact")
        if "security_definer_sha256" in item and not re.fullmatch(
            r"[0-9a-f]{64}", str(item["security_definer_sha256"])
        ):
            raise ValueError(
                "database security-definer function requires its exact definition digest"
            )
        if (
            item["schema"] not in schemas
            or not isinstance(item["name"], str)
            or not item["name"]
            or not isinstance(item["arguments"], str)
        ):
            raise ValueError("database function is outside the specified inventory")
        function_inventory.append((item["schema"], item["name"], item["arguments"]))
    if function_inventory != sorted(function_inventory) or len(function_inventory) != len(
        set(function_inventory)
    ):
        raise ValueError("database function inventory must be sorted and unique")

    principals = _object(policy["principals"], context="database principals")
    if tuple(principals) != DATABASE_ROLE_NAMES:
        raise ValueError("database principal inventory does not match the approved roles")
    for role, raw_principal in principals.items():
        principal = _object(raw_principal, context=f"database principal {role}")
        if set(principal) != _PRINCIPAL_FIELDS:
            raise ValueError(f"database principal {role} fields are not exact")
        database = principal["database"]
        if (
            not isinstance(database, list)
            or not database
            or len(database) != len(set(database))
            or set(database) - _DATABASE_PRIVILEGES
        ):
            raise ValueError(f"database principal {role} has invalid database privileges")
        _privilege_map(
            principal["tables"], allowed=_TABLE_PRIVILEGES, context=f"{role} table policy"
        )
        _privilege_map(
            principal["table_overrides"],
            allowed=_TABLE_PRIVILEGES,
            context=f"{role} table override policy",
        )
        _privilege_map(
            principal["sequences"],
            allowed=_SEQUENCE_PRIVILEGES,
            context=f"{role} sequence policy",
        )
        _privilege_map(
            principal["functions"],
            allowed=_FUNCTION_PRIVILEGES,
            context=f"{role} function policy",
        )
        search_path = principal["search_path"]
        if search_path not in (["pg_catalog"], ["pg_catalog", "public"]):
            raise ValueError(f"database principal {role} has an invalid search path")

    expected = _specified_principal_policy()
    if principals != expected:
        raise ValueError(
            "database access policy does not match the specified database access policy"
        )
    if hashlib.sha256(raw).hexdigest() != _EXPECTED_POLICY_DIGEST:
        raise ValueError(
            "database access policy does not match the specified database access policy"
        )
    return policy


def _specified_principal_policy() -> dict[str, object]:
    read_write = {
        "database": ["CONNECT"],
        "tables": {
            "evidence": ["SELECT"],
            "objects": ["SELECT"],
            "memory": ["SELECT", "INSERT", "UPDATE"],
            "semantic_runs": ["SELECT", "INSERT", "UPDATE"],
            "workflow_assimilation": ["SELECT", "INSERT", "UPDATE"],
            "workflow_reconciliation": ["SELECT", "INSERT", "UPDATE"],
        },
        "table_overrides": {
            "evidence.route_outbox": ["SELECT", "UPDATE"],
            "retrieval.embedding_generations": ["SELECT"],
            "retrieval.evidence_embeddings": ["SELECT"],
            "retrieval.proposition_embeddings": ["SELECT"],
        },
        "sequences": {"semantic_runs": ["SELECT", "USAGE"]},
        "functions": {"evidence": ["EXECUTE"], "objects": ["EXECUTE"]},
        "search_path": ["pg_catalog"],
    }
    policies: dict[str, object] = {
        "migrator": {
            "database": ["CONNECT", "CREATE"],
            "tables": {},
            "table_overrides": {},
            "sequences": {},
            "functions": {},
            "search_path": ["pg_catalog", "public"],
        },
        "backup": {
            "database": ["CONNECT"],
            "tables": {"*": ["SELECT"]},
            "table_overrides": {},
            "sequences": {"*": ["SELECT"]},
            "functions": {},
            "search_path": ["pg_catalog"],
        },
        "grafana-runtime": {
            "database": ["CONNECT"],
            "tables": {},
            "table_overrides": {
                "connector_runtime.current_grafana_lifecycle": ["SELECT", "INSERT", "UPDATE"],
                "connector_runtime.grafana_lifecycle_revisions": ["SELECT", "INSERT"],
                "connector_runtime.grafana_telemetry_custody": ["SELECT", "INSERT"],
                "connector_runtime.grafana_webhook_replay_claims": ["SELECT", "INSERT"],
                "connector_runtime.ingestion_installations": ["SELECT", "INSERT", "UPDATE"],
                "connector_runtime.ingestion_operator_events": ["SELECT", "INSERT"],
                "connector_runtime.ingestion_resources": ["SELECT", "INSERT", "UPDATE"],
                "connector_runtime.raw_capture_attempts": ["SELECT", "INSERT", "UPDATE"],
            },
            "sequences": {
                "connector_runtime.ingestion_operator_events_event_id_seq": ["SELECT", "USAGE"]
            },
            "functions": {},
            "search_path": ["pg_catalog"],
        },
        "evidence-coordinator": {
            "database": ["CONNECT"],
            "tables": {},
            "table_overrides": {
                "connector_runtime.github_installation_authorities": ["SELECT"],
                "connector_runtime.github_mcp_cycle_resources": ["SELECT", "INSERT", "UPDATE"],
                "connector_runtime.github_mcp_cycles": ["SELECT", "INSERT", "UPDATE"],
                "connector_runtime.github_mcp_observations": ["SELECT", "INSERT", "UPDATE"],
                "connector_runtime.github_source_identity_aliases": ["SELECT", "INSERT"],
                "connector_runtime.jira_installation_authorities": ["SELECT"],
                "connector_runtime.notion_installation_authorities": ["SELECT"],
                "connector_runtime.notion_single_operator_authorizations": ["SELECT"],
                "connector_runtime.slack_installation_authorities": ["SELECT"],
                "connector_runtime.slack_mcp_observations": ["SELECT", "INSERT", "UPDATE"],
                "evidence.append_receipts": ["SELECT", "INSERT"],
                "evidence.evidence_authorization_heads": ["SELECT", "INSERT"],
                "evidence.items": ["SELECT", "INSERT"],
                "evidence.revision_anomalies": ["INSERT"],
                "evidence.route_outbox": ["SELECT", "INSERT"],
                "evidence.route_readiness": ["SELECT", "INSERT"],
                "evidence.slack_thread_members": ["SELECT", "INSERT"],
                "evidence.slack_threads": ["SELECT", "INSERT", "UPDATE"],
                "evidence.source_descriptors": ["SELECT"],
                "evidence.source_items": ["SELECT", "INSERT", "UPDATE"],
                "evidence.tenant_sequences": ["SELECT", "INSERT", "UPDATE"],
                "ingestion.command_receipts": ["SELECT", "INSERT"],
                "ingestion.grounding_readiness_work": ["SELECT", "INSERT"],
                "ingestion.normalized_delivery_receipts": ["SELECT", "INSERT"],
                "ingestion.pipeline_delivery_receipts": ["SELECT", "INSERT"],
                "objects.evidence_object_postings": ["SELECT"],
                "semantic_runs.goal_gap_changes": ["INSERT"],
            },
            "sequences": {"semantic_runs.goal_gap_changes_change_id_seq": ["USAGE"]},
            "functions": {},
            "search_path": ["pg_catalog"],
        },
        "notion-aggregate": {
            "database": ["CONNECT"],
            "tables": {},
            "table_overrides": {
                "connector_runtime.notion_capture_staging": ["SELECT"],
                "connector_runtime.notion_resource_coverage_current": [
                    "SELECT",
                    "INSERT",
                    "UPDATE",
                ],
                "connector_runtime.ingestion_installations": ["SELECT"],
                "connector_runtime.notion_installation_authorities": ["SELECT"],
                "connector_runtime.notion_single_operator_authorizations": ["SELECT"],
                "connector_runtime.raw_capture_attempts": ["SELECT"],
                "evidence.document_catalog_versions": ["SELECT", "INSERT", "UPDATE"],
                "evidence.document_entitlement_acl_entries": ["SELECT", "INSERT"],
                "evidence.document_entitlement_heads": ["SELECT", "INSERT", "UPDATE"],
                "evidence.document_entitlement_receipts": ["SELECT", "INSERT"],
                "evidence.document_entitlement_transitions": ["SELECT", "INSERT"],
                "evidence.document_entitlement_versions": ["SELECT", "INSERT", "UPDATE"],
                "evidence.document_head_transitions": ["SELECT", "INSERT"],
                "evidence.document_heads": ["SELECT", "INSERT", "UPDATE"],
                "evidence.document_ingest_receipts": ["SELECT", "INSERT"],
                "evidence.document_revision_attributes": ["SELECT", "INSERT"],
                "evidence.document_revision_sections": ["SELECT", "INSERT"],
                "evidence.document_revisions": ["SELECT", "INSERT"],
                "evidence.document_route_members": ["SELECT", "INSERT"],
                "evidence.document_route_outbox": ["SELECT", "INSERT"],
                "evidence.items": ["SELECT", "INSERT"],
                "evidence.route_outbox": ["SELECT", "INSERT"],
                "evidence.source_descriptors": ["SELECT", "INSERT"],
                "evidence.source_items": ["SELECT", "INSERT", "UPDATE"],
                "evidence.tenant_sequences": ["SELECT", "INSERT", "UPDATE"],
                "objects.binding_sequences": ["SELECT", "INSERT", "UPDATE"],
                "objects.current_evidence_bindings": ["SELECT", "INSERT", "UPDATE"],
                "objects.evidence_binding_decisions": ["SELECT", "INSERT"],
                "objects.evidence_binding_objects": ["SELECT", "INSERT"],
                "objects.evidence_object_postings": ["SELECT", "INSERT", "UPDATE"],
                "objects.identity_definition_support": ["SELECT"],
                "objects.identity_reference_support": ["SELECT"],
                "objects.native_identity_support": ["SELECT"],
                "objects.contextual_binding_support": ["SELECT"],
                "objects.object_aliases": ["SELECT"],
                "objects.object_command_receipts": ["SELECT", "INSERT"],
                "objects.object_merges": ["SELECT"],
                "objects.object_outbox": ["INSERT"],
                "objects.object_source_refs": ["SELECT", "INSERT"],
                "objects.objects": ["SELECT", "INSERT"],
                "objects.registry_versions": ["SELECT", "INSERT", "UPDATE"],
                "semantic_runs.goal_gap_changes": ["INSERT"],
            },
            "sequences": {"semantic_runs.goal_gap_changes_change_id_seq": ["USAGE"]},
            "functions": {"evidence": ["EXECUTE"], "objects": ["EXECUTE"]},
            "search_path": ["pg_catalog"],
        },
        "identity-repair-redrive": {
            "database": ["CONNECT"],
            "tables": {},
            "table_overrides": {
                "evidence.evidence_authorization_heads": ["SELECT", "UPDATE"],
                "evidence.items": ["SELECT"],
                "evidence.route_authorization_decisions": ["SELECT", "INSERT"],
                "evidence.route_authorization_heads": ["SELECT", "INSERT", "UPDATE"],
                "evidence.route_outbox": ["SELECT"],
                "evidence.route_readiness": ["SELECT", "UPDATE"],
                "evidence.source_items": ["SELECT"],
                "ingestion.grounding_attempts": ["SELECT", "INSERT", "UPDATE"],
                "ingestion.grounding_literal_decisions": ["SELECT", "INSERT"],
                "ingestion.grounding_readiness_work": ["SELECT", "UPDATE"],
                "ingestion.grounding_redrives": ["SELECT", "INSERT"],
                "ingestion.grounding_reference_decisions": ["SELECT", "INSERT"],
                "ingestion.installation_authorization_heads": ["SELECT", "INSERT", "UPDATE"],
                "ingestion.installation_authorization_transitions": ["SELECT", "INSERT"],
                "ingestion.item_lifecycle_heads": ["SELECT", "INSERT", "UPDATE"],
                "ingestion.item_lifecycle_transitions": ["SELECT", "INSERT"],
                "ingestion.primary_lifecycle_heads": ["SELECT", "INSERT", "UPDATE"],
                "ingestion.primary_lifecycle_transitions": ["SELECT", "INSERT"],
                "ingestion.scope_authorization_heads": ["SELECT", "INSERT", "UPDATE"],
                "ingestion.scope_authorization_transitions": ["SELECT", "INSERT"],
                "objects.binding_sequences": ["SELECT", "INSERT", "UPDATE"],
                "objects.current_evidence_bindings": ["SELECT", "INSERT", "UPDATE"],
                "objects.evidence_binding_decisions": ["SELECT", "INSERT"],
                "objects.evidence_binding_objects": ["SELECT", "INSERT"],
                "objects.evidence_object_postings": ["SELECT", "INSERT", "UPDATE"],
                "objects.object_aliases": ["SELECT"],
                "objects.object_command_receipts": ["SELECT", "INSERT"],
                "objects.object_merges": ["SELECT"],
                "objects.object_outbox": ["INSERT"],
                "objects.object_source_refs": ["SELECT"],
                "objects.objects": ["SELECT"],
                "objects.registry_versions": ["SELECT"],
                "semantic_runs.goal_gap_changes": ["INSERT"],
            },
            "sequences": {"semantic_runs.goal_gap_changes_change_id_seq": ["USAGE"]},
            "functions": {"evidence": ["EXECUTE"], "objects": ["EXECUTE"]},
            "search_path": ["pg_catalog"],
        },
        "assimilation": read_write,
        "reconciliation": read_write,
    }
    document_projection = deepcopy(policies["notion-aggregate"])
    assert isinstance(document_projection, dict)
    overrides = document_projection["table_overrides"]
    assert isinstance(overrides, dict)
    for name in tuple(overrides):
        if name.startswith("connector_runtime."):
            del overrides[name]
    overrides["evidence.document_route_outbox"] = ["SELECT", "INSERT", "UPDATE"]
    overrides["ingestion.pipeline_delivery_receipts"] = ["SELECT", "INSERT"]
    for table in (
        "connector_runtime.current_google_drive_document_state",
        "connector_runtime.google_drive_document_state",
        "connector_runtime.current_google_drive_root_custody",
    ):
        overrides[table] = ["SELECT"]
    overrides["connector_runtime.source_connection_transition_receipts"] = ["SELECT"]
    policies["document-projection"] = document_projection
    # Invoker-rights current-authority checks need only these metadata reads.
    native_reads = (
        "connector_runtime.ingestion_installations",
        "connector_runtime.source_connection_snapshots",
        "connector_runtime.notion_installation_authorities",
        "connector_runtime.notion_single_operator_authorizations",
        "objects.current_evidence_bindings",
        "objects.evidence_binding_decisions",
        "objects.evidence_binding_objects",
        "objects.object_source_refs",
        "objects.objects",
        "evidence.source_descriptors",
        "evidence.evidence_authorization_heads",
        "ingestion.grounding_readiness_work",
        "ingestion.normalized_delivery_receipts",
        "ingestion.installation_authorization_heads",
        "ingestion.primary_lifecycle_heads",
        "ingestion.item_lifecycle_heads",
        "ingestion.scope_authorization_heads",
    )
    for name in (
        "notion-aggregate",
        "document-projection",
        "identity-repair-redrive",
        "assimilation",
        "reconciliation",
    ):
        principal = cast(dict[str, Any], policies[name])
        for table in native_reads:
            if table.split(".")[0] not in principal["tables"]:
                principal["table_overrides"].setdefault(table, ["SELECT"])
        principal["table_overrides"].setdefault("connector_runtime.ingestion_resources", ["SELECT"])
    identity = cast(dict[str, Any], policies["identity-repair-redrive"])["table_overrides"]
    policies["assimilation"] = deepcopy(policies["assimilation"])
    for name in ("document-projection", "assimilation"):
        overrides = cast(dict[str, Any], policies[name])["table_overrides"]
        for table in (
            "connector_runtime.current_gmail_mailbox_state",
            "connector_runtime.gmail_mailbox_state_revisions",
            "connector_runtime.current_google_calendar_lifecycle",
            "connector_runtime.google_calendar_lifecycle_revisions",
        ):
            overrides[table] = ["SELECT"]
    assimilation = cast(dict[str, Any], policies["assimilation"])["table_overrides"]
    assimilation["workflow_assimilation.learning_pending_receipts"] = ["SELECT", "INSERT", "DELETE"]
    for table in (
        "connector_runtime.current_google_drive_document_state",
        "connector_runtime.google_drive_document_state",
        "connector_runtime.current_google_drive_root_custody",
    ):
        assimilation[table] = ["SELECT"]
    identity["evidence.source_descriptors"] = ["SELECT", "INSERT"]
    identity["connector_runtime.ingestion_resources"] = ["SELECT"]
    identity["connector_runtime.github_installation_authorities"] = ["SELECT"]
    identity["connector_runtime.jira_installation_authorities"] = ["SELECT"]
    identity["connector_runtime.slack_installation_authorities"] = ["SELECT"]
    identity["connector_runtime.miro_runtime_checkpoints"] = ["SELECT"]
    identity["connector_runtime.miro_capture_checkpoints"] = ["SELECT"]
    identity["connector_runtime.source_connection_transition_receipts"] = ["SELECT"]
    for table in ("objects.object_aliases", "objects.objects"):
        identity[table] = ["SELECT", "INSERT"]
    identity["objects.registry_versions"] = ["SELECT", "INSERT", "UPDATE"]
    identity["objects.object_source_refs"] = ["SELECT", "INSERT"]
    identity["objects.identity_definition_support"] = ["SELECT"]
    identity["objects.identity_reference_support"] = ["SELECT"]
    identity["objects.native_identity_support"] = ["SELECT"]
    identity["objects.identity_alias_support"] = ["SELECT"]
    identity["objects.contextual_binding_support"] = ["SELECT"]
    for table in (
        "evidence.document_revision_sections",
        "evidence.document_head_transitions",
        "evidence.document_entitlement_transitions",
        "evidence.document_entitlement_acl_entries",
        "evidence.document_catalog_versions",
        "evidence.document_entitlement_versions",
    ):
        identity[table] = ["SELECT"]
    code_tables = (
        "code_blob_analyses",
        "code_index_generations",
        "code_repository_heads",
        "code_generation_files",
        "code_chunks",
        "code_symbols",
        "code_edges",
        "code_embedding_cache",
        "code_chunk_embeddings",
        "code_references",
        "code_pull_overlays",
        "code_index_jobs",
        "code_index_attempts",
        "code_index_controls",
        "github_code_acquisitions",
        "github_code_requests",
        "github_code_files",
    )
    code_reads = (
        *native_reads,
        "connector_runtime.github_installation_authorities",
        "evidence.items",
        "evidence.source_items",
        "evidence.route_outbox",
        "evidence.route_readiness",
    )
    policies["code-index"] = {
        "database": ["CONNECT"],
        "tables": {},
        "table_overrides": {
            **{f"retrieval.{table}": ["SELECT", "INSERT", "UPDATE"] for table in code_tables},
            **{table: ["SELECT"] for table in code_reads},
        },
        "sequences": {},
        "functions": {"evidence.current_native_source_authority_valid": ["EXECUTE"]},
        "search_path": ["pg_catalog", "public"],
    }
    policies["source-runtime"] = {
        "database": ["CONNECT"],
        "tables": {},
        "table_overrides": {
            "connector_runtime.current_google_calendar_lifecycle": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.google_calendar_lifecycle_revisions": ["SELECT", "INSERT"],
            "connector_runtime.current_gmail_mailbox_state": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.gmail_mailbox_state_revisions": ["SELECT", "INSERT"],
            "connector_runtime.google_drive_root_custody": ["SELECT", "INSERT"],
            "connector_runtime.current_google_drive_root_custody": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.google_drive_document_state": ["SELECT", "INSERT"],
            "connector_runtime.current_google_drive_document_state": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.google_drive_initial_hydration_work": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.notion_capture_staging": ["SELECT", "INSERT", "DELETE"],
            "connector_runtime.notion_resource_coverage_current": ["SELECT"],
            "connector_runtime.ingestion_installations": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.ingestion_operator_events": ["SELECT", "INSERT"],
            "connector_runtime.ingestion_resources": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.jira_installation_authorities": ["SELECT", "INSERT"],
            "connector_runtime.jira_source_onboarding_contexts": [
                "SELECT",
                "INSERT",
                "UPDATE",
                "DELETE",
            ],
            "connector_runtime.miro_runtime_checkpoints": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.miro_capture_checkpoints": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.notion_installation_authorities": ["SELECT", "INSERT"],
            "connector_runtime.notion_single_operator_authorizations": ["SELECT", "INSERT"],
            "connector_runtime.raw_capture_attempts": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.slack_installation_authorities": ["SELECT", "INSERT"],
            "connector_runtime.source_connection_snapshots": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.source_connection_transition_receipts": ["SELECT", "INSERT"],
            "connector_runtime.source_credential_versions": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.source_oauth_authorization_states": ["SELECT", "INSERT", "UPDATE"],
        },
        # The pinned inventory has one sequence in this schema: operator event identity.
        "sequences": {"connector_runtime": ["USAGE"]},
        "functions": {},
        "search_path": ["pg_catalog"],
    }
    for role in (
        "document-projection",
        "evidence-coordinator",
        "identity-repair-redrive",
        "assimilation",
        "reconciliation",
    ):
        selected_principal = policies[role]
        assert isinstance(selected_principal, dict)
        selected_principal["table_overrides"]["connector_runtime.fireflies_transcript_custody"] = [
            "SELECT"
        ]
    for role in (
        "evidence-coordinator",
        "identity-repair-redrive",
        "assimilation",
        "reconciliation",
    ):
        selected_principal = policies[role]
        assert isinstance(selected_principal, dict)
        selected_principal["table_overrides"]["connector_runtime.raw_capture_attempts"] = ["SELECT"]
        selected_principal["table_overrides"]["connector_runtime.figma_folder_inventory_heads"] = [
            "SELECT"
        ]
    source_runtime = policies["source-runtime"]
    assert isinstance(source_runtime, dict)
    source_runtime["table_overrides"]["connector_runtime.fireflies_transcript_custody"] = [
        "SELECT",
        "INSERT",
        "UPDATE",
    ]
    source_runtime["table_overrides"]["connector_runtime.figma_folder_inventory_heads"] = ["SELECT"]
    source_runtime["table_overrides"]["connector_runtime.grafana_webhook_replay_claims"] = [
        "SELECT",
        "INSERT",
    ]
    evidence_owner = policies["evidence-coordinator"]
    assert isinstance(evidence_owner, dict)
    # Evidence INSERT maintains the existing immutable GitHub-reference index.
    # This pure text helper needs EXECUTE even for non-GitHub source rows.
    evidence_owner["functions"] = {"evidence.github_work_reference_keys": ["EXECUTE"]}
    evidence_owner["table_overrides"]["connector_runtime.figma_folder_inventory_heads"] = [
        "SELECT",
        "INSERT",
        "UPDATE",
    ]
    source_runtime["table_overrides"]["connector_runtime.github_installation_authorities"] = [
        "SELECT",
        "INSERT",
    ]
    for table in (
        "code_index_jobs",
        "code_index_generations",
        "code_repository_heads",
        "github_code_acquisitions",
        "github_code_requests",
    ):
        source_runtime["table_overrides"][f"retrieval.{table}"] = ["SELECT"]
    return policies


def database_access_policy_digest(path: Path | None = None) -> str:
    load_database_access_policy(path)
    return _EXPECTED_POLICY_DIGEST


def validate_database_object_inventory(
    policy: dict[str, Any],
    actual: tuple[tuple[str, str, str], ...],
) -> tuple[str, ...]:
    expected = tuple((item["schema"], item["name"], item["kind"]) for item in policy["objects"])
    violations: list[str] = []
    if len(actual) != len(set(actual)):
        violations.append("database object inventory contains duplicates")
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    if missing:
        violations.append(f"database object inventory is missing: {missing}")
    if extra:
        violations.append(f"database object inventory is unapproved: {extra}")
    return tuple(violations)


def validate_database_function_inventory(
    policy: dict[str, Any],
    actual: tuple[tuple[str, str, str, str | bool], ...],
) -> tuple[str, ...]:
    expected = tuple(
        (
            item["schema"],
            item["name"],
            item["arguments"],
            item.get("security_definer_sha256", False),
        )
        for item in policy["functions"]
    )
    violations: list[str] = []
    if len(actual) != len(set(actual)):
        violations.append("database function inventory contains duplicates")
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    if missing:
        violations.append(f"database function inventory is missing: {missing}")
    if extra:
        violations.append(f"database function inventory is unapproved: {extra}")
    return tuple(violations)


def database_object_inventory(
    connection: Connection[tuple[object, ...]],
    *,
    schemas: tuple[str, ...] | None = None,
) -> tuple[tuple[str, str, str], ...]:
    selected_schemas = schemas or tuple(load_database_access_policy()["schemas"])
    rows = connection.execute(
        """
        SELECT n.nspname, c.relname,
               CASE c.relkind
                   WHEN 'r' THEN 'table'
                   WHEN 'S' THEN 'sequence'
                   WHEN 'p' THEN 'partitioned_table'
                   WHEN 'v' THEN 'view'
                   WHEN 'm' THEN 'materialized_view'
                   WHEN 'f' THEN 'foreign_table'
               END
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = ANY(%s) AND c.relkind IN ('r', 'S', 'p', 'v', 'm', 'f')
        ORDER BY n.nspname, c.relname
        """,
        (list(selected_schemas),),
    ).fetchall()
    return tuple((str(row[0]), str(row[1]), str(row[2])) for row in rows)


def database_function_inventory(
    connection: Connection[tuple[object, ...]],
    *,
    schemas: tuple[str, ...] | None = None,
) -> tuple[tuple[str, str, str, str | bool], ...]:
    selected_schemas = schemas or tuple(load_database_access_policy()["schemas"])
    rows = connection.execute(
        """
        SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid),
               CASE WHEN p.prosecdef THEN
                   encode(sha256(convert_to(pg_get_functiondef(p.oid), 'UTF8')), 'hex')
               END
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = ANY(%s)
        ORDER BY n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)
        """,
        (list(selected_schemas),),
    ).fetchall()
    return tuple(
        (str(row[0]), str(row[1]), str(row[2]), str(row[3]) if row[3] else False) for row in rows
    )


def _validate_role_mapping(role_names: dict[str, str]) -> None:
    if tuple(role_names) != DATABASE_ROLE_NAMES:
        raise ValueError("database role-name mapping does not match the specified principal order")
    if len(set(role_names.values())) != len(role_names):
        raise ValueError("database role names must be distinct")
    for role_name in role_names.values():
        if (
            not isinstance(role_name, str)
            or re.fullmatch(r"[a-z][a-z0-9_]{0,62}", role_name) is None
        ):
            raise ValueError("database role names must be conservative PostgreSQL identifiers")


def _object_privileges(
    principal: dict[str, Any],
    *,
    schema: str,
    name: str,
    kind: str,
) -> tuple[str, ...]:
    policy_name = "tables" if kind == "table" else "sequences"
    policy = cast(dict[str, list[str]], principal[policy_name])
    privileges = policy.get(schema, policy.get("*", []))
    if kind == "table":
        overrides = cast(dict[str, list[str]], principal["table_overrides"])
        privileges = overrides.get(f"{schema}.{name}", privileges)
    return tuple(privileges)


def _function_privileges(principal: dict[str, Any], *, schema: str, name: str) -> tuple[str, ...]:
    policy = cast(dict[str, list[str]], principal["functions"])
    return tuple(policy.get(f"{schema}.{name}", policy.get(schema, policy.get("*", []))))


def _function_identifier(schema: str, name: str, arguments: str) -> sql.Composed:
    from psycopg import sql

    return sql.SQL("{}.{}({})").format(
        sql.Identifier(schema),
        sql.Identifier(name),
        sql.SQL(arguments),
    )


def _fetch_bool(
    connection: Connection[tuple[object, ...]],
    statement: QueryNoTemplate,
    parameters: tuple[object, ...],
) -> bool:
    row = connection.execute(statement, parameters).fetchone()
    return bool(row is not None and row[0])


def _membership_edges(
    connection: Connection[tuple[object, ...]], role_names: dict[str, str]
) -> tuple[tuple[str, str], ...]:
    rows = connection.execute(
        """
        SELECT member.rolname, parent.rolname
        FROM pg_auth_members membership
        JOIN pg_roles member ON member.oid = membership.member
        JOIN pg_roles parent ON parent.oid = membership.roleid
        WHERE member.rolname = ANY(%s) OR parent.rolname = ANY(%s)
        ORDER BY member.rolname, parent.rolname
        """,
        (list(role_names.values()), list(role_names.values())),
    ).fetchall()
    return tuple((str(row[0]), str(row[1])) for row in rows)


def _role_safety_violations(
    connection: Connection[tuple[object, ...]], role_names: dict[str, str]
) -> list[str]:
    rows = connection.execute(
        """
        SELECT rolname, rolcanlogin, rolinherit, rolsuper, rolcreatedb, rolcreaterole,
               rolreplication, rolbypassrls, rolconfig
        FROM pg_roles WHERE rolname = ANY(%s)
        """,
        (list(role_names.values()),),
    ).fetchall()
    by_name = {str(row[0]): row for row in rows}
    violations: list[str] = []
    for role_name in role_names.values():
        row = by_name.get(role_name)
        if row is None:
            violations.append(f"database role is missing: {role_name}")
            continue
        if row[1:8] != (True, False, False, False, False, False, False):
            violations.append(f"database role attributes are unsafe: {role_name}")
        if row[8] not in (None, []):
            violations.append(f"database role has unapproved global settings: {role_name}")
    memberships = _membership_edges(connection, role_names)
    if memberships:
        violations.append(f"deployment database roles participate in memberships: {memberships}")
    return violations


def _default_acl_violations(
    connection: Connection[tuple[object, ...]],
    *,
    schemas: tuple[str, ...],
    role_names: dict[str, str],
) -> list[str]:
    rows = connection.execute(
        """
        SELECT DISTINCT owner.rolname, COALESCE(namespace.nspname, '*'),
                        defaults.defaclobjtype, COALESCE(grantee.rolname, 'PUBLIC')
        FROM pg_default_acl defaults
        JOIN pg_roles owner ON owner.oid = defaults.defaclrole
        LEFT JOIN pg_namespace namespace ON namespace.oid = defaults.defaclnamespace,
             LATERAL aclexplode(defaults.defaclacl) acl
        LEFT JOIN pg_roles grantee ON grantee.oid = acl.grantee
        WHERE owner.rolname = ANY(%s)
           OR namespace.nspname = ANY(%s)
           OR grantee.rolname = ANY(%s)
        ORDER BY owner.rolname, COALESCE(namespace.nspname, '*'),
                 defaults.defaclobjtype, COALESCE(grantee.rolname, 'PUBLIC')
        """,
        (list(role_names.values()), list(schemas), list(role_names.values())),
    ).fetchall()
    if not rows:
        return []
    identities = [f"{row[0]}:{row[1]}:{row[2]}->{row[3]}" for row in rows]
    return [f"database has unapproved default privileges: {identities}"]


def _ownership_violations(
    connection: Connection[tuple[object, ...]],
    *,
    schemas: tuple[str, ...],
    expected_owner: str,
) -> list[str]:
    rows = connection.execute(
        """
        SELECT n.nspname, c.relname, pg_get_userbyid(c.relowner)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = ANY(%s) AND c.relkind IN ('r', 'S', 'p', 'v', 'm', 'f')
        UNION ALL
        SELECT n.nspname, p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')',
               pg_get_userbyid(p.proowner)
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = ANY(%s)
        UNION ALL
        SELECT nspname, '', pg_get_userbyid(nspowner)
        FROM pg_namespace WHERE nspname = ANY(%s)
        """,
        (list(schemas), list(schemas), list(schemas)),
    ).fetchall()
    wrong = sorted(f"{row[0]}.{row[1]}" for row in rows if str(row[2]) != expected_owner)
    return [] if not wrong else [f"migrator does not own specified database objects: {wrong}"]


def _function_oid(
    connection: Connection[tuple[object, ...]],
    *,
    schema: str,
    name: str,
    arguments: str,
) -> int:
    row = connection.execute(
        """
        SELECT p.oid
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = %s AND p.proname = %s
          AND pg_get_function_identity_arguments(p.oid) = %s
        """,
        (schema, name, arguments),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"specified database function is missing: {schema}.{name}")
    oid = row[0]
    if not isinstance(oid, int):
        raise RuntimeError(f"specified database function has an invalid OID: {schema}.{name}")
    return oid


def _public_acl_violations(
    connection: Connection[tuple[object, ...]],
    *,
    database_name: str,
    schemas: tuple[str, ...],
) -> list[str]:
    violations: list[str] = []
    if _fetch_bool(
        connection,
        """
        SELECT EXISTS (
            SELECT 1
            FROM pg_database database,
                 LATERAL aclexplode(COALESCE(database.datacl, acldefault('d', database.datdba))) acl
            WHERE database.datname = %s AND acl.grantee = 0
        )
        """,
        (database_name,),
    ):
        violations.append("PUBLIC retains a database privilege")
    if _fetch_bool(
        connection,
        """
        SELECT EXISTS (
            SELECT 1
            FROM pg_namespace namespace,
                 LATERAL aclexplode(
                     COALESCE(namespace.nspacl, acldefault('n', namespace.nspowner))
                 ) acl
            WHERE namespace.nspname = ANY(%s) AND acl.grantee = 0
        )
        """,
        (list(schemas),),
    ):
        violations.append("PUBLIC retains an application-schema privilege")
    if _fetch_bool(
        connection,
        """
        SELECT EXISTS (
            SELECT 1
            FROM pg_class relation
            JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace,
                 LATERAL aclexplode(
                     COALESCE(
                         relation.relacl,
                         acldefault(
                             CASE
                                 WHEN relation.relkind = 'S' THEN 'S'::\"char\"
                                 ELSE 'r'::\"char\"
                             END,
                             relation.relowner
                         )
                     )
                 ) acl
            WHERE namespace.nspname = ANY(%s)
              AND relation.relkind IN ('r', 'S', 'p', 'v', 'm', 'f')
              AND acl.grantee = 0
        )
        """,
        (list(schemas),),
    ):
        violations.append("PUBLIC retains an application-relation privilege")
    if _fetch_bool(
        connection,
        """
        SELECT EXISTS (
            SELECT 1
            FROM pg_proc function
            JOIN pg_namespace namespace ON namespace.oid = function.pronamespace,
                 LATERAL aclexplode(
                     COALESCE(function.proacl, acldefault('f', function.proowner))
                 ) acl
            WHERE namespace.nspname = ANY(%s) AND acl.grantee = 0
        )
        """,
        (list(schemas),),
    ):
        violations.append("PUBLIC retains an application-function privilege")
    return violations


def _unapproved_acl_violations(
    connection: Connection[tuple[object, ...]],
    *,
    database_name: str,
    schemas: tuple[str, ...],
    approved_roles: tuple[str, ...],
) -> list[str]:
    rows = connection.execute(
        """
        SELECT object_kind, object_identity, grantee_name, owner_name
        FROM (
            SELECT 'database' AS object_kind, database.datname AS object_identity,
                   COALESCE(grantee.rolname, 'PUBLIC') AS grantee_name,
                   owner.rolname AS owner_name
            FROM pg_database database
            JOIN pg_roles owner ON owner.oid = database.datdba,
                 LATERAL aclexplode(
                     COALESCE(database.datacl, acldefault('d', database.datdba))
                 ) acl
            LEFT JOIN pg_roles grantee ON grantee.oid = acl.grantee
            WHERE database.datname = %s
            UNION ALL
            SELECT 'schema', namespace.nspname,
                   COALESCE(grantee.rolname, 'PUBLIC'), owner.rolname
            FROM pg_namespace namespace
            JOIN pg_roles owner ON owner.oid = namespace.nspowner,
                 LATERAL aclexplode(
                     COALESCE(namespace.nspacl, acldefault('n', namespace.nspowner))
                 ) acl
            LEFT JOIN pg_roles grantee ON grantee.oid = acl.grantee
            WHERE namespace.nspname = ANY(%s) OR namespace.nspname = 'public'
            UNION ALL
            SELECT CASE WHEN relation.relkind = 'S' THEN 'sequence' ELSE 'relation' END,
                   namespace.nspname || '.' || relation.relname,
                   COALESCE(grantee.rolname, 'PUBLIC'), owner.rolname
            FROM pg_class relation
            JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
            JOIN pg_roles owner ON owner.oid = relation.relowner,
                 LATERAL aclexplode(
                     COALESCE(
                         relation.relacl,
                         acldefault(
                             CASE WHEN relation.relkind = 'S' THEN 'S'::"char"
                                  ELSE 'r'::"char" END,
                             relation.relowner
                         )
                     )
                 ) acl
            LEFT JOIN pg_roles grantee ON grantee.oid = acl.grantee
            WHERE namespace.nspname = ANY(%s)
              AND relation.relkind IN ('r', 'S', 'p', 'v', 'm', 'f')
            UNION ALL
            SELECT 'function',
                   namespace.nspname || '.' || function.proname || '('
                       || pg_get_function_identity_arguments(function.oid) || ')',
                   COALESCE(grantee.rolname, 'PUBLIC'), owner.rolname
            FROM pg_proc function
            JOIN pg_namespace namespace ON namespace.oid = function.pronamespace
            JOIN pg_roles owner ON owner.oid = function.proowner,
                 LATERAL aclexplode(
                     COALESCE(function.proacl, acldefault('f', function.proowner))
                 ) acl
            LEFT JOIN pg_roles grantee ON grantee.oid = acl.grantee
            WHERE namespace.nspname = ANY(%s)
        ) grants
        ORDER BY object_kind, object_identity, grantee_name
        """,
        (database_name, list(schemas), list(schemas), list(schemas)),
    ).fetchall()
    approved = set(approved_roles)
    unexpected = sorted(
        f"{row[0]} {row[1]} -> {row[2]}"
        for row in rows
        if str(row[2]) != "PUBLIC" and str(row[2]) != str(row[3]) and str(row[2]) not in approved
    )
    return [] if not unexpected else [f"database privilege has an unapproved grantee: {unexpected}"]


def _unapproved_schema_violations(
    connection: Connection[tuple[object, ...]], schemas: tuple[str, ...]
) -> list[str]:
    rows = connection.execute(
        """
        SELECT nspname
        FROM pg_namespace
        WHERE nspname <> 'public'
          AND nspname <> 'information_schema'
          AND nspname !~ '^pg_'
          AND NOT (nspname = ANY(%s))
        ORDER BY nspname
        """,
        (list(schemas),),
    ).fetchall()
    names = [str(row[0]) for row in rows]
    return [] if not names else [f"database contains an unapproved application schema: {names}"]


_STAFF_QUESTION_ACCESS_PREDICATE = (
    "((COALESCE(NULLIF(current_setting('fyralis.staff_compartments'::text, true), ''::text), "
    "'[]'::text))::jsonb @> to_jsonb(required_compartments))"
)


def _staff_question_access_policy(
    connection: Connection[tuple[object, ...]], role_names: dict[str, str]
) -> tuple[tuple[Any, ...], list[str], list[int]]:
    """Keep the exact audience predicate on all managed principals except read-only backup."""
    row = cast(
        tuple[Any, ...] | None,
        connection.execute(
            "SELECT polcmd,polpermissive,polroles,pg_get_expr(polqual,polrelid),"
            "pg_get_expr(polwithcheck,polrelid) FROM pg_policy "
            "WHERE polrelid='tool_execution.staff_questions'::regclass "
            "AND polname='fyralis_staff_question_access'"
        ).fetchone(),
    )
    applicable = sorted(role for name, role in role_names.items() if name != "backup")
    expected_oids = sorted(
        cast(int, record[0])
        for record in connection.execute(
            "SELECT oid FROM pg_roles WHERE rolname=ANY(%s)", (applicable,)
        ).fetchall()
    )
    if (
        row is None
        or row[:2] != ("*", False)
        or row[3:] != (_STAFF_QUESTION_ACCESS_PREDICATE, _STAFF_QUESTION_ACCESS_PREDICATE)
        or sorted(row[2]) not in ([0], expected_oids)
    ):
        raise RuntimeError("staff-question audience policy differs from the reviewed contract")
    return row, applicable, expected_oids


def backup_row_security_violations(
    connection: Connection[tuple[object, ...]],
    backup_role: str,
    *,
    schemas: tuple[str, ...],
) -> tuple[str, ...]:
    """Require complete SELECT visibility without a global RLS bypass."""
    violations = _role_safety_violations(connection, {"backup": backup_role})
    rows = connection.execute(
        """
        SELECT namespace.nspname, relation.relname, relation.relrowsecurity,
               policy.polcmd, policy.polpermissive,
               policy.polroles = ARRAY[selected.oid],
               pg_get_expr(policy.polqual, policy.polrelid),
               pg_get_expr(policy.polwithcheck, policy.polrelid),
               EXISTS (
                   SELECT 1 FROM pg_policy restrictive
                   WHERE restrictive.polrelid = relation.oid
                     AND NOT restrictive.polpermissive
                     AND restrictive.polcmd IN ('r', '*')
                     AND (0 = ANY(restrictive.polroles)
                          OR selected.oid = ANY(restrictive.polroles))
               )
        FROM pg_class relation
        JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
        JOIN pg_roles selected ON selected.rolname = %s
        LEFT JOIN pg_policy policy ON policy.polrelid = relation.oid
             AND policy.polname = 'fyralis_backup_read_all'
        WHERE namespace.nspname = ANY(%s) AND relation.relkind IN ('r', 'p')
        ORDER BY namespace.nspname, relation.relname
        """,
        (backup_role, list(schemas)),
    ).fetchall()
    for schema, table, enabled, *policy in rows:
        if enabled:
            if policy != ["r", True, True, "true", None, False]:
                violations.append(f"backup row-security policy mismatch: {schema}.{table}")
        elif policy[0] is not None:
            violations.append(f"backup row-security policy on non-RLS table: {schema}.{table}")
    return tuple(violations)


def _inspect_database_access_policy(
    connection: Connection[tuple[object, ...]],
    role_names: dict[str, str],
    policy: dict[str, Any],
) -> tuple[str, ...]:
    schemas = tuple(cast(list[str], policy["schemas"]))
    inventory = database_object_inventory(connection, schemas=schemas)
    functions = database_function_inventory(connection, schemas=schemas)
    violations = list(validate_database_object_inventory(policy, inventory))
    try:
        audience, _roles, audience_oids = _staff_question_access_policy(connection, role_names)
        if sorted(audience[2]) != audience_oids:
            violations.append("staff-question audience policy must bind every non-backup principal")
    except RuntimeError as error:
        violations.append(str(error))
    violations.extend(validate_database_function_inventory(policy, functions))
    violations.extend(_unapproved_schema_violations(connection, schemas))
    violations.extend(_role_safety_violations(connection, role_names))
    violations.extend(
        backup_row_security_violations(connection, role_names["backup"], schemas=schemas)
    )
    violations.extend(_default_acl_violations(connection, schemas=schemas, role_names=role_names))
    violations.extend(
        _ownership_violations(
            connection,
            schemas=schemas,
            expected_owner=role_names["migrator"],
        )
    )
    database_row = connection.execute("SELECT current_database()").fetchone()
    if database_row is None:
        return (*violations, "database identity is unavailable")
    database_name = str(database_row[0])
    violations.extend(
        _public_acl_violations(
            connection,
            database_name=database_name,
            schemas=schemas,
        )
    )
    violations.extend(
        _unapproved_acl_violations(
            connection,
            database_name=database_name,
            schemas=schemas,
            approved_roles=tuple(role_names.values()),
        )
    )

    setting_rows = connection.execute(
        """
        SELECT role.rolname, setting.setconfig
        FROM pg_db_role_setting setting
        JOIN pg_roles role ON role.oid = setting.setrole
        JOIN pg_database database ON database.oid = setting.setdatabase
        WHERE database.datname = %s AND role.rolname = ANY(%s)
        """,
        (database_name, list(role_names.values())),
    ).fetchall()
    settings = {str(row[0]): row[1] for row in setting_rows}

    column_acl_rows = connection.execute(
        """
        SELECT namespace.nspname, relation.relname, attribute.attname
        FROM pg_attribute attribute
        JOIN pg_class relation ON relation.oid = attribute.attrelid
        JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace,
             LATERAL aclexplode(attribute.attacl) acl
        LEFT JOIN pg_roles grantee ON grantee.oid = acl.grantee
        WHERE namespace.nspname = ANY(%s)
          AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND attribute.attnum > 0 AND NOT attribute.attisdropped
        ORDER BY namespace.nspname, relation.relname, attribute.attname
        """,
        (list(schemas),),
    ).fetchall()
    if column_acl_rows:
        violations.append("application relations retain column-level privileges")

    for principal_name, raw_principal in policy["principals"].items():
        role_name = role_names[principal_name]
        principal = cast(dict[str, Any], raw_principal)
        expected_setting = ["search_path=" + ", ".join(cast(list[str], principal["search_path"]))]
        if settings.get(role_name) != expected_setting:
            violations.append(f"database role search_path is not fail-closed: {role_name}")

        expected_database = set(cast(list[str], principal["database"]))
        for privilege in ("CONNECT", "CREATE", "TEMP"):
            granted = _fetch_bool(
                connection,
                "SELECT has_database_privilege(%s, %s, %s)",
                (role_name, database_name, privilege),
            )
            if granted != (privilege in expected_database):
                violations.append(f"{principal_name} database privilege mismatch: {privilege}")

        for schema_name in schemas:
            has_relation_grant = any(
                _object_privileges(
                    principal,
                    schema=object_schema,
                    name=object_name,
                    kind=kind,
                )
                for object_schema, object_name, kind in inventory
                if object_schema == schema_name
            )
            has_function_grant = any(
                _function_privileges(principal, schema=schema_name, name=entry["name"])
                for entry in policy["functions"]
                if entry["schema"] == schema_name
            )
            expected_usage = (
                principal_name == "migrator" or has_relation_grant or has_function_grant
            )
            for privilege, expected in (
                ("USAGE", expected_usage),
                ("CREATE", principal_name == "migrator"),
            ):
                granted = _fetch_bool(
                    connection,
                    "SELECT has_schema_privilege(%s, %s, %s)",
                    (role_name, schema_name, privilege),
                )
                if granted != expected:
                    violations.append(
                        f"{principal_name} schema privilege mismatch: {schema_name} {privilege}"
                    )

        expected_public_usage = "public" in cast(list[str], principal["search_path"])
        for privilege, expected in (("USAGE", expected_public_usage), ("CREATE", False)):
            if (
                _fetch_bool(
                    connection,
                    "SELECT has_schema_privilege(%s, 'public', %s)",
                    (role_name, privilege),
                )
                != expected
            ):
                violations.append(f"{principal_name} public schema privilege mismatch: {privilege}")

        expected_objects = tuple(
            (item["schema"], item["name"], item["kind"]) for item in policy["objects"]
        )
        for schema_name, object_name, kind in expected_objects:
            expected = set(
                _object_privileges(
                    principal,
                    schema=schema_name,
                    name=object_name,
                    kind=kind,
                )
            )
            if principal_name == "migrator":
                expected = set(
                    _ALL_TABLE_PRIVILEGES if kind == "table" else _ALL_SEQUENCE_PRIVILEGES
                )
            available = _ALL_TABLE_PRIVILEGES if kind == "table" else _ALL_SEQUENCE_PRIVILEGES
            function = "has_table_privilege" if kind == "table" else "has_sequence_privilege"
            qualified = f"{schema_name}.{object_name}"
            for privilege in available:
                granted = _fetch_bool(
                    connection,
                    f"SELECT {function}(%s, %s, %s)",
                    (role_name, qualified, privilege),
                )
                if granted != (privilege in expected):
                    violations.append(
                        f"{principal_name} {kind} privilege mismatch: {qualified} {privilege}"
                    )

        expected_functions = tuple(
            (item["schema"], item["name"], item["arguments"]) for item in policy["functions"]
        )
        for schema_name, name, arguments in expected_functions:
            expected_execute = principal_name == "migrator" or bool(
                _function_privileges(principal, schema=schema_name, name=name)
            )
            function_oid = _function_oid(
                connection,
                schema=schema_name,
                name=name,
                arguments=arguments,
            )
            if (
                _fetch_bool(
                    connection,
                    "SELECT has_function_privilege(%s, %s::oid, 'EXECUTE')",
                    (role_name, function_oid),
                )
                != expected_execute
            ):
                violations.append(
                    f"{principal_name} function privilege mismatch: {schema_name}.{name} EXECUTE"
                )
    return tuple(violations)


def apply_database_access_policy(
    connection: Connection[tuple[object, ...]],
    role_names: dict[str, str],
    *,
    policy_path: Path | None = None,
) -> None:
    """Apply exact grants to pre-created, secret-managed login roles.

    Bind backup SELECT and staff-audience role policies without creating roles or credentials.
    Table schemas, tenant isolation and the staff-audience predicate remain unchanged.
    """

    from psycopg import sql

    _validate_role_mapping(role_names)
    policy = load_database_access_policy(policy_path)
    schemas = tuple(cast(list[str], policy["schemas"]))
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('fyralis-migrations-v1'))")
        inventory = database_object_inventory(connection, schemas=schemas)
        functions = database_function_inventory(connection, schemas=schemas)
        inventory_violations = [
            *validate_database_object_inventory(policy, inventory),
            *validate_database_function_inventory(policy, functions),
        ]
        if inventory_violations:
            raise RuntimeError("; ".join(inventory_violations))
        database_row = connection.execute("SELECT current_database(), current_user").fetchone()
        if database_row is None:
            raise RuntimeError("database identity is unavailable")
        database_name, current_user = str(database_row[0]), str(database_row[1])
        if current_user in set(role_names.values()):
            raise RuntimeError("database access policy must be applied by a separate administrator")
        safety_violations = _role_safety_violations(connection, role_names)
        safety_violations.extend(
            _default_acl_violations(connection, schemas=schemas, role_names=role_names)
        )
        safety_violations.extend(_unapproved_schema_violations(connection, schemas))
        safety_violations.extend(
            _unapproved_acl_violations(
                connection,
                database_name=database_name,
                schemas=schemas,
                approved_roles=tuple(role_names.values()),
            )
        )
        safety_violations.extend(
            _ownership_violations(
                connection,
                schemas=schemas,
                expected_owner=role_names["migrator"],
            )
        )
        if safety_violations:
            raise RuntimeError("; ".join(safety_violations))

        identifiers = [sql.Identifier(role_name) for role_name in role_names.values()]
        connection.execute(
            sql.SQL("REVOKE ALL PRIVILEGES ON DATABASE {} FROM PUBLIC").format(
                sql.Identifier(database_name)
            )
        )
        for role_identifier in identifiers:
            connection.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON DATABASE {} FROM {}").format(
                    sql.Identifier(database_name), role_identifier
                )
            )
        for principal_name, raw_principal in policy["principals"].items():
            principal = cast(dict[str, Any], raw_principal)
            database_privilege_parts: list[sql.Composable] = [
                sql.SQL(item) for item in cast(list[str], principal["database"])
            ]
            database_privilege_sql = sql.SQL(", ").join(database_privilege_parts)
            connection.execute(
                sql.SQL("GRANT {} ON DATABASE {} TO {}").format(
                    database_privilege_sql,
                    sql.Identifier(database_name),
                    sql.Identifier(role_names[principal_name]),
                )
            )

        public_schema = sql.Identifier("public")
        connection.execute(
            sql.SQL("REVOKE ALL PRIVILEGES ON SCHEMA {} FROM PUBLIC").format(public_schema)
        )
        for role_identifier in identifiers:
            connection.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON SCHEMA {} FROM {}").format(
                    public_schema, role_identifier
                )
            )

        for schema_name in schemas:
            schema_identifier = sql.Identifier(schema_name)
            connection.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON SCHEMA {} FROM PUBLIC").format(schema_identifier)
            )
            for role_identifier in identifiers:
                connection.execute(
                    sql.SQL("REVOKE ALL PRIVILEGES ON SCHEMA {} FROM {}").format(
                        schema_identifier, role_identifier
                    )
                )
            for principal_name, raw_principal in policy["principals"].items():
                if principal_name == "migrator":
                    connection.execute(
                        sql.SQL("GRANT USAGE, CREATE ON SCHEMA {} TO {}").format(
                            schema_identifier,
                            sql.Identifier(role_names[principal_name]),
                        )
                    )
                    continue
                principal = cast(dict[str, Any], raw_principal)
                has_object_grant = any(
                    _object_privileges(
                        principal,
                        schema=object_schema,
                        name=object_name,
                        kind=kind,
                    )
                    for object_schema, object_name, kind in inventory
                    if object_schema == schema_name
                )
                if has_object_grant or any(
                    _function_privileges(principal, schema=schema_name, name=entry["name"])
                    for entry in policy["functions"]
                    if entry["schema"] == schema_name
                ):
                    connection.execute(
                        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                            schema_identifier,
                            sql.Identifier(role_names[principal_name]),
                        )
                    )

        for schema_name, object_name, kind in inventory:
            object_type = sql.SQL("TABLE") if kind == "table" else sql.SQL("SEQUENCE")
            qualified = sql.SQL("{}.{}").format(
                sql.Identifier(schema_name), sql.Identifier(object_name)
            )
            column_rows: list[tuple[object, ...]] = []
            columns: sql.Composable = sql.SQL("")
            connection.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON {} {} FROM PUBLIC").format(object_type, qualified)
            )
            if kind == "table":
                column_rows = connection.execute(
                    """
                    SELECT attribute.attname
                    FROM pg_attribute attribute
                    WHERE attribute.attrelid = %s::regclass
                      AND attribute.attnum > 0 AND NOT attribute.attisdropped
                    ORDER BY attribute.attnum
                    """,
                    (f"{schema_name}.{object_name}",),
                ).fetchall()
                columns = sql.SQL(", ").join(sql.Identifier(str(row[0])) for row in column_rows)
                if column_rows:
                    connection.execute(
                        sql.SQL("REVOKE ALL PRIVILEGES ({}) ON TABLE {} FROM PUBLIC").format(
                            columns, qualified
                        )
                    )
            for role_identifier in identifiers:
                connection.execute(
                    sql.SQL("REVOKE ALL PRIVILEGES ON {} {} FROM {}").format(
                        object_type, qualified, role_identifier
                    )
                )
                if kind == "table" and column_rows:
                    connection.execute(
                        sql.SQL("REVOKE ALL PRIVILEGES ({}) ON TABLE {} FROM {}").format(
                            columns, qualified, role_identifier
                        )
                    )
            for principal_name, raw_principal in policy["principals"].items():
                if principal_name == "migrator":
                    connection.execute(
                        sql.SQL("GRANT ALL PRIVILEGES ON {} {} TO {}").format(
                            object_type,
                            qualified,
                            sql.Identifier(role_names[principal_name]),
                        )
                    )
                    continue
                principal = cast(dict[str, Any], raw_principal)
                object_privileges = _object_privileges(
                    principal, schema=schema_name, name=object_name, kind=kind
                )
                if object_privileges:
                    connection.execute(
                        sql.SQL("GRANT {} ON {} {} TO {}").format(
                            sql.SQL(", ").join([sql.SQL(item) for item in object_privileges]),
                            object_type,
                            qualified,
                            sql.Identifier(role_names[principal_name]),
                        )
                    )

        for raw_function in policy["functions"]:
            function = cast(dict[str, str], raw_function)
            function_identifier = _function_identifier(
                function["schema"], function["name"], function["arguments"]
            )
            connection.execute(
                sql.SQL("REVOKE ALL PRIVILEGES ON FUNCTION {} FROM PUBLIC").format(
                    function_identifier
                )
            )
            for role_identifier in identifiers:
                connection.execute(
                    sql.SQL("REVOKE ALL PRIVILEGES ON FUNCTION {} FROM {}").format(
                        function_identifier, role_identifier
                    )
                )
            for principal_name, raw_principal in policy["principals"].items():
                principal = cast(dict[str, Any], raw_principal)
                function_privileges = (
                    ("EXECUTE",)
                    if principal_name == "migrator"
                    else _function_privileges(
                        principal, schema=function["schema"], name=function["name"]
                    )
                )
                if function_privileges:
                    connection.execute(
                        sql.SQL("GRANT {} ON FUNCTION {} TO {}").format(
                            sql.SQL(", ").join([sql.SQL(item) for item in function_privileges]),
                            function_identifier,
                            sql.Identifier(role_names[principal_name]),
                        )
                    )

        for principal_name, raw_principal in policy["principals"].items():
            principal = cast(dict[str, Any], raw_principal)
            search_path = cast(list[str], principal["search_path"])
            if "public" in search_path:
                connection.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                        public_schema, sql.Identifier(role_names[principal_name])
                    )
                )
            connection.execute(
                sql.SQL("ALTER ROLE {} IN DATABASE {} SET search_path TO {}").format(
                    sql.Identifier(role_names[principal_name]),
                    sql.Identifier(database_name),
                    sql.SQL(", ").join(sql.Identifier(item) for item in search_path),
                )
            )

        # PUBLIC restrictive audience policy also filters the designated backup. Bind its exact
        # unchanged predicate to the managed non-backup principals; grant no additional DML/read.
        _audience, audience_roles, _oids = _staff_question_access_policy(connection, role_names)
        connection.execute(
            sql.SQL(
                "ALTER POLICY fyralis_staff_question_access ON tool_execution.staff_questions TO {}"
            ).format(sql.SQL(", ").join(sql.Identifier(role) for role in audience_roles))
        )

        rls_tables = connection.execute(
            """
            SELECT namespace.nspname, relation.relname FROM pg_class relation
            JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
            WHERE namespace.nspname = ANY(%s) AND relation.relkind IN ('r', 'p')
              AND relation.relrowsecurity ORDER BY namespace.nspname, relation.relname
            """,
            (list(schemas),),
        ).fetchall()
        for schema_value, table_value in rls_tables:
            table = sql.Identifier(str(schema_value), str(table_value))
            connection.execute(
                sql.SQL("DROP POLICY IF EXISTS fyralis_backup_read_all ON {}").format(table)
            )
            connection.execute(
                sql.SQL(
                    "CREATE POLICY fyralis_backup_read_all ON {} FOR SELECT TO {} USING (true)"
                ).format(table, sql.Identifier(role_names["backup"]))
            )

        post_violations = _inspect_database_access_policy(connection, role_names, policy)
        if post_violations:
            raise RuntimeError(
                "database access policy verification failed: " + "; ".join(post_violations)
            )


def inspect_database_access_policy(
    connection: Connection[tuple[object, ...]],
    role_names: dict[str, str],
    *,
    policy_path: Path | None = None,
) -> tuple[str, ...]:
    _validate_role_mapping(role_names)
    policy = load_database_access_policy(policy_path)
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(hashtext('fyralis-migrations-v1'))")
        return _inspect_database_access_policy(connection, role_names, policy)
