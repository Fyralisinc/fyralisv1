from __future__ import annotations

import json
from pathlib import Path

import pytest

from fyralis.app.database_access import (
    DATABASE_ROLE_NAMES,
    database_access_policy_digest,
    load_database_access_policy,
    validate_database_function_inventory,
    validate_database_object_inventory,
)

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "deploy" / "release" / "database-access-v1.json"


def test_database_access_policy_is_packaged_exact_and_fail_closed() -> None:
    policy = load_database_access_policy(POLICY)

    assert policy["schema_version"] == "fyralis-database-access-policy-v1"
    assert set(policy["principals"]) == set(DATABASE_ROLE_NAMES)
    assert policy["principals"]["evidence-coordinator"]["tables"] == {}
    assert policy["principals"]["grafana-runtime"] == {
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
    }
    assert policy["principals"]["evidence-coordinator"]["functions"] == {
        "evidence.github_work_reference_keys": ["EXECUTE"]
    }
    assert policy["principals"]["evidence-coordinator"]["table_overrides"] == {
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
        "connector_runtime.figma_folder_inventory_heads": ["SELECT", "INSERT", "UPDATE"],
        "connector_runtime.fireflies_transcript_custody": ["SELECT"],
        "connector_runtime.raw_capture_attempts": ["SELECT"],
    }
    assert policy["principals"]["notion-aggregate"] == {
        "database": ["CONNECT"],
        "tables": {},
        "table_overrides": {
            "connector_runtime.source_connection_snapshots": ["SELECT"],
            "ingestion.grounding_readiness_work": ["SELECT"],
            "ingestion.installation_authorization_heads": ["SELECT"],
            "ingestion.item_lifecycle_heads": ["SELECT"],
            "ingestion.normalized_delivery_receipts": ["SELECT"],
            "ingestion.primary_lifecycle_heads": ["SELECT"],
            "ingestion.scope_authorization_heads": ["SELECT"],
            "connector_runtime.ingestion_installations": ["SELECT"],
            "connector_runtime.ingestion_resources": ["SELECT"],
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
            "objects.object_aliases": ["SELECT"],
            "objects.object_command_receipts": ["SELECT", "INSERT"],
            "objects.object_merges": ["SELECT"],
            "objects.object_outbox": ["INSERT"],
            "objects.object_source_refs": ["SELECT", "INSERT"],
            "objects.objects": ["SELECT", "INSERT"],
            "objects.registry_versions": ["SELECT", "INSERT", "UPDATE"],
            "semantic_runs.goal_gap_changes": ["INSERT"],
            "connector_runtime.notion_capture_staging": ["SELECT"],
            "connector_runtime.notion_resource_coverage_current": ["SELECT", "INSERT", "UPDATE"],
            "evidence.evidence_authorization_heads": ["SELECT"],
            "objects.contextual_binding_support": ["SELECT"],
            "objects.identity_reference_support": ["SELECT"],
            "objects.native_identity_support": ["SELECT"],
        },
        "sequences": {"semantic_runs.goal_gap_changes_change_id_seq": ["USAGE"]},
        "functions": {"evidence": ["EXECUTE"], "objects": ["EXECUTE"]},
        "search_path": ["pg_catalog"],
    }
    document_projection = policy["principals"]["document-projection"]
    projection_connector_reads = {
        "connector_runtime.current_gmail_mailbox_state": ["SELECT"],
        "connector_runtime.current_google_calendar_lifecycle": ["SELECT"],
        "connector_runtime.current_google_drive_document_state": ["SELECT"],
        "connector_runtime.current_google_drive_root_custody": ["SELECT"],
        "connector_runtime.fireflies_transcript_custody": ["SELECT"],
        "connector_runtime.gmail_mailbox_state_revisions": ["SELECT"],
        "connector_runtime.google_calendar_lifecycle_revisions": ["SELECT"],
        "connector_runtime.google_drive_document_state": ["SELECT"],
        "connector_runtime.ingestion_installations": ["SELECT"],
        "connector_runtime.ingestion_resources": ["SELECT"],
        "connector_runtime.notion_installation_authorities": ["SELECT"],
        "connector_runtime.notion_single_operator_authorizations": ["SELECT"],
        "connector_runtime.source_connection_snapshots": ["SELECT"],
        "connector_runtime.source_connection_transition_receipts": ["SELECT"],
    }
    assert document_projection == {
        **policy["principals"]["notion-aggregate"],
        "table_overrides": {
            **{
                name: privileges
                for name, privileges in policy["principals"]["notion-aggregate"][
                    "table_overrides"
                ].items()
                if not name.startswith("connector_runtime.")
            },
            **projection_connector_reads,
            "evidence.document_route_outbox": ["SELECT", "INSERT", "UPDATE"],
            "ingestion.pipeline_delivery_receipts": ["SELECT", "INSERT"],
        },
    }
    assert {
        name: privileges
        for name, privileges in document_projection["table_overrides"].items()
        if name.startswith("connector_runtime.")
    } == projection_connector_reads
    assert "memory" not in policy["principals"]["notion-aggregate"]["tables"]
    assert not any(
        name.startswith("retrieval.")
        for name in policy["principals"]["notion-aggregate"]["table_overrides"]
    )
    assert policy["principals"]["identity-repair-redrive"]["tables"] == {}
    assert policy["principals"]["identity-repair-redrive"]["table_overrides"] == {
        "objects.identity_reference_support": ["SELECT"],
        "objects.native_identity_support": ["SELECT"],
        "objects.identity_alias_support": ["SELECT"],
        "objects.identity_definition_support": ["SELECT"],
        "objects.contextual_binding_support": ["SELECT"],
        "evidence.document_revision_sections": ["SELECT"],
        "evidence.document_head_transitions": ["SELECT"],
        "evidence.document_entitlement_transitions": ["SELECT"],
        "evidence.document_entitlement_acl_entries": ["SELECT"],
        "evidence.document_catalog_versions": ["SELECT"],
        "evidence.document_entitlement_versions": ["SELECT"],
        "connector_runtime.github_installation_authorities": ["SELECT"],
        "connector_runtime.jira_installation_authorities": ["SELECT"],
        "connector_runtime.slack_installation_authorities": ["SELECT"],
        "connector_runtime.ingestion_installations": ["SELECT"],
        "connector_runtime.ingestion_resources": ["SELECT"],
        "connector_runtime.source_connection_snapshots": ["SELECT"],
        "evidence.source_descriptors": ["SELECT", "INSERT"],
        "ingestion.normalized_delivery_receipts": ["SELECT"],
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
        "objects.object_aliases": ["SELECT", "INSERT"],
        "objects.object_command_receipts": ["SELECT", "INSERT"],
        "objects.object_merges": ["SELECT"],
        "objects.object_outbox": ["INSERT"],
        "objects.object_source_refs": ["SELECT", "INSERT"],
        "objects.objects": ["SELECT", "INSERT"],
        "objects.registry_versions": ["SELECT", "INSERT", "UPDATE"],
        "semantic_runs.goal_gap_changes": ["INSERT"],
        "connector_runtime.figma_folder_inventory_heads": ["SELECT"],
        "connector_runtime.fireflies_transcript_custody": ["SELECT"],
        "connector_runtime.miro_capture_checkpoints": ["SELECT"],
        "connector_runtime.miro_runtime_checkpoints": ["SELECT"],
        "connector_runtime.notion_installation_authorities": ["SELECT"],
        "connector_runtime.notion_single_operator_authorizations": ["SELECT"],
        "connector_runtime.raw_capture_attempts": ["SELECT"],
        "connector_runtime.source_connection_transition_receipts": ["SELECT"],
    }
    assert policy["principals"]["identity-repair-redrive"]["functions"] == {
        "evidence": ["EXECUTE"],
        "objects": ["EXECUTE"],
    }
    assert policy["principals"]["backup"]["tables"] == {"*": ["SELECT"]}
    assert policy["principals"]["backup"]["sequences"] == {"*": ["SELECT"]}
    assert policy["principals"]["source-runtime"] == {
        "database": ["CONNECT"],
        "tables": {},
        "table_overrides": {
            "retrieval.github_code_acquisitions": ["SELECT"],
            "retrieval.github_code_requests": ["SELECT"],
            "retrieval.code_index_jobs": ["SELECT"],
            "retrieval.code_index_generations": ["SELECT"],
            "retrieval.code_repository_heads": ["SELECT"],
            "connector_runtime.github_installation_authorities": ["SELECT", "INSERT"],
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
            "connector_runtime.raw_capture_attempts": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.slack_installation_authorities": ["SELECT", "INSERT"],
            "connector_runtime.source_connection_snapshots": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.source_connection_transition_receipts": ["SELECT", "INSERT"],
            "connector_runtime.source_credential_versions": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.source_oauth_authorization_states": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.current_gmail_mailbox_state": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.current_google_calendar_lifecycle": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.current_google_drive_document_state": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.current_google_drive_root_custody": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.figma_folder_inventory_heads": ["SELECT"],
            "connector_runtime.fireflies_transcript_custody": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.gmail_mailbox_state_revisions": ["SELECT", "INSERT"],
            "connector_runtime.google_calendar_lifecycle_revisions": ["SELECT", "INSERT"],
            "connector_runtime.google_drive_document_state": ["SELECT", "INSERT"],
            "connector_runtime.google_drive_initial_hydration_work": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.google_drive_root_custody": ["SELECT", "INSERT"],
            "connector_runtime.grafana_webhook_replay_claims": ["SELECT", "INSERT"],
            "connector_runtime.miro_capture_checkpoints": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.miro_runtime_checkpoints": ["SELECT", "INSERT", "UPDATE"],
            "connector_runtime.notion_capture_staging": ["SELECT", "INSERT", "DELETE"],
            "connector_runtime.notion_installation_authorities": ["SELECT", "INSERT"],
            "connector_runtime.notion_resource_coverage_current": ["SELECT"],
            "connector_runtime.notion_single_operator_authorizations": ["SELECT", "INSERT"],
        },
        "sequences": {"connector_runtime": ["USAGE"]},
        "functions": {},
        "search_path": ["pg_catalog"],
    }
    reconciliation = policy["principals"]["reconciliation"]
    assert policy["principals"]["assimilation"] == {
        **reconciliation,
        "table_overrides": {
            **reconciliation["table_overrides"],
            "workflow_assimilation.learning_pending_receipts": ["SELECT", "INSERT", "DELETE"],
            "connector_runtime.current_gmail_mailbox_state": ["SELECT"],
            "connector_runtime.current_google_calendar_lifecycle": ["SELECT"],
            "connector_runtime.current_google_drive_document_state": ["SELECT"],
            "connector_runtime.current_google_drive_root_custody": ["SELECT"],
            "connector_runtime.gmail_mailbox_state_revisions": ["SELECT"],
            "connector_runtime.google_calendar_lifecycle_revisions": ["SELECT"],
            "connector_runtime.google_drive_document_state": ["SELECT"],
        },
    }
    assert policy["principals"]["assimilation"]["tables"]["evidence"] == ["SELECT"]
    assert policy["principals"]["assimilation"]["table_overrides"] == {
        "workflow_assimilation.learning_pending_receipts": ["SELECT", "INSERT", "DELETE"],
        "connector_runtime.ingestion_installations": ["SELECT"],
        "connector_runtime.ingestion_resources": ["SELECT"],
        "connector_runtime.source_connection_snapshots": ["SELECT"],
        "ingestion.grounding_readiness_work": ["SELECT"],
        "ingestion.installation_authorization_heads": ["SELECT"],
        "ingestion.item_lifecycle_heads": ["SELECT"],
        "ingestion.normalized_delivery_receipts": ["SELECT"],
        "ingestion.primary_lifecycle_heads": ["SELECT"],
        "ingestion.scope_authorization_heads": ["SELECT"],
        "evidence.route_outbox": ["SELECT", "UPDATE"],
        "retrieval.embedding_generations": ["SELECT"],
        "retrieval.evidence_embeddings": ["SELECT"],
        "retrieval.proposition_embeddings": ["SELECT"],
        "connector_runtime.current_gmail_mailbox_state": ["SELECT"],
        "connector_runtime.current_google_calendar_lifecycle": ["SELECT"],
        "connector_runtime.current_google_drive_document_state": ["SELECT"],
        "connector_runtime.current_google_drive_root_custody": ["SELECT"],
        "connector_runtime.figma_folder_inventory_heads": ["SELECT"],
        "connector_runtime.fireflies_transcript_custody": ["SELECT"],
        "connector_runtime.gmail_mailbox_state_revisions": ["SELECT"],
        "connector_runtime.google_calendar_lifecycle_revisions": ["SELECT"],
        "connector_runtime.google_drive_document_state": ["SELECT"],
        "connector_runtime.notion_installation_authorities": ["SELECT"],
        "connector_runtime.notion_single_operator_authorizations": ["SELECT"],
        "connector_runtime.raw_capture_attempts": ["SELECT"],
    }
    assert "retrieval" not in policy["principals"]["assimilation"]["tables"]
    assert policy["principals"]["assimilation"]["tables"]["memory"] == [
        "SELECT",
        "INSERT",
        "UPDATE",
    ]
    assert policy["principals"]["assimilation"]["functions"] == {
        "evidence": ["EXECUTE"],
        "objects": ["EXECUTE"],
    }
    assert policy["principals"]["assimilation"]["search_path"] == ["pg_catalog"]
    code_objects = {
        item["name"]
        for item in policy["objects"]
        if item["schema"] == "retrieval" and item["name"].startswith("code_")
    }
    assert code_objects == {
        "code_blob_analyses",
        "code_chunk_embeddings",
        "code_chunks",
        "code_edges",
        "code_embedding_cache",
        "code_generation_files",
        "code_index_generations",
        "code_index_attempts",
        "code_index_controls",
        "code_index_jobs",
        "code_pull_overlays",
        "code_references",
        "code_repository_heads",
        "code_symbols",
    }
    assert policy["functions"] == [
        {
            "schema": "evidence",
            "name": "current_document_evidence_visible",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_document_evidence_visible_before_receivables",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_document_evidence_visible_before_sap_reconciliation",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_document_evidence_visible_before_staff_collections",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_document_evidence_visible_ids",
            "arguments": "tenant text, items text[], viewer text, groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_document_evidence_visible_ids_before_inquiry_reply",
            "arguments": "requested_tenant text, requested_ids text[], requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_grounding_evidence_visible",
            "arguments": "tenant text, item text, viewer text, groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_grounding_evidence_visible_before_inquiry_reply",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_grounding_evidence_visible_before_media",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_grounding_evidence_visible_before_receivables",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_grounding_evidence_visible_before_staff_collections",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "current_native_source_authority_valid",
            "arguments": "requested_tenant text, requested_evidence text",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_arrival_visible_at",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_visible_at",
            "arguments": "tenant text, item text, viewer text, groups text[], catalog bigint, entitlement bigint",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_visible_before_inquiry_reply_at",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_visible_before_media_at",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_visible_before_receivables_at",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_visible_before_sap_reconciliation_at",
            "arguments": "tenant text, item text, viewer text, groups text[], catalog bigint, entitlement bigint",
        },
        {
            "schema": "evidence",
            "name": "document_evidence_visible_before_staff_collections_at",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint",
        },
        {
            "schema": "evidence",
            "name": "document_route_ordering_neighbors",
            "arguments": "requested_tenant text, requested_source text, requested_document text, requested_generation bigint",
        },
        {"schema": "evidence", "name": "github_work_reference_keys", "arguments": "original text"},
        {
            "schema": "evidence",
            "name": "hidden_media_evidence_ids",
            "arguments": "requested_tenant text, requested_ids text[], requested_groups text[]",
            "security_definer_sha256": "2da4ad8f01e206be3e744c09e002aed4bf54dbb9bee9be264d633eacd5b016ee",
        },
        {
            "schema": "evidence",
            "name": "human_inquiry_reply_sources_visible",
            "arguments": "requested_tenant text, requested_reply text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "media_source_visible",
            "arguments": "requested_tenant text, requested_evidence text, requested_groups text[]",
            "security_definer_sha256": "ba65ada30b582a4b026d71fc65e6e52f6b084092aed38f4fd7995cb6175a26ec",
        },
        {
            "schema": "evidence",
            "name": "receivables_case_source_allowed",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text",
            "security_definer_sha256": "d8836067be00e5067713fcc2357c61525ea759f4e06c568d62dc4566c2593701",
        },
        {
            "schema": "evidence",
            "name": "sap_reconciliation_history_visible",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]",
        },
        {
            "schema": "evidence",
            "name": "staff_collections_source_allowed",
            "arguments": "requested_tenant text, requested_evidence text, requested_principal text",
            "security_definer_sha256": "659dd46a6f852951f7c19ebb745629ef9f002eef85598188bc2d7962d5f0817d",
        },
        {
            "schema": "objects",
            "name": "identity_alias_visible",
            "arguments": "tenant text, object_key text, alias_key text, viewer text, compartments text[]",
        },
        {
            "schema": "objects",
            "name": "identity_reference_visible",
            "arguments": "tenant text, source_key text, namespace_key text, value_key text, viewer text, compartments text[]",
        },
        {
            "schema": "objects",
            "name": "identity_support_visible",
            "arguments": "tenant text, ids text[], viewer text, compartments text[]",
        },
        {
            "schema": "objects",
            "name": "identity_visible",
            "arguments": "tenant text, object_key text, viewer text, compartments text[]",
        },
        {
            "schema": "objects",
            "name": "native_identity_display_name",
            "arguments": "tenant text, object_key text, viewer text, compartments text[], cutoff bigint",
        },
        {
            "schema": "objects",
            "name": "native_identity_fact_visible",
            "arguments": "tenant text, object_key text, kind_key text, fact text, viewer text, compartments text[], cutoff bigint",
        },
        {
            "schema": "objects",
            "name": "visible_identity_ids",
            "arguments": "requested_tenant text, requested_ids text[], requested_principal text, requested_groups text[]",
        },
        {
            "schema": "semantic_runs",
            "name": "bump_canonical_read_version",
            "arguments": "",
            "security_definer_sha256": "c3c25e8655f66c926331b2d5c33225fd63231778931a5c8262f5f027e3e776d5",
        },
        {"schema": "semantic_runs", "name": "guard_canonical_read_version", "arguments": ""},
        {"schema": "semantic_runs", "name": "project_goal_gap_change", "arguments": ""},
        {"schema": "tool_execution", "name": "work_poll_due", "arguments": ""},
        {
            "schema": "workflow_assimilation",
            "name": "project_gap_processing_change",
            "arguments": "",
        },
        {
            "schema": "workflow_assimilation",
            "name": "remove_grouped_learning_receipt",
            "arguments": "",
        },
        {"schema": "workflow_assimilation", "name": "track_learning_receipt", "arguments": ""},
    ]
    assert len(database_access_policy_digest(POLICY)) == 64


def test_database_access_policy_rejects_unknown_fields_and_privilege_widening(
    tmp_path: Path,
) -> None:
    raw = json.loads(POLICY.read_text(encoding="utf-8"))
    raw["principals"]["assimilation"]["tables"]["evidence"].append("DELETE")
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(
        ValueError,
        match=r"unsupported privileges|specified database access policy",
    ):
        load_database_access_policy(path)
    with pytest.raises(
        ValueError,
        match=r"unsupported privileges|specified database access policy",
    ):
        database_access_policy_digest(path)

    raw = json.loads(POLICY.read_text(encoding="utf-8"))
    raw["unexpected"] = True
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="fields"):
        load_database_access_policy(path)

    raw = json.loads(POLICY.read_text(encoding="utf-8"))
    raw["objects"][0]["name"] = "unreviewed_table"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=r"inventory|specified database access policy"):
        load_database_access_policy(path)


def test_database_access_policy_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    path = tmp_path / "policy.json"
    path.write_text('{"schema_version":"one","schema_version":"two"}', encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate JSON field"):
        load_database_access_policy(path)


def test_database_object_inventory_rejects_missing_extra_or_wrong_kind() -> None:
    policy = load_database_access_policy(POLICY)
    inventory = tuple((item["schema"], item["name"], item["kind"]) for item in policy["objects"])

    assert validate_database_object_inventory(policy, inventory) == ()
    assert validate_database_object_inventory(policy, inventory[:-1])
    assert validate_database_object_inventory(
        policy, (*inventory, ("evidence", "unexpected", "table"))
    )
    changed = list(inventory)
    schema, name, _kind = changed[0]
    changed[0] = (schema, name, "sequence")
    assert validate_database_object_inventory(policy, tuple(changed))

    functions = tuple(
        (
            item["schema"],
            item["name"],
            item["arguments"],
            item.get("security_definer_sha256", False),
        )
        for item in policy["functions"]
    )
    assert validate_database_function_inventory(policy, functions) == ()
    assert validate_database_function_inventory(
        policy,
        (*functions, ("evidence", "unreviewed", "value text", True)),
    )


def test_document_retirement_receipts_have_only_named_journal_privileges() -> None:
    policy = load_database_access_policy(POLICY)
    table = "ingestion.pipeline_delivery_receipts"
    assert policy["principals"]["document-projection"]["table_overrides"][table] == [
        "SELECT",
        "INSERT",
    ]
    for name, principal in policy["principals"].items():
        if name in {"evidence-coordinator", "document-projection"}:
            continue
        assert "INSERT" not in principal["table_overrides"].get(table, [])
    assert table not in policy["principals"]["notion-aggregate"]["table_overrides"]


def test_code_index_policy_permits_pgvector_schema_without_public_create() -> None:
    policy = load_database_access_policy(POLICY)
    assert policy["principals"]["code-index"]["search_path"] == ["pg_catalog", "public"]
    assert policy["principals"]["code-index"]["database"] == ["CONNECT"]
    assert policy["principals"]["code-index"]["table_overrides"][
        "retrieval.code_embedding_cache"
    ] == ["SELECT", "INSERT", "UPDATE"]


def test_onboarding_code_progress_grants_metadata_only() -> None:
    tables = load_database_access_policy(POLICY)["principals"]["source-runtime"]["table_overrides"]
    for table in (
        "code_index_jobs",
        "code_index_generations",
        "code_repository_heads",
        "github_code_acquisitions",
        "github_code_requests",
    ):
        assert tables[f"retrieval.{table}"] == ["SELECT"]
    assert "retrieval.code_chunks" not in tables
    assert "retrieval.code_generation_files" not in tables


def test_github_source_runtime_can_register_but_not_rewrite_typed_authority() -> None:
    tables = load_database_access_policy(POLICY)["principals"]["source-runtime"]["table_overrides"]
    assert tables["connector_runtime.github_installation_authorities"] == ["SELECT", "INSERT"]
