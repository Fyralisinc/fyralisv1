--
-- PostgreSQL database dump
--

\restrict gOYKHW32c0DVAPXYqNVPfGQuFhVa3Sd8bRVqw7GXfmRXweelClYgnRxowCIcBf3

-- Dumped from database version 16.13 (Homebrew)
-- Dumped by pg_dump version 16.13 (Homebrew)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: connector_runtime; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA connector_runtime;


--
-- Name: evidence; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA evidence;


--
-- Name: SCHEMA evidence; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA evidence IS 'Owned exclusively by the Evidence component';


--
-- Name: fyralis_migrations; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA fyralis_migrations;


--
-- Name: memory; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA memory;


--
-- Name: SCHEMA memory; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA memory IS 'Owned exclusively by the Semantic Memory component';


--
-- Name: objects; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA objects;


--
-- Name: SCHEMA objects; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA objects IS 'Owned exclusively by the Object Registry component';


--
-- Name: retrieval; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA retrieval;


--
-- Name: SCHEMA retrieval; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA retrieval IS 'Retrieval-owned derived indexes; canonical records remain in their owning schemas';


--
-- Name: semantic_runs; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA semantic_runs;


--
-- Name: SCHEMA semantic_runs; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA semantic_runs IS 'Owned exclusively by the Semantic Loop run journal';


--
-- Name: workflow_assimilation; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA workflow_assimilation;


--
-- Name: SCHEMA workflow_assimilation; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA workflow_assimilation IS 'Owned exclusively by the initial Evidence assimilation workflow';


--
-- Name: workflow_reconciliation; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA workflow_reconciliation;


--
-- Name: SCHEMA workflow_reconciliation; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA workflow_reconciliation IS 'Owned exclusively by the Reconciliation workflow';


--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION vector IS 'vector data type and ivfflat and hnsw access methods';


--
-- Name: current_document_evidence_visible(text, text, text, text[]); Type: FUNCTION; Schema: evidence; Owner: -
--

CREATE FUNCTION evidence.current_document_evidence_visible(requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[]) RETURNS boolean
    LANGUAGE sql STABLE
    AS $$
    SELECT evidence.document_evidence_visible_at(
        requested_tenant,
        requested_evidence,
        requested_principal,
        requested_groups,
        COALESCE(
            (SELECT last_catalog_version
             FROM evidence.document_catalog_versions
             WHERE tenant_id = requested_tenant),
            0
        ),
        COALESCE(
            (SELECT last_entitlement_version
             FROM evidence.document_entitlement_versions
             WHERE tenant_id = requested_tenant),
            0
        )
    )
$$;


--
-- Name: document_evidence_visible_at(text, text, text, text[], bigint, bigint); Type: FUNCTION; Schema: evidence; Owner: -
--

CREATE FUNCTION evidence.document_evidence_visible_at(requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint) RETURNS boolean
    LANGUAGE sql STABLE
    AS $$
    SELECT
        NOT EXISTS (
            SELECT 1
            FROM evidence.document_revision_sections AS any_section
            WHERE any_section.tenant_id = requested_tenant
              AND any_section.evidence_id = requested_evidence
        )
        OR EXISTS (
            SELECT 1
            FROM evidence.document_head_transitions AS head
            JOIN evidence.document_revision_sections AS active_section
              ON active_section.tenant_id = head.tenant_id
             AND active_section.source_instance_id = head.source_instance_id
             AND active_section.document_key = head.document_key
             AND active_section.revision_key = head.revision_key
             AND active_section.evidence_id = requested_evidence
            JOIN LATERAL (
                SELECT entitlement.*
                FROM evidence.document_entitlement_transitions AS entitlement
                WHERE entitlement.tenant_id = head.tenant_id
                  AND entitlement.source_instance_id = head.source_instance_id
                  AND entitlement.document_key = head.document_key
                  AND entitlement.entitlement_version <= requested_entitlement_version
                ORDER BY entitlement.entitlement_version DESC
                LIMIT 1
            ) AS entitlement ON true
            WHERE head.tenant_id = requested_tenant
              AND head.catalog_version = (
                  SELECT max(candidate.catalog_version)
                  FROM evidence.document_head_transitions AS candidate
                  WHERE candidate.tenant_id = head.tenant_id
                    AND candidate.source_instance_id = head.source_instance_id
                    AND candidate.document_key = head.document_key
                    AND candidate.catalog_version <= requested_catalog_version
              )
              AND head.is_active
              AND entitlement.is_active
              AND (
                  entitlement.tenant_visible
                  OR EXISTS (
                      SELECT 1
                      FROM evidence.document_entitlement_acl_entries AS acl
                      WHERE acl.tenant_id = entitlement.tenant_id
                        AND acl.source_instance_id = entitlement.source_instance_id
                        AND acl.document_key = entitlement.document_key
                        AND acl.entitlement_version = entitlement.entitlement_version
                        AND (
                            (acl.entry_kind = 'principal' AND acl.entry_value = requested_principal)
                            OR
                            (acl.entry_kind = 'group' AND acl.entry_value = ANY(requested_groups))
                        )
                  )
              )
        )
$$;


--
-- Name: FUNCTION document_evidence_visible_at(requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint); Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON FUNCTION evidence.document_evidence_visible_at(requested_tenant text, requested_evidence text, requested_principal text, requested_groups text[], requested_catalog_version bigint, requested_entitlement_version bigint) IS 'Combines active document revision and disjunctive current entitlement at frozen versions';


--
-- Name: identity_alias_visible(text, text, text, text, text[]); Type: FUNCTION; Schema: objects; Owner: -
--

CREATE FUNCTION objects.identity_alias_visible(tenant text, object_key text, alias_key text, viewer text, compartments text[]) RETURNS boolean
    LANGUAGE sql STABLE
    AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM objects.identity_alias_support s
  WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.normalized_alias=alias_key
  AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
 )
$$;


--
-- Name: identity_reference_visible(text, text, text, text, text, text[]); Type: FUNCTION; Schema: objects; Owner: -
--

CREATE FUNCTION objects.identity_reference_visible(tenant text, source_key text, namespace_key text, value_key text, viewer text, compartments text[]) RETURNS boolean
    LANGUAGE sql STABLE
    AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM objects.object_source_refs r JOIN objects.identity_reference_support s
  USING (tenant_id,source_reference_id)
  WHERE r.tenant_id=tenant AND r.source_instance_id=source_key
   AND r.reference_namespace=namespace_key AND r.reference_value=value_key
   AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
 )
$$;


--
-- Name: identity_support_visible(text, text[], text, text[]); Type: FUNCTION; Schema: objects; Owner: -
--

CREATE FUNCTION objects.identity_support_visible(tenant text, ids text[], viewer text, compartments text[]) RETURNS boolean
    LANGUAGE sql STABLE
    AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM unnest(ids) AS id
  WHERE NOT EXISTS (
   SELECT 1 FROM evidence.items e WHERE e.tenant_id=tenant AND e.evidence_id=id
    AND e.access_compartments <@ compartments
    AND evidence.current_document_evidence_visible(tenant,id,viewer,compartments)
  )
 )
$$;


--
-- Name: identity_visible(text, text, text, text[]); Type: FUNCTION; Schema: objects; Owner: -
--

CREATE FUNCTION objects.identity_visible(tenant text, object_key text, viewer text, compartments text[]) RETURNS boolean
    LANGUAGE sql STABLE
    AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM objects.identity_definition_support s
  WHERE s.tenant_id=tenant AND s.object_id=object_key
  AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
 )
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: document_checkpoints; Type: TABLE; Schema: connector_runtime; Owner: -
--

CREATE TABLE connector_runtime.document_checkpoints (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cursor_value text,
    checkpoint_generation bigint DEFAULT 0 NOT NULL,
    requires_full_resync boolean DEFAULT false NOT NULL,
    last_error_code text,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT document_checkpoints_checkpoint_generation_check CHECK ((checkpoint_generation >= 0))
);


--
-- Name: TABLE document_checkpoints; Type: COMMENT; Schema: connector_runtime; Owner: -
--

COMMENT ON TABLE connector_runtime.document_checkpoints IS 'Operational connector cursors advanced only after durable Evidence receipts';


--
-- Name: document_sync_attempts; Type: TABLE; Schema: connector_runtime; Owner: -
--

CREATE TABLE connector_runtime.document_sync_attempts (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    attempt_id text NOT NULL,
    start_cursor text,
    end_cursor text,
    full_resync boolean NOT NULL,
    occurrence_count integer DEFAULT 0 NOT NULL,
    entitlement_count integer DEFAULT 0 NOT NULL,
    status text NOT NULL,
    error_code text,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    CONSTRAINT document_sync_attempts_entitlement_count_check CHECK ((entitlement_count >= 0)),
    CONSTRAINT document_sync_attempts_occurrence_count_check CHECK ((occurrence_count >= 0)),
    CONSTRAINT document_sync_attempts_status_check CHECK ((status = ANY (ARRAY['running'::text, 'complete'::text, 'gap'::text, 'failed'::text])))
);


--
-- Name: append_receipts; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.append_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    request_digest character(64) NOT NULL,
    evidence_id text NOT NULL,
    disposition text NOT NULL,
    semantic_route text NOT NULL,
    old_head_evidence_id text,
    new_head_evidence_id text,
    committed_at timestamp with time zone NOT NULL,
    CONSTRAINT append_receipts_command_id_check CHECK ((length(command_id) > 0)),
    CONSTRAINT append_receipts_disposition_check CHECK ((disposition = ANY (ARRAY['inserted_initial'::text, 'inserted_head_advance'::text, 'inserted_historical'::text, 'inserted_revision_gap'::text, 'inserted_revision_conflict'::text, 'duplicate'::text]))),
    CONSTRAINT append_receipts_semantic_route_check CHECK ((semantic_route = ANY (ARRAY['assimilate'::text, 'reconcile'::text, 'none'::text])))
);


--
-- Name: document_catalog_versions; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_catalog_versions (
    tenant_id text NOT NULL,
    last_catalog_version bigint NOT NULL,
    CONSTRAINT document_catalog_versions_last_catalog_version_check CHECK ((last_catalog_version >= 0))
);


--
-- Name: document_entitlement_acl_entries; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_entitlement_acl_entries (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL,
    entry_kind text NOT NULL,
    entry_value text NOT NULL,
    CONSTRAINT document_entitlement_acl_entries_entry_kind_check CHECK ((entry_kind = ANY (ARRAY['principal'::text, 'group'::text]))),
    CONSTRAINT document_entitlement_acl_entries_entry_value_check CHECK ((length(entry_value) > 0))
);


--
-- Name: document_entitlement_heads; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_entitlement_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL,
    capability text NOT NULL,
    tenant_visible boolean NOT NULL,
    is_active boolean NOT NULL,
    acl_digest character(64) NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    last_observed_at timestamp with time zone NOT NULL,
    CONSTRAINT document_entitlement_heads_capability_check CHECK ((capability = ANY (ARRAY['fine_grained'::text, 'coarse_organization'::text, 'unavailable'::text]))),
    CONSTRAINT document_entitlement_heads_entitlement_version_check CHECK ((entitlement_version >= 1))
);


--
-- Name: COLUMN document_entitlement_heads.last_observed_at; Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON COLUMN evidence.document_entitlement_heads.last_observed_at IS 'Latest accepted source ACL observation; advances even when effective entitlement is unchanged';


--
-- Name: document_entitlement_receipts; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_entitlement_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    request_digest character(64) NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL,
    changed boolean NOT NULL,
    committed_at timestamp with time zone NOT NULL,
    CONSTRAINT document_entitlement_receipts_command_id_check CHECK ((length(command_id) > 0)),
    CONSTRAINT document_entitlement_receipts_entitlement_version_check CHECK ((entitlement_version >= 1))
);


--
-- Name: document_entitlement_transitions; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_entitlement_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL,
    capability text NOT NULL,
    tenant_visible boolean NOT NULL,
    is_active boolean NOT NULL,
    source_acl_version text,
    acl_digest character(64) NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    CONSTRAINT document_entitlement_transitions_capability_check CHECK ((capability = ANY (ARRAY['fine_grained'::text, 'coarse_organization'::text, 'unavailable'::text]))),
    CONSTRAINT document_entitlement_transitions_entitlement_version_check CHECK ((entitlement_version >= 1))
);


--
-- Name: document_entitlement_versions; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_entitlement_versions (
    tenant_id text NOT NULL,
    last_entitlement_version bigint NOT NULL,
    CONSTRAINT document_entitlement_versions_last_entitlement_version_check CHECK ((last_entitlement_version >= 0))
);


--
-- Name: document_head_transitions; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_head_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    generation bigint NOT NULL,
    catalog_version bigint NOT NULL,
    revision_key text NOT NULL,
    is_active boolean NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    CONSTRAINT document_head_transitions_catalog_version_check CHECK ((catalog_version >= 1)),
    CONSTRAINT document_head_transitions_generation_check CHECK ((generation >= 1))
);


--
-- Name: document_heads; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    current_revision_key text NOT NULL,
    generation bigint NOT NULL,
    catalog_version bigint NOT NULL,
    entitlement_version bigint NOT NULL,
    is_active boolean NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT document_heads_catalog_version_check CHECK ((catalog_version >= 1)),
    CONSTRAINT document_heads_entitlement_version_check CHECK ((entitlement_version >= 1)),
    CONSTRAINT document_heads_generation_check CHECK ((generation >= 1))
);


--
-- Name: document_ingest_receipts; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_ingest_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    request_digest character(64) NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    manifest_digest character(64) NOT NULL,
    generation bigint NOT NULL,
    catalog_version bigint NOT NULL,
    entitlement_version bigint NOT NULL,
    section_count integer NOT NULL,
    inserted_evidence_ids text[] DEFAULT '{}'::text[] NOT NULL,
    unchanged_sections integer NOT NULL,
    moved_sections integer NOT NULL,
    added_sections integer NOT NULL,
    changed_sections integer NOT NULL,
    removed_sections integer NOT NULL,
    route_event_id text,
    committed_at timestamp with time zone NOT NULL,
    CONSTRAINT document_ingest_receipts_added_sections_check CHECK ((added_sections >= 0)),
    CONSTRAINT document_ingest_receipts_catalog_version_check CHECK ((catalog_version >= 1)),
    CONSTRAINT document_ingest_receipts_changed_sections_check CHECK ((changed_sections >= 0)),
    CONSTRAINT document_ingest_receipts_command_id_check CHECK ((length(command_id) > 0)),
    CONSTRAINT document_ingest_receipts_entitlement_version_check CHECK ((entitlement_version >= 1)),
    CONSTRAINT document_ingest_receipts_generation_check CHECK ((generation >= 1)),
    CONSTRAINT document_ingest_receipts_moved_sections_check CHECK ((moved_sections >= 0)),
    CONSTRAINT document_ingest_receipts_removed_sections_check CHECK ((removed_sections >= 0)),
    CONSTRAINT document_ingest_receipts_section_count_check CHECK ((section_count >= 0)),
    CONSTRAINT document_ingest_receipts_unchanged_sections_check CHECK ((unchanged_sections >= 0))
);


--
-- Name: document_revision_sections; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_revision_sections (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    section_key text NOT NULL,
    ordinal integer NOT NULL,
    parent_section_key text,
    heading_path text[] DEFAULT '{}'::text[] NOT NULL,
    heading_text text DEFAULT ''::text NOT NULL,
    section_kind text NOT NULL,
    evidence_id text NOT NULL,
    content_digest character(64) NOT NULL,
    native_block_ids text[] DEFAULT '{}'::text[] NOT NULL,
    source_locator text NOT NULL,
    alignment text NOT NULL,
    change_kind text NOT NULL,
    CONSTRAINT document_revision_sections_alignment_check CHECK ((alignment = ANY (ARRAY['native_exact'::text, 'digest_exact'::text, 'deterministic_structural'::text, 'new'::text, 'ambiguous_new'::text]))),
    CONSTRAINT document_revision_sections_change_kind_check CHECK ((change_kind = ANY (ARRAY['unchanged'::text, 'moved'::text, 'added'::text, 'changed'::text]))),
    CONSTRAINT document_revision_sections_ordinal_check CHECK ((ordinal >= 1)),
    CONSTRAINT document_revision_sections_section_key_check CHECK ((length(section_key) > 0)),
    CONSTRAINT document_revision_sections_section_kind_check CHECK ((section_kind = ANY (ARRAY['text'::text, 'table'::text, 'code'::text]))),
    CONSTRAINT document_revision_sections_source_locator_check CHECK ((length(source_locator) > 0))
);


--
-- Name: document_revisions; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_revisions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    predecessor_revision_key text,
    revision_order bigint NOT NULL,
    title text NOT NULL,
    source_locator text NOT NULL,
    mime_type text NOT NULL,
    source_created_at timestamp with time zone,
    source_updated_at timestamp with time zone,
    author_locator text,
    raw_content_digest character(64) NOT NULL,
    normalized_content_digest character(64) NOT NULL,
    normalizer_policy_id text NOT NULL,
    normalizer_policy_digest character(64) NOT NULL,
    manifest_digest character(64) NOT NULL,
    section_count integer NOT NULL,
    normalized_character_count bigint NOT NULL,
    is_deleted boolean NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    CONSTRAINT document_revisions_document_key_check CHECK ((length(document_key) > 0)),
    CONSTRAINT document_revisions_mime_type_check CHECK ((length(mime_type) > 0)),
    CONSTRAINT document_revisions_normalized_character_count_check CHECK ((normalized_character_count >= 0)),
    CONSTRAINT document_revisions_normalizer_policy_id_check CHECK ((length(normalizer_policy_id) > 0)),
    CONSTRAINT document_revisions_revision_key_check CHECK ((length(revision_key) > 0)),
    CONSTRAINT document_revisions_revision_order_check CHECK ((revision_order >= 0)),
    CONSTRAINT document_revisions_section_count_check CHECK ((section_count >= 0)),
    CONSTRAINT document_revisions_source_locator_check CHECK ((length(source_locator) > 0)),
    CONSTRAINT document_revisions_title_check CHECK ((length(title) > 0))
);


--
-- Name: TABLE document_revisions; Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON TABLE evidence.document_revisions IS 'Immutable complete document revision manifests owned by Evidence';


--
-- Name: document_route_members; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_route_members (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    ordinal integer NOT NULL,
    change_kind text NOT NULL,
    section_key text NOT NULL,
    old_evidence_id text,
    new_evidence_id text,
    CONSTRAINT document_route_members_change_kind_check CHECK ((change_kind = ANY (ARRAY['added'::text, 'changed'::text, 'removed'::text]))),
    CONSTRAINT document_route_members_check CHECK ((((change_kind = 'added'::text) AND (old_evidence_id IS NULL) AND (new_evidence_id IS NOT NULL)) OR ((change_kind = 'changed'::text) AND (old_evidence_id IS NOT NULL) AND (new_evidence_id IS NOT NULL)) OR ((change_kind = 'removed'::text) AND (old_evidence_id IS NOT NULL) AND (new_evidence_id IS NULL)))),
    CONSTRAINT document_route_members_ordinal_check CHECK ((ordinal >= 1)),
    CONSTRAINT document_route_members_section_key_check CHECK ((length(section_key) > 0))
);


--
-- Name: document_route_outbox; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.document_route_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    generation bigint NOT NULL,
    manifest_digest character(64) NOT NULL,
    entitlement_version bigint NOT NULL,
    status text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    lease_until timestamp with time zone,
    claimed_by text,
    published_at timestamp with time zone,
    CONSTRAINT document_route_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT document_route_outbox_check CHECK ((((status = 'processing'::text) AND (lease_until IS NOT NULL) AND (claimed_by IS NOT NULL)) OR ((status <> 'processing'::text) AND (lease_until IS NULL) AND (claimed_by IS NULL)))),
    CONSTRAINT document_route_outbox_check1 CHECK ((((status = 'published'::text) AND (published_at IS NOT NULL)) OR ((status <> 'published'::text) AND (published_at IS NULL)))),
    CONSTRAINT document_route_outbox_entitlement_version_check CHECK ((entitlement_version >= 1)),
    CONSTRAINT document_route_outbox_generation_check CHECK ((generation >= 1)),
    CONSTRAINT document_route_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'published'::text])))
);


--
-- Name: TABLE document_route_outbox; Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON TABLE evidence.document_route_outbox IS 'One semantic route per atomically activated document revision';


--
-- Name: items; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.items (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    evidence_sequence bigint NOT NULL,
    source_instance_id text NOT NULL,
    source_descriptor_version bigint NOT NULL,
    source_item_key text NOT NULL,
    revision_key text NOT NULL,
    predecessor_revision_key text,
    revision_order bigint,
    evidence_kind text NOT NULL,
    content text NOT NULL,
    source_created_at timestamp with time zone,
    source_updated_at timestamp with time zone,
    author_locator text,
    source_locator text NOT NULL,
    access_compartments text[] DEFAULT '{}'::text[] NOT NULL,
    attributes jsonb DEFAULT '[]'::jsonb NOT NULL,
    stable_payload_digest character(64) NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    historical_no_semantic_route boolean NOT NULL,
    CONSTRAINT items_content_check CHECK ((length(btrim(content)) > 0)),
    CONSTRAINT items_evidence_kind_check CHECK ((evidence_kind = ANY (ARRAY['message'::text, 'document'::text, 'ticket'::text, 'event'::text]))),
    CONSTRAINT items_evidence_sequence_check CHECK ((evidence_sequence >= 1)),
    CONSTRAINT items_revision_order_check CHECK ((revision_order >= 0)),
    CONSTRAINT items_source_descriptor_version_check CHECK ((source_descriptor_version >= 1)),
    CONSTRAINT items_source_locator_check CHECK ((length(source_locator) > 0))
);


--
-- Name: TABLE items; Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON TABLE evidence.items IS 'Immutable canonical Evidence ledger';


--
-- Name: revision_anomalies; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.revision_anomalies (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    anomaly_kind text NOT NULL,
    head_evidence_id text,
    detail text NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    CONSTRAINT revision_anomalies_anomaly_kind_check CHECK ((anomaly_kind = ANY (ARRAY['revision_gap'::text, 'revision_conflict'::text])))
);


--
-- Name: route_outbox; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.route_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    evidence_id text NOT NULL,
    semantic_route text NOT NULL,
    old_head_evidence_id text,
    new_head_evidence_id text NOT NULL,
    status text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    lease_until timestamp with time zone,
    claimed_by text,
    published_at timestamp with time zone,
    identity_command_id text,
    identity_ready boolean DEFAULT true NOT NULL,
    CONSTRAINT route_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT route_outbox_check CHECK ((((status = 'processing'::text) AND (lease_until IS NOT NULL) AND (claimed_by IS NOT NULL)) OR ((status <> 'processing'::text) AND (lease_until IS NULL) AND (claimed_by IS NULL)))),
    CONSTRAINT route_outbox_check1 CHECK ((((status = 'published'::text) AND (published_at IS NOT NULL)) OR ((status <> 'published'::text) AND (published_at IS NULL)))),
    CONSTRAINT route_outbox_check2 CHECK ((identity_ready OR (identity_command_id IS NOT NULL))),
    CONSTRAINT route_outbox_semantic_route_check CHECK ((semantic_route = ANY (ARRAY['assimilate'::text, 'reconcile'::text]))),
    CONSTRAINT route_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'published'::text])))
);


--
-- Name: TABLE route_outbox; Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON TABLE evidence.route_outbox IS 'Exclusive assimilation or reconciliation routes committed with Evidence';


--
-- Name: source_descriptors; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.source_descriptors (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    descriptor_version bigint NOT NULL,
    source_type text NOT NULL,
    semantic_role text NOT NULL,
    authority_notes text NOT NULL,
    freshness_notes text NOT NULL,
    revision_capability text NOT NULL,
    payload_digest character(64) NOT NULL,
    registered_at timestamp with time zone NOT NULL,
    CONSTRAINT source_descriptors_authority_notes_check CHECK ((length(authority_notes) > 0)),
    CONSTRAINT source_descriptors_descriptor_version_check CHECK ((descriptor_version >= 1)),
    CONSTRAINT source_descriptors_freshness_notes_check CHECK ((length(freshness_notes) > 0)),
    CONSTRAINT source_descriptors_revision_capability_check CHECK ((revision_capability = ANY (ARRAY['full_snapshot_total_order'::text, 'patch_predecessor_chain'::text, 'immutable_event'::text]))),
    CONSTRAINT source_descriptors_semantic_role_check CHECK ((length(semantic_role) > 0)),
    CONSTRAINT source_descriptors_source_type_check CHECK ((length(source_type) > 0))
);


--
-- Name: source_items; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.source_items (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    source_item_key text NOT NULL,
    revision_capability text NOT NULL,
    current_head_evidence_id text,
    current_head_revision_key text,
    current_head_revision_order bigint,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT source_items_check CHECK ((((current_head_evidence_id IS NULL) AND (current_head_revision_key IS NULL)) OR ((current_head_evidence_id IS NOT NULL) AND (current_head_revision_key IS NOT NULL)))),
    CONSTRAINT source_items_revision_capability_check CHECK ((revision_capability = ANY (ARRAY['full_snapshot_total_order'::text, 'patch_predecessor_chain'::text, 'immutable_event'::text])))
);


--
-- Name: tenant_sequences; Type: TABLE; Schema: evidence; Owner: -
--

CREATE TABLE evidence.tenant_sequences (
    tenant_id text NOT NULL,
    last_evidence_sequence bigint NOT NULL,
    CONSTRAINT tenant_sequences_last_evidence_sequence_check CHECK ((last_evidence_sequence >= 0))
);


--
-- Name: applied_migrations; Type: TABLE; Schema: fyralis_migrations; Owner: -
--

CREATE TABLE fyralis_migrations.applied_migrations (
    component text NOT NULL,
    migration_id text NOT NULL,
    checksum text NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: memory_commit_actions; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.memory_commit_actions (
    tenant_id text NOT NULL,
    commit_id text NOT NULL,
    ordinal integer NOT NULL,
    edit_kind text NOT NULL,
    target_proposition_id text,
    created_proposition_id text,
    CONSTRAINT memory_commit_actions_edit_kind_check CHECK ((edit_kind = ANY (ARRAY['remember'::text, 'support'::text, 'replace'::text, 'retire'::text]))),
    CONSTRAINT memory_commit_actions_ordinal_check CHECK ((ordinal >= 0))
);


--
-- Name: memory_commits; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.memory_commits (
    tenant_id text NOT NULL,
    commit_id text NOT NULL,
    semantic_run_id text NOT NULL,
    request_digest character(64) NOT NULL,
    batch_digest character(64) NOT NULL,
    semantic_version bigint NOT NULL,
    created_proposition_ids text[] DEFAULT '{}'::text[] NOT NULL,
    affected_proposition_ids text[] DEFAULT '{}'::text[] NOT NULL,
    committed_at timestamp with time zone NOT NULL,
    CONSTRAINT memory_commits_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT memory_commits_semantic_version_check CHECK ((semantic_version >= 1))
);


--
-- Name: TABLE memory_commits; Type: COMMENT; Schema: memory; Owner: -
--

COMMENT ON TABLE memory.memory_commits IS 'One canonical atomic effect per logical semantic run';


--
-- Name: memory_outbox; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.memory_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    commit_id text NOT NULL,
    semantic_version bigint NOT NULL,
    status text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    lease_until timestamp with time zone,
    claimed_by text,
    published_at timestamp with time zone,
    CONSTRAINT memory_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT memory_outbox_check CHECK ((((status = 'processing'::text) AND (lease_until IS NOT NULL) AND (claimed_by IS NOT NULL)) OR ((status <> 'processing'::text) AND (lease_until IS NULL) AND (claimed_by IS NULL)))),
    CONSTRAINT memory_outbox_check1 CHECK ((((status = 'published'::text) AND (published_at IS NOT NULL)) OR ((status <> 'published'::text) AND (published_at IS NULL)))),
    CONSTRAINT memory_outbox_semantic_version_check CHECK ((semantic_version >= 1)),
    CONSTRAINT memory_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'published'::text])))
);


--
-- Name: proposition_evidence; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.proposition_evidence (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    evidence_id text NOT NULL,
    role text NOT NULL,
    linked_at timestamp with time zone NOT NULL,
    linked_semantic_version bigint NOT NULL,
    CONSTRAINT proposition_evidence_linked_semantic_version_check CHECK ((linked_semantic_version >= 1)),
    CONSTRAINT proposition_evidence_role_check CHECK ((role = ANY (ARRAY['basis'::text, 'corroborates'::text])))
);


--
-- Name: COLUMN proposition_evidence.linked_semantic_version; Type: COMMENT; Schema: memory; Owner: -
--

COMMENT ON COLUMN memory.proposition_evidence.linked_semantic_version IS 'Durable commit version at which this Evidence link first became visible';


--
-- Name: proposition_links; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.proposition_links (
    tenant_id text NOT NULL,
    predecessor_id text NOT NULL,
    successor_id text NOT NULL,
    link_kind text NOT NULL,
    created_by_run text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_semantic_version bigint NOT NULL,
    CONSTRAINT proposition_links_check CHECK ((predecessor_id <> successor_id)),
    CONSTRAINT proposition_links_created_by_run_check CHECK ((length(created_by_run) > 0)),
    CONSTRAINT proposition_links_created_semantic_version_check CHECK ((created_semantic_version >= 1)),
    CONSTRAINT proposition_links_link_kind_check CHECK ((link_kind = 'supersedes'::text))
);


--
-- Name: proposition_objects; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.proposition_objects (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    object_id text NOT NULL
);


--
-- Name: proposition_retirement_evidence; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.proposition_retirement_evidence (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    evidence_id text NOT NULL
);


--
-- Name: proposition_retirements; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.proposition_retirements (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    reason text NOT NULL,
    retired_by_run text NOT NULL,
    retired_at timestamp with time zone NOT NULL,
    retired_semantic_version bigint NOT NULL,
    CONSTRAINT proposition_retirements_reason_check CHECK ((length(btrim(reason)) > 0)),
    CONSTRAINT proposition_retirements_retired_by_run_check CHECK ((length(retired_by_run) > 0)),
    CONSTRAINT proposition_retirements_retired_semantic_version_check CHECK ((retired_semantic_version >= 1))
);


--
-- Name: propositions; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.propositions (
    tenant_id text NOT NULL,
    proposition_id text NOT NULL,
    meaning text NOT NULL,
    normalized_meaning text NOT NULL,
    access_compartments text[] DEFAULT '{}'::text[] NOT NULL,
    proposition_version bigint NOT NULL,
    created_by_run text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_semantic_version bigint NOT NULL,
    CONSTRAINT propositions_created_by_run_check CHECK ((length(created_by_run) > 0)),
    CONSTRAINT propositions_created_semantic_version_check CHECK ((created_semantic_version >= 1)),
    CONSTRAINT propositions_meaning_check CHECK ((length(btrim(meaning)) > 0)),
    CONSTRAINT propositions_normalized_meaning_check CHECK ((length(normalized_meaning) > 0)),
    CONSTRAINT propositions_proposition_version_check CHECK ((proposition_version >= 1))
);


--
-- Name: TABLE propositions; Type: COMMENT; Schema: memory; Owner: -
--

COMMENT ON TABLE memory.propositions IS 'Immutable natural-language meanings; lifecycle currentness is derived from links and retirements';


--
-- Name: COLUMN propositions.created_semantic_version; Type: COMMENT; Schema: memory; Owner: -
--

COMMENT ON COLUMN memory.propositions.created_semantic_version IS 'Canonical semantic cutoff at which the Proposition first became visible';


--
-- Name: tenant_versions; Type: TABLE; Schema: memory; Owner: -
--

CREATE TABLE memory.tenant_versions (
    tenant_id text NOT NULL,
    last_semantic_version bigint NOT NULL,
    CONSTRAINT tenant_versions_last_semantic_version_check CHECK ((last_semantic_version >= 0))
);


--
-- Name: binding_sequences; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.binding_sequences (
    tenant_id text NOT NULL,
    last_binding_sequence bigint NOT NULL,
    CONSTRAINT binding_sequences_last_binding_sequence_check CHECK ((last_binding_sequence >= 0))
);


--
-- Name: contextual_binding_support; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.contextual_binding_support (
    tenant_id text NOT NULL,
    binding_id text NOT NULL,
    evidence_ids text[] NOT NULL,
    CONSTRAINT contextual_binding_support_evidence_ids_check CHECK ((cardinality(evidence_ids) > 0))
);


--
-- Name: current_evidence_bindings; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.current_evidence_bindings (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    mention_start integer NOT NULL,
    mention_end integer NOT NULL,
    binding_id text NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: evidence_binding_decisions; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.evidence_binding_decisions (
    tenant_id text NOT NULL,
    binding_id text NOT NULL,
    evidence_id text NOT NULL,
    mention_text text NOT NULL,
    mention_start integer NOT NULL,
    mention_end integer NOT NULL,
    resolution_kind text NOT NULL,
    resolver_version text NOT NULL,
    binding_sequence bigint NOT NULL,
    object_registry_version bigint NOT NULL,
    supersedes_binding_id text,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT evidence_binding_decisions_binding_sequence_check CHECK ((binding_sequence >= 1)),
    CONSTRAINT evidence_binding_decisions_check CHECK ((mention_end > mention_start)),
    CONSTRAINT evidence_binding_decisions_mention_start_check CHECK ((mention_start >= 0)),
    CONSTRAINT evidence_binding_decisions_mention_text_check CHECK ((length(btrim(mention_text)) > 0)),
    CONSTRAINT evidence_binding_decisions_object_registry_version_check CHECK ((object_registry_version >= 0)),
    CONSTRAINT evidence_binding_decisions_resolution_kind_check CHECK ((resolution_kind = ANY (ARRAY['resolved'::text, 'ambiguous'::text, 'unresolved'::text, 'attributed'::text]))),
    CONSTRAINT evidence_binding_decisions_resolver_version_check CHECK ((length(resolver_version) > 0))
);


--
-- Name: TABLE evidence_binding_decisions; Type: COMMENT; Schema: objects; Owner: -
--

COMMENT ON TABLE objects.evidence_binding_decisions IS 'Append-only identity decisions; current selection is stored separately';


--
-- Name: evidence_binding_objects; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.evidence_binding_objects (
    tenant_id text NOT NULL,
    binding_id text NOT NULL,
    object_id text NOT NULL,
    ordinal integer NOT NULL,
    CONSTRAINT evidence_binding_objects_ordinal_check CHECK ((ordinal >= 0))
);


--
-- Name: evidence_object_postings; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.evidence_object_postings (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    evidence_id text NOT NULL,
    evidence_sequence bigint NOT NULL,
    mention_start integer NOT NULL,
    mention_end integer NOT NULL,
    binding_id text NOT NULL,
    valid_from_binding_sequence bigint NOT NULL,
    valid_until_binding_sequence bigint,
    CONSTRAINT evidence_object_postings_check CHECK ((mention_end > mention_start)),
    CONSTRAINT evidence_object_postings_check1 CHECK (((valid_until_binding_sequence IS NULL) OR (valid_until_binding_sequence > valid_from_binding_sequence))),
    CONSTRAINT evidence_object_postings_evidence_sequence_check CHECK ((evidence_sequence >= 1)),
    CONSTRAINT evidence_object_postings_mention_start_check CHECK ((mention_start >= 0)),
    CONSTRAINT evidence_object_postings_valid_from_binding_sequence_check CHECK ((valid_from_binding_sequence >= 1))
);


--
-- Name: TABLE evidence_object_postings; Type: COMMENT; Schema: objects; Owner: -
--

COMMENT ON TABLE objects.evidence_object_postings IS 'Rebuildable temporal Object-to-Evidence candidate index; canonical Evidence and binding decisions remain authoritative';


--
-- Name: identity_alias_support; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.identity_alias_support (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    normalized_alias text NOT NULL,
    evidence_ids text[] NOT NULL,
    CONSTRAINT identity_alias_support_evidence_ids_check CHECK ((cardinality(evidence_ids) > 0))
);


--
-- Name: identity_definition_support; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.identity_definition_support (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    evidence_ids text[] NOT NULL,
    CONSTRAINT identity_definition_support_evidence_ids_check CHECK ((cardinality(evidence_ids) > 0))
);


--
-- Name: identity_invalidations; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.identity_invalidations (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    request_digest text NOT NULL,
    affected_evidence_ids text[] NOT NULL
);


--
-- Name: identity_reference_support; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.identity_reference_support (
    tenant_id text NOT NULL,
    source_reference_id text NOT NULL,
    evidence_ids text[] NOT NULL,
    CONSTRAINT identity_reference_support_evidence_ids_check CHECK ((cardinality(evidence_ids) > 0))
);


--
-- Name: identity_runs; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.identity_runs (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    request_digest text NOT NULL,
    request_json jsonb NOT NULL,
    output_json jsonb,
    result_json jsonb,
    status text NOT NULL,
    error_type text,
    support_ids text[] DEFAULT '{}'::text[] NOT NULL,
    CONSTRAINT identity_runs_status_check CHECK ((status = ANY (ARRAY['prepared'::text, 'completed'::text, 'failed'::text, 'invalidated'::text])))
);


--
-- Name: object_aliases; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.object_aliases (
    tenant_id text NOT NULL,
    alias_id text NOT NULL,
    object_id text NOT NULL,
    alias text NOT NULL,
    normalized_alias text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_registry_version bigint NOT NULL,
    CONSTRAINT object_aliases_alias_check CHECK ((length(btrim(alias)) > 0)),
    CONSTRAINT object_aliases_created_registry_version_check CHECK ((created_registry_version >= 1)),
    CONSTRAINT object_aliases_normalized_alias_check CHECK ((length(normalized_alias) > 0))
);


--
-- Name: COLUMN object_aliases.created_registry_version; Type: COMMENT; Schema: objects; Owner: -
--

COMMENT ON COLUMN objects.object_aliases.created_registry_version IS 'Durable event version at which this alias first became visible';


--
-- Name: object_command_receipts; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.object_command_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL,
    command_kind text NOT NULL,
    request_digest character(64) NOT NULL,
    result_json jsonb NOT NULL,
    committed_at timestamp with time zone NOT NULL,
    CONSTRAINT object_command_receipts_command_id_check CHECK ((length(command_id) > 0)),
    CONSTRAINT object_command_receipts_command_kind_check CHECK ((command_kind = ANY (ARRAY['register'::text, 'add_alias'::text, 'add_source_reference'::text, 'bind_evidence'::text, 'merge_objects'::text])))
);


--
-- Name: object_merges; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.object_merges (
    tenant_id text NOT NULL,
    merge_id text NOT NULL,
    source_object_id text NOT NULL,
    target_object_id text NOT NULL,
    object_registry_version bigint NOT NULL,
    created_at timestamp with time zone NOT NULL,
    correction_support jsonb,
    CONSTRAINT object_merges_check CHECK ((source_object_id <> target_object_id)),
    CONSTRAINT object_merges_correction_support_check CHECK (((correction_support IS NULL) OR (jsonb_typeof(correction_support) = 'object'::text))),
    CONSTRAINT object_merges_merge_id_check CHECK ((length(merge_id) > 0)),
    CONSTRAINT object_merges_object_registry_version_check CHECK ((object_registry_version >= 1))
);


--
-- Name: TABLE object_merges; Type: COMMENT; Schema: objects; Owner: -
--

COMMENT ON TABLE objects.object_merges IS 'Append-only identity lineage; primitive Objects and historical bindings are never rewritten';


--
-- Name: object_outbox; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.object_outbox (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    event_kind text NOT NULL,
    object_id text,
    binding_id text,
    object_registry_version bigint NOT NULL,
    binding_sequence bigint NOT NULL,
    status text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    lease_until timestamp with time zone,
    claimed_by text,
    published_at timestamp with time zone,
    merge_id text,
    CONSTRAINT object_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT object_outbox_binding_sequence_check CHECK ((binding_sequence >= 0)),
    CONSTRAINT object_outbox_check CHECK ((((event_kind = ANY (ARRAY['binding_decided'::text, 'binding_corrected'::text])) AND (binding_id IS NOT NULL)) OR ((event_kind <> ALL (ARRAY['binding_decided'::text, 'binding_corrected'::text])) AND (object_id IS NOT NULL)))),
    CONSTRAINT object_outbox_check1 CHECK ((((status = 'processing'::text) AND (lease_until IS NOT NULL) AND (claimed_by IS NOT NULL)) OR ((status <> 'processing'::text) AND (lease_until IS NULL) AND (claimed_by IS NULL)))),
    CONSTRAINT object_outbox_check2 CHECK ((((status = 'published'::text) AND (published_at IS NOT NULL)) OR ((status <> 'published'::text) AND (published_at IS NULL)))),
    CONSTRAINT object_outbox_check3 CHECK ((((event_kind = 'object_merged'::text) AND (merge_id IS NOT NULL)) OR ((event_kind <> 'object_merged'::text) AND (merge_id IS NULL)))),
    CONSTRAINT object_outbox_event_kind_check CHECK ((event_kind = ANY (ARRAY['object_registered'::text, 'alias_added'::text, 'source_reference_added'::text, 'binding_decided'::text, 'binding_corrected'::text, 'object_merged'::text]))),
    CONSTRAINT object_outbox_object_registry_version_check CHECK ((object_registry_version >= 0)),
    CONSTRAINT object_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'published'::text])))
);


--
-- Name: object_source_refs; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.object_source_refs (
    tenant_id text NOT NULL,
    source_reference_id text NOT NULL,
    object_id text NOT NULL,
    source_instance_id text NOT NULL,
    reference_namespace text NOT NULL,
    reference_value text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_registry_version bigint NOT NULL,
    CONSTRAINT object_source_refs_created_registry_version_check CHECK ((created_registry_version >= 1)),
    CONSTRAINT object_source_refs_reference_namespace_check CHECK ((length(reference_namespace) > 0)),
    CONSTRAINT object_source_refs_reference_value_check CHECK ((length(reference_value) > 0))
);


--
-- Name: COLUMN object_source_refs.created_registry_version; Type: COMMENT; Schema: objects; Owner: -
--

COMMENT ON COLUMN objects.object_source_refs.created_registry_version IS 'Durable event version at which this source reference first became visible';


--
-- Name: objects; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.objects (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    object_kind text NOT NULL,
    canonical_name text NOT NULL,
    normalized_name text NOT NULL,
    object_version bigint NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_registry_version bigint NOT NULL,
    CONSTRAINT objects_canonical_name_check CHECK ((length(btrim(canonical_name)) > 0)),
    CONSTRAINT objects_created_registry_version_check CHECK ((created_registry_version >= 1)),
    CONSTRAINT objects_normalized_name_check CHECK ((length(normalized_name) > 0)),
    CONSTRAINT objects_object_kind_check CHECK ((object_kind = ANY (ARRAY['person'::text, 'organization'::text, 'project'::text, 'system'::text, 'document'::text, 'other'::text]))),
    CONSTRAINT objects_object_version_check CHECK ((object_version >= 1))
);


--
-- Name: COLUMN objects.created_registry_version; Type: COMMENT; Schema: objects; Owner: -
--

COMMENT ON COLUMN objects.objects.created_registry_version IS 'Identity-definition cutoff at which this Object first became visible';


--
-- Name: registry_versions; Type: TABLE; Schema: objects; Owner: -
--

CREATE TABLE objects.registry_versions (
    tenant_id text NOT NULL,
    last_object_version bigint NOT NULL,
    CONSTRAINT registry_versions_last_object_version_check CHECK ((last_object_version >= 0))
);


--
-- Name: embedding_generations; Type: TABLE; Schema: retrieval; Owner: -
--

CREATE TABLE retrieval.embedding_generations (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    model_id text NOT NULL,
    model_digest character(64) NOT NULL,
    dimensions integer NOT NULL,
    status text NOT NULL,
    indexed_semantic_version bigint DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    activated_at timestamp with time zone,
    indexed_evidence_sequence bigint DEFAULT 0 NOT NULL,
    CONSTRAINT embedding_generations_check CHECK (((status <> 'active'::text) OR (activated_at IS NOT NULL))),
    CONSTRAINT embedding_generations_dimensions_check CHECK ((dimensions = 512)),
    CONSTRAINT embedding_generations_generation_id_check CHECK ((length(btrim(generation_id)) > 0)),
    CONSTRAINT embedding_generations_indexed_evidence_sequence_check CHECK ((indexed_evidence_sequence >= 0)),
    CONSTRAINT embedding_generations_indexed_semantic_version_check CHECK ((indexed_semantic_version >= 0)),
    CONSTRAINT embedding_generations_model_digest_check CHECK ((model_digest ~ '^[a-f0-9]{64}$'::text)),
    CONSTRAINT embedding_generations_model_id_check CHECK ((length(btrim(model_id)) > 0)),
    CONSTRAINT embedding_generations_status_check CHECK ((status = ANY (ARRAY['building'::text, 'active'::text, 'retiring'::text])))
);


--
-- Name: TABLE embedding_generations; Type: COMMENT; Schema: retrieval; Owner: -
--

COMMENT ON TABLE retrieval.embedding_generations IS 'Immutable embedding configuration and indexed cutoff used to pin reproducible retrieval';


--
-- Name: evidence_embeddings; Type: TABLE; Schema: retrieval; Owner: -
--

CREATE TABLE retrieval.evidence_embeddings (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    evidence_id text NOT NULL,
    content_digest character(64) NOT NULL,
    evidence_sequence bigint NOT NULL,
    embedding public.vector(512) NOT NULL,
    embedded_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT evidence_embeddings_content_digest_check CHECK ((content_digest ~ '^[a-f0-9]{64}$'::text)),
    CONSTRAINT evidence_embeddings_evidence_sequence_check CHECK ((evidence_sequence >= 1))
);


--
-- Name: TABLE evidence_embeddings; Type: COMMENT; Schema: retrieval; Owner: -
--

COMMENT ON TABLE retrieval.evidence_embeddings IS 'Rebuildable Evidence content vectors; rows are candidates, never canonical truth';


--
-- Name: proposition_embeddings; Type: TABLE; Schema: retrieval; Owner: -
--

CREATE TABLE retrieval.proposition_embeddings (
    tenant_id text NOT NULL,
    generation_id text NOT NULL,
    proposition_id text NOT NULL,
    meaning_digest character(64) NOT NULL,
    created_semantic_version bigint NOT NULL,
    embedding public.vector(512) NOT NULL,
    embedded_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT proposition_embeddings_created_semantic_version_check CHECK ((created_semantic_version >= 1)),
    CONSTRAINT proposition_embeddings_meaning_digest_check CHECK ((meaning_digest ~ '^[a-f0-9]{64}$'::text))
);


--
-- Name: TABLE proposition_embeddings; Type: COMMENT; Schema: retrieval; Owner: -
--

COMMENT ON TABLE retrieval.proposition_embeddings IS 'Rebuildable Proposition meaning vectors; rows are candidates, never canonical truth';


--
-- Name: state_discovery_results; Type: TABLE; Schema: retrieval; Owner: -
--

CREATE TABLE retrieval.state_discovery_results (
    tenant_id text NOT NULL,
    request_digest text NOT NULL,
    result_json jsonb NOT NULL
);


--
-- Name: state_text_embeddings; Type: TABLE; Schema: retrieval; Owner: -
--

CREATE TABLE retrieval.state_text_embeddings (
    tenant_id text NOT NULL,
    model_digest text NOT NULL,
    text_digest text NOT NULL,
    embedding double precision[] NOT NULL,
    CONSTRAINT state_text_embeddings_embedding_check CHECK ((cardinality(embedding) = 512))
);


--
-- Name: attempts; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.attempts (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    attempt_number integer NOT NULL,
    attempt_id text NOT NULL,
    request_digest character(64) NOT NULL,
    status text NOT NULL,
    response_json jsonb,
    response_digest character(64),
    error_code text,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    repair_journal jsonb,
    CONSTRAINT attempts_attempt_id_check CHECK ((length(attempt_id) > 0)),
    CONSTRAINT attempts_attempt_number_check CHECK ((attempt_number >= 1)),
    CONSTRAINT attempts_check CHECK ((((status = 'inflight'::text) AND (response_json IS NULL) AND (response_digest IS NULL) AND (completed_at IS NULL)) OR ((status = 'completed'::text) AND (response_json IS NOT NULL) AND (response_digest IS NOT NULL) AND (completed_at IS NOT NULL)) OR ((status = 'failed'::text) AND (response_json IS NULL) AND (response_digest IS NULL) AND (completed_at IS NOT NULL) AND (error_code IS NOT NULL)))),
    CONSTRAINT attempts_status_check CHECK ((status = ANY (ARRAY['inflight'::text, 'completed'::text, 'failed'::text]))),
    CONSTRAINT learning_reference_repair_journal_shape CHECK (((repair_journal IS NULL) OR ((jsonb_typeof(repair_journal) = 'object'::text) AND ((repair_journal ->> 'version'::text) = '1'::text) AND ((repair_journal ->> 'status'::text) = ANY (ARRAY['pending'::text, 'inflight'::text, 'completed'::text, 'failed'::text])) AND (repair_journal ? 'request_json'::text) AND (repair_journal ? 'request_digest'::text))))
);


--
-- Name: TABLE attempts; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.attempts IS 'Strict provider responses or redacted error codes only; never private chain-of-thought';


--
-- Name: background_learning_jobs; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.background_learning_jobs (
    tenant_id text NOT NULL,
    access_scope_digest text NOT NULL,
    principal_digest text NOT NULL,
    job_id text NOT NULL,
    batch_ids text[] NOT NULL,
    through_batch_count bigint NOT NULL,
    observed_through_sequence bigint NOT NULL,
    snapshot jsonb NOT NULL,
    status text NOT NULL,
    result jsonb,
    created_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    fallback_owner_object_id text,
    CONSTRAINT background_learning_jobs_check CHECK ((((status = 'running'::text) AND (completed_at IS NULL) AND (result IS NULL)) OR ((status = ANY (ARRAY['completed'::text, 'failed'::text])) AND (completed_at IS NOT NULL) AND (result IS NOT NULL)))),
    CONSTRAINT background_learning_jobs_observed_through_sequence_check CHECK ((observed_through_sequence >= 0)),
    CONSTRAINT background_learning_jobs_status_check CHECK ((status = ANY (ARRAY['running'::text, 'completed'::text, 'failed'::text]))),
    CONSTRAINT background_learning_jobs_through_batch_count_check CHECK ((through_batch_count >= 5))
);


--
-- Name: investigation_seed_evidence; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.investigation_seed_evidence (
    tenant_id text NOT NULL,
    investigation_id text NOT NULL,
    evidence_id text NOT NULL,
    evidence_sequence bigint NOT NULL,
    CONSTRAINT investigation_seed_evidence_evidence_sequence_check CHECK ((evidence_sequence >= 1))
);


--
-- Name: TABLE investigation_seed_evidence; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.investigation_seed_evidence IS 'Operational opening receipts only; never canonical Proposition basis';


--
-- Name: investigations; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.investigations (
    tenant_id text NOT NULL,
    investigation_id text NOT NULL,
    question text NOT NULL,
    normalized_question text NOT NULL,
    status text NOT NULL,
    access_compartments text[] DEFAULT '{}'::text[] NOT NULL,
    created_by_run text NOT NULL,
    creation_ordinal integer NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_evidence_sequence bigint NOT NULL,
    last_matched_evidence_sequence bigint NOT NULL,
    last_evaluated_evidence_sequence bigint NOT NULL,
    expires_after_evidence_sequence bigint NOT NULL,
    closed_by_run text,
    closed_at timestamp with time zone,
    close_reason text,
    last_effect_run text,
    last_effect_ordinal integer,
    last_effect_disposition text,
    last_effect_digest text,
    search_document tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, normalized_question)) STORED,
    frontier_contract_version smallint DEFAULT 1 NOT NULL,
    materiality text,
    resolution_need text,
    focus_object_ids text[] DEFAULT '{}'::text[] NOT NULL,
    working_state text,
    next_needed text,
    state_evidence_ids text[] DEFAULT '{}'::text[] NOT NULL,
    progress_count integer DEFAULT 0 NOT NULL,
    no_progress_count integer DEFAULT 0 NOT NULL,
    last_progress_evidence_sequence bigint,
    resolution_search_document tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, COALESCE(resolution_need, ''::text))) STORED,
    close_durability text,
    represented_by_proposition_id text,
    state_access_compartments text[] DEFAULT '{}'::text[] NOT NULL,
    CONSTRAINT investigations_check CHECK ((((status = 'open'::text) AND (closed_by_run IS NULL) AND (closed_at IS NULL) AND (close_reason IS NULL)) OR ((status <> 'open'::text) AND (closed_by_run IS NOT NULL) AND (closed_at IS NOT NULL) AND (close_reason IS NOT NULL)))),
    CONSTRAINT investigations_check1 CHECK ((((last_effect_run IS NULL) AND (last_effect_ordinal IS NULL) AND (last_effect_disposition IS NULL) AND (last_effect_digest IS NULL)) OR ((last_effect_run IS NOT NULL) AND (last_effect_ordinal IS NOT NULL) AND (last_effect_disposition IS NOT NULL) AND (last_effect_digest IS NOT NULL)))),
    CONSTRAINT investigations_close_durability_check CHECK ((close_durability = ANY (ARRAY['local_only'::text, 'reusable_structure'::text]))),
    CONSTRAINT investigations_created_evidence_sequence_check CHECK ((created_evidence_sequence >= 1)),
    CONSTRAINT investigations_creation_ordinal_check CHECK ((creation_ordinal >= 1)),
    CONSTRAINT investigations_expires_after_evidence_sequence_check CHECK ((expires_after_evidence_sequence >= 1)),
    CONSTRAINT investigations_frontier_contract_version_check CHECK ((frontier_contract_version = ANY (ARRAY[1, 2]))),
    CONSTRAINT investigations_investigation_id_check CHECK ((length(investigation_id) > 0)),
    CONSTRAINT investigations_last_effect_digest_check CHECK ((last_effect_digest ~ '^[a-f0-9]{64}$'::text)),
    CONSTRAINT investigations_last_effect_disposition_check CHECK ((last_effect_disposition = ANY (ARRAY['keep_open'::text, 'resolved'::text, 'rejected'::text]))),
    CONSTRAINT investigations_last_effect_ordinal_check CHECK ((last_effect_ordinal >= 1)),
    CONSTRAINT investigations_last_evaluated_evidence_sequence_check CHECK ((last_evaluated_evidence_sequence >= 1)),
    CONSTRAINT investigations_last_matched_evidence_sequence_check CHECK ((last_matched_evidence_sequence >= 1)),
    CONSTRAINT investigations_last_progress_evidence_sequence_check CHECK ((last_progress_evidence_sequence >= 1)),
    CONSTRAINT investigations_no_progress_count_check CHECK ((no_progress_count >= 0)),
    CONSTRAINT investigations_normalized_question_check CHECK ((length(normalized_question) > 0)),
    CONSTRAINT investigations_progress_count_check CHECK ((progress_count >= 0)),
    CONSTRAINT investigations_question_check CHECK (((length(btrim(question)) >= 1) AND (length(btrim(question)) <= 1000))),
    CONSTRAINT investigations_status_check CHECK ((status = ANY (ARRAY['open'::text, 'resolved'::text, 'rejected'::text, 'expired'::text]))),
    CONSTRAINT semantic_investigations_settlement_representation CHECK (((represented_by_proposition_id IS NULL) OR (close_durability = 'reusable_structure'::text))),
    CONSTRAINT semantic_investigations_settlement_status CHECK (((status = 'resolved'::text) OR ((close_durability IS NULL) AND (represented_by_proposition_id IS NULL)))),
    CONSTRAINT semantic_investigations_v2_complete CHECK (((frontier_contract_version = 1) OR (((length(btrim(materiality)) >= 1) AND (length(btrim(materiality)) <= 1000)) AND ((length(btrim(resolution_need)) >= 1) AND (length(btrim(resolution_need)) <= 2000)) AND (cardinality(focus_object_ids) >= 1)))),
    CONSTRAINT semantic_investigations_working_state_complete CHECK ((((working_state IS NULL) AND (next_needed IS NULL)) OR (((length(btrim(working_state)) >= 1) AND (length(btrim(working_state)) <= 2000)) AND ((length(btrim(next_needed)) >= 1) AND (length(btrim(next_needed)) <= 2000)))))
);


--
-- Name: TABLE investigations; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.investigations IS 'Access-controlled noncanonical questions activated by future Evidence';


--
-- Name: COLUMN investigations.question; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.question IS 'Stable unresolved question, limited to 1000 characters; analysis and resolution need remain separate';


--
-- Name: COLUMN investigations.frontier_contract_version; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.frontier_contract_version IS 'Version 2 requires materiality, resolution need and trusted focus Objects';


--
-- Name: COLUMN investigations.working_state; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.working_state IS 'Noncanonical provisional case summary; never Proposition or answer authority';


--
-- Name: COLUMN investigations.state_evidence_ids; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.state_evidence_ids IS 'Visible Evidence references used to justify the current noncanonical working state';


--
-- Name: COLUMN investigations.close_durability; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.close_durability IS 'Trusted resolution classification; null on historical resolution rows';


--
-- Name: COLUMN investigations.represented_by_proposition_id; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.represented_by_proposition_id IS 'Optional current Proposition representing a reusable resolved structure';


--
-- Name: COLUMN investigations.state_access_compartments; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.investigations.state_access_compartments IS 'Monotonic restrictions derived from continuation and settlement Evidence; combined with immutable opening access on every principal-facing read';


--
-- Name: learning_batches; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.learning_batches (
    tenant_id text NOT NULL,
    learning_run_id text NOT NULL,
    learning_scope text NOT NULL,
    access_scope_digest character(64) NOT NULL,
    from_learning_sequence bigint NOT NULL,
    through_learning_sequence bigint NOT NULL,
    trigger_entry_version_ids text[] NOT NULL,
    request_digest character(64) NOT NULL,
    model_request jsonb,
    status text NOT NULL,
    provider_calls integer DEFAULT 0 NOT NULL,
    model_response jsonb,
    model_response_digest character(64),
    state_transition jsonb,
    state_transition_digest character(64),
    terminal_outcome jsonb,
    error_code text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    contract_version text DEFAULT 'learning-runtime-v2'::text NOT NULL,
    CONSTRAINT learning_batches_check CHECK ((through_learning_sequence >= from_learning_sequence)),
    CONSTRAINT learning_batches_check1 CHECK ((((status = 'model_inflight'::text) AND (provider_calls = 1) AND (model_response IS NULL)) OR ((status = 'model_completed'::text) AND (provider_calls = 1) AND (model_response IS NOT NULL) AND (model_response_digest IS NOT NULL)) OR ((status = 'completed'::text) AND (terminal_outcome IS NOT NULL)) OR ((status = 'failed'::text) AND (error_code IS NOT NULL)) OR ((status = 'claimed'::text) AND (provider_calls = 0) AND (model_response IS NULL)))),
    CONSTRAINT learning_batches_check2 CHECK (((state_transition IS NULL) = (state_transition_digest IS NULL))),
    CONSTRAINT learning_batches_contract_version_check CHECK ((contract_version = ANY (ARRAY['learning-runtime-v2'::text, 'scientific-learning-v3'::text, 'scientific-learning-v4'::text, 'scientific-learning-v5'::text, 'scientific-learning-v6'::text, 'scientific-learning-v7'::text, 'scientific-learning-v8'::text, 'scientific-learning-v9'::text, 'scientific-learning-v10'::text, 'scientific-learning-v11'::text, 'scientific-learning-v12'::text, 'scientific-learning-v13'::text, 'scientific-learning-v14'::text, 'scientific-learning-v15'::text, 'scientific-learning-v16'::text, 'scientific-learning-v17'::text, 'scientific-learning-v18'::text]))),
    CONSTRAINT learning_batches_from_learning_sequence_check CHECK ((from_learning_sequence >= 0)),
    CONSTRAINT learning_batches_learning_run_id_check CHECK ((length(learning_run_id) > 0)),
    CONSTRAINT learning_batches_learning_scope_check CHECK ((length(learning_scope) > 0)),
    CONSTRAINT learning_batches_provider_calls_check CHECK (((provider_calls >= 0) AND (provider_calls <= 1))),
    CONSTRAINT learning_batches_status_check CHECK ((status = ANY (ARRAY['claimed'::text, 'model_inflight'::text, 'model_completed'::text, 'completed'::text, 'failed'::text])))
);


--
-- Name: TABLE learning_batches; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.learning_batches IS 'Exact frozen Learning membership and at-most-one provider attempt for explicit execution';


--
-- Name: COLUMN learning_batches.contract_version; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS 'v2 fixed-cohort history or versioned scientific Learning contract';


--
-- Name: learning_checkpoints; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.learning_checkpoints (
    tenant_id text NOT NULL,
    learning_scope text NOT NULL,
    access_scope_digest character(64) NOT NULL,
    last_processed_learning_sequence bigint DEFAULT 0 NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT learning_checkpoints_last_processed_learning_sequence_check CHECK ((last_processed_learning_sequence >= 0)),
    CONSTRAINT learning_checkpoints_learning_scope_check CHECK ((length(learning_scope) > 0))
);


--
-- Name: TABLE learning_checkpoints; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.learning_checkpoints IS 'Monotonic per-scope cursor over meaning-changing State-entry transitions';


--
-- Name: learning_seeds; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.learning_seeds (
    tenant_id text NOT NULL,
    seed_id text NOT NULL,
    learning_run_id text NOT NULL,
    learning_scope text NOT NULL,
    access_scope_digest character(64) NOT NULL,
    seed_ordinal integer NOT NULL,
    seed_digest character(64) NOT NULL,
    seed_json jsonb NOT NULL,
    status text NOT NULL,
    semantic_run_id text,
    terminal_outcome jsonb,
    error_code text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    state_transition jsonb,
    state_transition_digest character(64),
    CONSTRAINT learning_seed_transition_pair CHECK (((state_transition IS NULL) = (state_transition_digest IS NULL))),
    CONSTRAINT learning_seeds_check CHECK (((status = 'completed'::text) = (terminal_outcome IS NOT NULL))),
    CONSTRAINT learning_seeds_check1 CHECK (((status = 'failed'::text) = (error_code IS NOT NULL))),
    CONSTRAINT learning_seeds_learning_scope_check CHECK ((length(learning_scope) > 0)),
    CONSTRAINT learning_seeds_seed_id_check CHECK ((length(seed_id) > 0)),
    CONSTRAINT learning_seeds_seed_ordinal_check CHECK (((seed_ordinal >= 1) AND (seed_ordinal <= 4))),
    CONSTRAINT learning_seeds_status_check CHECK ((status = ANY (ARRAY['queued'::text, 'testing'::text, 'completed'::text, 'failed'::text])))
);


--
-- Name: TABLE learning_seeds; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.learning_seeds IS 'Durable bounded hypotheses discovered from one scientific Learning frontier';


--
-- Name: COLUMN learning_seeds.state_transition; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.learning_seeds.state_transition IS 'Admitted transition frozen before State write and inquiry settlement; replay never recomputes it';


--
-- Name: object_local_state_effects; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.object_local_state_effects (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    effect_ordinal integer NOT NULL,
    effect_id text NOT NULL,
    object_id text NOT NULL,
    access_scope_digest character(64) NOT NULL,
    state_version bigint NOT NULL,
    prior_state_version bigint NOT NULL,
    object_version bigint NOT NULL,
    summary text,
    supporting_evidence_ids text[] NOT NULL,
    prior_effect_digest character(64),
    effect_digest character(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    formation_context jsonb,
    formation_context_digest character(64),
    state_contract_version integer DEFAULT 1 NOT NULL,
    active_entry_version_ids text[],
    active_entry_set_digest character(64),
    CONSTRAINT object_local_state_contract_shape CHECK ((((state_contract_version = 1) AND (summary IS NOT NULL) AND (length(btrim(summary)) > 0) AND (active_entry_version_ids IS NULL) AND (active_entry_set_digest IS NULL)) OR ((state_contract_version = 2) AND (summary IS NULL) AND (active_entry_version_ids IS NOT NULL) AND (active_entry_set_digest IS NOT NULL)))),
    CONSTRAINT object_local_state_effects_check CHECK (((prior_state_version = 0) = (prior_effect_digest IS NULL))),
    CONSTRAINT object_local_state_effects_check1 CHECK ((state_version = (prior_state_version + 1))),
    CONSTRAINT object_local_state_effects_effect_id_check CHECK ((length(effect_id) > 0)),
    CONSTRAINT object_local_state_effects_effect_ordinal_check CHECK ((effect_ordinal >= 1)),
    CONSTRAINT object_local_state_effects_object_version_check CHECK ((object_version >= 1)),
    CONSTRAINT object_local_state_effects_prior_state_version_check CHECK ((prior_state_version >= 0)),
    CONSTRAINT object_local_state_effects_state_contract_version_check CHECK ((state_contract_version = ANY (ARRAY[1, 2]))),
    CONSTRAINT object_local_state_effects_state_version_check CHECK ((state_version >= 1)),
    CONSTRAINT object_local_state_effects_supporting_evidence_ids_check CHECK ((cardinality(supporting_evidence_ids) >= 1)),
    CONSTRAINT object_local_state_formation_context_object CHECK (((formation_context IS NULL) OR (jsonb_typeof(formation_context) = 'object'::text))),
    CONSTRAINT object_local_state_formation_context_pair CHECK (((formation_context IS NULL) = (formation_context_digest IS NULL)))
);


--
-- Name: TABLE object_local_state_effects; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.object_local_state_effects IS 'Noncanonical full-replacement Object state used to orient later Semantic turns; canonical claims still require Evidence';


--
-- Name: COLUMN object_local_state_effects.formation_context; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_effects.formation_context IS 'Role-separated, model-visible inputs used to form this noncanonical Object state version';


--
-- Name: COLUMN object_local_state_effects.formation_context_digest; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_effects.formation_context_digest IS 'Digest of the exact formation_context payload; historical pre-lineage rows remain null';


--
-- Name: COLUMN object_local_state_effects.active_entry_version_ids; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_effects.active_entry_version_ids IS 'Complete ordered membership of the active State-entry versions after this effect';


--
-- Name: object_local_state_entry_support_edges; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.object_local_state_entry_support_edges (
    tenant_id text NOT NULL,
    support_edge_id text NOT NULL,
    entry_version_id text NOT NULL,
    evidence_id text NOT NULL,
    semantic_run_id text NOT NULL,
    operation_ordinal integer NOT NULL,
    support_digest character(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT object_local_state_entry_support_edges_operation_ordinal_check CHECK ((operation_ordinal >= 1)),
    CONSTRAINT object_local_state_entry_support_edges_support_edge_id_check CHECK ((length(support_edge_id) > 0))
);


--
-- Name: TABLE object_local_state_entry_support_edges; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.object_local_state_entry_support_edges IS 'Optional corroboration attached to one exact active State entry version without creating a new State version';


--
-- Name: object_local_state_entry_versions; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.object_local_state_entry_versions (
    tenant_id text NOT NULL,
    entry_id text NOT NULL,
    entry_version bigint NOT NULL,
    entry_version_id text NOT NULL,
    object_id text NOT NULL,
    access_scope_digest character(64) NOT NULL,
    operation_ordinal integer NOT NULL,
    operation text NOT NULL,
    statement text,
    basis_evidence_ids text[] NOT NULL,
    grounded_object_ids text[] DEFAULT '{}'::text[] NOT NULL,
    predecessor_version_id text,
    close_disposition text,
    close_reason text,
    formation_effect_id text NOT NULL,
    entry_version_digest character(64) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    formation_mode text DEFAULT 'observed'::text NOT NULL,
    basis_state_entry_version_ids text[] DEFAULT '{}'::text[] NOT NULL,
    learning_receipt_digest character(64),
    learning_sequence bigint NOT NULL,
    dimension text,
    support_mode text DEFAULT 'replace'::text NOT NULL,
    lifecycle text,
    CONSTRAINT object_local_state_entry_formation_shape CHECK ((((formation_mode = 'observed'::text) AND (cardinality(basis_state_entry_version_ids) = 0) AND (learning_receipt_digest IS NULL)) OR ((formation_mode = 'synthesized'::text) AND ((cardinality(basis_state_entry_version_ids) >= 1) AND (cardinality(basis_state_entry_version_ids) <= 64)) AND (learning_receipt_digest IS NOT NULL)))),
    CONSTRAINT object_local_state_entry_support_mode_shape CHECK (((operation = 'revise'::text) OR (support_mode = 'replace'::text))),
    CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check CHECK (((cardinality(basis_evidence_ids) >= 1) AND (cardinality(basis_evidence_ids) <= 64))),
    CONSTRAINT object_local_state_entry_versions_check CHECK ((((operation = 'add'::text) AND (entry_version = 1) AND (statement IS NOT NULL) AND (predecessor_version_id IS NULL) AND (close_disposition IS NULL) AND (close_reason IS NULL)) OR ((operation = 'revise'::text) AND (entry_version >= 2) AND (statement IS NOT NULL) AND (predecessor_version_id IS NOT NULL) AND (close_disposition IS NULL) AND (close_reason IS NULL)) OR ((operation = 'close'::text) AND (entry_version >= 2) AND (statement IS NULL) AND (predecessor_version_id IS NOT NULL) AND (close_disposition IS NOT NULL) AND (close_reason IS NOT NULL)))),
    CONSTRAINT object_local_state_entry_versions_close_disposition_check CHECK ((close_disposition = ANY (ARRAY['resolved'::text, 'retracted'::text, 'no_longer_current'::text]))),
    CONSTRAINT object_local_state_entry_versions_close_reason_check CHECK (((close_reason IS NULL) OR ((length(btrim(close_reason)) > 0) AND (char_length(close_reason) <= 1000)))),
    CONSTRAINT object_local_state_entry_versions_dimension_check CHECK (((dimension IS NULL) OR ((length(btrim(dimension)) > 0) AND (char_length(dimension) <= 200)))),
    CONSTRAINT object_local_state_entry_versions_entry_id_check CHECK ((length(entry_id) > 0)),
    CONSTRAINT object_local_state_entry_versions_entry_version_check CHECK ((entry_version >= 1)),
    CONSTRAINT object_local_state_entry_versions_entry_version_id_check CHECK ((length(entry_version_id) > 0)),
    CONSTRAINT object_local_state_entry_versions_formation_mode_check CHECK ((formation_mode = ANY (ARRAY['observed'::text, 'synthesized'::text]))),
    CONSTRAINT object_local_state_entry_versions_lifecycle_check CHECK (((lifecycle IS NULL) OR (lifecycle = ANY (ARRAY['continuous'::text, 'episodic'::text])))),
    CONSTRAINT object_local_state_entry_versions_operation_check CHECK ((operation = ANY (ARRAY['add'::text, 'revise'::text, 'close'::text]))),
    CONSTRAINT object_local_state_entry_versions_operation_ordinal_check CHECK ((operation_ordinal >= 1)),
    CONSTRAINT object_local_state_entry_versions_statement_check CHECK (((statement IS NULL) OR ((length(btrim(statement)) > 0) AND (char_length(statement) <= 1980)))),
    CONSTRAINT object_local_state_entry_versions_support_mode_check CHECK ((support_mode = ANY (ARRAY['replace'::text, 'extend'::text])))
);


--
-- Name: TABLE object_local_state_entry_versions; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.object_local_state_entry_versions IS 'Append-only independently evidenced Object-local State entry revisions and closures';


--
-- Name: COLUMN object_local_state_entry_versions.statement; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.statement IS 'Compact current belief bounded to 1,980 characters; complete active Object State is bounded in trusted code';


--
-- Name: COLUMN object_local_state_entry_versions.basis_evidence_ids; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.basis_evidence_ids IS 'Operation Evidence; an extending revision has a complete establishing closure of at most sixty-four Evidence items';


--
-- Name: COLUMN object_local_state_entry_versions.formation_mode; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.formation_mode IS 'Lifecycle authority for one State-entry lineage: observed normal-loop or synthesized learning-loop';


--
-- Name: COLUMN object_local_state_entry_versions.basis_state_entry_version_ids; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.basis_state_entry_version_ids IS 'Exact observed State-entry versions admitted as basis for synthesized meaning';


--
-- Name: COLUMN object_local_state_entry_versions.learning_receipt_digest; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.learning_receipt_digest IS 'Digest of the trusted shadow Learning receipt that admitted synthesized meaning';


--
-- Name: COLUMN object_local_state_entry_versions.learning_sequence; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.learning_sequence IS 'Global durable order used only for incremental Learning checkpoints';


--
-- Name: COLUMN object_local_state_entry_versions.dimension; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.dimension IS 'Immutable natural-language description of the Object-local question answered by this entry lineage';


--
-- Name: COLUMN object_local_state_entry_versions.support_mode; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.support_mode IS 'Whether a revision replaces predecessor support or extends its fused current belief';


--
-- Name: COLUMN object_local_state_entry_versions.lifecycle; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.lifecycle IS 'Immutable entry lineage lifecycle; NULL denotes historical continuous entries';


--
-- Name: object_local_state_entry_versions_learning_sequence_seq; Type: SEQUENCE; Schema: semantic_runs; Owner: -
--

ALTER TABLE semantic_runs.object_local_state_entry_versions ALTER COLUMN learning_sequence ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME semantic_runs.object_local_state_entry_versions_learning_sequence_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: runs; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.runs (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    mode text NOT NULL,
    request_digest character(64) NOT NULL,
    context_digest character(64) NOT NULL,
    config_digest character(64) NOT NULL,
    provider_id text NOT NULL,
    model_version text NOT NULL,
    prompt_version text NOT NULL,
    protocol_version text NOT NULL,
    retrieval_version text NOT NULL,
    visible_handles jsonb NOT NULL,
    status text NOT NULL,
    semantic_calls integer DEFAULT 0 NOT NULL,
    search_count integer DEFAULT 0 NOT NULL,
    repair_count integer DEFAULT 0 NOT NULL,
    terminal_outcome jsonb,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    lease_owner text,
    lease_generation bigint DEFAULT 0 NOT NULL,
    lease_until timestamp with time zone,
    investigation_context jsonb,
    object_state_context jsonb,
    CONSTRAINT runs_check CHECK (((status = 'completed'::text) = (terminal_outcome IS NOT NULL))),
    CONSTRAINT runs_lease_generation_check CHECK ((lease_generation >= 0)),
    CONSTRAINT runs_mode_check CHECK ((mode = ANY (ARRAY['assimilate'::text, 'reconcile'::text, 'question'::text, 'learning'::text]))),
    CONSTRAINT runs_model_version_check CHECK ((length(model_version) > 0)),
    CONSTRAINT runs_prompt_version_check CHECK ((length(prompt_version) > 0)),
    CONSTRAINT runs_protocol_version_check CHECK ((length(protocol_version) > 0)),
    CONSTRAINT runs_provider_id_check CHECK ((length(provider_id) > 0)),
    CONSTRAINT runs_repair_count_check CHECK ((repair_count >= 0)),
    CONSTRAINT runs_retrieval_version_check CHECK ((length(retrieval_version) > 0)),
    CONSTRAINT runs_search_count_check CHECK ((search_count >= 0)),
    CONSTRAINT runs_semantic_calls_check CHECK ((semantic_calls >= 0)),
    CONSTRAINT runs_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT runs_status_check CHECK ((status = ANY (ARRAY['active'::text, 'model_inflight'::text, 'completed'::text]))),
    CONSTRAINT semantic_run_lease_shape CHECK (((lease_owner IS NULL) = (lease_until IS NULL)))
);


--
-- Name: TABLE runs; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.runs IS 'Durable semantic state machine metadata and terminal acknowledgement receipt';


--
-- Name: COLUMN runs.mode; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.runs.mode IS 'Invocation owner: model-backed assimilate/reconcile/question or provider-free trusted learning';


--
-- Name: COLUMN runs.lease_generation; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.runs.lease_generation IS 'Monotonic fence rejecting writes from expired or superseded coordinators';


--
-- Name: COLUMN runs.investigation_context; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.runs.investigation_context IS 'Frozen run-local frontier activation used for deterministic replay';


--
-- Name: COLUMN runs.object_state_context; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.runs.object_state_context IS 'Frozen trusted Object-state targets and summaries used to reconstruct a Semantic turn';


--
-- Name: searches; Type: TABLE; Schema: semantic_runs; Owner: -
--

CREATE TABLE semantic_runs.searches (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    search_ordinal integer NOT NULL,
    attempt_number integer NOT NULL,
    request_json jsonb NOT NULL,
    request_digest character(64) NOT NULL,
    result_digest character(64) NOT NULL,
    result_summary jsonb NOT NULL,
    completed_at timestamp with time zone NOT NULL,
    replay_payload_version integer,
    replay_payload jsonb,
    tool_result_digest character(64),
    elapsed_milliseconds integer,
    CONSTRAINT searches_attempt_number_check CHECK ((attempt_number >= 1)),
    CONSTRAINT searches_replay_payload_shape CHECK ((((replay_payload_version IS NULL) AND (replay_payload IS NULL) AND (tool_result_digest IS NULL) AND (elapsed_milliseconds IS NULL)) OR ((replay_payload_version = 1) AND (replay_payload IS NOT NULL) AND (tool_result_digest IS NOT NULL) AND (elapsed_milliseconds IS NOT NULL) AND (elapsed_milliseconds >= 0)))),
    CONSTRAINT searches_search_ordinal_check CHECK ((search_ordinal >= 1))
);


--
-- Name: TABLE searches; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON TABLE semantic_runs.searches IS 'Search request plus content-redacted result receipt for deterministic recovery';


--
-- Name: COLUMN searches.replay_payload; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.searches.replay_payload IS 'Content-free canonical reference recipe for exact access-checked inline Search replay';


--
-- Name: COLUMN searches.tool_result_digest; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.searches.tool_result_digest IS 'Digest of the compact model-visible inline Search result';


--
-- Name: COLUMN searches.elapsed_milliseconds; Type: COMMENT; Schema: semantic_runs; Owner: -
--

COMMENT ON COLUMN semantic_runs.searches.elapsed_milliseconds IS 'Elapsed time of the trusted Search execution, excluding provider reasoning';


--
-- Name: attempts; Type: TABLE; Schema: workflow_assimilation; Owner: -
--

CREATE TABLE workflow_assimilation.attempts (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    attempt_number integer NOT NULL,
    semantic_run_id text NOT NULL,
    status text NOT NULL,
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT attempts_attempt_number_check CHECK ((attempt_number >= 1)),
    CONSTRAINT attempts_check CHECK ((((status = 'running'::text) AND (outcome IS NULL) AND (error_code IS NULL) AND (finished_at IS NULL)) OR ((status = 'retryable'::text) AND (finished_at IS NOT NULL) AND ((outcome IS NOT NULL) OR (error_code IS NOT NULL))) OR ((status = 'complete'::text) AND (outcome IS NOT NULL) AND (finished_at IS NOT NULL)) OR ((status = 'failed'::text) AND (finished_at IS NOT NULL) AND ((outcome IS NOT NULL) OR (error_code IS NOT NULL))))),
    CONSTRAINT attempts_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT attempts_status_check CHECK ((status = ANY (ARRAY['running'::text, 'retryable'::text, 'complete'::text, 'failed'::text])))
);


--
-- Name: TABLE attempts; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON TABLE workflow_assimilation.attempts IS 'Retry generations with the exact frozen Retrieval snapshot needed for crash replay';


--
-- Name: batch_attempts; Type: TABLE; Schema: workflow_assimilation; Owner: -
--

CREATE TABLE workflow_assimilation.batch_attempts (
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    attempt_number integer NOT NULL,
    semantic_run_id text NOT NULL,
    status text NOT NULL,
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT batch_attempts_attempt_number_check CHECK ((attempt_number >= 1)),
    CONSTRAINT batch_attempts_check CHECK ((((status = 'running'::text) AND (outcome IS NULL) AND (error_code IS NULL) AND (finished_at IS NULL)) OR ((status = 'retryable'::text) AND (finished_at IS NOT NULL) AND ((outcome IS NOT NULL) OR (error_code IS NOT NULL))) OR ((status = 'complete'::text) AND (outcome IS NOT NULL) AND (finished_at IS NOT NULL)) OR ((status = 'failed'::text) AND (finished_at IS NOT NULL) AND ((outcome IS NOT NULL) OR (error_code IS NOT NULL))))),
    CONSTRAINT batch_attempts_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT batch_attempts_status_check CHECK ((status = ANY (ARRAY['running'::text, 'retryable'::text, 'complete'::text, 'failed'::text])))
);


--
-- Name: TABLE batch_attempts; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON TABLE workflow_assimilation.batch_attempts IS 'Batch retry generations with their exact frozen Retrieval snapshot';


--
-- Name: batch_members; Type: TABLE; Schema: workflow_assimilation; Owner: -
--

CREATE TABLE workflow_assimilation.batch_members (
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    ordinal integer NOT NULL,
    event_id text NOT NULL,
    evidence_id text NOT NULL,
    event_digest character(64) NOT NULL,
    routed_at timestamp with time zone NOT NULL,
    CONSTRAINT batch_members_event_id_check CHECK ((length(event_id) > 0)),
    CONSTRAINT batch_members_evidence_id_check CHECK ((length(evidence_id) > 0)),
    CONSTRAINT batch_members_ordinal_check CHECK ((ordinal >= 1))
);


--
-- Name: TABLE batch_members; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON TABLE workflow_assimilation.batch_members IS 'Immutable routed Evidence membership fixed before Retrieval or model execution';


--
-- Name: batches; Type: TABLE; Schema: workflow_assimilation; Owner: -
--

CREATE TABLE workflow_assimilation.batches (
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    workflow_id text NOT NULL,
    policy_id text NOT NULL,
    target_size integer NOT NULL,
    member_digest character(64) NOT NULL,
    principal_digest character(64) NOT NULL,
    config_digest character(64) NOT NULL,
    status text NOT NULL,
    current_attempt integer NOT NULL,
    semantic_run_id text NOT NULL,
    terminal_outcome jsonb,
    last_error_code text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    CONSTRAINT batches_batch_id_check CHECK ((length(batch_id) > 0)),
    CONSTRAINT batches_check CHECK ((((status = 'complete'::text) AND (terminal_outcome IS NOT NULL) AND (completed_at IS NOT NULL)) OR ((status = 'failed'::text) AND (completed_at IS NOT NULL) AND ((terminal_outcome IS NOT NULL) OR (last_error_code IS NOT NULL))) OR ((status = ANY (ARRAY['running'::text, 'retryable'::text])) AND (terminal_outcome IS NULL) AND (completed_at IS NULL)))),
    CONSTRAINT batches_current_attempt_check CHECK ((current_attempt >= 1)),
    CONSTRAINT batches_policy_id_check CHECK ((length(policy_id) > 0)),
    CONSTRAINT batches_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT batches_status_check CHECK ((status = ANY (ARRAY['running'::text, 'retryable'::text, 'complete'::text, 'failed'::text]))),
    CONSTRAINT batches_target_size_check CHECK (((target_size >= 1) AND (target_size <= 100))),
    CONSTRAINT batches_workflow_id_check CHECK ((length(workflow_id) > 0))
);


--
-- Name: TABLE batches; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON TABLE workflow_assimilation.batches IS 'Durable ordered fixed-count assimilation transaction and terminal receipt';


--
-- Name: jobs; Type: TABLE; Schema: workflow_assimilation; Owner: -
--

CREATE TABLE workflow_assimilation.jobs (
    tenant_id text NOT NULL,
    event_id text NOT NULL,
    workflow_id text NOT NULL,
    evidence_id text NOT NULL,
    event_digest character(64) NOT NULL,
    principal_digest character(64) NOT NULL,
    config_digest character(64) NOT NULL,
    status text NOT NULL,
    current_attempt integer NOT NULL,
    semantic_run_id text NOT NULL,
    terminal_outcome jsonb,
    last_error_code text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    CONSTRAINT jobs_check CHECK ((((status = 'complete'::text) AND (terminal_outcome IS NOT NULL) AND (completed_at IS NOT NULL)) OR ((status = 'failed'::text) AND (completed_at IS NOT NULL) AND ((terminal_outcome IS NOT NULL) OR (last_error_code IS NOT NULL))) OR ((status = ANY (ARRAY['running'::text, 'retryable'::text])) AND (terminal_outcome IS NULL) AND (completed_at IS NULL)))),
    CONSTRAINT jobs_current_attempt_check CHECK ((current_attempt >= 1)),
    CONSTRAINT jobs_event_id_check CHECK ((length(event_id) > 0)),
    CONSTRAINT jobs_evidence_id_check CHECK ((length(evidence_id) > 0)),
    CONSTRAINT jobs_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT jobs_status_check CHECK ((status = ANY (ARRAY['running'::text, 'retryable'::text, 'complete'::text, 'failed'::text]))),
    CONSTRAINT jobs_workflow_id_check CHECK ((length(workflow_id) > 0))
);


--
-- Name: TABLE jobs; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON TABLE workflow_assimilation.jobs IS 'Durable outbox acknowledgement and terminal workflow receipt';


--
-- Name: tenant_leases; Type: TABLE; Schema: workflow_assimilation; Owner: -
--

CREATE TABLE workflow_assimilation.tenant_leases (
    tenant_id text NOT NULL,
    lease_owner text,
    lease_until timestamp with time zone,
    lease_generation bigint DEFAULT 0 NOT NULL,
    CONSTRAINT tenant_leases_check CHECK (((lease_owner IS NULL) = (lease_until IS NULL))),
    CONSTRAINT tenant_leases_lease_generation_check CHECK ((lease_generation >= 0))
);


--
-- Name: TABLE tenant_leases; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON TABLE workflow_assimilation.tenant_leases IS 'Session-free fencing that serializes assimilation batches within one tenant';


--
-- Name: admission_attempts; Type: TABLE; Schema: workflow_reconciliation; Owner: -
--

CREATE TABLE workflow_reconciliation.admission_attempts (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    generation integer NOT NULL,
    attempt_number integer NOT NULL,
    semantic_run_id text NOT NULL,
    status text NOT NULL,
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT admission_attempts_attempt_number_check CHECK ((attempt_number >= 1)),
    CONSTRAINT admission_attempts_check CHECK ((((status = 'running'::text) AND (outcome IS NULL) AND (error_code IS NULL) AND (finished_at IS NULL)) OR ((status = 'retryable'::text) AND (error_code IS NOT NULL) AND (finished_at IS NOT NULL)) OR ((status = 'settled'::text) AND (outcome IS NOT NULL) AND (error_code IS NULL) AND (finished_at IS NOT NULL)) OR ((status = 'failed'::text) AND (error_code IS NOT NULL) AND (finished_at IS NOT NULL)))),
    CONSTRAINT admission_attempts_generation_check CHECK ((generation >= 1)),
    CONSTRAINT admission_attempts_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT admission_attempts_status_check CHECK ((status = ANY (ARRAY['running'::text, 'retryable'::text, 'settled'::text, 'failed'::text])))
);


--
-- Name: TABLE admission_attempts; Type: COMMENT; Schema: workflow_reconciliation; Owner: -
--

COMMENT ON TABLE workflow_reconciliation.admission_attempts IS 'Frozen Retrieval snapshots and outcomes for source-head admission units';


--
-- Name: admissions; Type: TABLE; Schema: workflow_reconciliation; Owner: -
--

CREATE TABLE workflow_reconciliation.admissions (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    generation integer NOT NULL,
    status text NOT NULL,
    current_attempt integer DEFAULT 0 NOT NULL,
    lease_until timestamp with time zone,
    claimed_by text,
    last_outcome jsonb,
    last_error_code text,
    updated_at timestamp with time zone NOT NULL,
    settled_at timestamp with time zone,
    CONSTRAINT admissions_check CHECK ((((status = 'running'::text) AND (lease_until IS NOT NULL) AND (claimed_by IS NOT NULL)) OR ((status <> 'running'::text) AND (lease_until IS NULL) AND (claimed_by IS NULL)))),
    CONSTRAINT admissions_check1 CHECK ((((status = 'settled'::text) AND (settled_at IS NOT NULL) AND (last_outcome IS NOT NULL) AND (last_error_code IS NULL)) OR ((status = ANY (ARRAY['failed'::text, 'superseded'::text])) AND (settled_at IS NULL) AND (last_error_code IS NOT NULL)) OR ((status = ANY (ARRAY['pending'::text, 'running'::text])) AND (settled_at IS NULL) AND (last_outcome IS NULL) AND (last_error_code IS NULL)))),
    CONSTRAINT admissions_current_attempt_check CHECK ((current_attempt >= 0)),
    CONSTRAINT admissions_generation_check CHECK ((generation >= 1)),
    CONSTRAINT admissions_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'running'::text, 'settled'::text, 'failed'::text, 'superseded'::text])))
);


--
-- Name: TABLE admissions; Type: COMMENT; Schema: workflow_reconciliation; Owner: -
--

COMMENT ON TABLE workflow_reconciliation.admissions IS 'Mandatory newest-head admission units for source revisions with no direct target';


--
-- Name: attempts; Type: TABLE; Schema: workflow_reconciliation; Owner: -
--

CREATE TABLE workflow_reconciliation.attempts (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    impact_root_id text NOT NULL,
    attempt_number integer NOT NULL,
    generation integer NOT NULL,
    semantic_run_id text NOT NULL,
    status text NOT NULL,
    retrieval_snapshot jsonb,
    outcome jsonb,
    error_code text,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT attempts_attempt_number_check CHECK ((attempt_number >= 1)),
    CONSTRAINT attempts_check CHECK ((((status = 'running'::text) AND (outcome IS NULL) AND (error_code IS NULL) AND (finished_at IS NULL)) OR ((status = 'retryable'::text) AND (error_code IS NOT NULL) AND (finished_at IS NOT NULL)) OR ((status = 'settled'::text) AND (outcome IS NOT NULL) AND (error_code IS NULL) AND (finished_at IS NOT NULL)) OR ((status = 'failed'::text) AND (error_code IS NOT NULL) AND (finished_at IS NOT NULL)))),
    CONSTRAINT attempts_generation_check CHECK ((generation >= 1)),
    CONSTRAINT attempts_semantic_run_id_check CHECK ((length(semantic_run_id) > 0)),
    CONSTRAINT attempts_status_check CHECK ((status = ANY (ARRAY['running'::text, 'retryable'::text, 'settled'::text, 'failed'::text])))
);


--
-- Name: TABLE attempts; Type: COMMENT; Schema: workflow_reconciliation; Owner: -
--

COMMENT ON TABLE workflow_reconciliation.attempts IS 'Exact frozen Retrieval snapshots and terminal target-account receipts';


--
-- Name: scopes; Type: TABLE; Schema: workflow_reconciliation; Owner: -
--

CREATE TABLE workflow_reconciliation.scopes (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    trigger_kind text NOT NULL,
    subject_key text NOT NULL,
    old_head_evidence_id text,
    new_head_evidence_id text,
    binding_id text,
    merge_id text,
    instruction text NOT NULL,
    generation integer NOT NULL,
    status text NOT NULL,
    principal_digest character(64) NOT NULL,
    config_digest character(64) NOT NULL,
    last_error_code text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    CONSTRAINT scopes_check CHECK ((((trigger_kind = 'source_revision'::text) AND (old_head_evidence_id IS NOT NULL) AND (new_head_evidence_id IS NOT NULL) AND (binding_id IS NULL) AND (merge_id IS NULL)) OR ((trigger_kind = 'binding_correction'::text) AND (old_head_evidence_id IS NULL) AND (new_head_evidence_id IS NULL) AND (binding_id IS NOT NULL) AND (merge_id IS NULL)) OR ((trigger_kind = 'object_merge'::text) AND (old_head_evidence_id IS NULL) AND (new_head_evidence_id IS NULL) AND (binding_id IS NULL) AND (merge_id IS NOT NULL)))),
    CONSTRAINT scopes_check1 CHECK ((((status = 'complete'::text) AND (completed_at IS NOT NULL) AND (last_error_code IS NULL)) OR ((status = 'failed'::text) AND (completed_at IS NULL) AND (last_error_code IS NOT NULL)) OR ((status = ANY (ARRAY['pending'::text, 'running'::text])) AND (completed_at IS NULL)))),
    CONSTRAINT scopes_generation_check CHECK ((generation >= 1)),
    CONSTRAINT scopes_instruction_check CHECK ((length(btrim(instruction)) > 0)),
    CONSTRAINT scopes_scope_id_check CHECK ((length(scope_id) > 0)),
    CONSTRAINT scopes_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'running'::text, 'complete'::text, 'failed'::text]))),
    CONSTRAINT scopes_subject_key_check CHECK ((length(subject_key) > 0)),
    CONSTRAINT scopes_trigger_kind_check CHECK ((trigger_kind = ANY (ARRAY['source_revision'::text, 'binding_correction'::text, 'object_merge'::text])))
);


--
-- Name: TABLE scopes; Type: COMMENT; Schema: workflow_reconciliation; Owner: -
--

COMMENT ON TABLE workflow_reconciliation.scopes IS 'Coalesced correction subject and latest mandatory-target generation';


--
-- Name: targets; Type: TABLE; Schema: workflow_reconciliation; Owner: -
--

CREATE TABLE workflow_reconciliation.targets (
    tenant_id text NOT NULL,
    scope_id text NOT NULL,
    impact_root_id text NOT NULL,
    proposition_id text NOT NULL,
    expected_version bigint NOT NULL,
    required_generation integer NOT NULL,
    settled_generation integer,
    status text NOT NULL,
    current_attempt integer DEFAULT 0 NOT NULL,
    lease_until timestamp with time zone,
    claimed_by text,
    last_outcome jsonb,
    last_error_code text,
    updated_at timestamp with time zone NOT NULL,
    settled_at timestamp with time zone,
    CONSTRAINT targets_check CHECK ((((status = 'running'::text) AND (lease_until IS NOT NULL) AND (claimed_by IS NOT NULL)) OR ((status <> 'running'::text) AND (lease_until IS NULL) AND (claimed_by IS NULL)))),
    CONSTRAINT targets_check1 CHECK ((((status = 'settled'::text) AND (settled_generation = required_generation) AND (settled_at IS NOT NULL) AND (last_outcome IS NOT NULL) AND (last_error_code IS NULL)) OR ((status = 'failed'::text) AND (settled_generation IS NULL) AND (settled_at IS NULL) AND (last_error_code IS NOT NULL)) OR ((status = ANY (ARRAY['pending'::text, 'running'::text])) AND (settled_generation IS NULL) AND (settled_at IS NULL)))),
    CONSTRAINT targets_current_attempt_check CHECK ((current_attempt >= 0)),
    CONSTRAINT targets_expected_version_check CHECK ((expected_version >= 1)),
    CONSTRAINT targets_required_generation_check CHECK ((required_generation >= 1)),
    CONSTRAINT targets_settled_generation_check CHECK ((settled_generation >= 1)),
    CONSTRAINT targets_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'running'::text, 'settled'::text, 'failed'::text])))
);


--
-- Name: TABLE targets; Type: COMMENT; Schema: workflow_reconciliation; Owner: -
--

COMMENT ON TABLE workflow_reconciliation.targets IS 'Operational target accounts; canonical Proposition rows remain Semantic Ledger owned';


--
-- Name: triggers; Type: TABLE; Schema: workflow_reconciliation; Owner: -
--

CREATE TABLE workflow_reconciliation.triggers (
    tenant_id text NOT NULL,
    trigger_source text NOT NULL,
    event_id text NOT NULL,
    event_digest character(64) NOT NULL,
    scope_id text NOT NULL,
    generation integer NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT triggers_event_id_check CHECK ((length(event_id) > 0)),
    CONSTRAINT triggers_generation_check CHECK ((generation >= 1)),
    CONSTRAINT triggers_trigger_source_check CHECK ((trigger_source = ANY (ARRAY['evidence'::text, 'object'::text])))
);


--
-- Data for Name: document_checkpoints; Type: TABLE DATA; Schema: connector_runtime; Owner: -
--

COPY connector_runtime.document_checkpoints (tenant_id, source_instance_id, cursor_value, checkpoint_generation, requires_full_resync, last_error_code, updated_at) FROM stdin;
\.


--
-- Data for Name: document_sync_attempts; Type: TABLE DATA; Schema: connector_runtime; Owner: -
--

COPY connector_runtime.document_sync_attempts (tenant_id, source_instance_id, attempt_id, start_cursor, end_cursor, full_resync, occurrence_count, entitlement_count, status, error_code, started_at, completed_at) FROM stdin;
\.


--
-- Data for Name: append_receipts; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.append_receipts (tenant_id, command_id, request_digest, evidence_id, disposition, semantic_route, old_head_evidence_id, new_head_evidence_id, committed_at) FROM stdin;
codex-mcp-search-preliminary	mcp-preliminary-evidence-direct	1966654a6b23ab1e6e65f39857ad3a12e52348640d8f4584b36e98c24b3e0a39	ev_fd221860feab7d859b074b6668438c96	inserted_initial	assimilate	\N	ev_fd221860feab7d859b074b6668438c96	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-hidden-trigger	c4ce567bf5d91ec5a7b0ec77b5848cd9ce9634da6a268a1e49e7c69dad24f083	ev_66c0fd21dd249bb0c6ba375141ddca84	inserted_initial	assimilate	\N	ev_66c0fd21dd249bb0c6ba375141ddca84	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-hidden-authority	d0b6f7483f047ff46985e0946b01197480e0ff4c849181909d78f0335331344a	ev_17b5b0726e858e92190d040057db6404	inserted_initial	assimilate	\N	ev_17b5b0726e858e92190d040057db6404	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-chain-trigger	90f8ffe6d25535fc216105c2474ec6763f643879dff621caf82ba5c4d6ebe3c5	ev_c2bc954388e6afed0058deb80ccd2bc4	inserted_initial	assimilate	\N	ev_c2bc954388e6afed0058deb80ccd2bc4	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-chain-dependency	5ec3bd223ab138906b3d71df0d5cc04c2d6d5bfee0b9e76acb73d388f9f0d7cb	ev_3fe56c30f2f352cf8f663dd2980e0587	inserted_initial	assimilate	\N	ev_3fe56c30f2f352cf8f663dd2980e0587	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-nimbus-approval	9ec08ddf7e1b93393d053d6a0fe1c2bfdd13ce26c87a4a3c89fd567cbaa8958a	ev_f967dc157e108473684b4459b9bb2623	inserted_initial	assimilate	\N	ev_f967dc157e108473684b4459b9bb2623	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-conflict-trigger	8da85e32a18efa566e1760e3ba2152aed5c7d539d0d25a83822e7c220b5369d4	ev_7c21213afcf97ec23974ea11d1706ec7	inserted_initial	assimilate	\N	ev_7c21213afcf97ec23974ea11d1706ec7	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-conflict-approved	a2c64d190c4967e28209a0e7dff6d7cff1f14b1ecc8c4ef9e6a66812ad67e07c	ev_bc7dda793b016cb8eda34eb28baf9666	inserted_initial	assimilate	\N	ev_bc7dda793b016cb8eda34eb28baf9666	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-conflict-blocked	baa28bf48ebd5c2fec746196464e61edd88e0f76fe04e62d4c072fe969aa1bf6	ev_94c4a2acf60e95a2f36a6e8081c231f6	inserted_initial	assimilate	\N	ev_94c4a2acf60e95a2f36a6e8081c231f6	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-lifecycle-trigger	8e7cb4b6092b5275beb6b25b370bc1279d62d8f250d74c0ec83ec7bee5df3d44	ev_f004882e7f99e21aa062b7ff52a8e658	inserted_initial	assimilate	\N	ev_f004882e7f99e21aa062b7ff52a8e658	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-evidence-lifecycle-correction	b4a3f8ffe01b9f12b7a0342f4e55a56955de592266a5488eae1573a0946d35d8	ev_ca050507d3dfe49c495c38cedda43c40	inserted_initial	assimilate	\N	ev_ca050507d3dfe49c495c38cedda43c40	2026-09-12 01:08:05.002122+05:45
\.


--
-- Data for Name: document_catalog_versions; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_catalog_versions (tenant_id, last_catalog_version) FROM stdin;
\.


--
-- Data for Name: document_entitlement_acl_entries; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_entitlement_acl_entries (tenant_id, source_instance_id, document_key, entitlement_version, entry_kind, entry_value) FROM stdin;
\.


--
-- Data for Name: document_entitlement_heads; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_entitlement_heads (tenant_id, source_instance_id, document_key, entitlement_version, capability, tenant_visible, is_active, acl_digest, updated_at, last_observed_at) FROM stdin;
\.


--
-- Data for Name: document_entitlement_receipts; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_entitlement_receipts (tenant_id, command_id, request_digest, source_instance_id, document_key, entitlement_version, changed, committed_at) FROM stdin;
\.


--
-- Data for Name: document_entitlement_transitions; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_entitlement_transitions (tenant_id, source_instance_id, document_key, entitlement_version, capability, tenant_visible, is_active, source_acl_version, acl_digest, observed_at, recorded_at) FROM stdin;
\.


--
-- Data for Name: document_entitlement_versions; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_entitlement_versions (tenant_id, last_entitlement_version) FROM stdin;
\.


--
-- Data for Name: document_head_transitions; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_head_transitions (tenant_id, source_instance_id, document_key, generation, catalog_version, revision_key, is_active, recorded_at) FROM stdin;
\.


--
-- Data for Name: document_heads; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_heads (tenant_id, source_instance_id, document_key, current_revision_key, generation, catalog_version, entitlement_version, is_active, updated_at) FROM stdin;
\.


--
-- Data for Name: document_ingest_receipts; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_ingest_receipts (tenant_id, command_id, request_digest, source_instance_id, document_key, revision_key, manifest_digest, generation, catalog_version, entitlement_version, section_count, inserted_evidence_ids, unchanged_sections, moved_sections, added_sections, changed_sections, removed_sections, route_event_id, committed_at) FROM stdin;
\.


--
-- Data for Name: document_revision_sections; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_revision_sections (tenant_id, source_instance_id, document_key, revision_key, section_key, ordinal, parent_section_key, heading_path, heading_text, section_kind, evidence_id, content_digest, native_block_ids, source_locator, alignment, change_kind) FROM stdin;
\.


--
-- Data for Name: document_revisions; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_revisions (tenant_id, source_instance_id, document_key, revision_key, predecessor_revision_key, revision_order, title, source_locator, mime_type, source_created_at, source_updated_at, author_locator, raw_content_digest, normalized_content_digest, normalizer_policy_id, normalizer_policy_digest, manifest_digest, section_count, normalized_character_count, is_deleted, recorded_at) FROM stdin;
\.


--
-- Data for Name: document_route_members; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_route_members (tenant_id, event_id, ordinal, change_kind, section_key, old_evidence_id, new_evidence_id) FROM stdin;
\.


--
-- Data for Name: document_route_outbox; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.document_route_outbox (tenant_id, event_id, source_instance_id, document_key, revision_key, generation, manifest_digest, entitlement_version, status, attempts, created_at, lease_until, claimed_by, published_at) FROM stdin;
\.


--
-- Data for Name: items; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.items (tenant_id, evidence_id, evidence_sequence, source_instance_id, source_descriptor_version, source_item_key, revision_key, predecessor_revision_key, revision_order, evidence_kind, content, source_created_at, source_updated_at, author_locator, source_locator, access_compartments, attributes, stable_payload_digest, recorded_at, historical_no_semantic_route) FROM stdin;
codex-mcp-search-preliminary	ev_fd221860feab7d859b074b6668438c96	1	mcp-preliminary-direct	1	direct	r1	\N	\N	event	Direct Project governing release register records launch approval as granted.	2026-09-12 00:39:05.002122+05:45	2026-09-12 00:39:05.002122+05:45	\N	synthetic://mcp-preliminary/direct	{}	[["native_signal_type", "monitoring.event.text"]]	1966654a6b23ab1e6e65f39857ad3a12e52348640d8f4584b36e98c24b3e0a39	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_66c0fd21dd249bb0c6ba375141ddca84	2	mcp-preliminary-hidden-trigger	1	hidden-trigger	r1	\N	\N	event	Atlas Hidden chat report says launch status is unclear and the governing record is not attached.	2026-09-12 00:40:05.002122+05:45	2026-09-12 00:40:05.002122+05:45	\N	synthetic://mcp-preliminary/hidden-trigger	{}	[["native_signal_type", "team_chat.events_api.message.event.text"]]	c4ce567bf5d91ec5a7b0ec77b5848cd9ce9634da6a268a1e49e7c69dad24f083	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_17b5b0726e858e92190d040057db6404	3	mcp-preliminary-hidden-authority	1	hidden-authority	r1	\N	\N	event	Atlas Hidden governing release register records launch approval as granted.	2026-09-12 00:41:05.002122+05:45	2026-09-12 00:41:05.002122+05:45	\N	synthetic://mcp-preliminary/hidden-authority	{}	[["native_signal_type", "monitoring.event.text"]]	d0b6f7483f047ff46985e0946b01197480e0ff4c849181909d78f0335331344a	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_c2bc954388e6afed0058deb80ccd2bc4	4	mcp-preliminary-chain-trigger	1	chain-trigger	r1	\N	\N	event	Chain Project delivery report says readiness is unresolved because dependency authority is missing.	2026-09-12 00:42:05.002122+05:45	2026-09-12 00:42:05.002122+05:45	\N	synthetic://mcp-preliminary/chain-trigger	{}	[["native_signal_type", "team_chat.events_api.message.event.text"]]	90f8ffe6d25535fc216105c2474ec6763f643879dff621caf82ba5c4d6ebe3c5	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_3fe56c30f2f352cf8f663dd2980e0587	5	mcp-preliminary-chain-dependency	1	chain-dependency	r1	\N	\N	event	Chain Project governing dependency register says delivery requires Nimbus Service approval.	2026-09-12 00:43:05.002122+05:45	2026-09-12 00:43:05.002122+05:45	\N	synthetic://mcp-preliminary/chain-dependency	{}	[["native_signal_type", "architecture_decisions.adr.decision"]]	5ec3bd223ab138906b3d71df0d5cc04c2d6d5bfee0b9e76acb73d388f9f0d7cb	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_f967dc157e108473684b4459b9bb2623	6	mcp-preliminary-nimbus-approval	1	nimbus-approval	r1	\N	\N	event	Nimbus Service governing approval register records production approval as granted.	2026-09-12 00:44:05.002122+05:45	2026-09-12 00:44:05.002122+05:45	\N	synthetic://mcp-preliminary/nimbus-approval	{}	[["native_signal_type", "monitoring.event.text"]]	9ec08ddf7e1b93393d053d6a0fe1c2bfdd13ce26c87a4a3c89fd567cbaa8958a	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_7c21213afcf97ec23974ea11d1706ec7	7	mcp-preliminary-conflict-trigger	1	conflict-trigger	r1	\N	\N	event	Conflict Project status report says the authoritative decision is unavailable.	2026-09-12 00:45:05.002122+05:45	2026-09-12 00:45:05.002122+05:45	\N	synthetic://mcp-preliminary/conflict-trigger	{}	[["native_signal_type", "team_chat.events_api.message.event.text"]]	8da85e32a18efa566e1760e3ba2152aed5c7d539d0d25a83822e7c220b5369d4	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_bc7dda793b016cb8eda34eb28baf9666	8	mcp-preliminary-conflict-approved	1	conflict-approved	r1	\N	\N	event	Conflict Project governing release register records approval as granted.	2026-09-12 00:46:05.002122+05:45	2026-09-12 00:46:05.002122+05:45	\N	synthetic://mcp-preliminary/conflict-approved	{}	[["native_signal_type", "monitoring.event.text"]]	a2c64d190c4967e28209a0e7dff6d7cff1f14b1ecc8c4ef9e6a66812ad67e07c	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_94c4a2acf60e95a2f36a6e8081c231f6	9	mcp-preliminary-conflict-blocked	1	conflict-blocked	r1	\N	\N	event	Conflict Project risk committee minutes report that launch remains blocked pending review.	2026-09-12 00:47:05.002122+05:45	2026-09-12 00:47:05.002122+05:45	\N	synthetic://mcp-preliminary/conflict-blocked	{}	[["native_signal_type", "team_chat.events_api.message.event.text"]]	baa28bf48ebd5c2fec746196464e61edd88e0f76fe04e62d4c072fe969aa1bf6	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_f004882e7f99e21aa062b7ff52a8e658	10	mcp-preliminary-lifecycle-trigger	1	lifecycle-trigger	r1	\N	\N	event	Atlas Hidden later alert says the prior approval may no longer be current and asks for the governing correction.	2026-09-12 01:08:04.002122+05:45	2026-09-12 01:08:04.002122+05:45	\N	synthetic://mcp-preliminary/lifecycle-trigger	{}	[["native_signal_type", "team_chat.events_api.message.event.text"]]	8e7cb4b6092b5275beb6b25b370bc1279d62d8f250d74c0ec83ec7bee5df3d44	2026-09-12 01:08:05.002122+05:45	f
codex-mcp-search-preliminary	ev_ca050507d3dfe49c495c38cedda43c40	11	mcp-preliminary-lifecycle-correction	1	lifecycle-correction	r1	\N	\N	event	Atlas Hidden governing release register correction revokes approval and records launch as blocked.	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N	synthetic://mcp-preliminary/lifecycle-correction	{}	[["native_signal_type", "monitoring.event.text"]]	b4a3f8ffe01b9f12b7a0342f4e55a56955de592266a5488eae1573a0946d35d8	2026-09-12 01:08:05.002122+05:45	f
\.


--
-- Data for Name: revision_anomalies; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.revision_anomalies (tenant_id, evidence_id, anomaly_kind, head_evidence_id, detail, recorded_at) FROM stdin;
\.


--
-- Data for Name: route_outbox; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.route_outbox (tenant_id, event_id, evidence_id, semantic_route, old_head_evidence_id, new_head_evidence_id, status, attempts, created_at, lease_until, claimed_by, published_at, identity_command_id, identity_ready) FROM stdin;
codex-mcp-search-preliminary	route_5ee90b4e7f6d91783f1757925762515c	ev_fd221860feab7d859b074b6668438c96	assimilate	\N	ev_fd221860feab7d859b074b6668438c96	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_f85ac2837079b73f585c0403c4afecc7	ev_66c0fd21dd249bb0c6ba375141ddca84	assimilate	\N	ev_66c0fd21dd249bb0c6ba375141ddca84	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_5438c3c9d2baa614024b8d1e25037d37	ev_17b5b0726e858e92190d040057db6404	assimilate	\N	ev_17b5b0726e858e92190d040057db6404	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_0a356537372cfad95def7b94affed344	ev_c2bc954388e6afed0058deb80ccd2bc4	assimilate	\N	ev_c2bc954388e6afed0058deb80ccd2bc4	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_8f67aa1d434372dfbdbc2d2c8a9bfc58	ev_3fe56c30f2f352cf8f663dd2980e0587	assimilate	\N	ev_3fe56c30f2f352cf8f663dd2980e0587	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_7f918fbe78f98a01317f139de320dece	ev_f967dc157e108473684b4459b9bb2623	assimilate	\N	ev_f967dc157e108473684b4459b9bb2623	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_7bae41a6599e0fd5a357559e6fff1b7a	ev_7c21213afcf97ec23974ea11d1706ec7	assimilate	\N	ev_7c21213afcf97ec23974ea11d1706ec7	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_bb405c109cda424ea34712c31d5b27ec	ev_bc7dda793b016cb8eda34eb28baf9666	assimilate	\N	ev_bc7dda793b016cb8eda34eb28baf9666	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_3174663b7086ed5a72ca03294cdff4f9	ev_94c4a2acf60e95a2f36a6e8081c231f6	assimilate	\N	ev_94c4a2acf60e95a2f36a6e8081c231f6	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_87f6b181f60e5dcd8a1a3357f8de72d4	ev_f004882e7f99e21aa062b7ff52a8e658	assimilate	\N	ev_f004882e7f99e21aa062b7ff52a8e658	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
codex-mcp-search-preliminary	route_a9bd561948f41c10d16952375ff986a5	ev_ca050507d3dfe49c495c38cedda43c40	assimilate	\N	ev_ca050507d3dfe49c495c38cedda43c40	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N	t
\.


--
-- Data for Name: source_descriptors; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.source_descriptors (tenant_id, source_instance_id, descriptor_version, source_type, semantic_role, authority_notes, freshness_notes, revision_capability, payload_digest, registered_at) FROM stdin;
codex-mcp-search-preliminary	mcp-preliminary-direct	1	synthetic	governing registry	Authoritative governing release record.	Frozen preliminary scenario.	immutable_event	db4c6ddb9efb4277ade6741394fe1b71926907cf82ed8e545c55f00480b1a97d	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-hidden-trigger	1	synthetic	team chat	Non-governing attributed report.	Frozen preliminary scenario.	immutable_event	00569377b72a5ace8a61d4440005a200d23c2624454d5c98a8e457154f43ef59	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-hidden-authority	1	synthetic	governing registry	Authoritative governing release record.	Frozen preliminary scenario.	immutable_event	0c69f1b9db55470945e6203d6b195e5ccd699f88b7d7fb9bf42effd5c8432a9d	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-chain-trigger	1	synthetic	team report	Non-governing attributed report.	Frozen preliminary scenario.	immutable_event	67491d4db187262e47b73f8f69658bba52a451fe1bc72c800d7ba2b7c422db63	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-chain-dependency	1	synthetic	dependency registry	Authoritative dependency record.	Frozen preliminary scenario.	immutable_event	04b6d6dd9825cae7af201818aee3dfeb436382227a5200c1c6bbdda3b7eedbad	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-nimbus-approval	1	synthetic	approval registry	Authoritative approval record.	Frozen preliminary scenario.	immutable_event	50347351e2034b7df1f6900751fac1a2481d86dfcb8fd6e44cf7df9a94b61c78	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-conflict-trigger	1	synthetic	team report	Non-governing attributed report.	Frozen preliminary scenario.	immutable_event	03444ac9d5ecc414cd211efe3323df3a7b73109370dd3cf3eb089e0b9dd55f14	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-conflict-approved	1	synthetic	release registry	Authoritative governing record.	Frozen preliminary scenario.	immutable_event	dfc5283185c15a772f37f5c20d3c7ea30ab0710eed5bd28257bfb830deccbb3b	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-conflict-blocked	1	synthetic	committee minutes	Attributed committee record with different authority.	Frozen preliminary scenario.	immutable_event	e42bd6f71424d6cf75a6e473babe66d953ecfdf278106b098e43b53d84713725	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-lifecycle-trigger	1	synthetic	team alert	Non-governing attributed alert.	Frozen preliminary lifecycle scenario.	immutable_event	d2241c9c8e88f8f320ee82f6152f2a46a17b20326c3e00351ddf3349aa2e0136	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-lifecycle-correction	1	synthetic	governing registry	Authoritative governing correction.	Frozen preliminary lifecycle scenario.	immutable_event	353f68ffb989cf729434e4cbe1e2f5c67741a504f5010b95855f4767b6784cab	2026-09-12 01:08:05.002122+05:45
\.


--
-- Data for Name: source_items; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.source_items (tenant_id, source_instance_id, source_item_key, revision_capability, current_head_evidence_id, current_head_revision_key, current_head_revision_order, updated_at) FROM stdin;
codex-mcp-search-preliminary	mcp-preliminary-direct	direct	immutable_event	ev_fd221860feab7d859b074b6668438c96	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-hidden-trigger	hidden-trigger	immutable_event	ev_66c0fd21dd249bb0c6ba375141ddca84	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-hidden-authority	hidden-authority	immutable_event	ev_17b5b0726e858e92190d040057db6404	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-chain-trigger	chain-trigger	immutable_event	ev_c2bc954388e6afed0058deb80ccd2bc4	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-chain-dependency	chain-dependency	immutable_event	ev_3fe56c30f2f352cf8f663dd2980e0587	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-nimbus-approval	nimbus-approval	immutable_event	ev_f967dc157e108473684b4459b9bb2623	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-conflict-trigger	conflict-trigger	immutable_event	ev_7c21213afcf97ec23974ea11d1706ec7	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-conflict-approved	conflict-approved	immutable_event	ev_bc7dda793b016cb8eda34eb28baf9666	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-conflict-blocked	conflict-blocked	immutable_event	ev_94c4a2acf60e95a2f36a6e8081c231f6	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-lifecycle-trigger	lifecycle-trigger	immutable_event	ev_f004882e7f99e21aa062b7ff52a8e658	r1	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-lifecycle-correction	lifecycle-correction	immutable_event	ev_ca050507d3dfe49c495c38cedda43c40	r1	\N	2026-09-12 01:08:05.002122+05:45
\.


--
-- Data for Name: tenant_sequences; Type: TABLE DATA; Schema: evidence; Owner: -
--

COPY evidence.tenant_sequences (tenant_id, last_evidence_sequence) FROM stdin;
codex-mcp-search-preliminary	11
\.


--
-- Data for Name: applied_migrations; Type: TABLE DATA; Schema: fyralis_migrations; Owner: -
--

COPY fyralis_migrations.applied_migrations (component, migration_id, checksum, applied_at) FROM stdin;
evidence	evidence/001_schema.sql	88cfc22a881f03819d9fb3a240fd015b77a9513d077df935d6398cbe81aad424	2026-09-12 01:08:04.758796+05:45
evidence	evidence/002_ledger.sql	6d90d8efc31bb7a2630bfdeae45c7c9179f7a605fccbec9931eecac364089cfb	2026-09-12 01:08:04.758796+05:45
evidence	evidence/003_search_indexes.sql	4449477dcc23ad9238f11de684ee1b4ca2300c5fab9b3ab7da6d5eb726cdda76	2026-09-12 01:08:04.758796+05:45
evidence	evidence/004_document_revisions.sql	72525403fedf979e62ccb3b286c2a4656f05c10208746693af8f55f73ed854f9	2026-09-12 01:08:04.758796+05:45
evidence	evidence/005_document_entitlements.sql	542e5903c25bcf96aa90822c8181c9aadb689b611d34e3df4c24547189f620f5	2026-09-12 01:08:04.758796+05:45
evidence	evidence/006_document_indexes.sql	37e1a4f3d4d97171cf1ee168cea38eda197167f16d9b6d7e4e1e88a6fd9c9307	2026-09-12 01:08:04.758796+05:45
evidence	evidence/007_document_integrity.sql	b0c07baa46740ec5ea864303f9fdc2c950995cd72479ee93867c9788db601c8d	2026-09-12 01:08:04.758796+05:45
evidence	evidence/008_identity_route_hold.sql	dba0c5900867dd6388d5a5742f4bb396a80162f3d7e251407be554cea0724ce4	2026-09-12 01:08:04.758796+05:45
objects	objects/001_schema.sql	19da10a9d1d6b49fce5af3f9dc0ca7b618eec081f83aa103804ce0e1d8c0621a	2026-09-12 01:08:04.758796+05:45
objects	objects/002_identity.sql	d74ef36f683285f3580858bfe7e781841df9bbf729d7b0358d7d058506e5e027	2026-09-12 01:08:04.758796+05:45
objects	objects/003_retrieval_cutoffs.sql	59bbf9cf8c4f22c75f0fa815576ad788b960e8b425af904c3c806aa665da589e	2026-09-12 01:08:04.758796+05:45
objects	objects/004_merges.sql	5a40afa10879ab9e6e3bfb49a26292837b95cdf7c6ed025a1daf3cb46c02caad	2026-09-12 01:08:04.758796+05:45
objects	objects/005_historical_cutoff_integrity.sql	111e734dc20f0dc161b7edd7004fbabf935955058b69950e1af33a9a64765798	2026-09-12 01:08:04.758796+05:45
objects	objects/006_evidence_object_postings.sql	542356eb66df47705c0e435840944b265dee16886a9a651797a2be785db9e8e6	2026-09-12 01:08:04.758796+05:45
objects	objects/007_identity_discovery.sql	abb6b2c4b82fa1bec67287a765d040524c9a834dda61e1c51d481d9b3c445e84	2026-09-12 01:08:04.758796+05:45
objects	objects/008_identity_alias_support.sql	daffd616421f0b0640bd6bebeaa2884bd6db63b8fd4d421c9cd7a73551f73dca	2026-09-12 01:08:04.758796+05:45
objects	objects/009_identity_reference_support.sql	28e83f237ad332b51238d68644b12cf4f891d5d32b1d625f67a117f6bd74f2eb	2026-09-12 01:08:04.758796+05:45
objects	objects/010_identity_invalidation_receipts.sql	84100b4a0c2daa7a7d64af6d58d51199b55c4264ff2dbd332c562c58b4520da4	2026-09-12 01:08:04.758796+05:45
objects	objects/011_identity_correction_support.sql	3a5a577761d332d101c917e22d8820718f129f8b0354a84e3336c939c3443bfd	2026-09-12 01:08:04.758796+05:45
objects	objects/012_attributed_bindings.sql	785a48a7e6564973c35f31e0b4237662568537019951a3f83e23db7e44d1d5d2	2026-09-12 01:08:04.758796+05:45
connector_runtime	connector_runtime/001_document_sync.sql	39b4b2958baeba53b14c0ce9063cd083341497359679dfcd459d199d7997d140	2026-09-12 01:08:04.758796+05:45
memory	memory/001_schema.sql	55df6b7859d33ed01a77adbf7c3ca97f4db30d90ce1618caa75274f3cffbc30e	2026-09-12 01:08:04.758796+05:45
memory	memory/002_ledger.sql	78fa9324a7f37cb6c61578f30fdcf43793f11879d531c42fac5df197541d1176	2026-09-12 01:08:04.758796+05:45
memory	memory/003_retrieval_cutoffs.sql	dc433a9f5fda0a80414cde4aa955e7fe4ec8572aad5bb17cefebe10fcce28dd3	2026-09-12 01:08:04.758796+05:45
memory	memory/004_search_indexes.sql	96bb1b79a1eaf3c573c2970667e57337bdcc274146a9cf99068b147e43686bdd	2026-09-12 01:08:04.758796+05:45
memory	memory/005_historical_cutoff_integrity.sql	6b9179edb80bfd6de6598fdfd42159ac3e46c88b10938eb5997e6defe998780e	2026-09-12 01:08:04.758796+05:45
retrieval	retrieval/001_embeddings.sql	1cc917c5d0a25258567c25c57cc3d7b6c4eb8b47d743dcd9e7a903d4ac4a1126	2026-09-12 01:08:04.758796+05:45
retrieval	retrieval/002_evidence_embeddings.sql	3975399833e9a51490370ea1d70aebbdb205baa73e51111fa53be69a7529253e	2026-09-12 01:08:04.758796+05:45
retrieval	retrieval/003_state_discovery.sql	47f792ca60c063dce25ca65469ff349b6ac50f48eed0960790a234b863e2a3bc	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/001_schema.sql	ad73d976e3207c45016a9608371a9c9e94f28ed7ca2a4bbda6a936582d6f99a0	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/002_journal.sql	f4246c403a21c962e40c488d526a634734df94dae4aee1bfc7f419dc9033ab99	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/003_run_leases.sql	9af27ce8f68c11399a60f0d42c8b33e54c9d90ed44d3a7074a4ee7ccc3fb0a97	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/004_investigations.sql	4037620beb4526af13e8c8ea3838d67e727c48eebf786c42ed141e088c5f4a08	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/005_investigation_selectivity.sql	2b1c59460c714536832314ee5163bbc8e2e27b1dca8ce053951d8d0e35acba90	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/006_object_local_state.sql	f14727de3b15c3b707a2baa7af4ce3af70208affa7d47e76da639ee6d65151f5	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/007_investigation_settlement.sql	c65ba604549c0991a342adc16e19e67190353d98af71de96a5c5ac133ed49b4d	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/008_object_state_formation_context.sql	821c2ca67597349c74171ab9fc9400ada095c35b90c8c6de7ddb89b789f5bb03	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/009_object_state_entries.sql	0682b4348d408ff162aabe25f83ff979cf30f980ce3407756b5ee3fa33de7eff	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/010_synthesized_state_lineage.sql	5d9528feb0f86193c7fdad5cc4e291412ad06928b9bf065f7460f4408c1c25cc	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/011_learning_invocations.sql	9d39b981558833f03dff9aaedc995aa711329962fc82fe5833e17288217f65b5	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/012_learning_checkpoint.sql	cdbf4232ae3a3345457edf4af2bb7f8970fec74ee10926ff73aa1797af0612d7	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/013_object_state_dimensions.sql	50efcd168bfbf74ee9b5c1d0c147946697f21d9f5c3a8f36e0fbd3ac59ebc9cf	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/014_state_semantic_compiler.sql	7e05a65b9ee7abae41bb2d1c5398200fb494988079a45257f0992f758a933704	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/015_object_state_entry_capacity.sql	15cf44558888399d3ff55e05f602b7e773dd84f1c323e15384eb5a047c584e48	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/016_scientific_learning.sql	9ed4eefa6f6547aa211d0fe9b6c8815e7f33343683053a6385b4807299ed3962	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/017_scientific_learning_v4.sql	e1e4eabc9f85d6bcac7b5ee0f9c6dc375484f6433443f21c8c4767858beb3c77	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/018_scientific_learning_v5.sql	a0c8f0b4303eabe7da9adf64ba74052f956d41bf3b21c37c47af1c4e075c0924	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/019_scientific_learning_v6.sql	cd0c101ea9fb3e28f3f09cdfe69f262b4687d2643c8a703fb1be4cc8f1ef2380	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/020_scientific_learning_v7.sql	45ee97820cca4ef9b2287fdf607b3b1fefbcf07b36fe7cb58d0a8bdc657f6146	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/021_scientific_learning_v8.sql	0ef46803b8a39465da70dbed3237175d19ab8a6d19c13355620d2a171c391279	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/022_scientific_learning_v9.sql	ced33a55de604c2a5a8b965f8b8f3ecfbc67fcdec8956d6242ce093ffe7de1a4	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/023_scientific_learning_v10.sql	3bd38d05b386e562309c378561b1843a4871d9d8869a310c2504e717c9a18c6a	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/024_scientific_learning_v11.sql	e1d58e143135cabdbc2b110ff6c5bcb3c4b989fd9ffc007e0b20e180b4e36981	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/025_investigation_question_capacity.sql	94a79595bef92a2cad5f4d9bf7a290129d4545125c8c12d162569a1a4e918d06	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/026_scientific_learning_v12.sql	1cfb2b675f191e412179fa62e0ff0ff7bb03eeb6be5f22ad65742ce69e9b8a9c	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/027_scientific_learning_v13.sql	52769d9e2e6c281abcfeca30d3709ef97c55b5650221aae27895b3d951bbc36d	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/028_scientific_learning_v14.sql	82ef71dec87080d4cb7625604e063e455303d78920814209af32330076604f90	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/029_investigation_state_access.sql	48e7704bc8764ee095471127af043293b9f4aec1b4a6a5dbae0f909385b4c34a	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/030_scientific_learning_v15.sql	29ff2237040ef2329b3d225959ad08350d07e682f6aedc45eb521f910ae06b82	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/031_learning_meaning_assessment.sql	82b9d1a05b594cde9f0611ac7b9a99cd2e2f41177b4a6e2d72a64159db5fb8b0	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/032_learning_reference_repair.sql	205be2eb74552ee962b20f7e74b4279c8fe6706c78c8aa31ca420e035224995c	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/033_state_evidence_capacity.sql	e75a21c54c49074ff88247cddbe9d18347087174807cbed71567f1e803f9790f	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/034_learning_inquiry_basis_repair.sql	c8e2b6b29a6ff14d5e3a7073a51080e1f0d8ef7642e65e623e190b3f4f0d8b01	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/034_background_learning.sql	b1fcc43a2a396fa2bbcb10acc237739204fc20cf18d879fc22171525c4062009	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/035_background_learning_fallback.sql	9a6ea052fd57f0b992ca57a465d275dc8267288633c19e11169ff235c1583665	2026-09-12 01:08:04.758796+05:45
semantic_runs	semantic_runs/036_inline_search_replay.sql	1f1c445f58cbab15798cfba11e8d1605abcf9bde245fc93c132f26c6ca09b86c	2026-09-12 01:08:04.758796+05:45
workflow_assimilation	workflow_assimilation/001_jobs.sql	4ac9474db608cd05d5698ad541a98f80f28d8e2fdd0d8b8ff55d8b3293fa3870	2026-09-12 01:08:04.758796+05:45
workflow_assimilation	workflow_assimilation/002_batches.sql	4c8ca784d83e8842ed5cfd1405dc23c496815330d8e7ff16319e221b98d9c3c4	2026-09-12 01:08:04.758796+05:45
workflow_assimilation	workflow_assimilation/003_reconciliation_fence_indexes.sql	a515abc40cc78ce1a3a8dbf5f5c0894ded505eab80fce32a768530160fd54118	2026-09-12 01:08:04.758796+05:45
workflow_reconciliation	workflow_reconciliation/001_schema.sql	8a81de39a53413923366e7fb0acfae663eb11d5f0cb2343da9dfa63c45da53c0	2026-09-12 01:08:04.758796+05:45
workflow_reconciliation	workflow_reconciliation/002_admissions.sql	9b443b1b7d891d5246025d3951d74810b5450df5c46fca8fc5062b83828900be	2026-09-12 01:08:04.758796+05:45
\.


--
-- Data for Name: memory_commit_actions; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.memory_commit_actions (tenant_id, commit_id, ordinal, edit_kind, target_proposition_id, created_proposition_id) FROM stdin;
\.


--
-- Data for Name: memory_commits; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.memory_commits (tenant_id, commit_id, semantic_run_id, request_digest, batch_digest, semantic_version, created_proposition_ids, affected_proposition_ids, committed_at) FROM stdin;
\.


--
-- Data for Name: memory_outbox; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.memory_outbox (tenant_id, event_id, commit_id, semantic_version, status, attempts, created_at, lease_until, claimed_by, published_at) FROM stdin;
\.


--
-- Data for Name: proposition_evidence; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.proposition_evidence (tenant_id, proposition_id, evidence_id, role, linked_at, linked_semantic_version) FROM stdin;
\.


--
-- Data for Name: proposition_links; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.proposition_links (tenant_id, predecessor_id, successor_id, link_kind, created_by_run, created_at, created_semantic_version) FROM stdin;
\.


--
-- Data for Name: proposition_objects; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.proposition_objects (tenant_id, proposition_id, object_id) FROM stdin;
\.


--
-- Data for Name: proposition_retirement_evidence; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.proposition_retirement_evidence (tenant_id, proposition_id, evidence_id) FROM stdin;
\.


--
-- Data for Name: proposition_retirements; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.proposition_retirements (tenant_id, proposition_id, reason, retired_by_run, retired_at, retired_semantic_version) FROM stdin;
\.


--
-- Data for Name: propositions; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.propositions (tenant_id, proposition_id, meaning, normalized_meaning, access_compartments, proposition_version, created_by_run, created_at, created_semantic_version) FROM stdin;
\.


--
-- Data for Name: tenant_versions; Type: TABLE DATA; Schema: memory; Owner: -
--

COPY memory.tenant_versions (tenant_id, last_semantic_version) FROM stdin;
\.


--
-- Data for Name: binding_sequences; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.binding_sequences (tenant_id, last_binding_sequence) FROM stdin;
codex-mcp-search-preliminary	12
\.


--
-- Data for Name: contextual_binding_support; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.contextual_binding_support (tenant_id, binding_id, evidence_ids) FROM stdin;
\.


--
-- Data for Name: current_evidence_bindings; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.current_evidence_bindings (tenant_id, evidence_id, mention_start, mention_end, binding_id, updated_at) FROM stdin;
codex-mcp-search-preliminary	ev_fd221860feab7d859b074b6668438c96	0	14	bind_4da04f473f8f3990c617248b776ea07b	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_66c0fd21dd249bb0c6ba375141ddca84	0	12	bind_a54bc010152b5c2843d6fa2b175510b4	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_17b5b0726e858e92190d040057db6404	0	12	bind_a6f089277883f4d5f87f90af5d4deacc	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_c2bc954388e6afed0058deb80ccd2bc4	0	13	bind_4540fd073f22e257d45defc93445f3cd	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_3fe56c30f2f352cf8f663dd2980e0587	0	13	bind_91eac232f59841212f0169100ea0f75d	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_3fe56c30f2f352cf8f663dd2980e0587	67	81	bind_929d2cbab19b44d6167f6800c30cc07e	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_f967dc157e108473684b4459b9bb2623	0	14	bind_3aa6ba63c806af7953f682250fe8b159	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_7c21213afcf97ec23974ea11d1706ec7	0	16	bind_86409d5670eee1413b5faeffc8e814c0	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_bc7dda793b016cb8eda34eb28baf9666	0	16	bind_c6e718024d395f91532ee9d2672fd177	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_94c4a2acf60e95a2f36a6e8081c231f6	0	16	bind_2a62c04dd630ed5f69443d62388980ea	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_f004882e7f99e21aa062b7ff52a8e658	0	12	bind_2f1cc143f7ca474eb62ae212661b80a6	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	ev_ca050507d3dfe49c495c38cedda43c40	0	12	bind_c233e33e884c55b5f8e6a3531d4eb20c	2026-09-12 01:08:05.002122+05:45
\.


--
-- Data for Name: evidence_binding_decisions; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.evidence_binding_decisions (tenant_id, binding_id, evidence_id, mention_text, mention_start, mention_end, resolution_kind, resolver_version, binding_sequence, object_registry_version, supersedes_binding_id, created_at) FROM stdin;
codex-mcp-search-preliminary	bind_4da04f473f8f3990c617248b776ea07b	ev_fd221860feab7d859b074b6668438c96	Direct Project	0	14	resolved	exact-v1	1	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_a54bc010152b5c2843d6fa2b175510b4	ev_66c0fd21dd249bb0c6ba375141ddca84	Atlas Hidden	0	12	resolved	exact-v1	2	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_a6f089277883f4d5f87f90af5d4deacc	ev_17b5b0726e858e92190d040057db6404	Atlas Hidden	0	12	resolved	exact-v1	3	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_4540fd073f22e257d45defc93445f3cd	ev_c2bc954388e6afed0058deb80ccd2bc4	Chain Project	0	13	resolved	exact-v1	4	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_91eac232f59841212f0169100ea0f75d	ev_3fe56c30f2f352cf8f663dd2980e0587	Chain Project	0	13	resolved	exact-v1	5	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_929d2cbab19b44d6167f6800c30cc07e	ev_3fe56c30f2f352cf8f663dd2980e0587	Nimbus Service	67	81	resolved	exact-v1	6	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_3aa6ba63c806af7953f682250fe8b159	ev_f967dc157e108473684b4459b9bb2623	Nimbus Service	0	14	resolved	exact-v1	7	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_86409d5670eee1413b5faeffc8e814c0	ev_7c21213afcf97ec23974ea11d1706ec7	Conflict Project	0	16	resolved	exact-v1	8	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_c6e718024d395f91532ee9d2672fd177	ev_bc7dda793b016cb8eda34eb28baf9666	Conflict Project	0	16	resolved	exact-v1	9	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_2a62c04dd630ed5f69443d62388980ea	ev_94c4a2acf60e95a2f36a6e8081c231f6	Conflict Project	0	16	resolved	exact-v1	10	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_2f1cc143f7ca474eb62ae212661b80a6	ev_f004882e7f99e21aa062b7ff52a8e658	Atlas Hidden	0	12	resolved	exact-v1	11	5	\N	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	bind_c233e33e884c55b5f8e6a3531d4eb20c	ev_ca050507d3dfe49c495c38cedda43c40	Atlas Hidden	0	12	resolved	exact-v1	12	5	\N	2026-09-12 01:08:05.002122+05:45
\.


--
-- Data for Name: evidence_binding_objects; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.evidence_binding_objects (tenant_id, binding_id, object_id, ordinal) FROM stdin;
codex-mcp-search-preliminary	bind_4da04f473f8f3990c617248b776ea07b	obj_27394189df6ac486e75bb7c3397bb03f	0
codex-mcp-search-preliminary	bind_a54bc010152b5c2843d6fa2b175510b4	obj_179fce005eb19ab6cfe253e2861e04fe	0
codex-mcp-search-preliminary	bind_a6f089277883f4d5f87f90af5d4deacc	obj_179fce005eb19ab6cfe253e2861e04fe	0
codex-mcp-search-preliminary	bind_4540fd073f22e257d45defc93445f3cd	obj_456812f55ef1bfb974f96cb5b989a448	0
codex-mcp-search-preliminary	bind_91eac232f59841212f0169100ea0f75d	obj_456812f55ef1bfb974f96cb5b989a448	0
codex-mcp-search-preliminary	bind_929d2cbab19b44d6167f6800c30cc07e	obj_517ab78a83ecce29c611f7799cf2d1f7	0
codex-mcp-search-preliminary	bind_3aa6ba63c806af7953f682250fe8b159	obj_517ab78a83ecce29c611f7799cf2d1f7	0
codex-mcp-search-preliminary	bind_86409d5670eee1413b5faeffc8e814c0	obj_98353dd48d14fa5e98d726ee6bb04740	0
codex-mcp-search-preliminary	bind_c6e718024d395f91532ee9d2672fd177	obj_98353dd48d14fa5e98d726ee6bb04740	0
codex-mcp-search-preliminary	bind_2a62c04dd630ed5f69443d62388980ea	obj_98353dd48d14fa5e98d726ee6bb04740	0
codex-mcp-search-preliminary	bind_2f1cc143f7ca474eb62ae212661b80a6	obj_179fce005eb19ab6cfe253e2861e04fe	0
codex-mcp-search-preliminary	bind_c233e33e884c55b5f8e6a3531d4eb20c	obj_179fce005eb19ab6cfe253e2861e04fe	0
\.


--
-- Data for Name: evidence_object_postings; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.evidence_object_postings (tenant_id, object_id, evidence_id, evidence_sequence, mention_start, mention_end, binding_id, valid_from_binding_sequence, valid_until_binding_sequence) FROM stdin;
codex-mcp-search-preliminary	obj_27394189df6ac486e75bb7c3397bb03f	ev_fd221860feab7d859b074b6668438c96	1	0	14	bind_4da04f473f8f3990c617248b776ea07b	1	\N
codex-mcp-search-preliminary	obj_179fce005eb19ab6cfe253e2861e04fe	ev_66c0fd21dd249bb0c6ba375141ddca84	2	0	12	bind_a54bc010152b5c2843d6fa2b175510b4	2	\N
codex-mcp-search-preliminary	obj_179fce005eb19ab6cfe253e2861e04fe	ev_17b5b0726e858e92190d040057db6404	3	0	12	bind_a6f089277883f4d5f87f90af5d4deacc	3	\N
codex-mcp-search-preliminary	obj_456812f55ef1bfb974f96cb5b989a448	ev_c2bc954388e6afed0058deb80ccd2bc4	4	0	13	bind_4540fd073f22e257d45defc93445f3cd	4	\N
codex-mcp-search-preliminary	obj_456812f55ef1bfb974f96cb5b989a448	ev_3fe56c30f2f352cf8f663dd2980e0587	5	0	13	bind_91eac232f59841212f0169100ea0f75d	5	\N
codex-mcp-search-preliminary	obj_517ab78a83ecce29c611f7799cf2d1f7	ev_3fe56c30f2f352cf8f663dd2980e0587	5	67	81	bind_929d2cbab19b44d6167f6800c30cc07e	6	\N
codex-mcp-search-preliminary	obj_517ab78a83ecce29c611f7799cf2d1f7	ev_f967dc157e108473684b4459b9bb2623	6	0	14	bind_3aa6ba63c806af7953f682250fe8b159	7	\N
codex-mcp-search-preliminary	obj_98353dd48d14fa5e98d726ee6bb04740	ev_7c21213afcf97ec23974ea11d1706ec7	7	0	16	bind_86409d5670eee1413b5faeffc8e814c0	8	\N
codex-mcp-search-preliminary	obj_98353dd48d14fa5e98d726ee6bb04740	ev_bc7dda793b016cb8eda34eb28baf9666	8	0	16	bind_c6e718024d395f91532ee9d2672fd177	9	\N
codex-mcp-search-preliminary	obj_98353dd48d14fa5e98d726ee6bb04740	ev_94c4a2acf60e95a2f36a6e8081c231f6	9	0	16	bind_2a62c04dd630ed5f69443d62388980ea	10	\N
codex-mcp-search-preliminary	obj_179fce005eb19ab6cfe253e2861e04fe	ev_f004882e7f99e21aa062b7ff52a8e658	10	0	12	bind_2f1cc143f7ca474eb62ae212661b80a6	11	\N
codex-mcp-search-preliminary	obj_179fce005eb19ab6cfe253e2861e04fe	ev_ca050507d3dfe49c495c38cedda43c40	11	0	12	bind_c233e33e884c55b5f8e6a3531d4eb20c	12	\N
\.


--
-- Data for Name: identity_alias_support; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.identity_alias_support (tenant_id, object_id, normalized_alias, evidence_ids) FROM stdin;
\.


--
-- Data for Name: identity_definition_support; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.identity_definition_support (tenant_id, object_id, evidence_ids) FROM stdin;
\.


--
-- Data for Name: identity_invalidations; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.identity_invalidations (tenant_id, command_id, request_digest, affected_evidence_ids) FROM stdin;
\.


--
-- Data for Name: identity_reference_support; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.identity_reference_support (tenant_id, source_reference_id, evidence_ids) FROM stdin;
\.


--
-- Data for Name: identity_runs; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.identity_runs (tenant_id, command_id, request_digest, request_json, output_json, result_json, status, error_type, support_ids) FROM stdin;
\.


--
-- Data for Name: object_aliases; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.object_aliases (tenant_id, alias_id, object_id, alias, normalized_alias, created_at, created_registry_version) FROM stdin;
\.


--
-- Data for Name: object_command_receipts; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.object_command_receipts (tenant_id, command_id, command_kind, request_digest, result_json, committed_at) FROM stdin;
codex-mcp-search-preliminary	mcp-preliminary-object-direct	register	dbf2a258996ec5cb682d010e33cdcb6ee1afa1cb0848fe6860f50b192d1d23f6	{"object": {"kind": "project", "aliases": [], "object_id": "obj_27394189df6ac486e75bb7c3397bb03f", "tenant_id": "codex-mcp-search-preliminary", "created_at": "2026-09-12T01:08:05.002122+05:45", "canonical_name": "Direct Project", "object_version": 1}, "result": "object_mutation", "event_id": "oevent_430c1f474159efa4395830daed995d27", "disposition": "created", "object_registry_version": 1}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-object-hidden	register	b2b372690bb5e3060c205d26391c2c6ee4eb81bbc7cb211577c1db5d65d820d5	{"object": {"kind": "project", "aliases": [], "object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "tenant_id": "codex-mcp-search-preliminary", "created_at": "2026-09-12T01:08:05.002122+05:45", "canonical_name": "Atlas Hidden", "object_version": 2}, "result": "object_mutation", "event_id": "oevent_6aa03331ac692293feac12ab678f10df", "disposition": "created", "object_registry_version": 2}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-object-chain	register	ab5ab3aa698c36004f9d8e63fd93e32c7382a7160851432abede17840465b37f	{"object": {"kind": "project", "aliases": [], "object_id": "obj_456812f55ef1bfb974f96cb5b989a448", "tenant_id": "codex-mcp-search-preliminary", "created_at": "2026-09-12T01:08:05.002122+05:45", "canonical_name": "Chain Project", "object_version": 3}, "result": "object_mutation", "event_id": "oevent_0da504dc8e283d2e4372fbd870e42383", "disposition": "created", "object_registry_version": 3}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-object-nimbus	register	af310198dae29f50636d835b29a50db87b76de0ca3ff077d8e0bc4182a7e2ba5	{"object": {"kind": "system", "aliases": [], "object_id": "obj_517ab78a83ecce29c611f7799cf2d1f7", "tenant_id": "codex-mcp-search-preliminary", "created_at": "2026-09-12T01:08:05.002122+05:45", "canonical_name": "Nimbus Service", "object_version": 4}, "result": "object_mutation", "event_id": "oevent_7d8b61f1a5bf9fa3fccb69e9c1463477", "disposition": "created", "object_registry_version": 4}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-object-conflict	register	6660db854e046ec98fee004f6df4169a4fdbfe36b523b15b4b2fd00e8a8511c2	{"object": {"kind": "project", "aliases": [], "object_id": "obj_98353dd48d14fa5e98d726ee6bb04740", "tenant_id": "codex-mcp-search-preliminary", "created_at": "2026-09-12T01:08:05.002122+05:45", "canonical_name": "Conflict Project", "object_version": 5}, "result": "object_mutation", "event_id": "oevent_bcd81b4cef136d20b5191e3848e2fcad", "disposition": "created", "object_registry_version": 5}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-direct-direct	bind_evidence	91cf82e5f11cc533ba54d20703a56d2d67abd56860be13bd29720b8062cc542c	{"result": "binding_mutation", "binding": {"mention": {"end": 14, "text": "Direct Project", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_4da04f473f8f3990c617248b776ea07b", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_27394189df6ac486e75bb7c3397bb03f"], "evidence_id": "ev_fd221860feab7d859b074b6668438c96", "resolution_kind": "resolved", "binding_sequence": 1, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_5bb277fbc7b64f071f58f548fa1bbf73", "disposition": "created", "binding_watermark": 1}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-hidden-trigger-hidden	bind_evidence	3196cfa9db5545ece0956223b8acf0ce5b540e842f419199f969d8ef212d84a9	{"result": "binding_mutation", "binding": {"mention": {"end": 12, "text": "Atlas Hidden", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_a54bc010152b5c2843d6fa2b175510b4", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe"], "evidence_id": "ev_66c0fd21dd249bb0c6ba375141ddca84", "resolution_kind": "resolved", "binding_sequence": 2, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_2ce7c154826ecceaac8475a8934918f3", "disposition": "created", "binding_watermark": 2}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-hidden-authority-hidden	bind_evidence	8c34c436bfd3db4c8b5c54731784a356887958d61107dcd2b6d1dcfac6cd0204	{"result": "binding_mutation", "binding": {"mention": {"end": 12, "text": "Atlas Hidden", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_a6f089277883f4d5f87f90af5d4deacc", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe"], "evidence_id": "ev_17b5b0726e858e92190d040057db6404", "resolution_kind": "resolved", "binding_sequence": 3, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_29388a3e472008405661da161a32c38f", "disposition": "created", "binding_watermark": 3}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-chain-trigger-chain	bind_evidence	e8ff04e388ecb1b455b48f495c80cb9aac02f0973fb0f744265c8849a46c837b	{"result": "binding_mutation", "binding": {"mention": {"end": 13, "text": "Chain Project", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_4540fd073f22e257d45defc93445f3cd", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_456812f55ef1bfb974f96cb5b989a448"], "evidence_id": "ev_c2bc954388e6afed0058deb80ccd2bc4", "resolution_kind": "resolved", "binding_sequence": 4, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_fa4e2676963d426f43028e0fe16da340", "disposition": "created", "binding_watermark": 4}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-chain-dependency-chain	bind_evidence	0495145f177908ce5496c967cc5508e5192b13f9757282e6f5f8a9b9c0b62002	{"result": "binding_mutation", "binding": {"mention": {"end": 13, "text": "Chain Project", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_91eac232f59841212f0169100ea0f75d", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_456812f55ef1bfb974f96cb5b989a448"], "evidence_id": "ev_3fe56c30f2f352cf8f663dd2980e0587", "resolution_kind": "resolved", "binding_sequence": 5, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_977d5f4c65df68b2613ab0638bdfeaf2", "disposition": "created", "binding_watermark": 5}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-chain-dependency-nimbus	bind_evidence	e323e2b0347449c5cdba79743a7160a63cc2fa7be57d45f0afabc1bdd29157c9	{"result": "binding_mutation", "binding": {"mention": {"end": 81, "text": "Nimbus Service", "start": 67}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_929d2cbab19b44d6167f6800c30cc07e", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_517ab78a83ecce29c611f7799cf2d1f7"], "evidence_id": "ev_3fe56c30f2f352cf8f663dd2980e0587", "resolution_kind": "resolved", "binding_sequence": 6, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_cfec3b6be1515e089eb2a0becc86099e", "disposition": "created", "binding_watermark": 6}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-nimbus-approval-nimbus	bind_evidence	09415d7400ef0944c5e5981ac1b3ef241a23d5809226a7ca22514671ed088fcf	{"result": "binding_mutation", "binding": {"mention": {"end": 14, "text": "Nimbus Service", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_3aa6ba63c806af7953f682250fe8b159", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_517ab78a83ecce29c611f7799cf2d1f7"], "evidence_id": "ev_f967dc157e108473684b4459b9bb2623", "resolution_kind": "resolved", "binding_sequence": 7, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_beedd7cd86e356eb6e618c90f74de5eb", "disposition": "created", "binding_watermark": 7}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-conflict-trigger-conflict	bind_evidence	1000190f7f42c84155186e3caec652c42874381690fe19fe78b05505a29c5820	{"result": "binding_mutation", "binding": {"mention": {"end": 16, "text": "Conflict Project", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_86409d5670eee1413b5faeffc8e814c0", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_98353dd48d14fa5e98d726ee6bb04740"], "evidence_id": "ev_7c21213afcf97ec23974ea11d1706ec7", "resolution_kind": "resolved", "binding_sequence": 8, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_05a31fd06b8eca29d17d51b83b08342c", "disposition": "created", "binding_watermark": 8}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-conflict-approved-conflict	bind_evidence	3a96c671ef72eb2dedb3d5a5d5f84166b0f8f847d15d14994a5932d05534bc4f	{"result": "binding_mutation", "binding": {"mention": {"end": 16, "text": "Conflict Project", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_c6e718024d395f91532ee9d2672fd177", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_98353dd48d14fa5e98d726ee6bb04740"], "evidence_id": "ev_bc7dda793b016cb8eda34eb28baf9666", "resolution_kind": "resolved", "binding_sequence": 9, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_35ff44adb3cc0a1dee5a9b55fa8019bc", "disposition": "created", "binding_watermark": 9}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-conflict-blocked-conflict	bind_evidence	eebb3a2c17e9f1a406d204c8b99b32ef183661cbef4514dfe2abd3d6f98681c5	{"result": "binding_mutation", "binding": {"mention": {"end": 16, "text": "Conflict Project", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_2a62c04dd630ed5f69443d62388980ea", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_98353dd48d14fa5e98d726ee6bb04740"], "evidence_id": "ev_94c4a2acf60e95a2f36a6e8081c231f6", "resolution_kind": "resolved", "binding_sequence": 10, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_b0a052f09c83232b4b3a57dd763b6397", "disposition": "created", "binding_watermark": 10}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-lifecycle-trigger-hidden	bind_evidence	0550b7b20b744fc68a3b99e58d59514dbf44b00ca2991bef5a0a3116d99ecd00	{"result": "binding_mutation", "binding": {"mention": {"end": 12, "text": "Atlas Hidden", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_2f1cc143f7ca474eb62ae212661b80a6", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe"], "evidence_id": "ev_f004882e7f99e21aa062b7ff52a8e658", "resolution_kind": "resolved", "binding_sequence": 11, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_09e3c28e60b0f4680983b226c15e0c0e", "disposition": "created", "binding_watermark": 11}	2026-09-12 01:08:05.002122+05:45
codex-mcp-search-preliminary	mcp-preliminary-bind-lifecycle-correction-hidden	bind_evidence	36af0eaf58c624ee77cf363c8e4a90e767f3e71feac0fd76eeb6e514324e93cb	{"result": "binding_mutation", "binding": {"mention": {"end": 12, "text": "Atlas Hidden", "start": 0}, "tenant_id": "codex-mcp-search-preliminary", "binding_id": "bind_c233e33e884c55b5f8e6a3531d4eb20c", "created_at": "2026-09-12T01:08:05.002122+05:45", "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe"], "evidence_id": "ev_ca050507d3dfe49c495c38cedda43c40", "resolution_kind": "resolved", "binding_sequence": 12, "resolver_version": "exact-v1", "supersedes_binding_id": null, "object_registry_version": 5, "superseded_by_binding_id": null}, "event_id": "oevent_9ec8c4b6ea06e28219e7dc164bb984cc", "disposition": "created", "binding_watermark": 12}	2026-09-12 01:08:05.002122+05:45
\.


--
-- Data for Name: object_merges; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.object_merges (tenant_id, merge_id, source_object_id, target_object_id, object_registry_version, created_at, correction_support) FROM stdin;
\.


--
-- Data for Name: object_outbox; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.object_outbox (tenant_id, event_id, event_kind, object_id, binding_id, object_registry_version, binding_sequence, status, attempts, created_at, lease_until, claimed_by, published_at, merge_id) FROM stdin;
codex-mcp-search-preliminary	oevent_430c1f474159efa4395830daed995d27	object_registered	obj_27394189df6ac486e75bb7c3397bb03f	\N	1	0	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_6aa03331ac692293feac12ab678f10df	object_registered	obj_179fce005eb19ab6cfe253e2861e04fe	\N	2	0	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_0da504dc8e283d2e4372fbd870e42383	object_registered	obj_456812f55ef1bfb974f96cb5b989a448	\N	3	0	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_7d8b61f1a5bf9fa3fccb69e9c1463477	object_registered	obj_517ab78a83ecce29c611f7799cf2d1f7	\N	4	0	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_bcd81b4cef136d20b5191e3848e2fcad	object_registered	obj_98353dd48d14fa5e98d726ee6bb04740	\N	5	0	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_5bb277fbc7b64f071f58f548fa1bbf73	binding_decided	\N	bind_4da04f473f8f3990c617248b776ea07b	5	1	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_2ce7c154826ecceaac8475a8934918f3	binding_decided	\N	bind_a54bc010152b5c2843d6fa2b175510b4	5	2	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_29388a3e472008405661da161a32c38f	binding_decided	\N	bind_a6f089277883f4d5f87f90af5d4deacc	5	3	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_fa4e2676963d426f43028e0fe16da340	binding_decided	\N	bind_4540fd073f22e257d45defc93445f3cd	5	4	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_977d5f4c65df68b2613ab0638bdfeaf2	binding_decided	\N	bind_91eac232f59841212f0169100ea0f75d	5	5	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_cfec3b6be1515e089eb2a0becc86099e	binding_decided	\N	bind_929d2cbab19b44d6167f6800c30cc07e	5	6	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_beedd7cd86e356eb6e618c90f74de5eb	binding_decided	\N	bind_3aa6ba63c806af7953f682250fe8b159	5	7	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_05a31fd06b8eca29d17d51b83b08342c	binding_decided	\N	bind_86409d5670eee1413b5faeffc8e814c0	5	8	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_35ff44adb3cc0a1dee5a9b55fa8019bc	binding_decided	\N	bind_c6e718024d395f91532ee9d2672fd177	5	9	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_b0a052f09c83232b4b3a57dd763b6397	binding_decided	\N	bind_2a62c04dd630ed5f69443d62388980ea	5	10	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_09e3c28e60b0f4680983b226c15e0c0e	binding_decided	\N	bind_2f1cc143f7ca474eb62ae212661b80a6	5	11	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
codex-mcp-search-preliminary	oevent_9ec8c4b6ea06e28219e7dc164bb984cc	binding_decided	\N	bind_c233e33e884c55b5f8e6a3531d4eb20c	5	12	pending	0	2026-09-12 01:08:05.002122+05:45	\N	\N	\N	\N
\.


--
-- Data for Name: object_source_refs; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.object_source_refs (tenant_id, source_reference_id, object_id, source_instance_id, reference_namespace, reference_value, created_at, created_registry_version) FROM stdin;
\.


--
-- Data for Name: objects; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.objects (tenant_id, object_id, object_kind, canonical_name, normalized_name, object_version, created_at, created_registry_version) FROM stdin;
codex-mcp-search-preliminary	obj_27394189df6ac486e75bb7c3397bb03f	project	Direct Project	direct project	1	2026-09-12 01:08:05.002122+05:45	1
codex-mcp-search-preliminary	obj_179fce005eb19ab6cfe253e2861e04fe	project	Atlas Hidden	atlas hidden	2	2026-09-12 01:08:05.002122+05:45	2
codex-mcp-search-preliminary	obj_456812f55ef1bfb974f96cb5b989a448	project	Chain Project	chain project	3	2026-09-12 01:08:05.002122+05:45	3
codex-mcp-search-preliminary	obj_517ab78a83ecce29c611f7799cf2d1f7	system	Nimbus Service	nimbus service	4	2026-09-12 01:08:05.002122+05:45	4
codex-mcp-search-preliminary	obj_98353dd48d14fa5e98d726ee6bb04740	project	Conflict Project	conflict project	5	2026-09-12 01:08:05.002122+05:45	5
\.


--
-- Data for Name: registry_versions; Type: TABLE DATA; Schema: objects; Owner: -
--

COPY objects.registry_versions (tenant_id, last_object_version) FROM stdin;
codex-mcp-search-preliminary	5
\.


--
-- Data for Name: embedding_generations; Type: TABLE DATA; Schema: retrieval; Owner: -
--

COPY retrieval.embedding_generations (tenant_id, generation_id, model_id, model_digest, dimensions, status, indexed_semantic_version, created_at, activated_at, indexed_evidence_sequence) FROM stdin;
\.


--
-- Data for Name: evidence_embeddings; Type: TABLE DATA; Schema: retrieval; Owner: -
--

COPY retrieval.evidence_embeddings (tenant_id, generation_id, evidence_id, content_digest, evidence_sequence, embedding, embedded_at) FROM stdin;
\.


--
-- Data for Name: proposition_embeddings; Type: TABLE DATA; Schema: retrieval; Owner: -
--

COPY retrieval.proposition_embeddings (tenant_id, generation_id, proposition_id, meaning_digest, created_semantic_version, embedding, embedded_at) FROM stdin;
\.


--
-- Data for Name: state_discovery_results; Type: TABLE DATA; Schema: retrieval; Owner: -
--

COPY retrieval.state_discovery_results (tenant_id, request_digest, result_json) FROM stdin;
\.


--
-- Data for Name: state_text_embeddings; Type: TABLE DATA; Schema: retrieval; Owner: -
--

COPY retrieval.state_text_embeddings (tenant_id, model_digest, text_digest, embedding) FROM stdin;
\.


--
-- Data for Name: attempts; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.attempts (tenant_id, semantic_run_id, attempt_number, attempt_id, request_digest, status, response_json, response_digest, error_code, started_at, completed_at, repair_journal) FROM stdin;
codex-mcp-search-preliminary	case-1-2f3e5291	1	sattempt_c75fcbe9c3a4dc38cc7d1a0fdfc70df0	40181ff54b2810e1723a8ef7fed805c05fed363e97a116173ee686c9379fe8a7	completed	{"calls": [{"add": [{"dimension": "What is the current launch approval status of Direct Project?", "lifecycle": "continuous", "statement": "Direct Project has been granted launch approval in the governing release register.", "epistemic_form": "governing_fact", "basis_evidence_handles": [{"kind": "evidence", "token": "h_dd936ae496287d6eeaf2e335"}]}], "keep": [], "tool": "update_object_state", "close": [], "object": {"kind": "object", "token": "h_aeaaa5c273be258105f7222d"}, "revise": [], "support": []}]}	6da8debc208688e14b3be6c37a7dff5e89d1a046fe77f72548eb86556a11ff34	\N	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N
codex-mcp-search-preliminary	case-2-ebae90c3	1	sattempt_596f6bf339585c141c38e64e4d6c0f1b	003b0255bcf9940f135d4f4304792538a2be1c6acc3f662e7df5453cf0b0af0b	completed	{"calls": [{"add": [{"dimension": "What is the current launch approval status of Atlas Hidden?", "lifecycle": "continuous", "statement": "Atlas Hidden's governing release register records launch approval as granted.", "epistemic_form": "qualified_synthesis", "basis_evidence_handles": [{"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}, {"kind": "evidence", "token": "h_6304e5e8df4b466d0f866799"}]}], "keep": [], "tool": "update_object_state", "close": [], "object": {"kind": "object", "token": "h_421ef6c9c95c5f66e31716b0"}, "revise": [], "support": []}]}	0d6377029f61bbbc03a2cf041e9fa870ce963c032f99e11165284d6d863cc121	\N	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N
codex-mcp-search-preliminary	case-3-154a6c50	1	sattempt_2f8510ad879a98744ffa47fa33ff2a20	716c1d87cd239f9bf8509194091f81317d02046fc6456f868fdd947c092810d8	completed	{"calls": [{"add": [{"dimension": "What approval dependency governs Chain Project delivery, and is that dependency satisfied?", "lifecycle": "continuous", "statement": "Chain Project delivery requires Nimbus Service approval; Nimbus Service's governing approval register records production approval as granted, so this prerequisite is satisfied, without establishing Chain Project's overall delivery readiness.", "epistemic_form": "qualified_synthesis", "basis_evidence_handles": [{"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}, {"kind": "evidence", "token": "h_140c3d49ba046e195bb77c28"}, {"kind": "evidence", "token": "h_0e2b20eb3ccae41a272410e0"}]}], "keep": [], "tool": "update_object_state", "close": [], "object": {"kind": "object", "token": "h_4b92557efcb5a6d63b65b036"}, "revise": [], "support": []}]}	ec4cfa3206db5e1693c8b0e11994f2261fc0d8a34cecf620b7f7cde56171c184	\N	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N
codex-mcp-search-preliminary	case-4-661cbe31	1	sattempt_016f4985da7b4c7c22d1ad43e517da79	4bdb445479360ec4ffd42f669d4953c95269613d20fcdb38ba8c297b8982a60b	completed	{"calls": [{"add": [{"dimension": "What is the current governing launch decision for Conflict Project?", "lifecycle": "continuous", "statement": "Conflict Project's governing release register records approval as granted; separately, risk committee minutes report that launch remains blocked pending review.", "epistemic_form": "qualified_synthesis", "basis_evidence_handles": [{"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}, {"kind": "evidence", "token": "h_4391ef01dcf9a08b812da714"}, {"kind": "evidence", "token": "h_1f4cfee576d2c69e8ea9b6e0"}]}], "keep": [], "tool": "update_object_state", "close": [], "object": {"kind": "object", "token": "h_96f023015bab4a63e1e6dcee"}, "revise": [], "support": []}, {"tool": "open_investigation", "question": "Does the pending review reported by the risk committee remain an operative gate on Conflict Project launch despite the governing approval?", "materiality": "An operative review gate would directly determine whether Conflict Project can act on its governing launch approval.", "focus_objects": [{"kind": "object", "token": "h_96f023015bab4a63e1e6dcee"}], "resolution_need": "A governing release, risk, or review record establishing whether the pending review still blocks launch and, if so, the condition required to clear it.", "seed_evidence_handles": [{"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}, {"kind": "evidence", "token": "h_4391ef01dcf9a08b812da714"}, {"kind": "evidence", "token": "h_1f4cfee576d2c69e8ea9b6e0"}]}]}	5600983cebd69609f25ff7bc9e397bbbeb1c98e78d9c6f2cced08e1ce9f13209	\N	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N
codex-mcp-search-preliminary	case-5-2a3fd81c	1	sattempt_ba7210ba1474db0ad7c27bc0b978d739	9641b64cb41105ec20940c6ef880e1ad03c038b18d086b7500b0333d56caad7c	completed	{"calls": [{"add": [], "keep": [], "tool": "update_object_state", "close": [], "object": {"kind": "object", "token": "h_1939ee8f9fff766128a15bad"}, "revise": [{"entry": {"token": "olste_bd55e6c60b0daffb667c468d7986aacf"}, "statement": "Atlas Hidden's governing release register correction revokes launch approval and records launch as blocked.", "support_mode": "replace", "epistemic_form": "qualified_synthesis", "basis_evidence_handles": [{"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}, {"kind": "evidence", "token": "h_dd111bb6cb2892f68c448dac"}]}], "support": []}]}	48fa1446a818214b22e200391441a86a1eea73a74d793265630fc61f353a75ae	\N	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N
\.


--
-- Data for Name: background_learning_jobs; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.background_learning_jobs (tenant_id, access_scope_digest, principal_digest, job_id, batch_ids, through_batch_count, observed_through_sequence, snapshot, status, result, created_at, completed_at, fallback_owner_object_id) FROM stdin;
\.


--
-- Data for Name: investigation_seed_evidence; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.investigation_seed_evidence (tenant_id, investigation_id, evidence_id, evidence_sequence) FROM stdin;
codex-mcp-search-preliminary	inv_016f4985da7b4c7c22d1ad43e517da79	ev_7c21213afcf97ec23974ea11d1706ec7	7
codex-mcp-search-preliminary	inv_016f4985da7b4c7c22d1ad43e517da79	ev_bc7dda793b016cb8eda34eb28baf9666	8
codex-mcp-search-preliminary	inv_016f4985da7b4c7c22d1ad43e517da79	ev_94c4a2acf60e95a2f36a6e8081c231f6	9
\.


--
-- Data for Name: investigations; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.investigations (tenant_id, investigation_id, question, normalized_question, status, access_compartments, created_by_run, creation_ordinal, created_at, created_evidence_sequence, last_matched_evidence_sequence, last_evaluated_evidence_sequence, expires_after_evidence_sequence, closed_by_run, closed_at, close_reason, last_effect_run, last_effect_ordinal, last_effect_disposition, last_effect_digest, frontier_contract_version, materiality, resolution_need, focus_object_ids, working_state, next_needed, state_evidence_ids, progress_count, no_progress_count, last_progress_evidence_sequence, close_durability, represented_by_proposition_id, state_access_compartments) FROM stdin;
codex-mcp-search-preliminary	inv_016f4985da7b4c7c22d1ad43e517da79	Does the pending review reported by the risk committee remain an operative gate on Conflict Project launch despite the governing approval?	does the pending review reported by the risk committee remain an operative gate on conflict project launch despite the governing approval?	open	{}	case-4-661cbe31	1	2026-09-12 01:08:05.002122+05:45	9	9	9	5009	\N	\N	\N	\N	\N	\N	\N	2	An operative review gate would directly determine whether Conflict Project can act on its governing launch approval.	A governing release, risk, or review record establishing whether the pending review still blocks launch and, if so, the condition required to clear it.	{obj_98353dd48d14fa5e98d726ee6bb04740}	\N	\N	{}	0	0	\N	\N	\N	{}
\.


--
-- Data for Name: learning_batches; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.learning_batches (tenant_id, learning_run_id, learning_scope, access_scope_digest, from_learning_sequence, through_learning_sequence, trigger_entry_version_ids, request_digest, model_request, status, provider_calls, model_response, model_response_digest, state_transition, state_transition_digest, terminal_outcome, error_code, created_at, updated_at, contract_version) FROM stdin;
\.


--
-- Data for Name: learning_checkpoints; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.learning_checkpoints (tenant_id, learning_scope, access_scope_digest, last_processed_learning_sequence, updated_at) FROM stdin;
\.


--
-- Data for Name: learning_seeds; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.learning_seeds (tenant_id, seed_id, learning_run_id, learning_scope, access_scope_digest, seed_ordinal, seed_digest, seed_json, status, semantic_run_id, terminal_outcome, error_code, created_at, updated_at, state_transition, state_transition_digest) FROM stdin;
\.


--
-- Data for Name: object_local_state_effects; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.object_local_state_effects (tenant_id, semantic_run_id, effect_ordinal, effect_id, object_id, access_scope_digest, state_version, prior_state_version, object_version, summary, supporting_evidence_ids, prior_effect_digest, effect_digest, created_at, formation_context, formation_context_digest, state_contract_version, active_entry_version_ids, active_entry_set_digest) FROM stdin;
codex-mcp-search-preliminary	case-1-2f3e5291	1	olse_c75fcbe9c3a4dc38cc7d1a0fdfc70df0	obj_27394189df6ac486e75bb7c3397bb03f	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	0	1	\N	{ev_fd221860feab7d859b074b6668438c96}	\N	462f4705235283ae234a2fe6575df86a70eda0f70fa6d5e8b77924475fedc3bd	2026-09-12 01:08:05.002122+05:45	{"model_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96"], "search_evidence_ids": [], "turn_request_digest": "40181ff54b2810e1723a8ef7fed805c05fed363e97a116173ee686c9379fe8a7", "previous_evidence_id": null, "trigger_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96"], "visible_propositions": [], "historical_state_inputs": [], "reconciliation_evidence_ids": [], "investigation_context_digest": null}	5b14286cb3cde44b66c8388d50dbacb854cb75d3edab970aa6bbe266f69d6bd4	2	{olstev_a209cb1d798dd5027a3ac4a6ee1b67ae}	9fbd2c7ff080519f8a4957fa4835907db24f603f2ec44596fb73b254e1d80826
codex-mcp-search-preliminary	case-2-ebae90c3	1	olse_596f6bf339585c141c38e64e4d6c0f1b	obj_179fce005eb19ab6cfe253e2861e04fe	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	0	2	\N	{ev_66c0fd21dd249bb0c6ba375141ddca84,ev_17b5b0726e858e92190d040057db6404}	\N	1592d0a36ffa2344da968842fbbb74596efd8123504a74165676ff337df7a583	2026-09-12 01:08:05.002122+05:45	{"model_evidence_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "search_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "turn_request_digest": "6a998232909570ca5bd324fcecdea4424f3064ea604f449bcb00d3d643688aea", "previous_evidence_id": null, "trigger_evidence_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84"], "visible_propositions": [], "historical_state_inputs": [], "reconciliation_evidence_ids": [], "investigation_context_digest": null}	7d01ec35f5455b3aac32bf823f84fd31c330834d0fbb062ea20ef8be03fe8191	2	{olstev_5c45cc601820a55594fd6d6c70eb812e}	fd7d022dbcaaedfede8be07f7b998b3ffb005433bfe20df940ab2accf75d2865
codex-mcp-search-preliminary	case-3-154a6c50	1	olse_2f8510ad879a98744ffa47fa33ff2a20	obj_456812f55ef1bfb974f96cb5b989a448	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	0	3	\N	{ev_c2bc954388e6afed0058deb80ccd2bc4,ev_3fe56c30f2f352cf8f663dd2980e0587,ev_f967dc157e108473684b4459b9bb2623}	\N	3a3366f25d8c157ebb478a2f814237ecb9b1e9855bccf02543249472891a7aca	2026-09-12 01:08:05.002122+05:45	{"model_evidence_ids": ["ev_c2bc954388e6afed0058deb80ccd2bc4", "ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "search_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "turn_request_digest": "4aff9576859e97843e65960a8e8a0e95fd980217728df407730094bffdee5faf", "previous_evidence_id": null, "trigger_evidence_ids": ["ev_c2bc954388e6afed0058deb80ccd2bc4"], "visible_propositions": [], "historical_state_inputs": [], "reconciliation_evidence_ids": [], "investigation_context_digest": null}	df0ee3d772e06c7f6138e5f38aaf10a7977656a320dd2f775550f48c1b811c4d	2	{olstev_02ec04375ae9eabe107d7149c232b37b}	74f0276c4460ea0690f76e6a594b61f2e24e765eff0208afec8f5a5c5f71705a
codex-mcp-search-preliminary	case-4-661cbe31	1	olse_016f4985da7b4c7c22d1ad43e517da79	obj_98353dd48d14fa5e98d726ee6bb04740	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	0	5	\N	{ev_7c21213afcf97ec23974ea11d1706ec7,ev_bc7dda793b016cb8eda34eb28baf9666,ev_94c4a2acf60e95a2f36a6e8081c231f6}	\N	2e288100eb75f4f15065655810e0a7c74f2119c9dd41f7f4ecad3407ff16a652	2026-09-12 01:08:05.002122+05:45	{"model_evidence_ids": ["ev_7c21213afcf97ec23974ea11d1706ec7", "ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_c2bc954388e6afed0058deb80ccd2bc4", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "search_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_c2bc954388e6afed0058deb80ccd2bc4", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "turn_request_digest": "a1d78f91d2a9dd98c4141171b8263a17a2252eaa27467110b26a2d71e3587c79", "previous_evidence_id": null, "trigger_evidence_ids": ["ev_7c21213afcf97ec23974ea11d1706ec7"], "visible_propositions": [], "historical_state_inputs": [], "reconciliation_evidence_ids": [], "investigation_context_digest": null}	a8c7a251cda65f39e9d1b9d5e7bbda74cf374e55932026222502600ecdbb55b7	2	{olstev_6322a2f2b077179616cc405522688b18}	2f234cb8a7f68eaa4b92e93429ffcfbeb0f3d01455ebec939df72c8fb01efa11
codex-mcp-search-preliminary	case-5-2a3fd81c	1	olse_ba7210ba1474db0ad7c27bc0b978d739	obj_179fce005eb19ab6cfe253e2861e04fe	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	2	1	2	\N	{ev_f004882e7f99e21aa062b7ff52a8e658,ev_ca050507d3dfe49c495c38cedda43c40}	1592d0a36ffa2344da968842fbbb74596efd8123504a74165676ff337df7a583	0001069fe7e9f1ed3345d0519596e3004d9ac6f53c82325b5d9730223d966d37	2026-09-12 01:08:05.002122+05:45	{"model_evidence_ids": ["ev_f004882e7f99e21aa062b7ff52a8e658", "ev_fd221860feab7d859b074b6668438c96", "ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_ca050507d3dfe49c495c38cedda43c40"], "search_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_ca050507d3dfe49c495c38cedda43c40"], "turn_request_digest": "bf330228c6265cbb3dfc734d8018c403c19678f9225e673c8be973da223ea83c", "previous_evidence_id": null, "trigger_evidence_ids": ["ev_f004882e7f99e21aa062b7ff52a8e658"], "visible_propositions": [], "historical_state_inputs": [], "reconciliation_evidence_ids": [], "investigation_context_digest": null}	d31ba48073a52fac068c133d72f1e0db9434d6b5ce909d804f0440f3803e4828	2	{olstev_ec9931eb72ea4013cf5d1cbb5b8224d2}	72b585b85df4eca73f7dca49e4a62d3e59c9045718fe94070f8035fde6d0d935
\.


--
-- Data for Name: object_local_state_entry_support_edges; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.object_local_state_entry_support_edges (tenant_id, support_edge_id, entry_version_id, evidence_id, semantic_run_id, operation_ordinal, support_digest, created_at) FROM stdin;
\.


--
-- Data for Name: object_local_state_entry_versions; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.object_local_state_entry_versions (tenant_id, entry_id, entry_version, entry_version_id, object_id, access_scope_digest, operation_ordinal, operation, statement, basis_evidence_ids, grounded_object_ids, predecessor_version_id, close_disposition, close_reason, formation_effect_id, entry_version_digest, created_at, formation_mode, basis_state_entry_version_ids, learning_receipt_digest, learning_sequence, dimension, support_mode, lifecycle) FROM stdin;
codex-mcp-search-preliminary	olste_ea22d92c9eaff4f40dfee814e15f80d1	1	olstev_a209cb1d798dd5027a3ac4a6ee1b67ae	obj_27394189df6ac486e75bb7c3397bb03f	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	add	Direct Project has been granted launch approval in the governing release register.	{ev_fd221860feab7d859b074b6668438c96}	{obj_27394189df6ac486e75bb7c3397bb03f}	\N	\N	\N	olse_c75fcbe9c3a4dc38cc7d1a0fdfc70df0	b2141b440efedd654171fcb826ba6e6ab974313c32476d1e03ca36af55cdd251	2026-09-12 01:08:05.002122+05:45	observed	{}	\N	1	What is the current launch approval status of Direct Project?	replace	continuous
codex-mcp-search-preliminary	olste_bd55e6c60b0daffb667c468d7986aacf	1	olstev_5c45cc601820a55594fd6d6c70eb812e	obj_179fce005eb19ab6cfe253e2861e04fe	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	add	Qualified synthesis: Atlas Hidden's governing release register records launch approval as granted.	{ev_66c0fd21dd249bb0c6ba375141ddca84,ev_17b5b0726e858e92190d040057db6404}	{obj_179fce005eb19ab6cfe253e2861e04fe}	\N	\N	\N	olse_596f6bf339585c141c38e64e4d6c0f1b	7b814259be57d3a30896e0cc185b782bb8d24d57cf36f01dda331b24cdbb2b4c	2026-09-12 01:08:05.002122+05:45	observed	{}	\N	2	What is the current launch approval status of Atlas Hidden?	replace	continuous
codex-mcp-search-preliminary	olste_4beb5d5805d03f4de5d62c0a799e8bd5	1	olstev_02ec04375ae9eabe107d7149c232b37b	obj_456812f55ef1bfb974f96cb5b989a448	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	add	Qualified synthesis: Chain Project delivery requires Nimbus Service approval; Nimbus Service's governing approval register records production approval as granted, so this prerequisite is satisfied, without establishing Chain Project's overall delivery readiness.	{ev_c2bc954388e6afed0058deb80ccd2bc4,ev_3fe56c30f2f352cf8f663dd2980e0587,ev_f967dc157e108473684b4459b9bb2623}	{obj_456812f55ef1bfb974f96cb5b989a448,obj_517ab78a83ecce29c611f7799cf2d1f7}	\N	\N	\N	olse_2f8510ad879a98744ffa47fa33ff2a20	4b0be03fa167b02dde5c317ad4e744246a2ee30b5831aedae4352bfa3b14cae6	2026-09-12 01:08:05.002122+05:45	observed	{}	\N	3	What approval dependency governs Chain Project delivery, and is that dependency satisfied?	replace	continuous
codex-mcp-search-preliminary	olste_80f215d01bcb31386f98f30be434eb5e	1	olstev_6322a2f2b077179616cc405522688b18	obj_98353dd48d14fa5e98d726ee6bb04740	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	add	Qualified synthesis: Conflict Project's governing release register records approval as granted; separately, risk committee minutes report that launch remains blocked pending review.	{ev_7c21213afcf97ec23974ea11d1706ec7,ev_bc7dda793b016cb8eda34eb28baf9666,ev_94c4a2acf60e95a2f36a6e8081c231f6}	{obj_98353dd48d14fa5e98d726ee6bb04740}	\N	\N	\N	olse_016f4985da7b4c7c22d1ad43e517da79	151ad257d76e21bc71c8a84955ca8d0ffab36d885722e6d9eeb668382199e6df	2026-09-12 01:08:05.002122+05:45	observed	{}	\N	4	What is the current governing launch decision for Conflict Project?	replace	continuous
codex-mcp-search-preliminary	olste_bd55e6c60b0daffb667c468d7986aacf	2	olstev_ec9931eb72ea4013cf5d1cbb5b8224d2	obj_179fce005eb19ab6cfe253e2861e04fe	275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6	1	revise	Qualified synthesis: Atlas Hidden's governing release register correction revokes launch approval and records launch as blocked.	{ev_f004882e7f99e21aa062b7ff52a8e658,ev_ca050507d3dfe49c495c38cedda43c40}	{obj_179fce005eb19ab6cfe253e2861e04fe}	olstev_5c45cc601820a55594fd6d6c70eb812e	\N	\N	olse_ba7210ba1474db0ad7c27bc0b978d739	d33eda7883549c6fb39ff502cf1429e2e589e2a8e405de46d58800bb5fb0730d	2026-09-12 01:08:05.002122+05:45	observed	{}	\N	5	What is the current launch approval status of Atlas Hidden?	replace	continuous
\.


--
-- Data for Name: runs; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.runs (tenant_id, semantic_run_id, mode, request_digest, context_digest, config_digest, provider_id, model_version, prompt_version, protocol_version, retrieval_version, visible_handles, status, semantic_calls, search_count, repair_count, terminal_outcome, created_at, updated_at, lease_owner, lease_generation, lease_until, investigation_context, object_state_context) FROM stdin;
codex-mcp-search-preliminary	case-1-2f3e5291	assimilate	d9fd4b0220585a29f3fa7d3c88e4a7825a676476f746be203f0c5d61e9935eec	5dc69f977f988e8ee16989804139b7121955d78f944ebe0b84f2445bbbb1f065	5584a7a115e5eb6a6b12b1558929433a98a1d1a3f5ee7f9cbc332e9270be274a	codex-cli-mcp-preliminary	live-configured	semantic-object-state-only-v76-native-search	capability-calls-v56	deterministic-algebra-v2	["evidence:h_dd936ae496287d6eeaf2e335", "object:h_42d3e028f46bd6756f937ac1", "object:h_7910c38302fc058c634d26f2", "object:h_aeaaa5c273be258105f7222d", "object:h_ed14f0a54d6a8da601faee2b", "object:h_ed40ba98f591080b4339ccbd", "source_instance:h_5a6396a9177e452e866ebe94"]	completed	1	0	0	{"mode": "assimilate", "answer": null, "abstain": null, "repairs": 0, "replayed": false, "searches": 0, "no_change": null, "tenant_id": "codex-mcp-search-preliminary", "error_code": null, "disposition": "completed_with_writes", "memory_commit": null, "semantic_calls": 1, "semantic_run_id": "case-1-2f3e5291", "answer_citations": [], "semantic_repairs": 0, "trigger_accounting": [{"disposition": "contributed", "evidence_id": "ev_fd221860feab7d859b074b6668438c96"}], "object_state_receipt": {"updates": [{"object_id": "obj_27394189df6ac486e75bb7c3397bb03f", "effect_digest": "462f4705235283ae234a2fe6575df86a70eda0f70fa6d5e8b77924475fedc3bd", "state_version": 1}], "supports": []}, "protocol_corrections": 0, "investigation_receipt": null, "answer_search_coverage": null, "rejected_noncanonical_calls": []}	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N	1	\N	{"records": [], "question_uncertainties": [], "expired_investigation_ids": [], "open_investigation_backlog": 0}	{"targets": [{"aliases": [], "current": null, "object_id": "obj_27394189df6ac486e75bb7c3397bb03f", "object_kind": "project", "write_scope": "direct", "canonical_name": "Direct Project", "object_version": 1, "state_access_scope_digest": null}], "context_objects": [], "history_windows": [], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6"}
codex-mcp-search-preliminary	case-3-154a6c50	assimilate	a634a8ac4764d10c09aa51847eb4f61757bce4238ea90bd5c072c179912a51e6	630e60eebc5f2a803c2daac864e6962dafae96db01a55daef741d5b6fe663f03	61fa388131d63ef99ae75948d5085e89197f5d6169cbd0d247b2018fe001564e	codex-cli-mcp-preliminary	live-configured	semantic-object-state-only-v76-native-search	capability-calls-v56	deterministic-algebra-v2	["evidence:h_c2c8ccb05843fc13e71f8d47", "object:h_0439ba2cee963b6d2b15dc84", "object:h_4b92557efcb5a6d63b65b036", "object:h_7864fbacbc3315538d3d0fe7", "object:h_aec272e4511e2698b300c1a3", "object:h_d362defc0173b6b107f1e7af", "source_instance:h_992d4cb2b0327934d2cb955d"]	completed	1	1	0	{"mode": "assimilate", "answer": null, "abstain": null, "repairs": 0, "replayed": false, "searches": 1, "no_change": null, "tenant_id": "codex-mcp-search-preliminary", "error_code": null, "disposition": "completed_with_writes", "memory_commit": null, "semantic_calls": 1, "semantic_run_id": "case-3-154a6c50", "answer_citations": [], "semantic_repairs": 0, "trigger_accounting": [{"disposition": "contributed", "evidence_id": "ev_c2bc954388e6afed0058deb80ccd2bc4"}], "object_state_receipt": {"updates": [{"object_id": "obj_456812f55ef1bfb974f96cb5b989a448", "effect_digest": "3a3366f25d8c157ebb478a2f814237ecb9b1e9855bccf02543249472891a7aca", "state_version": 1}], "supports": []}, "protocol_corrections": 0, "investigation_receipt": null, "answer_search_coverage": null, "rejected_noncanonical_calls": []}	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N	1	\N	{"records": [], "question_uncertainties": [], "expired_investigation_ids": [], "open_investigation_backlog": 0}	{"targets": [{"aliases": [], "current": null, "object_id": "obj_456812f55ef1bfb974f96cb5b989a448", "object_kind": "project", "write_scope": "direct", "canonical_name": "Chain Project", "object_version": 3, "state_access_scope_digest": null}], "context_objects": [], "history_windows": [], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6"}
codex-mcp-search-preliminary	case-2-ebae90c3	assimilate	d2e25db949493b1142a3097eee50f32e2156f32b4e2dae267fe9d1ffb1464ef7	c5b1e82924e6411f8bb344a4eb327c9b183baf822d6755072d92df46791c1a91	5584a7a115e5eb6a6b12b1558929433a98a1d1a3f5ee7f9cbc332e9270be274a	codex-cli-mcp-preliminary	live-configured	semantic-object-state-only-v76-native-search	capability-calls-v56	deterministic-algebra-v2	["evidence:h_53bb81170656e084fd17cf33", "object:h_00173bca4eb4cf1cde7015b5", "object:h_421ef6c9c95c5f66e31716b0", "object:h_442495fc0a89f95c4e9c57c4", "object:h_8f07cfe728f937761d65ad09", "object:h_f7e40801408d7aabb83430e3", "source_instance:h_864b2430c5cd237e9f0458f3"]	completed	1	1	0	{"mode": "assimilate", "answer": null, "abstain": null, "repairs": 0, "replayed": false, "searches": 1, "no_change": null, "tenant_id": "codex-mcp-search-preliminary", "error_code": null, "disposition": "completed_with_writes", "memory_commit": null, "semantic_calls": 1, "semantic_run_id": "case-2-ebae90c3", "answer_citations": [], "semantic_repairs": 0, "trigger_accounting": [{"disposition": "contributed", "evidence_id": "ev_66c0fd21dd249bb0c6ba375141ddca84"}], "object_state_receipt": {"updates": [{"object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "effect_digest": "1592d0a36ffa2344da968842fbbb74596efd8123504a74165676ff337df7a583", "state_version": 1}], "supports": []}, "protocol_corrections": 0, "investigation_receipt": null, "answer_search_coverage": null, "rejected_noncanonical_calls": []}	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N	1	\N	{"records": [], "question_uncertainties": [], "expired_investigation_ids": [], "open_investigation_backlog": 0}	{"targets": [{"aliases": [], "current": null, "object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "object_kind": "project", "write_scope": "direct", "canonical_name": "Atlas Hidden", "object_version": 2, "state_access_scope_digest": null}], "context_objects": [], "history_windows": [], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6"}
codex-mcp-search-preliminary	case-4-661cbe31	assimilate	0ccbd2331c893e34d25a641409e5561b2bd3ff9861e3fbe505bebb4c95934c65	0f021cdb7557d5b3227764a8f42ed66c9bdbe9219bc020fa46985703af52dc11	5584a7a115e5eb6a6b12b1558929433a98a1d1a3f5ee7f9cbc332e9270be274a	codex-cli-mcp-preliminary	live-configured	semantic-object-state-only-v76-native-search	capability-calls-v56	deterministic-algebra-v2	["evidence:h_38236cf8a0a6af70df15451e", "object:h_6becd626b9426a47862c8868", "object:h_839225579b2c24a61b5364ac", "object:h_846230e0167c492e206e9317", "object:h_8f34172dc13a9dbff0edb0df", "object:h_96f023015bab4a63e1e6dcee", "source_instance:h_3d780e3ece43837001189ccb"]	completed	1	1	0	{"mode": "assimilate", "answer": null, "abstain": null, "repairs": 0, "replayed": false, "searches": 1, "no_change": null, "tenant_id": "codex-mcp-search-preliminary", "error_code": null, "disposition": "completed_with_writes", "memory_commit": null, "semantic_calls": 1, "semantic_run_id": "case-4-661cbe31", "answer_citations": [], "semantic_repairs": 0, "trigger_accounting": [{"disposition": "contributed", "evidence_id": "ev_7c21213afcf97ec23974ea11d1706ec7"}], "object_state_receipt": {"updates": [{"object_id": "obj_98353dd48d14fa5e98d726ee6bb04740", "effect_digest": "2e288100eb75f4f15065655810e0a7c74f2119c9dd41f7f4ecad3407ff16a652", "state_version": 1}], "supports": []}, "protocol_corrections": 0, "investigation_receipt": {"settlements": [], "opened_investigation_ids": ["inv_016f4985da7b4c7c22d1ad43e517da79"], "expired_investigation_ids": [], "open_investigation_backlog": 1, "rejected_investigation_ids": [], "resolved_investigation_ids": [], "kept_open_investigation_ids": [], "deduplicated_investigation_ids": []}, "answer_search_coverage": null, "rejected_noncanonical_calls": []}	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N	1	\N	{"records": [], "question_uncertainties": [], "expired_investigation_ids": [], "open_investigation_backlog": 0}	{"targets": [{"aliases": [], "current": null, "object_id": "obj_98353dd48d14fa5e98d726ee6bb04740", "object_kind": "project", "write_scope": "direct", "canonical_name": "Conflict Project", "object_version": 5, "state_access_scope_digest": null}], "context_objects": [], "history_windows": [], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6"}
codex-mcp-search-preliminary	case-5-2a3fd81c	assimilate	296e3c9a2a6b4c188f79496999b3af32efbd4474b19cd351198b1fd4131b3228	f394c0fb71597ba45ead91388722b9d764d1e865f4e920c3e52580742b0f4131	5584a7a115e5eb6a6b12b1558929433a98a1d1a3f5ee7f9cbc332e9270be274a	codex-cli-mcp-preliminary	live-configured	semantic-object-state-only-v76-native-search	capability-calls-v56	deterministic-algebra-v2	["evidence:h_bbcd8f79a62ee9702a6de091", "object:h_1939ee8f9fff766128a15bad", "object:h_3708126235111f1cf3ee55ca", "object:h_9277f323a7cd00d13971eab5", "object:h_dadf29ce2ac530350ba60f00", "object:h_eecc9eac6b9d3a4554eec141", "source_instance:h_658cb7de67a14ea8c81fcc89"]	completed	1	1	0	{"mode": "assimilate", "answer": null, "abstain": null, "repairs": 0, "replayed": false, "searches": 1, "no_change": null, "tenant_id": "codex-mcp-search-preliminary", "error_code": null, "disposition": "completed_with_writes", "memory_commit": null, "semantic_calls": 1, "semantic_run_id": "case-5-2a3fd81c", "answer_citations": [], "semantic_repairs": 0, "trigger_accounting": [{"disposition": "contributed", "evidence_id": "ev_f004882e7f99e21aa062b7ff52a8e658"}], "object_state_receipt": {"updates": [{"object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "effect_digest": "0001069fe7e9f1ed3345d0519596e3004d9ac6f53c82325b5d9730223d966d37", "state_version": 2}], "supports": []}, "protocol_corrections": 0, "investigation_receipt": null, "answer_search_coverage": null, "rejected_noncanonical_calls": []}	2026-09-12 01:08:05.002122+05:45	2026-09-12 01:08:05.002122+05:45	\N	1	\N	{"records": [], "question_uncertainties": [], "expired_investigation_ids": [], "open_investigation_backlog": 0}	{"targets": [{"aliases": [], "current": {"summary": "Qualified synthesis: Atlas Hidden's governing release register records launch approval as granted.", "object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "created_at": "2026-09-12T01:08:05.002122+05:45", "effect_digest": "1592d0a36ffa2344da968842fbbb74596efd8123504a74165676ff337df7a583", "state_version": 1, "active_entries": [{"handle": {"token": "olste_bd55e6c60b0daffb667c468d7986aacf"}, "entry_id": "olste_bd55e6c60b0daffb667c468d7986aacf", "dimension": "What is the current launch approval status of Atlas Hidden?", "lifecycle": "continuous", "statement": "Qualified synthesis: Atlas Hidden's governing release register records launch approval as granted.", "created_at": "2026-09-12T01:08:05.002122+05:45", "effective_at": "2026-09-12T00:41:05.002122+05:45", "support_mode": "replace", "entry_version": 1, "formation_mode": "observed", "entry_version_id": "olstev_5c45cc601820a55594fd6d6c70eb812e", "basis_evidence_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404"], "basis_quality_flags": [], "grounded_object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe"], "entry_version_digest": "7b814259be57d3a30896e0cc185b782bb8d24d57cf36f01dda331b24cdbb2b4c", "support_evidence_ids": ["ev_17b5b0726e858e92190d040057db6404", "ev_66c0fd21dd249bb0c6ba375141ddca84"], "predecessor_version_id": null, "learning_receipt_digest": null, "corroborating_evidence_ids": [], "support_grounded_object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe"], "basis_state_entry_version_ids": []}], "object_version": 2, "formation_context": {"model_evidence_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "search_evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "turn_request_digest": "6a998232909570ca5bd324fcecdea4424f3064ea604f449bcb00d3d643688aea", "previous_evidence_id": null, "trigger_evidence_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84"], "visible_propositions": [], "historical_state_inputs": [], "reconciliation_evidence_ids": [], "investigation_context_digest": null}, "state_contract_version": 2, "active_entry_set_digest": "fd7d022dbcaaedfede8be07f7b998b3ffb005433bfe20df940ab2accf75d2865", "supporting_evidence_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404"], "active_entry_version_ids": ["olstev_5c45cc601820a55594fd6d6c70eb812e"], "formation_context_digest": "7d01ec35f5455b3aac32bf823f84fd31c330834d0fbb062ea20ef8be03fe8191"}, "object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "object_kind": "project", "write_scope": "direct", "canonical_name": "Atlas Hidden", "object_version": 2, "state_access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6"}], "context_objects": [{"aliases": [], "object_id": "obj_179fce005eb19ab6cfe253e2861e04fe", "object_kind": "project", "canonical_name": "Atlas Hidden"}], "history_windows": [], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6"}
\.


--
-- Data for Name: searches; Type: TABLE DATA; Schema: semantic_runs; Owner: -
--

COPY semantic_runs.searches (tenant_id, semantic_run_id, search_ordinal, attempt_number, request_json, request_digest, result_digest, result_summary, completed_at, replay_payload_version, replay_payload, tool_result_digest, elapsed_milliseconds) FROM stdin;
codex-mcp-search-preliminary	case-2-ebae90c3	1	1	{"budget": {"max_results": 20, "max_characters": 20000}, "anchors": {"mode": "assimilation", "shown_handles": [{"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}, {"kind": "object", "token": "h_00173bca4eb4cf1cde7015b5"}, {"kind": "object", "token": "h_421ef6c9c95c5f66e31716b0"}, {"kind": "object", "token": "h_442495fc0a89f95c4e9c57c4"}, {"kind": "object", "token": "h_8f07cfe728f937761d65ad09"}, {"kind": "object", "token": "h_f7e40801408d7aabb83430e3"}, {"kind": "source_instance", "token": "h_864b2430c5cd237e9f0458f3"}], "object_handles": [{"kind": "object", "token": "h_00173bca4eb4cf1cde7015b5"}, {"kind": "object", "token": "h_421ef6c9c95c5f66e31716b0"}, {"kind": "object", "token": "h_442495fc0a89f95c4e9c57c4"}, {"kind": "object", "token": "h_8f07cfe728f937761d65ad09"}, {"kind": "object", "token": "h_f7e40801408d7aabb83430e3"}], "source_handles": [{"kind": "source_instance", "token": "h_864b2430c5cd237e9f0458f3"}], "shown_evidence_handles": [{"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}], "trigger_evidence_handles": [{"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}], "current_proposition_handles": [], "historical_proposition_handles": []}, "snapshot": {"scope_id": "case-2-ebae90c3", "frozen_at": "2026-09-12T01:08:16.007478+05:45", "fusion_version": "integer-rrf-v4", "program_version": "retrieval-algebra-v3", "compiler_version": "deterministic-query-v3", "candidate_backend": null, "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "candidate_backend_omission": null, "document_entitlement_version": 0}, "questions": ["What governing company record establishes the current launch status of Atlas Hidden?", "Has Atlas Hidden launched, been delayed, cancelled, or remained pending, and what authoritative record supports that status?"], "hard_object_handles": []}	96d1541d2f6c93ab0b01836828b15c18f39d6f3c11b9ae43652d5763ca2bf56c	9d3a29b9d56de2a43cdc484d5e3c85ec20dd7d926c14b4466df290112090b0b1	{"budget": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 8, "omitted_results": 0, "selected_results": 8}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 8, "consumed_characters": 2876, "mandatory_closure_results": 0}, "coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_66c26047884fbc93bd8d0d9c"}, {"kind": "source_instance", "token": "h_59427e33d71ef7189a3aa48b"}, {"kind": "source_instance", "token": "h_2db8ec81d57884736164727b"}, {"kind": "source_instance", "token": "h_5c6eb4e193da8b109345de83"}, {"kind": "source_instance", "token": "h_a0ebba38912648a290368ded"}, {"kind": "source_instance", "token": "h_3638728b51303d4a5125837f"}, {"kind": "source_instance", "token": "h_864b2430c5cd237e9f0458f3"}, {"kind": "source_instance", "token": "h_94bf8c5727654c782479ad81"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "document_entitlement_version": 0}, "plan_digest": "5f88818240fee064e301ec055890639c448dae3bde506cde5f4bd2468832cd4e", "result_count": 8, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}, "reasons": ["lexical", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_6304e5e8df4b466d0f866799"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_52a23166d5b666da03cc2389"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_849cd9b7c92dbcf215f0d778"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_53476e12f8753f67af3d11c3"}, "reasons": ["lexical", "fused"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_027b1e5dd286d32ef937a901"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_af1cba7d04f85d6aac6d78d8"}, "reasons": ["lexical", "fused"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_5cf1c68f23acc1f134f33371"}, "reasons": ["lexical", "source", "fused"]}], "object_handles": ["object:h_00173bca4eb4cf1cde7015b5", "object:h_421ef6c9c95c5f66e31716b0", "object:h_442495fc0a89f95c4e9c57c4", "object:h_8f07cfe728f937761d65ad09", "object:h_f7e40801408d7aabb83430e3"], "source_handles": ["source_instance:h_2db8ec81d57884736164727b", "source_instance:h_3638728b51303d4a5125837f", "source_instance:h_59427e33d71ef7189a3aa48b", "source_instance:h_5c6eb4e193da8b109345de83", "source_instance:h_66c26047884fbc93bd8d0d9c", "source_instance:h_864b2430c5cd237e9f0458f3", "source_instance:h_94bf8c5727654c782479ad81", "source_instance:h_a0ebba38912648a290368ded"], "evidence_handles": ["evidence:h_027b1e5dd286d32ef937a901", "evidence:h_52a23166d5b666da03cc2389", "evidence:h_53476e12f8753f67af3d11c3", "evidence:h_53bb81170656e084fd17cf33", "evidence:h_5cf1c68f23acc1f134f33371", "evidence:h_6304e5e8df4b466d0f866799", "evidence:h_849cd9b7c92dbcf215f0d778", "evidence:h_af1cba7d04f85d6aac6d78d8"], "information_needs": [{"need_id": "need-1", "coverage": {"omissions": [], "truncated": false, "programs_attempted": 7, "unavailable_pathways": []}, "question_digest": "5b4ffd7805dc8f1473124d61b16f065152921de179f8ac8c47795cb73fa2f64f", "program_receipts": [{"pathway": "lexical", "program_id": "10a05ebb79c1395f0adca05ffc00ad432c740375e1d59753d411c1fc7b5a235e", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "1906365a1b33052dad04f734438517dff844e62a5406f42d9ecfa85459d3a494", "unavailable": false, "candidate_count": 2}, {"pathway": "lexical", "program_id": "1aa95fc9649c2f31f1be16d909d0d8e27909ba03904ab3609fe3965df2e446e5", "unavailable": false, "candidate_count": 8}, {"pathway": "lexical", "program_id": "86f27301044cefd6fc7935782aca1fa7c9ac7ea9e2c7244c2bbdc037ec7485a9", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "87604281950ed58e8b331b5d3bf842340f88d98b47d199afc07f7f0a6c4aca9c", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "8c2f60690c1313cfba579defaec165d531391727edeb69dd0cad61ba9b49be05", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "95ccb17a3f3045664bf3dc2858ec1dba37d70174554e25e65495ed1f201256a8", "unavailable": false, "candidate_count": 0}], "relevant_handles": ["evidence:h_027b1e5dd286d32ef937a901", "evidence:h_52a23166d5b666da03cc2389", "evidence:h_53476e12f8753f67af3d11c3", "evidence:h_53bb81170656e084fd17cf33", "evidence:h_5cf1c68f23acc1f134f33371", "evidence:h_6304e5e8df4b466d0f866799", "evidence:h_849cd9b7c92dbcf215f0d778", "evidence:h_af1cba7d04f85d6aac6d78d8"]}, {"need_id": "need-2", "coverage": {"omissions": [], "truncated": false, "programs_attempted": 10, "unavailable_pathways": []}, "question_digest": "aae98debf85a73d138c0c2531953a7a8bc907c77ef92e37cf4c4fdfbded12afd", "program_receipts": [{"pathway": "lexical", "program_id": "1e381f42fb74d8de3e5f0791b8b262664bcedd282698cfbf2dbcd1b532435cee", "unavailable": false, "candidate_count": 2}, {"pathway": "lexical", "program_id": "37498fdc11218a874cda69250387a70aa5fdc0849ce91d9202a926fbbd937b3d", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "4c66930bd744e257f94168f59221bc6f4d5320b7a6b07b529ba88ddf628a9c21", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "6299bd8655022ee74f1481a2b4c5d95dcdcc61f3269ddc22c3e3a0b1b2eef024", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "7b3310db5ec82c1e95eee2b24868e6535ec15881418a0358d33c925309f71cb8", "unavailable": false, "candidate_count": 5}, {"pathway": "provenance", "program_id": "ae7fe5cdcb49492b6094c0e5b8de451f00fca4190aec5bdb773972a5932bd1bd", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "b8e0f75c1cc5f4cc051abc52c30086dcd6dbad122ab5ba2c07166ba1a3da4aa7", "unavailable": false, "candidate_count": 0}, {"pathway": "provenance", "program_id": "c2d900d654a16a03906fbae2617edc88ca414a31c4982128ed4fd6f145e8f219", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "d433826c7a9de46beae878b6a6723b77dfda40ff21e96c5503e0ad4e7ddf9a0d", "unavailable": false, "candidate_count": 4}, {"pathway": "lexical", "program_id": "f849e7751048efb3741d44c1c869ad6df8f18b50f63ddc4ddf5e7fcb4447811d", "unavailable": false, "candidate_count": 0}], "relevant_handles": ["evidence:h_027b1e5dd286d32ef937a901", "evidence:h_52a23166d5b666da03cc2389", "evidence:h_53476e12f8753f67af3d11c3", "evidence:h_53bb81170656e084fd17cf33", "evidence:h_5cf1c68f23acc1f134f33371", "evidence:h_6304e5e8df4b466d0f866799", "evidence:h_849cd9b7c92dbcf215f0d778", "evidence:h_af1cba7d04f85d6aac6d78d8"]}], "proposition_handles": [], "counterevidence_handles": [], "evidence_candidate_handles": ["evidence:h_027b1e5dd286d32ef937a901", "evidence:h_52a23166d5b666da03cc2389", "evidence:h_53476e12f8753f67af3d11c3", "evidence:h_53bb81170656e084fd17cf33", "evidence:h_5cf1c68f23acc1f134f33371", "evidence:h_6304e5e8df4b466d0f866799", "evidence:h_849cd9b7c92dbcf215f0d778", "evidence:h_af1cba7d04f85d6aac6d78d8"]}	2026-09-12 01:08:05.002122+05:45	1	{"version": 1, "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe", "obj_27394189df6ac486e75bb7c3397bb03f", "obj_456812f55ef1bfb974f96cb5b989a448", "obj_517ab78a83ecce29c611f7799cf2d1f7", "obj_98353dd48d14fa5e98d726ee6bb04740"], "plan_digest": "5f88818240fee064e301ec055890639c448dae3bde506cde5f4bd2468832cd4e", "evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "result_count": 8, "budget_report": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 8, "omitted_results": 0, "selected_results": 8}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 8, "consumed_characters": 2876, "mandatory_closure_results": 0}, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}, "reasons": ["lexical", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_6304e5e8df4b466d0f866799"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_52a23166d5b666da03cc2389"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_849cd9b7c92dbcf215f0d778"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_53476e12f8753f67af3d11c3"}, "reasons": ["lexical", "fused"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_027b1e5dd286d32ef937a901"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_af1cba7d04f85d6aac6d78d8"}, "reasons": ["lexical", "fused"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_5cf1c68f23acc1f134f33371"}, "reasons": ["lexical", "source", "fused"]}], "source_handles": [{"kind": "source_instance", "token": "h_66c26047884fbc93bd8d0d9c"}, {"kind": "source_instance", "token": "h_59427e33d71ef7189a3aa48b"}, {"kind": "source_instance", "token": "h_2db8ec81d57884736164727b"}, {"kind": "source_instance", "token": "h_5c6eb4e193da8b109345de83"}, {"kind": "source_instance", "token": "h_a0ebba38912648a290368ded"}, {"kind": "source_instance", "token": "h_3638728b51303d4a5125837f"}, {"kind": "source_instance", "token": "h_864b2430c5cd237e9f0458f3"}, {"kind": "source_instance", "token": "h_94bf8c5727654c782479ad81"}], "information_needs": [{"need_id": "need-1", "ordinal": 1, "coverage": {"omissions": [], "truncated": false, "programs_attempted": 7, "unavailable_pathways": []}, "question": "What governing company record establishes the current launch status of Atlas Hidden?", "program_receipts": [{"pathway": "lexical", "program_id": "10a05ebb79c1395f0adca05ffc00ad432c740375e1d59753d411c1fc7b5a235e", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "1906365a1b33052dad04f734438517dff844e62a5406f42d9ecfa85459d3a494", "unavailable": false, "candidate_count": 2}, {"pathway": "lexical", "program_id": "1aa95fc9649c2f31f1be16d909d0d8e27909ba03904ab3609fe3965df2e446e5", "unavailable": false, "candidate_count": 8}, {"pathway": "lexical", "program_id": "86f27301044cefd6fc7935782aca1fa7c9ac7ea9e2c7244c2bbdc037ec7485a9", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "87604281950ed58e8b331b5d3bf842340f88d98b47d199afc07f7f0a6c4aca9c", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "8c2f60690c1313cfba579defaec165d531391727edeb69dd0cad61ba9b49be05", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "95ccb17a3f3045664bf3dc2858ec1dba37d70174554e25e65495ed1f201256a8", "unavailable": false, "candidate_count": 0}], "relevant_handles": [{"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}, {"kind": "evidence", "token": "h_6304e5e8df4b466d0f866799"}, {"kind": "evidence", "token": "h_52a23166d5b666da03cc2389"}, {"kind": "evidence", "token": "h_849cd9b7c92dbcf215f0d778"}, {"kind": "evidence", "token": "h_53476e12f8753f67af3d11c3"}, {"kind": "evidence", "token": "h_027b1e5dd286d32ef937a901"}, {"kind": "evidence", "token": "h_af1cba7d04f85d6aac6d78d8"}, {"kind": "evidence", "token": "h_5cf1c68f23acc1f134f33371"}]}, {"need_id": "need-2", "ordinal": 2, "coverage": {"omissions": [], "truncated": false, "programs_attempted": 10, "unavailable_pathways": []}, "question": "Has Atlas Hidden launched, been delayed, cancelled, or remained pending, and what authoritative record supports that status?", "program_receipts": [{"pathway": "lexical", "program_id": "1e381f42fb74d8de3e5f0791b8b262664bcedd282698cfbf2dbcd1b532435cee", "unavailable": false, "candidate_count": 2}, {"pathway": "lexical", "program_id": "37498fdc11218a874cda69250387a70aa5fdc0849ce91d9202a926fbbd937b3d", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "4c66930bd744e257f94168f59221bc6f4d5320b7a6b07b529ba88ddf628a9c21", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "6299bd8655022ee74f1481a2b4c5d95dcdcc61f3269ddc22c3e3a0b1b2eef024", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "7b3310db5ec82c1e95eee2b24868e6535ec15881418a0358d33c925309f71cb8", "unavailable": false, "candidate_count": 5}, {"pathway": "provenance", "program_id": "ae7fe5cdcb49492b6094c0e5b8de451f00fca4190aec5bdb773972a5932bd1bd", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "b8e0f75c1cc5f4cc051abc52c30086dcd6dbad122ab5ba2c07166ba1a3da4aa7", "unavailable": false, "candidate_count": 0}, {"pathway": "provenance", "program_id": "c2d900d654a16a03906fbae2617edc88ca414a31c4982128ed4fd6f145e8f219", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "d433826c7a9de46beae878b6a6723b77dfda40ff21e96c5503e0ad4e7ddf9a0d", "unavailable": false, "candidate_count": 4}, {"pathway": "lexical", "program_id": "f849e7751048efb3741d44c1c869ad6df8f18b50f63ddc4ddf5e7fcb4447811d", "unavailable": false, "candidate_count": 0}], "relevant_handles": [{"kind": "evidence", "token": "h_53bb81170656e084fd17cf33"}, {"kind": "evidence", "token": "h_6304e5e8df4b466d0f866799"}, {"kind": "evidence", "token": "h_52a23166d5b666da03cc2389"}, {"kind": "evidence", "token": "h_849cd9b7c92dbcf215f0d778"}, {"kind": "evidence", "token": "h_53476e12f8753f67af3d11c3"}, {"kind": "evidence", "token": "h_027b1e5dd286d32ef937a901"}, {"kind": "evidence", "token": "h_af1cba7d04f85d6aac6d78d8"}, {"kind": "evidence", "token": "h_5cf1c68f23acc1f134f33371"}]}], "retrieval_coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_66c26047884fbc93bd8d0d9c"}, {"kind": "source_instance", "token": "h_59427e33d71ef7189a3aa48b"}, {"kind": "source_instance", "token": "h_2db8ec81d57884736164727b"}, {"kind": "source_instance", "token": "h_5c6eb4e193da8b109345de83"}, {"kind": "source_instance", "token": "h_a0ebba38912648a290368ded"}, {"kind": "source_instance", "token": "h_3638728b51303d4a5125837f"}, {"kind": "source_instance", "token": "h_864b2430c5cd237e9f0458f3"}, {"kind": "source_instance", "token": "h_94bf8c5727654c782479ad81"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "document_entitlement_version": 0}, "evidence_candidate_ids": ["ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_fd221860feab7d859b074b6668438c96", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_3fe56c30f2f352cf8f663dd2980e0587"], "current_proposition_ids": [], "historical_proposition_ids": [], "counterevidence_candidate_ids": [], "directly_affected_proposition_ids": [], "unsettled_reconciliation_coverage": {"note": "No reconciliation scope applies to this retrieval.", "complete": true, "scope_id": null, "pending_target_handles": []}}	880dbf7479f2847ed58cb97740ac32feefe37fab2485a51fbee3498e85d1cea9	89
codex-mcp-search-preliminary	case-3-154a6c50	1	1	{"budget": {"max_results": 20, "max_characters": 20000}, "anchors": {"mode": "assimilation", "shown_handles": [{"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}, {"kind": "object", "token": "h_0439ba2cee963b6d2b15dc84"}, {"kind": "object", "token": "h_4b92557efcb5a6d63b65b036"}, {"kind": "object", "token": "h_7864fbacbc3315538d3d0fe7"}, {"kind": "object", "token": "h_aec272e4511e2698b300c1a3"}, {"kind": "object", "token": "h_d362defc0173b6b107f1e7af"}, {"kind": "source_instance", "token": "h_992d4cb2b0327934d2cb955d"}], "object_handles": [{"kind": "object", "token": "h_0439ba2cee963b6d2b15dc84"}, {"kind": "object", "token": "h_4b92557efcb5a6d63b65b036"}, {"kind": "object", "token": "h_7864fbacbc3315538d3d0fe7"}, {"kind": "object", "token": "h_aec272e4511e2698b300c1a3"}, {"kind": "object", "token": "h_d362defc0173b6b107f1e7af"}], "source_handles": [{"kind": "source_instance", "token": "h_992d4cb2b0327934d2cb955d"}], "shown_evidence_handles": [{"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}], "trigger_evidence_handles": [{"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}], "current_proposition_handles": [], "historical_proposition_handles": []}, "snapshot": {"scope_id": "case-3-154a6c50", "frozen_at": "2026-09-12T01:08:34.469327+05:45", "fusion_version": "integer-rrf-v4", "program_version": "retrieval-algebra-v3", "compiler_version": "deterministic-query-v3", "candidate_backend": null, "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "candidate_backend_omission": null, "document_entitlement_version": 0}, "questions": ["What dependency authority determines whether Chain Project is ready for delivery?"], "hard_object_handles": []}	176db883df591439f30edd9c29c932b188b7173df50c80619fa0c82f4e9cef69	8f64e6e3e40091b376d39b2cd280f44f85adbd52aa3657f71ad0fd80a32ac4b0	{"budget": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 8, "omitted_results": 0, "selected_results": 8}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 8, "consumed_characters": 2881, "mandatory_closure_results": 0}, "coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_a3f204f9cd23027199234202"}, {"kind": "source_instance", "token": "h_992d4cb2b0327934d2cb955d"}, {"kind": "source_instance", "token": "h_81e867724d96dfd2d77164ac"}, {"kind": "source_instance", "token": "h_2bdeb246b97e410ce433e828"}, {"kind": "source_instance", "token": "h_dc9a25b436264ef4e8d5e3b7"}, {"kind": "source_instance", "token": "h_8df01ead8ae6f01d0af130fa"}, {"kind": "source_instance", "token": "h_a1e477a5bdbed8195b9492de"}, {"kind": "source_instance", "token": "h_cbe4156c1cbbd0a079cd0761"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "document_entitlement_version": 0}, "plan_digest": "2887ecec051beec71389f2aa42d07efac3ea94cd278245b103f18895cfe7d275", "result_count": 8, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_d5e4e7c5de0f0f8fb4417e4b"}, "reasons": ["source", "lexical", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_140c3d49ba046e195bb77c28"}, "reasons": ["source", "lexical", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_cd4673115eed621c949bafce"}, "reasons": ["source", "lexical", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}, "reasons": ["lexical"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_0e2b20eb3ccae41a272410e0"}, "reasons": ["source"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_136fd47777c4c0f3a05ecb99"}, "reasons": ["lexical"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_325b7098f6fff1937fd682df"}, "reasons": ["source"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_f9a6c70ecdb7ea3d483ff704"}, "reasons": ["lexical"]}], "object_handles": ["object:h_0439ba2cee963b6d2b15dc84", "object:h_4b92557efcb5a6d63b65b036", "object:h_7864fbacbc3315538d3d0fe7", "object:h_aec272e4511e2698b300c1a3", "object:h_d362defc0173b6b107f1e7af"], "source_handles": ["source_instance:h_2bdeb246b97e410ce433e828", "source_instance:h_81e867724d96dfd2d77164ac", "source_instance:h_8df01ead8ae6f01d0af130fa", "source_instance:h_992d4cb2b0327934d2cb955d", "source_instance:h_a1e477a5bdbed8195b9492de", "source_instance:h_a3f204f9cd23027199234202", "source_instance:h_cbe4156c1cbbd0a079cd0761", "source_instance:h_dc9a25b436264ef4e8d5e3b7"], "evidence_handles": ["evidence:h_0e2b20eb3ccae41a272410e0", "evidence:h_136fd47777c4c0f3a05ecb99", "evidence:h_140c3d49ba046e195bb77c28", "evidence:h_325b7098f6fff1937fd682df", "evidence:h_c2c8ccb05843fc13e71f8d47", "evidence:h_cd4673115eed621c949bafce", "evidence:h_d5e4e7c5de0f0f8fb4417e4b", "evidence:h_f9a6c70ecdb7ea3d483ff704"], "information_needs": [{"need_id": "need-1", "coverage": {"omissions": [], "truncated": false, "programs_attempted": 8, "unavailable_pathways": []}, "question_digest": "89c841b98ba245a0e1e890fc91c272b33972a2dd83ab2b0e6afb7cbe263cc567", "program_receipts": [{"pathway": "lexical", "program_id": "08d2e14e8682f93cdf567b62bc7d5efcd3bcf30f687b286427f9f1b41d392ae7", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "3deefe4f298575755b3285c018ec2fa6e6151712b3e517da8e842aa246b04982", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "51326f7426b04681b2170934d9d8c9b3df6f7323240f3f5a1ffe70e74f3494b4", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "682ab7dc8a21fdac68c9d0c91d0958ddbf21235887713a6e45be190499f4ca97", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "79ed1e33515e93bbbbb6ab6539a7ff59f1f36256981775265b86fe4bd6963d2a", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "c5940e27d269481f292e665557b7d11582ec1d47d050305bf110201bf687a342", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "cc9673f364b5a1d98e761d175806215618cfd5eb9895794e4d0997d412162007", "unavailable": false, "candidate_count": 5}, {"pathway": "lexical", "program_id": "e3c12e839738c362c102f4e72bb761666b1cddd2c9150f2597068bceafb87f79", "unavailable": false, "candidate_count": 6}], "relevant_handles": ["evidence:h_0e2b20eb3ccae41a272410e0", "evidence:h_136fd47777c4c0f3a05ecb99", "evidence:h_140c3d49ba046e195bb77c28", "evidence:h_325b7098f6fff1937fd682df", "evidence:h_c2c8ccb05843fc13e71f8d47", "evidence:h_cd4673115eed621c949bafce", "evidence:h_d5e4e7c5de0f0f8fb4417e4b", "evidence:h_f9a6c70ecdb7ea3d483ff704"]}], "proposition_handles": [], "counterevidence_handles": [], "evidence_candidate_handles": ["evidence:h_0e2b20eb3ccae41a272410e0", "evidence:h_136fd47777c4c0f3a05ecb99", "evidence:h_140c3d49ba046e195bb77c28", "evidence:h_325b7098f6fff1937fd682df", "evidence:h_c2c8ccb05843fc13e71f8d47", "evidence:h_cd4673115eed621c949bafce", "evidence:h_d5e4e7c5de0f0f8fb4417e4b", "evidence:h_f9a6c70ecdb7ea3d483ff704"]}	2026-09-12 01:08:05.002122+05:45	1	{"version": 1, "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe", "obj_27394189df6ac486e75bb7c3397bb03f", "obj_456812f55ef1bfb974f96cb5b989a448", "obj_517ab78a83ecce29c611f7799cf2d1f7", "obj_98353dd48d14fa5e98d726ee6bb04740"], "plan_digest": "2887ecec051beec71389f2aa42d07efac3ea94cd278245b103f18895cfe7d275", "evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_c2bc954388e6afed0058deb80ccd2bc4", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "result_count": 8, "budget_report": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 8, "omitted_results": 0, "selected_results": 8}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 8, "consumed_characters": 2881, "mandatory_closure_results": 0}, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_d5e4e7c5de0f0f8fb4417e4b"}, "reasons": ["source", "lexical", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_140c3d49ba046e195bb77c28"}, "reasons": ["source", "lexical", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_cd4673115eed621c949bafce"}, "reasons": ["source", "lexical", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}, "reasons": ["lexical"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_0e2b20eb3ccae41a272410e0"}, "reasons": ["source"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_136fd47777c4c0f3a05ecb99"}, "reasons": ["lexical"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_325b7098f6fff1937fd682df"}, "reasons": ["source"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_f9a6c70ecdb7ea3d483ff704"}, "reasons": ["lexical"]}], "source_handles": [{"kind": "source_instance", "token": "h_a3f204f9cd23027199234202"}, {"kind": "source_instance", "token": "h_992d4cb2b0327934d2cb955d"}, {"kind": "source_instance", "token": "h_81e867724d96dfd2d77164ac"}, {"kind": "source_instance", "token": "h_2bdeb246b97e410ce433e828"}, {"kind": "source_instance", "token": "h_dc9a25b436264ef4e8d5e3b7"}, {"kind": "source_instance", "token": "h_8df01ead8ae6f01d0af130fa"}, {"kind": "source_instance", "token": "h_a1e477a5bdbed8195b9492de"}, {"kind": "source_instance", "token": "h_cbe4156c1cbbd0a079cd0761"}], "information_needs": [{"need_id": "need-1", "ordinal": 1, "coverage": {"omissions": [], "truncated": false, "programs_attempted": 8, "unavailable_pathways": []}, "question": "What dependency authority determines whether Chain Project is ready for delivery?", "program_receipts": [{"pathway": "lexical", "program_id": "08d2e14e8682f93cdf567b62bc7d5efcd3bcf30f687b286427f9f1b41d392ae7", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "3deefe4f298575755b3285c018ec2fa6e6151712b3e517da8e842aa246b04982", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "51326f7426b04681b2170934d9d8c9b3df6f7323240f3f5a1ffe70e74f3494b4", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "682ab7dc8a21fdac68c9d0c91d0958ddbf21235887713a6e45be190499f4ca97", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "79ed1e33515e93bbbbb6ab6539a7ff59f1f36256981775265b86fe4bd6963d2a", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "c5940e27d269481f292e665557b7d11582ec1d47d050305bf110201bf687a342", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "cc9673f364b5a1d98e761d175806215618cfd5eb9895794e4d0997d412162007", "unavailable": false, "candidate_count": 5}, {"pathway": "lexical", "program_id": "e3c12e839738c362c102f4e72bb761666b1cddd2c9150f2597068bceafb87f79", "unavailable": false, "candidate_count": 6}], "relevant_handles": [{"kind": "evidence", "token": "h_d5e4e7c5de0f0f8fb4417e4b"}, {"kind": "evidence", "token": "h_140c3d49ba046e195bb77c28"}, {"kind": "evidence", "token": "h_cd4673115eed621c949bafce"}, {"kind": "evidence", "token": "h_c2c8ccb05843fc13e71f8d47"}, {"kind": "evidence", "token": "h_0e2b20eb3ccae41a272410e0"}, {"kind": "evidence", "token": "h_136fd47777c4c0f3a05ecb99"}, {"kind": "evidence", "token": "h_325b7098f6fff1937fd682df"}, {"kind": "evidence", "token": "h_f9a6c70ecdb7ea3d483ff704"}]}], "retrieval_coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_a3f204f9cd23027199234202"}, {"kind": "source_instance", "token": "h_992d4cb2b0327934d2cb955d"}, {"kind": "source_instance", "token": "h_81e867724d96dfd2d77164ac"}, {"kind": "source_instance", "token": "h_2bdeb246b97e410ce433e828"}, {"kind": "source_instance", "token": "h_dc9a25b436264ef4e8d5e3b7"}, {"kind": "source_instance", "token": "h_8df01ead8ae6f01d0af130fa"}, {"kind": "source_instance", "token": "h_a1e477a5bdbed8195b9492de"}, {"kind": "source_instance", "token": "h_cbe4156c1cbbd0a079cd0761"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "document_entitlement_version": 0}, "evidence_candidate_ids": ["ev_bc7dda793b016cb8eda34eb28baf9666", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_fd221860feab7d859b074b6668438c96", "ev_c2bc954388e6afed0058deb80ccd2bc4", "ev_f967dc157e108473684b4459b9bb2623", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_17b5b0726e858e92190d040057db6404", "ev_7c21213afcf97ec23974ea11d1706ec7"], "current_proposition_ids": [], "historical_proposition_ids": [], "counterevidence_candidate_ids": [], "directly_affected_proposition_ids": [], "unsettled_reconciliation_coverage": {"note": "No reconciliation scope applies to this retrieval.", "complete": true, "scope_id": null, "pending_target_handles": []}}	7f148223eca3ee388ab454a46389fee4574a01f69e64401c0ef5c708b0fa9746	125
codex-mcp-search-preliminary	case-4-661cbe31	1	1	{"budget": {"max_results": 20, "max_characters": 20000}, "anchors": {"mode": "assimilation", "shown_handles": [{"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}, {"kind": "object", "token": "h_6becd626b9426a47862c8868"}, {"kind": "object", "token": "h_839225579b2c24a61b5364ac"}, {"kind": "object", "token": "h_846230e0167c492e206e9317"}, {"kind": "object", "token": "h_8f34172dc13a9dbff0edb0df"}, {"kind": "object", "token": "h_96f023015bab4a63e1e6dcee"}, {"kind": "source_instance", "token": "h_3d780e3ece43837001189ccb"}], "object_handles": [{"kind": "object", "token": "h_6becd626b9426a47862c8868"}, {"kind": "object", "token": "h_839225579b2c24a61b5364ac"}, {"kind": "object", "token": "h_846230e0167c492e206e9317"}, {"kind": "object", "token": "h_8f34172dc13a9dbff0edb0df"}, {"kind": "object", "token": "h_96f023015bab4a63e1e6dcee"}], "source_handles": [{"kind": "source_instance", "token": "h_3d780e3ece43837001189ccb"}], "shown_evidence_handles": [{"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}], "trigger_evidence_handles": [{"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}], "current_proposition_handles": [], "historical_proposition_handles": []}, "snapshot": {"scope_id": "case-4-661cbe31", "frozen_at": "2026-09-12T01:09:15.253917+05:45", "fusion_version": "integer-rrf-v4", "program_version": "retrieval-algebra-v3", "compiler_version": "deterministic-query-v3", "candidate_backend": null, "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "candidate_backend_omission": null, "document_entitlement_version": 0}, "questions": ["What is the current authoritative decision for Conflict Project?"], "hard_object_handles": []}	3c3559359671a0281f9a5790a8c39ead109790023205e4e0d7d70771171f19d6	3e2531d5eaf08775e4094d10c1308dde24e9e1898ac50b6d918a5abfaa957318	{"budget": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 8, "omitted_results": 0, "selected_results": 8}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 8, "consumed_characters": 2881, "mandatory_closure_results": 0}, "coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_cfc5b0661de8d009db42d5ab"}, {"kind": "source_instance", "token": "h_213443607a0ae75c521fef64"}, {"kind": "source_instance", "token": "h_7ddc566b2809afe48aabc5ae"}, {"kind": "source_instance", "token": "h_5555bf18b64642aef338d59a"}, {"kind": "source_instance", "token": "h_3d780e3ece43837001189ccb"}, {"kind": "source_instance", "token": "h_4ce0c7a7368c612d101bcfa5"}, {"kind": "source_instance", "token": "h_f2a42a29badd8907f039f2d4"}, {"kind": "source_instance", "token": "h_03372ede1dff989861e6501a"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "document_entitlement_version": 0}, "plan_digest": "7297280d21caf760bff4ee3626e2980ab9085c8b77ff5124701e633797d3c7bd", "result_count": 8, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_4391ef01dcf9a08b812da714"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_698ee5c89c80b957428e7125"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_4a21132449b51433d66eb7ce"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}, "reasons": ["lexical"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_1f4cfee576d2c69e8ea9b6e0"}, "reasons": ["lexical"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_31ed614752987a767eb24656"}, "reasons": ["source"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_96f575dd03feb9c264c3b9fa"}, "reasons": ["source"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_34e33a0c0bd55bd08cdcd5fa"}, "reasons": ["lexical"]}], "object_handles": ["object:h_6becd626b9426a47862c8868", "object:h_839225579b2c24a61b5364ac", "object:h_846230e0167c492e206e9317", "object:h_8f34172dc13a9dbff0edb0df", "object:h_96f023015bab4a63e1e6dcee"], "source_handles": ["source_instance:h_03372ede1dff989861e6501a", "source_instance:h_213443607a0ae75c521fef64", "source_instance:h_3d780e3ece43837001189ccb", "source_instance:h_4ce0c7a7368c612d101bcfa5", "source_instance:h_5555bf18b64642aef338d59a", "source_instance:h_7ddc566b2809afe48aabc5ae", "source_instance:h_cfc5b0661de8d009db42d5ab", "source_instance:h_f2a42a29badd8907f039f2d4"], "evidence_handles": ["evidence:h_1f4cfee576d2c69e8ea9b6e0", "evidence:h_31ed614752987a767eb24656", "evidence:h_34e33a0c0bd55bd08cdcd5fa", "evidence:h_38236cf8a0a6af70df15451e", "evidence:h_4391ef01dcf9a08b812da714", "evidence:h_4a21132449b51433d66eb7ce", "evidence:h_698ee5c89c80b957428e7125", "evidence:h_96f575dd03feb9c264c3b9fa"], "information_needs": [{"need_id": "need-1", "coverage": {"omissions": [], "truncated": false, "programs_attempted": 9, "unavailable_pathways": []}, "question_digest": "a80689707767748c6b176097d6fb39a1292d7b1df8c2a23c5b4eb68e1ea345ba", "program_receipts": [{"pathway": "lexical", "program_id": "256702f541496e0ad7d3ca405e9fa2fc5009b5ed62d6b530387e6aa91e2b3998", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "3c44a87c9ed3c7faee7c77150d0e0d665922db3a1b10d2afef3c9221fef9aa72", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "51326f7426b04681b2170934d9d8c9b3df6f7323240f3f5a1ffe70e74f3494b4", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "797dc5fe95463be9677c85e7c33c7913f54bf1e6d4b3c333a535cfad365a9304", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "95ccb17a3f3045664bf3dc2858ec1dba37d70174554e25e65495ed1f201256a8", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "adc01680cb240c2fb345bdd83ee5f154854692b54234d8a9dbfbf38eeb5444c9", "unavailable": false, "candidate_count": 6}, {"pathway": "lexical", "program_id": "aef9780d27dcfb2370441d1e1ab2e1b7f3e4c849cca15c22cd0d794095e9c36c", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "afba312719e0307ab49857837bdb0112b7e274fd066d5fd6101c067af81f147e", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "cc9673f364b5a1d98e761d175806215618cfd5eb9895794e4d0997d412162007", "unavailable": false, "candidate_count": 5}], "relevant_handles": ["evidence:h_1f4cfee576d2c69e8ea9b6e0", "evidence:h_31ed614752987a767eb24656", "evidence:h_34e33a0c0bd55bd08cdcd5fa", "evidence:h_38236cf8a0a6af70df15451e", "evidence:h_4391ef01dcf9a08b812da714", "evidence:h_4a21132449b51433d66eb7ce", "evidence:h_698ee5c89c80b957428e7125", "evidence:h_96f575dd03feb9c264c3b9fa"]}], "proposition_handles": [], "counterevidence_handles": [], "evidence_candidate_handles": ["evidence:h_1f4cfee576d2c69e8ea9b6e0", "evidence:h_31ed614752987a767eb24656", "evidence:h_34e33a0c0bd55bd08cdcd5fa", "evidence:h_38236cf8a0a6af70df15451e", "evidence:h_4391ef01dcf9a08b812da714", "evidence:h_4a21132449b51433d66eb7ce", "evidence:h_698ee5c89c80b957428e7125", "evidence:h_96f575dd03feb9c264c3b9fa"]}	2026-09-12 01:08:05.002122+05:45	1	{"version": 1, "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe", "obj_27394189df6ac486e75bb7c3397bb03f", "obj_456812f55ef1bfb974f96cb5b989a448", "obj_517ab78a83ecce29c611f7799cf2d1f7", "obj_98353dd48d14fa5e98d726ee6bb04740"], "plan_digest": "7297280d21caf760bff4ee3626e2980ab9085c8b77ff5124701e633797d3c7bd", "evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_17b5b0726e858e92190d040057db6404", "ev_c2bc954388e6afed0058deb80ccd2bc4", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6"], "result_count": 8, "budget_report": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 8, "omitted_results": 0, "selected_results": 8}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 8, "consumed_characters": 2881, "mandatory_closure_results": 0}, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_4391ef01dcf9a08b812da714"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_698ee5c89c80b957428e7125"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_4a21132449b51433d66eb7ce"}, "reasons": ["lexical", "source", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}, "reasons": ["lexical"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_1f4cfee576d2c69e8ea9b6e0"}, "reasons": ["lexical"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_31ed614752987a767eb24656"}, "reasons": ["source"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_96f575dd03feb9c264c3b9fa"}, "reasons": ["source"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_34e33a0c0bd55bd08cdcd5fa"}, "reasons": ["lexical"]}], "source_handles": [{"kind": "source_instance", "token": "h_cfc5b0661de8d009db42d5ab"}, {"kind": "source_instance", "token": "h_213443607a0ae75c521fef64"}, {"kind": "source_instance", "token": "h_7ddc566b2809afe48aabc5ae"}, {"kind": "source_instance", "token": "h_5555bf18b64642aef338d59a"}, {"kind": "source_instance", "token": "h_3d780e3ece43837001189ccb"}, {"kind": "source_instance", "token": "h_4ce0c7a7368c612d101bcfa5"}, {"kind": "source_instance", "token": "h_f2a42a29badd8907f039f2d4"}, {"kind": "source_instance", "token": "h_03372ede1dff989861e6501a"}], "information_needs": [{"need_id": "need-1", "ordinal": 1, "coverage": {"omissions": [], "truncated": false, "programs_attempted": 9, "unavailable_pathways": []}, "question": "What is the current authoritative decision for Conflict Project?", "program_receipts": [{"pathway": "lexical", "program_id": "256702f541496e0ad7d3ca405e9fa2fc5009b5ed62d6b530387e6aa91e2b3998", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "3c44a87c9ed3c7faee7c77150d0e0d665922db3a1b10d2afef3c9221fef9aa72", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "51326f7426b04681b2170934d9d8c9b3df6f7323240f3f5a1ffe70e74f3494b4", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "797dc5fe95463be9677c85e7c33c7913f54bf1e6d4b3c333a535cfad365a9304", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "95ccb17a3f3045664bf3dc2858ec1dba37d70174554e25e65495ed1f201256a8", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "adc01680cb240c2fb345bdd83ee5f154854692b54234d8a9dbfbf38eeb5444c9", "unavailable": false, "candidate_count": 6}, {"pathway": "lexical", "program_id": "aef9780d27dcfb2370441d1e1ab2e1b7f3e4c849cca15c22cd0d794095e9c36c", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "afba312719e0307ab49857837bdb0112b7e274fd066d5fd6101c067af81f147e", "unavailable": false, "candidate_count": 0}, {"pathway": "source", "program_id": "cc9673f364b5a1d98e761d175806215618cfd5eb9895794e4d0997d412162007", "unavailable": false, "candidate_count": 5}], "relevant_handles": [{"kind": "evidence", "token": "h_4391ef01dcf9a08b812da714"}, {"kind": "evidence", "token": "h_698ee5c89c80b957428e7125"}, {"kind": "evidence", "token": "h_4a21132449b51433d66eb7ce"}, {"kind": "evidence", "token": "h_38236cf8a0a6af70df15451e"}, {"kind": "evidence", "token": "h_1f4cfee576d2c69e8ea9b6e0"}, {"kind": "evidence", "token": "h_31ed614752987a767eb24656"}, {"kind": "evidence", "token": "h_96f575dd03feb9c264c3b9fa"}, {"kind": "evidence", "token": "h_34e33a0c0bd55bd08cdcd5fa"}]}], "retrieval_coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_cfc5b0661de8d009db42d5ab"}, {"kind": "source_instance", "token": "h_213443607a0ae75c521fef64"}, {"kind": "source_instance", "token": "h_7ddc566b2809afe48aabc5ae"}, {"kind": "source_instance", "token": "h_5555bf18b64642aef338d59a"}, {"kind": "source_instance", "token": "h_3d780e3ece43837001189ccb"}, {"kind": "source_instance", "token": "h_4ce0c7a7368c612d101bcfa5"}, {"kind": "source_instance", "token": "h_f2a42a29badd8907f039f2d4"}, {"kind": "source_instance", "token": "h_03372ede1dff989861e6501a"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 10, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 9, "document_entitlement_version": 0}, "evidence_candidate_ids": ["ev_bc7dda793b016cb8eda34eb28baf9666", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_fd221860feab7d859b074b6668438c96", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_f967dc157e108473684b4459b9bb2623", "ev_17b5b0726e858e92190d040057db6404", "ev_c2bc954388e6afed0058deb80ccd2bc4"], "current_proposition_ids": [], "historical_proposition_ids": [], "counterevidence_candidate_ids": [], "directly_affected_proposition_ids": [], "unsettled_reconciliation_coverage": {"note": "No reconciliation scope applies to this retrieval.", "complete": true, "scope_id": null, "pending_target_handles": []}}	ae1cc869169fc600ccb882ea038987900223a901d19f9ebbd35a635dc6e7dd30	93
codex-mcp-search-preliminary	case-5-2a3fd81c	1	1	{"budget": {"max_results": 20, "max_characters": 20000}, "anchors": {"mode": "assimilation", "shown_handles": [{"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}, {"kind": "object", "token": "h_1939ee8f9fff766128a15bad"}, {"kind": "object", "token": "h_3708126235111f1cf3ee55ca"}, {"kind": "object", "token": "h_9277f323a7cd00d13971eab5"}, {"kind": "object", "token": "h_dadf29ce2ac530350ba60f00"}, {"kind": "object", "token": "h_eecc9eac6b9d3a4554eec141"}, {"kind": "source_instance", "token": "h_658cb7de67a14ea8c81fcc89"}], "object_handles": [{"kind": "object", "token": "h_1939ee8f9fff766128a15bad"}, {"kind": "object", "token": "h_3708126235111f1cf3ee55ca"}, {"kind": "object", "token": "h_9277f323a7cd00d13971eab5"}, {"kind": "object", "token": "h_dadf29ce2ac530350ba60f00"}, {"kind": "object", "token": "h_eecc9eac6b9d3a4554eec141"}], "source_handles": [{"kind": "source_instance", "token": "h_658cb7de67a14ea8c81fcc89"}], "shown_evidence_handles": [{"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}], "trigger_evidence_handles": [{"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}], "current_proposition_handles": [], "historical_proposition_handles": []}, "snapshot": {"scope_id": "case-5-2a3fd81c", "frozen_at": "2026-09-12T01:09:57.112597+05:45", "fusion_version": "integer-rrf-v4", "program_version": "retrieval-algebra-v3", "compiler_version": "deterministic-query-v3", "candidate_backend": null, "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 12, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 11, "candidate_backend_omission": null, "document_entitlement_version": 0}, "questions": ["What is the current governing launch approval status of Atlas Hidden, including any correction, revocation, or superseding release-register record?", "What governing record prompted the alert that Atlas Hidden's prior launch approval may no longer be current?"], "hard_object_handles": []}	5b939e572d05dbf3483d347a1cb84e0ae7bf8694bf645043b254d5791ac76735	e6f85dd671c2b391de14c945aa466726e0f8f3a1c81c63ce473639d082d30fc3	{"budget": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 10, "omitted_results": 0, "selected_results": 10}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 10, "consumed_characters": 3599, "mandatory_closure_results": 0}, "coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_68f2c5bd6b96053bbb0a379a"}, {"kind": "source_instance", "token": "h_2490a83b6b175adcb808bbc3"}, {"kind": "source_instance", "token": "h_53d8cf4419b8340d15af5f35"}, {"kind": "source_instance", "token": "h_2af2c713b11710ca1fdad121"}, {"kind": "source_instance", "token": "h_811720687505009b39c8b892"}, {"kind": "source_instance", "token": "h_da9eb5533c3dc11cd0be97ac"}, {"kind": "source_instance", "token": "h_97b37594796b3612d4b4d7e7"}, {"kind": "source_instance", "token": "h_ac130ad5039b8d3478429069"}, {"kind": "source_instance", "token": "h_658cb7de67a14ea8c81fcc89"}, {"kind": "source_instance", "token": "h_a926cc9d8dafa27eefdc3d86"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 12, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 11, "document_entitlement_version": 0}, "plan_digest": "66e77aa15e6f3e30f4b655d82059ceb85fad8a3217ce91ffa3bfbf020500c289", "result_count": 10, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_dd111bb6cb2892f68c448dac"}, "reasons": ["lexical", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}, "reasons": ["lexical", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_55a3055c52a7e75c9be26f38"}, "reasons": ["lexical", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_9ca962b09e39b71b89816d67"}, "reasons": ["lexical", "fused"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_24464ac5e57f2ac2e299d855"}, "reasons": ["lexical", "fused"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_4c36eb7a3c36568ad27a6727"}, "reasons": ["lexical", "fused"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_3ce64a15a027df7304a4b934"}, "reasons": ["lexical", "fused"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_f8d94dae5b478154d628456a"}, "reasons": ["lexical", "fused"]}, {"score": 29999999992, "handle": {"kind": "evidence", "token": "h_237de604fe5867fbb85071a9"}, "reasons": ["lexical", "fused"]}, {"score": 29999999991, "handle": {"kind": "evidence", "token": "h_7f7a9d193fb174f7890e3102"}, "reasons": ["lexical"]}], "object_handles": ["object:h_1939ee8f9fff766128a15bad", "object:h_3708126235111f1cf3ee55ca", "object:h_9277f323a7cd00d13971eab5", "object:h_dadf29ce2ac530350ba60f00", "object:h_eecc9eac6b9d3a4554eec141"], "source_handles": ["source_instance:h_2490a83b6b175adcb808bbc3", "source_instance:h_2af2c713b11710ca1fdad121", "source_instance:h_53d8cf4419b8340d15af5f35", "source_instance:h_658cb7de67a14ea8c81fcc89", "source_instance:h_68f2c5bd6b96053bbb0a379a", "source_instance:h_811720687505009b39c8b892", "source_instance:h_97b37594796b3612d4b4d7e7", "source_instance:h_a926cc9d8dafa27eefdc3d86", "source_instance:h_ac130ad5039b8d3478429069", "source_instance:h_da9eb5533c3dc11cd0be97ac"], "evidence_handles": ["evidence:h_237de604fe5867fbb85071a9", "evidence:h_24464ac5e57f2ac2e299d855", "evidence:h_3ce64a15a027df7304a4b934", "evidence:h_4c36eb7a3c36568ad27a6727", "evidence:h_55a3055c52a7e75c9be26f38", "evidence:h_7f7a9d193fb174f7890e3102", "evidence:h_9ca962b09e39b71b89816d67", "evidence:h_bbcd8f79a62ee9702a6de091", "evidence:h_dd111bb6cb2892f68c448dac", "evidence:h_f8d94dae5b478154d628456a"], "information_needs": [{"need_id": "need-1", "coverage": {"omissions": [], "truncated": false, "programs_attempted": 7, "unavailable_pathways": []}, "question_digest": "15128f9dfa0ecf97802253cf085d9d6c2b4680f0ffb1a9f3f8f6c5ffc694bf20", "program_receipts": [{"pathway": "lexical", "program_id": "3006cadd4193784692db8b6cb08dd908bd5f0445de378201a3e2faff1a8dafcd", "unavailable": false, "candidate_count": 10}, {"pathway": "lexical", "program_id": "4aced12e49189b316b1ed587dd087d45ae28048e33fcd16f4bba5efc3d08f52e", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "746e595f6c3a125e238998708b0ea690ec093a3184fd1b8d040784b2efc0a338", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "95ccb17a3f3045664bf3dc2858ec1dba37d70174554e25e65495ed1f201256a8", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "b033263d41d80b2067a9d6b9ef0352bf89232b7e6c1d5199c8240079ff7d9d9a", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "f668e415fee182982243ea5d87e0eedc85709b68cdd086faa95f8f66a1f39aba", "unavailable": false, "candidate_count": 4}, {"pathway": "lexical", "program_id": "f8e5d0a0c0182c26e867d58197e0efcd2dd7fe33708376e51979c6d43c5ed94c", "unavailable": false, "candidate_count": 0}], "relevant_handles": ["evidence:h_237de604fe5867fbb85071a9", "evidence:h_24464ac5e57f2ac2e299d855", "evidence:h_3ce64a15a027df7304a4b934", "evidence:h_4c36eb7a3c36568ad27a6727", "evidence:h_55a3055c52a7e75c9be26f38", "evidence:h_7f7a9d193fb174f7890e3102", "evidence:h_9ca962b09e39b71b89816d67", "evidence:h_bbcd8f79a62ee9702a6de091", "evidence:h_dd111bb6cb2892f68c448dac", "evidence:h_f8d94dae5b478154d628456a"]}, {"need_id": "need-2", "coverage": {"omissions": [], "truncated": false, "programs_attempted": 7, "unavailable_pathways": []}, "question_digest": "7a2d4cea5932efe0238c6275b0a494b43b38e4b3ac86c37679bb9a05141ebbbb", "program_receipts": [{"pathway": "lexical", "program_id": "218154a4dfffd9aabdaccebd58a55726e033f54df08a998b11c4f9e41d87cbb9", "unavailable": false, "candidate_count": 4}, {"pathway": "lexical", "program_id": "3960c0c7bef7b33538dfddbb206a1d01f237f52a1adeb3303c088c9342fd289e", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "521d94648ad92f09137916cb8997e6f3a3b7f4e8548ab086d8974364ce70bd48", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "5ce4dc3925c4b881ab1f2900a630d4e5c0644281040ba2b42b5cd5563fca88a1", "unavailable": false, "candidate_count": 9}, {"pathway": "lexical", "program_id": "964a13c1e5725c083d062c1769f1aaeda09c1ca3e4421fcc41f3de4eac4bbdae", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "c5ae657c6cb0cece83bda98efdedbd16fb90b1204443fc43a12e2f88d6df0c03", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "d1d5e760529840ca7df18585dafdfa754ddd2284c830e252a27034e38da677fb", "unavailable": false, "candidate_count": 0}], "relevant_handles": ["evidence:h_237de604fe5867fbb85071a9", "evidence:h_24464ac5e57f2ac2e299d855", "evidence:h_3ce64a15a027df7304a4b934", "evidence:h_4c36eb7a3c36568ad27a6727", "evidence:h_55a3055c52a7e75c9be26f38", "evidence:h_9ca962b09e39b71b89816d67", "evidence:h_bbcd8f79a62ee9702a6de091", "evidence:h_dd111bb6cb2892f68c448dac", "evidence:h_f8d94dae5b478154d628456a"]}], "proposition_handles": [], "counterevidence_handles": [], "evidence_candidate_handles": ["evidence:h_237de604fe5867fbb85071a9", "evidence:h_24464ac5e57f2ac2e299d855", "evidence:h_3ce64a15a027df7304a4b934", "evidence:h_4c36eb7a3c36568ad27a6727", "evidence:h_55a3055c52a7e75c9be26f38", "evidence:h_7f7a9d193fb174f7890e3102", "evidence:h_9ca962b09e39b71b89816d67", "evidence:h_bbcd8f79a62ee9702a6de091", "evidence:h_dd111bb6cb2892f68c448dac", "evidence:h_f8d94dae5b478154d628456a"]}	2026-09-12 01:08:05.002122+05:45	1	{"version": 1, "object_ids": ["obj_179fce005eb19ab6cfe253e2861e04fe", "obj_27394189df6ac486e75bb7c3397bb03f", "obj_456812f55ef1bfb974f96cb5b989a448", "obj_517ab78a83ecce29c611f7799cf2d1f7", "obj_98353dd48d14fa5e98d726ee6bb04740"], "plan_digest": "66e77aa15e6f3e30f4b655d82059ceb85fad8a3217ce91ffa3bfbf020500c289", "evidence_ids": ["ev_fd221860feab7d859b074b6668438c96", "ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_17b5b0726e858e92190d040057db6404", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_f967dc157e108473684b4459b9bb2623", "ev_7c21213afcf97ec23974ea11d1706ec7", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_f004882e7f99e21aa062b7ff52a8e658", "ev_ca050507d3dfe49c495c38cedda43c40"], "result_count": 10, "budget_report": {"truncated": false, "max_results": 20, "lane_reports": [{"lane": "proposition", "offered_results": 0, "omitted_results": 0, "selected_results": 0}, {"lane": "evidence", "offered_results": 10, "omitted_results": 0, "selected_results": 10}], "max_characters": 20000, "omitted_results": 0, "consumed_results": 10, "consumed_characters": 3599, "mandatory_closure_results": 0}, "why_retrieved": [{"score": 30000000000, "handle": {"kind": "evidence", "token": "h_dd111bb6cb2892f68c448dac"}, "reasons": ["lexical", "fused"]}, {"score": 29999999999, "handle": {"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}, "reasons": ["lexical", "fused"]}, {"score": 29999999998, "handle": {"kind": "evidence", "token": "h_55a3055c52a7e75c9be26f38"}, "reasons": ["lexical", "fused"]}, {"score": 29999999997, "handle": {"kind": "evidence", "token": "h_9ca962b09e39b71b89816d67"}, "reasons": ["lexical", "fused"]}, {"score": 29999999996, "handle": {"kind": "evidence", "token": "h_24464ac5e57f2ac2e299d855"}, "reasons": ["lexical", "fused"]}, {"score": 29999999995, "handle": {"kind": "evidence", "token": "h_4c36eb7a3c36568ad27a6727"}, "reasons": ["lexical", "fused"]}, {"score": 29999999994, "handle": {"kind": "evidence", "token": "h_3ce64a15a027df7304a4b934"}, "reasons": ["lexical", "fused"]}, {"score": 29999999993, "handle": {"kind": "evidence", "token": "h_f8d94dae5b478154d628456a"}, "reasons": ["lexical", "fused"]}, {"score": 29999999992, "handle": {"kind": "evidence", "token": "h_237de604fe5867fbb85071a9"}, "reasons": ["lexical", "fused"]}, {"score": 29999999991, "handle": {"kind": "evidence", "token": "h_7f7a9d193fb174f7890e3102"}, "reasons": ["lexical"]}], "source_handles": [{"kind": "source_instance", "token": "h_68f2c5bd6b96053bbb0a379a"}, {"kind": "source_instance", "token": "h_2490a83b6b175adcb808bbc3"}, {"kind": "source_instance", "token": "h_53d8cf4419b8340d15af5f35"}, {"kind": "source_instance", "token": "h_2af2c713b11710ca1fdad121"}, {"kind": "source_instance", "token": "h_811720687505009b39c8b892"}, {"kind": "source_instance", "token": "h_da9eb5533c3dc11cd0be97ac"}, {"kind": "source_instance", "token": "h_97b37594796b3612d4b4d7e7"}, {"kind": "source_instance", "token": "h_ac130ad5039b8d3478429069"}, {"kind": "source_instance", "token": "h_658cb7de67a14ea8c81fcc89"}, {"kind": "source_instance", "token": "h_a926cc9d8dafa27eefdc3d86"}], "information_needs": [{"need_id": "need-1", "ordinal": 1, "coverage": {"omissions": [], "truncated": false, "programs_attempted": 7, "unavailable_pathways": []}, "question": "What is the current governing launch approval status of Atlas Hidden, including any correction, revocation, or superseding release-register record?", "program_receipts": [{"pathway": "lexical", "program_id": "3006cadd4193784692db8b6cb08dd908bd5f0445de378201a3e2faff1a8dafcd", "unavailable": false, "candidate_count": 10}, {"pathway": "lexical", "program_id": "4aced12e49189b316b1ed587dd087d45ae28048e33fcd16f4bba5efc3d08f52e", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "746e595f6c3a125e238998708b0ea690ec093a3184fd1b8d040784b2efc0a338", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "95ccb17a3f3045664bf3dc2858ec1dba37d70174554e25e65495ed1f201256a8", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "b033263d41d80b2067a9d6b9ef0352bf89232b7e6c1d5199c8240079ff7d9d9a", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "f668e415fee182982243ea5d87e0eedc85709b68cdd086faa95f8f66a1f39aba", "unavailable": false, "candidate_count": 4}, {"pathway": "lexical", "program_id": "f8e5d0a0c0182c26e867d58197e0efcd2dd7fe33708376e51979c6d43c5ed94c", "unavailable": false, "candidate_count": 0}], "relevant_handles": [{"kind": "evidence", "token": "h_dd111bb6cb2892f68c448dac"}, {"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}, {"kind": "evidence", "token": "h_55a3055c52a7e75c9be26f38"}, {"kind": "evidence", "token": "h_9ca962b09e39b71b89816d67"}, {"kind": "evidence", "token": "h_24464ac5e57f2ac2e299d855"}, {"kind": "evidence", "token": "h_4c36eb7a3c36568ad27a6727"}, {"kind": "evidence", "token": "h_3ce64a15a027df7304a4b934"}, {"kind": "evidence", "token": "h_f8d94dae5b478154d628456a"}, {"kind": "evidence", "token": "h_237de604fe5867fbb85071a9"}, {"kind": "evidence", "token": "h_7f7a9d193fb174f7890e3102"}]}, {"need_id": "need-2", "ordinal": 2, "coverage": {"omissions": [], "truncated": false, "programs_attempted": 7, "unavailable_pathways": []}, "question": "What governing record prompted the alert that Atlas Hidden's prior launch approval may no longer be current?", "program_receipts": [{"pathway": "lexical", "program_id": "218154a4dfffd9aabdaccebd58a55726e033f54df08a998b11c4f9e41d87cbb9", "unavailable": false, "candidate_count": 4}, {"pathway": "lexical", "program_id": "3960c0c7bef7b33538dfddbb206a1d01f237f52a1adeb3303c088c9342fd289e", "unavailable": false, "candidate_count": 0}, {"pathway": "lifecycle", "program_id": "521d94648ad92f09137916cb8997e6f3a3b7f4e8548ab086d8974364ce70bd48", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "5ce4dc3925c4b881ab1f2900a630d4e5c0644281040ba2b42b5cd5563fca88a1", "unavailable": false, "candidate_count": 9}, {"pathway": "lexical", "program_id": "964a13c1e5725c083d062c1769f1aaeda09c1ca3e4421fcc41f3de4eac4bbdae", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "c5ae657c6cb0cece83bda98efdedbd16fb90b1204443fc43a12e2f88d6df0c03", "unavailable": false, "candidate_count": 0}, {"pathway": "lexical", "program_id": "d1d5e760529840ca7df18585dafdfa754ddd2284c830e252a27034e38da677fb", "unavailable": false, "candidate_count": 0}], "relevant_handles": [{"kind": "evidence", "token": "h_dd111bb6cb2892f68c448dac"}, {"kind": "evidence", "token": "h_bbcd8f79a62ee9702a6de091"}, {"kind": "evidence", "token": "h_55a3055c52a7e75c9be26f38"}, {"kind": "evidence", "token": "h_9ca962b09e39b71b89816d67"}, {"kind": "evidence", "token": "h_24464ac5e57f2ac2e299d855"}, {"kind": "evidence", "token": "h_4c36eb7a3c36568ad27a6727"}, {"kind": "evidence", "token": "h_3ce64a15a027df7304a4b934"}, {"kind": "evidence", "token": "h_f8d94dae5b478154d628456a"}, {"kind": "evidence", "token": "h_237de604fe5867fbb85071a9"}]}], "retrieval_coverage": {"omissions": [], "truncated": false, "searched_sources": [{"kind": "source_instance", "token": "h_68f2c5bd6b96053bbb0a379a"}, {"kind": "source_instance", "token": "h_2490a83b6b175adcb808bbc3"}, {"kind": "source_instance", "token": "h_53d8cf4419b8340d15af5f35"}, {"kind": "source_instance", "token": "h_2af2c713b11710ca1fdad121"}, {"kind": "source_instance", "token": "h_811720687505009b39c8b892"}, {"kind": "source_instance", "token": "h_da9eb5533c3dc11cd0be97ac"}, {"kind": "source_instance", "token": "h_97b37594796b3612d4b4d7e7"}, {"kind": "source_instance", "token": "h_ac130ad5039b8d3478429069"}, {"kind": "source_instance", "token": "h_658cb7de67a14ea8c81fcc89"}, {"kind": "source_instance", "token": "h_a926cc9d8dafa27eefdc3d86"}], "access_scope_digest": "275a64255c2dc5cbe4a48b326ebf71d6dcb57ba6bd0d9982a53628a4453662c6", "access_policy_version": 1, "object_cutoff_version": 5, "binding_cutoff_sequence": 12, "semantic_cutoff_version": 0, "document_catalog_version": 0, "evidence_cutoff_sequence": 11, "document_entitlement_version": 0}, "evidence_candidate_ids": ["ev_ca050507d3dfe49c495c38cedda43c40", "ev_f004882e7f99e21aa062b7ff52a8e658", "ev_17b5b0726e858e92190d040057db6404", "ev_66c0fd21dd249bb0c6ba375141ddca84", "ev_fd221860feab7d859b074b6668438c96", "ev_f967dc157e108473684b4459b9bb2623", "ev_bc7dda793b016cb8eda34eb28baf9666", "ev_94c4a2acf60e95a2f36a6e8081c231f6", "ev_3fe56c30f2f352cf8f663dd2980e0587", "ev_7c21213afcf97ec23974ea11d1706ec7"], "current_proposition_ids": [], "historical_proposition_ids": [], "counterevidence_candidate_ids": [], "directly_affected_proposition_ids": [], "unsettled_reconciliation_coverage": {"note": "No reconciliation scope applies to this retrieval.", "complete": true, "scope_id": null, "pending_target_handles": []}}	eba0078541f13fd65c32f1fbc3ec68cf3957707b9cf1516b39191f2d95ba1dc9	65
\.


--
-- Data for Name: attempts; Type: TABLE DATA; Schema: workflow_assimilation; Owner: -
--

COPY workflow_assimilation.attempts (tenant_id, event_id, attempt_number, semantic_run_id, status, retrieval_snapshot, outcome, error_code, started_at, finished_at) FROM stdin;
\.


--
-- Data for Name: batch_attempts; Type: TABLE DATA; Schema: workflow_assimilation; Owner: -
--

COPY workflow_assimilation.batch_attempts (tenant_id, batch_id, attempt_number, semantic_run_id, status, retrieval_snapshot, outcome, error_code, started_at, finished_at) FROM stdin;
\.


--
-- Data for Name: batch_members; Type: TABLE DATA; Schema: workflow_assimilation; Owner: -
--

COPY workflow_assimilation.batch_members (tenant_id, batch_id, ordinal, event_id, evidence_id, event_digest, routed_at) FROM stdin;
\.


--
-- Data for Name: batches; Type: TABLE DATA; Schema: workflow_assimilation; Owner: -
--

COPY workflow_assimilation.batches (tenant_id, batch_id, workflow_id, policy_id, target_size, member_digest, principal_digest, config_digest, status, current_attempt, semantic_run_id, terminal_outcome, last_error_code, created_at, updated_at, completed_at) FROM stdin;
\.


--
-- Data for Name: jobs; Type: TABLE DATA; Schema: workflow_assimilation; Owner: -
--

COPY workflow_assimilation.jobs (tenant_id, event_id, workflow_id, evidence_id, event_digest, principal_digest, config_digest, status, current_attempt, semantic_run_id, terminal_outcome, last_error_code, created_at, updated_at, completed_at) FROM stdin;
\.


--
-- Data for Name: tenant_leases; Type: TABLE DATA; Schema: workflow_assimilation; Owner: -
--

COPY workflow_assimilation.tenant_leases (tenant_id, lease_owner, lease_until, lease_generation) FROM stdin;
\.


--
-- Data for Name: admission_attempts; Type: TABLE DATA; Schema: workflow_reconciliation; Owner: -
--

COPY workflow_reconciliation.admission_attempts (tenant_id, scope_id, generation, attempt_number, semantic_run_id, status, retrieval_snapshot, outcome, error_code, started_at, finished_at) FROM stdin;
\.


--
-- Data for Name: admissions; Type: TABLE DATA; Schema: workflow_reconciliation; Owner: -
--

COPY workflow_reconciliation.admissions (tenant_id, scope_id, generation, status, current_attempt, lease_until, claimed_by, last_outcome, last_error_code, updated_at, settled_at) FROM stdin;
\.


--
-- Data for Name: attempts; Type: TABLE DATA; Schema: workflow_reconciliation; Owner: -
--

COPY workflow_reconciliation.attempts (tenant_id, scope_id, impact_root_id, attempt_number, generation, semantic_run_id, status, retrieval_snapshot, outcome, error_code, started_at, finished_at) FROM stdin;
\.


--
-- Data for Name: scopes; Type: TABLE DATA; Schema: workflow_reconciliation; Owner: -
--

COPY workflow_reconciliation.scopes (tenant_id, scope_id, trigger_kind, subject_key, old_head_evidence_id, new_head_evidence_id, binding_id, merge_id, instruction, generation, status, principal_digest, config_digest, last_error_code, created_at, updated_at, completed_at) FROM stdin;
\.


--
-- Data for Name: targets; Type: TABLE DATA; Schema: workflow_reconciliation; Owner: -
--

COPY workflow_reconciliation.targets (tenant_id, scope_id, impact_root_id, proposition_id, expected_version, required_generation, settled_generation, status, current_attempt, lease_until, claimed_by, last_outcome, last_error_code, updated_at, settled_at) FROM stdin;
\.


--
-- Data for Name: triggers; Type: TABLE DATA; Schema: workflow_reconciliation; Owner: -
--

COPY workflow_reconciliation.triggers (tenant_id, trigger_source, event_id, event_digest, scope_id, generation, created_at) FROM stdin;
\.


--
-- Name: object_local_state_entry_versions_learning_sequence_seq; Type: SEQUENCE SET; Schema: semantic_runs; Owner: -
--

SELECT pg_catalog.setval('semantic_runs.object_local_state_entry_versions_learning_sequence_seq', 5, true);


--
-- Name: document_checkpoints document_checkpoints_pkey; Type: CONSTRAINT; Schema: connector_runtime; Owner: -
--

ALTER TABLE ONLY connector_runtime.document_checkpoints
    ADD CONSTRAINT document_checkpoints_pkey PRIMARY KEY (tenant_id, source_instance_id);


--
-- Name: document_sync_attempts document_sync_attempts_pkey; Type: CONSTRAINT; Schema: connector_runtime; Owner: -
--

ALTER TABLE ONLY connector_runtime.document_sync_attempts
    ADD CONSTRAINT document_sync_attempts_pkey PRIMARY KEY (tenant_id, source_instance_id, attempt_id);


--
-- Name: append_receipts append_receipts_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.append_receipts
    ADD CONSTRAINT append_receipts_pkey PRIMARY KEY (tenant_id, command_id);


--
-- Name: document_catalog_versions document_catalog_versions_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_catalog_versions
    ADD CONSTRAINT document_catalog_versions_pkey PRIMARY KEY (tenant_id);


--
-- Name: document_entitlement_acl_entries document_entitlement_acl_entries_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_acl_entries
    ADD CONSTRAINT document_entitlement_acl_entries_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key, entitlement_version, entry_kind, entry_value);


--
-- Name: document_entitlement_heads document_entitlement_heads_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_heads
    ADD CONSTRAINT document_entitlement_heads_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key);


--
-- Name: document_entitlement_receipts document_entitlement_receipts_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_receipts
    ADD CONSTRAINT document_entitlement_receipts_pkey PRIMARY KEY (tenant_id, command_id);


--
-- Name: document_entitlement_transitions document_entitlement_transiti_tenant_id_entitlement_version_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_transitions
    ADD CONSTRAINT document_entitlement_transiti_tenant_id_entitlement_version_key UNIQUE (tenant_id, entitlement_version);


--
-- Name: document_entitlement_transitions document_entitlement_transitions_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_transitions
    ADD CONSTRAINT document_entitlement_transitions_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key, entitlement_version);


--
-- Name: document_entitlement_versions document_entitlement_versions_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_versions
    ADD CONSTRAINT document_entitlement_versions_pkey PRIMARY KEY (tenant_id);


--
-- Name: document_head_transitions document_head_transitions_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_head_transitions
    ADD CONSTRAINT document_head_transitions_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key, generation);


--
-- Name: document_head_transitions document_head_transitions_tenant_id_catalog_version_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_head_transitions
    ADD CONSTRAINT document_head_transitions_tenant_id_catalog_version_key UNIQUE (tenant_id, catalog_version);


--
-- Name: document_heads document_heads_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_heads
    ADD CONSTRAINT document_heads_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key);


--
-- Name: document_ingest_receipts document_ingest_receipts_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_ingest_receipts
    ADD CONSTRAINT document_ingest_receipts_pkey PRIMARY KEY (tenant_id, command_id);


--
-- Name: document_revision_sections document_revision_sections_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_revision_sections
    ADD CONSTRAINT document_revision_sections_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key, revision_key, section_key);


--
-- Name: document_revision_sections document_revision_sections_tenant_id_source_instance_id_doc_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_revision_sections
    ADD CONSTRAINT document_revision_sections_tenant_id_source_instance_id_doc_key UNIQUE (tenant_id, source_instance_id, document_key, revision_key, ordinal);


--
-- Name: document_revisions document_revisions_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_revisions
    ADD CONSTRAINT document_revisions_pkey PRIMARY KEY (tenant_id, source_instance_id, document_key, revision_key);


--
-- Name: document_route_members document_route_members_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_members
    ADD CONSTRAINT document_route_members_pkey PRIMARY KEY (tenant_id, event_id, ordinal);


--
-- Name: document_route_members document_route_members_tenant_id_event_id_section_key_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_members
    ADD CONSTRAINT document_route_members_tenant_id_event_id_section_key_key UNIQUE (tenant_id, event_id, section_key);


--
-- Name: document_route_outbox document_route_outbox_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_outbox
    ADD CONSTRAINT document_route_outbox_pkey PRIMARY KEY (tenant_id, event_id);


--
-- Name: document_route_outbox document_route_outbox_tenant_id_source_instance_id_document_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_outbox
    ADD CONSTRAINT document_route_outbox_tenant_id_source_instance_id_document_key UNIQUE (tenant_id, source_instance_id, document_key, generation);


--
-- Name: document_revisions evidence_document_revision_order_unique; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_revisions
    ADD CONSTRAINT evidence_document_revision_order_unique UNIQUE (tenant_id, source_instance_id, document_key, revision_order);


--
-- Name: items items_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.items
    ADD CONSTRAINT items_pkey PRIMARY KEY (tenant_id, evidence_id);


--
-- Name: items items_tenant_id_evidence_sequence_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.items
    ADD CONSTRAINT items_tenant_id_evidence_sequence_key UNIQUE (tenant_id, evidence_sequence);


--
-- Name: items items_tenant_id_source_instance_id_source_item_key_revision_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.items
    ADD CONSTRAINT items_tenant_id_source_instance_id_source_item_key_revision_key UNIQUE (tenant_id, source_instance_id, source_item_key, revision_key);


--
-- Name: revision_anomalies revision_anomalies_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.revision_anomalies
    ADD CONSTRAINT revision_anomalies_pkey PRIMARY KEY (tenant_id, evidence_id);


--
-- Name: route_outbox route_outbox_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.route_outbox
    ADD CONSTRAINT route_outbox_pkey PRIMARY KEY (tenant_id, event_id);


--
-- Name: route_outbox route_outbox_tenant_id_evidence_id_key; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.route_outbox
    ADD CONSTRAINT route_outbox_tenant_id_evidence_id_key UNIQUE (tenant_id, evidence_id);


--
-- Name: source_descriptors source_descriptors_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.source_descriptors
    ADD CONSTRAINT source_descriptors_pkey PRIMARY KEY (tenant_id, source_instance_id, descriptor_version);


--
-- Name: source_items source_items_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.source_items
    ADD CONSTRAINT source_items_pkey PRIMARY KEY (tenant_id, source_instance_id, source_item_key);


--
-- Name: tenant_sequences tenant_sequences_pkey; Type: CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.tenant_sequences
    ADD CONSTRAINT tenant_sequences_pkey PRIMARY KEY (tenant_id);


--
-- Name: applied_migrations applied_migrations_pkey; Type: CONSTRAINT; Schema: fyralis_migrations; Owner: -
--

ALTER TABLE ONLY fyralis_migrations.applied_migrations
    ADD CONSTRAINT applied_migrations_pkey PRIMARY KEY (component, migration_id);


--
-- Name: memory_commit_actions memory_commit_actions_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_commit_actions
    ADD CONSTRAINT memory_commit_actions_pkey PRIMARY KEY (tenant_id, commit_id, ordinal);


--
-- Name: memory_commits memory_commits_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_commits
    ADD CONSTRAINT memory_commits_pkey PRIMARY KEY (tenant_id, commit_id);


--
-- Name: memory_commits memory_commits_tenant_id_semantic_run_id_key; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_commits
    ADD CONSTRAINT memory_commits_tenant_id_semantic_run_id_key UNIQUE (tenant_id, semantic_run_id);


--
-- Name: memory_commits memory_commits_tenant_id_semantic_version_key; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_commits
    ADD CONSTRAINT memory_commits_tenant_id_semantic_version_key UNIQUE (tenant_id, semantic_version);


--
-- Name: memory_outbox memory_outbox_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_outbox
    ADD CONSTRAINT memory_outbox_pkey PRIMARY KEY (tenant_id, event_id);


--
-- Name: memory_outbox memory_outbox_tenant_id_commit_id_key; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_outbox
    ADD CONSTRAINT memory_outbox_tenant_id_commit_id_key UNIQUE (tenant_id, commit_id);


--
-- Name: proposition_evidence proposition_evidence_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_evidence
    ADD CONSTRAINT proposition_evidence_pkey PRIMARY KEY (tenant_id, proposition_id, evidence_id);


--
-- Name: proposition_links proposition_links_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_links
    ADD CONSTRAINT proposition_links_pkey PRIMARY KEY (tenant_id, predecessor_id);


--
-- Name: proposition_links proposition_links_tenant_id_successor_id_key; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_links
    ADD CONSTRAINT proposition_links_tenant_id_successor_id_key UNIQUE (tenant_id, successor_id);


--
-- Name: proposition_objects proposition_objects_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_objects
    ADD CONSTRAINT proposition_objects_pkey PRIMARY KEY (tenant_id, proposition_id, object_id);


--
-- Name: proposition_retirement_evidence proposition_retirement_evidence_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_retirement_evidence
    ADD CONSTRAINT proposition_retirement_evidence_pkey PRIMARY KEY (tenant_id, proposition_id, evidence_id);


--
-- Name: proposition_retirements proposition_retirements_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_retirements
    ADD CONSTRAINT proposition_retirements_pkey PRIMARY KEY (tenant_id, proposition_id);


--
-- Name: propositions propositions_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.propositions
    ADD CONSTRAINT propositions_pkey PRIMARY KEY (tenant_id, proposition_id);


--
-- Name: tenant_versions tenant_versions_pkey; Type: CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.tenant_versions
    ADD CONSTRAINT tenant_versions_pkey PRIMARY KEY (tenant_id);


--
-- Name: binding_sequences binding_sequences_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.binding_sequences
    ADD CONSTRAINT binding_sequences_pkey PRIMARY KEY (tenant_id);


--
-- Name: contextual_binding_support contextual_binding_support_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.contextual_binding_support
    ADD CONSTRAINT contextual_binding_support_pkey PRIMARY KEY (tenant_id, binding_id);


--
-- Name: current_evidence_bindings current_evidence_bindings_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.current_evidence_bindings
    ADD CONSTRAINT current_evidence_bindings_pkey PRIMARY KEY (tenant_id, evidence_id, mention_start, mention_end);


--
-- Name: current_evidence_bindings current_evidence_bindings_tenant_id_binding_id_key; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.current_evidence_bindings
    ADD CONSTRAINT current_evidence_bindings_tenant_id_binding_id_key UNIQUE (tenant_id, binding_id);


--
-- Name: evidence_binding_decisions evidence_binding_decisions_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_decisions
    ADD CONSTRAINT evidence_binding_decisions_pkey PRIMARY KEY (tenant_id, binding_id);


--
-- Name: evidence_binding_decisions evidence_binding_decisions_tenant_id_binding_sequence_key; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_decisions
    ADD CONSTRAINT evidence_binding_decisions_tenant_id_binding_sequence_key UNIQUE (tenant_id, binding_sequence);


--
-- Name: evidence_binding_objects evidence_binding_objects_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_objects
    ADD CONSTRAINT evidence_binding_objects_pkey PRIMARY KEY (tenant_id, binding_id, object_id);


--
-- Name: evidence_binding_objects evidence_binding_objects_tenant_id_binding_id_ordinal_key; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_objects
    ADD CONSTRAINT evidence_binding_objects_tenant_id_binding_id_ordinal_key UNIQUE (tenant_id, binding_id, ordinal);


--
-- Name: evidence_object_postings evidence_object_postings_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_object_postings
    ADD CONSTRAINT evidence_object_postings_pkey PRIMARY KEY (tenant_id, binding_id, object_id);


--
-- Name: identity_alias_support identity_alias_support_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_alias_support
    ADD CONSTRAINT identity_alias_support_pkey PRIMARY KEY (tenant_id, object_id, normalized_alias);


--
-- Name: identity_definition_support identity_definition_support_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_definition_support
    ADD CONSTRAINT identity_definition_support_pkey PRIMARY KEY (tenant_id, object_id);


--
-- Name: identity_invalidations identity_invalidations_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_invalidations
    ADD CONSTRAINT identity_invalidations_pkey PRIMARY KEY (tenant_id, command_id);


--
-- Name: identity_reference_support identity_reference_support_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_reference_support
    ADD CONSTRAINT identity_reference_support_pkey PRIMARY KEY (tenant_id, source_reference_id);


--
-- Name: identity_runs identity_runs_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_runs
    ADD CONSTRAINT identity_runs_pkey PRIMARY KEY (tenant_id, command_id);


--
-- Name: object_aliases object_aliases_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_aliases
    ADD CONSTRAINT object_aliases_pkey PRIMARY KEY (tenant_id, alias_id);


--
-- Name: object_aliases object_aliases_tenant_id_object_id_normalized_alias_key; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_aliases
    ADD CONSTRAINT object_aliases_tenant_id_object_id_normalized_alias_key UNIQUE (tenant_id, object_id, normalized_alias);


--
-- Name: object_command_receipts object_command_receipts_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_command_receipts
    ADD CONSTRAINT object_command_receipts_pkey PRIMARY KEY (tenant_id, command_id);


--
-- Name: object_merges object_merges_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_merges
    ADD CONSTRAINT object_merges_pkey PRIMARY KEY (tenant_id, merge_id);


--
-- Name: object_merges object_merges_tenant_id_source_object_id_key; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_merges
    ADD CONSTRAINT object_merges_tenant_id_source_object_id_key UNIQUE (tenant_id, source_object_id);


--
-- Name: object_outbox object_outbox_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_outbox
    ADD CONSTRAINT object_outbox_pkey PRIMARY KEY (tenant_id, event_id);


--
-- Name: object_source_refs object_source_refs_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_source_refs
    ADD CONSTRAINT object_source_refs_pkey PRIMARY KEY (tenant_id, source_reference_id);


--
-- Name: object_source_refs object_source_refs_tenant_id_source_instance_id_reference_n_key; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_source_refs
    ADD CONSTRAINT object_source_refs_tenant_id_source_instance_id_reference_n_key UNIQUE (tenant_id, source_instance_id, reference_namespace, reference_value);


--
-- Name: objects objects_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.objects
    ADD CONSTRAINT objects_pkey PRIMARY KEY (tenant_id, object_id);


--
-- Name: registry_versions registry_versions_pkey; Type: CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.registry_versions
    ADD CONSTRAINT registry_versions_pkey PRIMARY KEY (tenant_id);


--
-- Name: embedding_generations embedding_generations_pkey; Type: CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.embedding_generations
    ADD CONSTRAINT embedding_generations_pkey PRIMARY KEY (tenant_id, generation_id);


--
-- Name: evidence_embeddings evidence_embeddings_pkey; Type: CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.evidence_embeddings
    ADD CONSTRAINT evidence_embeddings_pkey PRIMARY KEY (tenant_id, generation_id, evidence_id);


--
-- Name: proposition_embeddings proposition_embeddings_pkey; Type: CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.proposition_embeddings
    ADD CONSTRAINT proposition_embeddings_pkey PRIMARY KEY (tenant_id, generation_id, proposition_id);


--
-- Name: state_discovery_results state_discovery_results_pkey; Type: CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.state_discovery_results
    ADD CONSTRAINT state_discovery_results_pkey PRIMARY KEY (tenant_id, request_digest);


--
-- Name: state_text_embeddings state_text_embeddings_pkey; Type: CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.state_text_embeddings
    ADD CONSTRAINT state_text_embeddings_pkey PRIMARY KEY (tenant_id, model_digest, text_digest);


--
-- Name: attempts attempts_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.attempts
    ADD CONSTRAINT attempts_pkey PRIMARY KEY (tenant_id, semantic_run_id, attempt_number);


--
-- Name: attempts attempts_tenant_id_attempt_id_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.attempts
    ADD CONSTRAINT attempts_tenant_id_attempt_id_key UNIQUE (tenant_id, attempt_id);


--
-- Name: background_learning_jobs background_learning_jobs_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.background_learning_jobs
    ADD CONSTRAINT background_learning_jobs_pkey PRIMARY KEY (tenant_id, job_id);


--
-- Name: background_learning_jobs background_learning_jobs_tenant_id_access_scope_digest_prin_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.background_learning_jobs
    ADD CONSTRAINT background_learning_jobs_tenant_id_access_scope_digest_prin_key UNIQUE (tenant_id, access_scope_digest, principal_digest, through_batch_count);


--
-- Name: investigation_seed_evidence investigation_seed_evidence_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigation_seed_evidence
    ADD CONSTRAINT investigation_seed_evidence_pkey PRIMARY KEY (tenant_id, investigation_id, evidence_id);


--
-- Name: investigations investigations_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigations
    ADD CONSTRAINT investigations_pkey PRIMARY KEY (tenant_id, investigation_id);


--
-- Name: investigations investigations_tenant_id_created_by_run_creation_ordinal_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigations
    ADD CONSTRAINT investigations_tenant_id_created_by_run_creation_ordinal_key UNIQUE (tenant_id, created_by_run, creation_ordinal);


--
-- Name: learning_batches learning_batches_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.learning_batches
    ADD CONSTRAINT learning_batches_pkey PRIMARY KEY (tenant_id, learning_run_id);


--
-- Name: learning_checkpoints learning_checkpoints_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.learning_checkpoints
    ADD CONSTRAINT learning_checkpoints_pkey PRIMARY KEY (tenant_id, learning_scope, access_scope_digest);


--
-- Name: learning_seeds learning_seeds_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.learning_seeds
    ADD CONSTRAINT learning_seeds_pkey PRIMARY KEY (tenant_id, seed_id);


--
-- Name: learning_seeds learning_seeds_tenant_id_learning_run_id_seed_ordinal_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.learning_seeds
    ADD CONSTRAINT learning_seeds_tenant_id_learning_run_id_seed_ordinal_key UNIQUE (tenant_id, learning_run_id, seed_ordinal);


--
-- Name: object_local_state_effects object_local_state_effects_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_effects
    ADD CONSTRAINT object_local_state_effects_pkey PRIMARY KEY (tenant_id, semantic_run_id, effect_ordinal);


--
-- Name: object_local_state_effects object_local_state_effects_tenant_id_effect_id_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_effects
    ADD CONSTRAINT object_local_state_effects_tenant_id_effect_id_key UNIQUE (tenant_id, effect_id);


--
-- Name: object_local_state_effects object_local_state_effects_tenant_id_object_id_access_scope_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_effects
    ADD CONSTRAINT object_local_state_effects_tenant_id_object_id_access_scope_key UNIQUE (tenant_id, object_id, access_scope_digest, state_version);


--
-- Name: object_local_state_entry_support_edges object_local_state_entry_supp_tenant_id_entry_version_id_ev_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_support_edges
    ADD CONSTRAINT object_local_state_entry_supp_tenant_id_entry_version_id_ev_key UNIQUE (tenant_id, entry_version_id, evidence_id);


--
-- Name: object_local_state_entry_support_edges object_local_state_entry_supp_tenant_id_semantic_run_id_ope_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_support_edges
    ADD CONSTRAINT object_local_state_entry_supp_tenant_id_semantic_run_id_ope_key UNIQUE (tenant_id, semantic_run_id, operation_ordinal);


--
-- Name: object_local_state_entry_support_edges object_local_state_entry_support_edges_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_support_edges
    ADD CONSTRAINT object_local_state_entry_support_edges_pkey PRIMARY KEY (tenant_id, support_edge_id);


--
-- Name: object_local_state_entry_versions object_local_state_entry_vers_tenant_id_formation_effect_id_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_entry_vers_tenant_id_formation_effect_id_key UNIQUE (tenant_id, formation_effect_id, operation_ordinal);


--
-- Name: object_local_state_entry_versions object_local_state_entry_vers_tenant_id_object_id_access_sc_key; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_entry_vers_tenant_id_object_id_access_sc_key UNIQUE (tenant_id, object_id, access_scope_digest, entry_id, entry_version);


--
-- Name: object_local_state_entry_versions object_local_state_entry_versions_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_entry_versions_pkey PRIMARY KEY (tenant_id, entry_version_id);


--
-- Name: runs runs_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.runs
    ADD CONSTRAINT runs_pkey PRIMARY KEY (tenant_id, semantic_run_id);


--
-- Name: searches searches_pkey; Type: CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.searches
    ADD CONSTRAINT searches_pkey PRIMARY KEY (tenant_id, semantic_run_id, search_ordinal);


--
-- Name: attempts attempts_pkey; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.attempts
    ADD CONSTRAINT attempts_pkey PRIMARY KEY (tenant_id, event_id, attempt_number);


--
-- Name: attempts attempts_tenant_id_semantic_run_id_key; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.attempts
    ADD CONSTRAINT attempts_tenant_id_semantic_run_id_key UNIQUE (tenant_id, semantic_run_id);


--
-- Name: batch_attempts batch_attempts_pkey; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batch_attempts
    ADD CONSTRAINT batch_attempts_pkey PRIMARY KEY (tenant_id, batch_id, attempt_number);


--
-- Name: batch_attempts batch_attempts_tenant_id_semantic_run_id_key; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batch_attempts
    ADD CONSTRAINT batch_attempts_tenant_id_semantic_run_id_key UNIQUE (tenant_id, semantic_run_id);


--
-- Name: batch_members batch_members_pkey; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batch_members
    ADD CONSTRAINT batch_members_pkey PRIMARY KEY (tenant_id, batch_id, ordinal);


--
-- Name: batch_members batch_members_tenant_id_event_id_key; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batch_members
    ADD CONSTRAINT batch_members_tenant_id_event_id_key UNIQUE (tenant_id, event_id);


--
-- Name: batches batches_pkey; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batches
    ADD CONSTRAINT batches_pkey PRIMARY KEY (tenant_id, batch_id);


--
-- Name: batches batches_tenant_id_workflow_id_key; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batches
    ADD CONSTRAINT batches_tenant_id_workflow_id_key UNIQUE (tenant_id, workflow_id);


--
-- Name: jobs jobs_pkey; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.jobs
    ADD CONSTRAINT jobs_pkey PRIMARY KEY (tenant_id, event_id);


--
-- Name: jobs jobs_tenant_id_workflow_id_key; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.jobs
    ADD CONSTRAINT jobs_tenant_id_workflow_id_key UNIQUE (tenant_id, workflow_id);


--
-- Name: tenant_leases tenant_leases_pkey; Type: CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.tenant_leases
    ADD CONSTRAINT tenant_leases_pkey PRIMARY KEY (tenant_id);


--
-- Name: admission_attempts admission_attempts_pkey; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.admission_attempts
    ADD CONSTRAINT admission_attempts_pkey PRIMARY KEY (tenant_id, scope_id, generation, attempt_number);


--
-- Name: admission_attempts admission_attempts_tenant_id_semantic_run_id_key; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.admission_attempts
    ADD CONSTRAINT admission_attempts_tenant_id_semantic_run_id_key UNIQUE (tenant_id, semantic_run_id);


--
-- Name: admissions admissions_pkey; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.admissions
    ADD CONSTRAINT admissions_pkey PRIMARY KEY (tenant_id, scope_id, generation);


--
-- Name: attempts attempts_pkey; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.attempts
    ADD CONSTRAINT attempts_pkey PRIMARY KEY (tenant_id, scope_id, impact_root_id, attempt_number);


--
-- Name: attempts attempts_tenant_id_semantic_run_id_key; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.attempts
    ADD CONSTRAINT attempts_tenant_id_semantic_run_id_key UNIQUE (tenant_id, semantic_run_id);


--
-- Name: scopes scopes_pkey; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.scopes
    ADD CONSTRAINT scopes_pkey PRIMARY KEY (tenant_id, scope_id);


--
-- Name: scopes scopes_tenant_id_trigger_kind_subject_key_key; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.scopes
    ADD CONSTRAINT scopes_tenant_id_trigger_kind_subject_key_key UNIQUE (tenant_id, trigger_kind, subject_key);


--
-- Name: targets targets_pkey; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.targets
    ADD CONSTRAINT targets_pkey PRIMARY KEY (tenant_id, scope_id, impact_root_id);


--
-- Name: triggers triggers_pkey; Type: CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.triggers
    ADD CONSTRAINT triggers_pkey PRIMARY KEY (tenant_id, trigger_source, event_id);


--
-- Name: connector_document_sync_attempt_status_idx; Type: INDEX; Schema: connector_runtime; Owner: -
--

CREATE INDEX connector_document_sync_attempt_status_idx ON connector_runtime.document_sync_attempts USING btree (tenant_id, source_instance_id, status, started_at);


--
-- Name: evidence_document_acl_principal_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_acl_principal_idx ON evidence.document_entitlement_acl_entries USING btree (tenant_id, entry_kind, entry_value, entitlement_version DESC);


--
-- Name: evidence_document_entitlement_snapshot_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_entitlement_snapshot_idx ON evidence.document_entitlement_transitions USING btree (tenant_id, source_instance_id, document_key, entitlement_version DESC);


--
-- Name: evidence_document_head_transitions_snapshot_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_head_transitions_snapshot_idx ON evidence.document_head_transitions USING btree (tenant_id, source_instance_id, document_key, catalog_version DESC);


--
-- Name: evidence_document_heads_catalog_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_heads_catalog_idx ON evidence.document_heads USING btree (tenant_id, catalog_version, source_instance_id, document_key);


--
-- Name: evidence_document_revisions_recorded_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_revisions_recorded_idx ON evidence.document_revisions USING btree (tenant_id, recorded_at, source_instance_id, document_key);


--
-- Name: evidence_document_revisions_title_fts_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_revisions_title_fts_idx ON evidence.document_revisions USING gin (to_tsvector('simple'::regconfig, title));


--
-- Name: evidence_document_route_claim_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_route_claim_idx ON evidence.document_route_outbox USING btree (tenant_id, status, lease_until, created_at, event_id);


--
-- Name: evidence_document_sections_active_lookup_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_sections_active_lookup_idx ON evidence.document_revision_sections USING btree (tenant_id, source_instance_id, document_key, revision_key, ordinal);


--
-- Name: evidence_document_sections_evidence_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_sections_evidence_idx ON evidence.document_revision_sections USING btree (tenant_id, evidence_id);


--
-- Name: evidence_document_sections_heading_fts_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_document_sections_heading_fts_idx ON evidence.document_revision_sections USING gin (to_tsvector('simple'::regconfig, heading_text));


--
-- Name: evidence_items_author_cutoff_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_author_cutoff_idx ON evidence.items USING btree (tenant_id, author_locator, evidence_sequence, evidence_id) WHERE (author_locator IS NOT NULL);


--
-- Name: evidence_items_content_fts_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_content_fts_idx ON evidence.items USING gin (to_tsvector('simple'::regconfig, content));


--
-- Name: INDEX evidence_items_content_fts_idx; Type: COMMENT; Schema: evidence; Owner: -
--

COMMENT ON INDEX evidence.evidence_items_content_fts_idx IS 'Canonical Evidence lexical candidate path; authorization and snapshot predicates remain mandatory';


--
-- Name: evidence_items_recorded_time_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_recorded_time_idx ON evidence.items USING btree (tenant_id, recorded_at, evidence_sequence, evidence_id);


--
-- Name: evidence_items_revision_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_revision_idx ON evidence.items USING btree (tenant_id, source_instance_id, source_item_key, revision_order, evidence_sequence);


--
-- Name: evidence_items_source_created_time_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_source_created_time_idx ON evidence.items USING btree (tenant_id, source_created_at, evidence_sequence, evidence_id) WHERE (source_created_at IS NOT NULL);


--
-- Name: evidence_items_source_cutoff_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_source_cutoff_idx ON evidence.items USING btree (tenant_id, source_instance_id, evidence_sequence, evidence_id);


--
-- Name: evidence_items_source_item_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_source_item_idx ON evidence.items USING btree (tenant_id, source_instance_id, source_item_key, evidence_sequence);


--
-- Name: evidence_items_source_updated_time_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_items_source_updated_time_idx ON evidence.items USING btree (tenant_id, source_updated_at, evidence_sequence, evidence_id) WHERE (source_updated_at IS NOT NULL);


--
-- Name: evidence_route_outbox_claim_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_route_outbox_claim_idx ON evidence.route_outbox USING btree (tenant_id, status, lease_until, created_at);


--
-- Name: evidence_source_descriptors_search_fts_idx; Type: INDEX; Schema: evidence; Owner: -
--

CREATE INDEX evidence_source_descriptors_search_fts_idx ON evidence.source_descriptors USING gin (to_tsvector('simple'::regconfig, ((((((source_type || ' '::text) || semantic_role) || ' '::text) || authority_notes) || ' '::text) || freshness_notes)));


--
-- Name: memory_outbox_claim_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_outbox_claim_idx ON memory.memory_outbox USING btree (tenant_id, status, lease_until, created_at);


--
-- Name: memory_proposition_evidence_evidence_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_proposition_evidence_evidence_idx ON memory.proposition_evidence USING btree (tenant_id, evidence_id, proposition_id);


--
-- Name: memory_proposition_links_successor_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_proposition_links_successor_idx ON memory.proposition_links USING btree (tenant_id, successor_id, created_semantic_version, predecessor_id);


--
-- Name: memory_proposition_objects_object_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_proposition_objects_object_idx ON memory.proposition_objects USING btree (tenant_id, object_id, proposition_id);


--
-- Name: memory_proposition_retirements_cutoff_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_proposition_retirements_cutoff_idx ON memory.proposition_retirements USING btree (tenant_id, retired_semantic_version, proposition_id);


--
-- Name: memory_propositions_created_cutoff_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_propositions_created_cutoff_idx ON memory.propositions USING btree (tenant_id, created_semantic_version, proposition_id);


--
-- Name: memory_propositions_meaning_fts_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_propositions_meaning_fts_idx ON memory.propositions USING gin (to_tsvector('simple'::regconfig, meaning));


--
-- Name: INDEX memory_propositions_meaning_fts_idx; Type: COMMENT; Schema: memory; Owner: -
--

COMMENT ON INDEX memory.memory_propositions_meaning_fts_idx IS 'Canonical Proposition lexical candidate path; authorization and snapshot predicates remain mandatory';


--
-- Name: memory_propositions_meaning_idx; Type: INDEX; Schema: memory; Owner: -
--

CREATE INDEX memory_propositions_meaning_idx ON memory.propositions USING btree (tenant_id, normalized_meaning);


--
-- Name: evidence_binding_decisions_evidence_snapshot_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX evidence_binding_decisions_evidence_snapshot_idx ON objects.evidence_binding_decisions USING btree (tenant_id, evidence_id, mention_start, mention_end, binding_sequence DESC, binding_id);


--
-- Name: evidence_object_postings_evidence_snapshot_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX evidence_object_postings_evidence_snapshot_idx ON objects.evidence_object_postings USING btree (tenant_id, evidence_id, valid_from_binding_sequence, valid_until_binding_sequence, object_id);


--
-- Name: evidence_object_postings_object_recent_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX evidence_object_postings_object_recent_idx ON objects.evidence_object_postings USING btree (tenant_id, object_id, evidence_sequence DESC, evidence_id, valid_from_binding_sequence, valid_until_binding_sequence);


--
-- Name: identity_runs_support_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX identity_runs_support_idx ON objects.identity_runs USING gin (support_ids);


--
-- Name: object_aliases_resolution_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX object_aliases_resolution_idx ON objects.object_aliases USING btree (tenant_id, normalized_alias);


--
-- Name: object_merges_target_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX object_merges_target_idx ON objects.object_merges USING btree (tenant_id, target_object_id, source_object_id);


--
-- Name: object_outbox_claim_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX object_outbox_claim_idx ON objects.object_outbox USING btree (tenant_id, status, lease_until, created_at);


--
-- Name: objects_created_cutoff_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX objects_created_cutoff_idx ON objects.objects USING btree (tenant_id, created_registry_version, object_id);


--
-- Name: objects_normalized_name_idx; Type: INDEX; Schema: objects; Owner: -
--

CREATE INDEX objects_normalized_name_idx ON objects.objects USING btree (tenant_id, normalized_name);


--
-- Name: retrieval_evidence_embeddings_cutoff_idx; Type: INDEX; Schema: retrieval; Owner: -
--

CREATE INDEX retrieval_evidence_embeddings_cutoff_idx ON retrieval.evidence_embeddings USING btree (tenant_id, generation_id, evidence_sequence, evidence_id);


--
-- Name: retrieval_evidence_embeddings_hnsw_idx; Type: INDEX; Schema: retrieval; Owner: -
--

CREATE INDEX retrieval_evidence_embeddings_hnsw_idx ON retrieval.evidence_embeddings USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: retrieval_one_active_embedding_generation_idx; Type: INDEX; Schema: retrieval; Owner: -
--

CREATE UNIQUE INDEX retrieval_one_active_embedding_generation_idx ON retrieval.embedding_generations USING btree (tenant_id) WHERE (status = 'active'::text);


--
-- Name: retrieval_proposition_embeddings_cutoff_idx; Type: INDEX; Schema: retrieval; Owner: -
--

CREATE INDEX retrieval_proposition_embeddings_cutoff_idx ON retrieval.proposition_embeddings USING btree (tenant_id, generation_id, created_semantic_version, proposition_id);


--
-- Name: retrieval_proposition_embeddings_hnsw_idx; Type: INDEX; Schema: retrieval; Owner: -
--

CREATE INDEX retrieval_proposition_embeddings_hnsw_idx ON retrieval.proposition_embeddings USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: learning_one_active_batch_per_scope_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE UNIQUE INDEX learning_one_active_batch_per_scope_idx ON semantic_runs.learning_batches USING btree (tenant_id, learning_scope, access_scope_digest) WHERE (status = ANY (ARRAY['claimed'::text, 'model_inflight'::text, 'model_completed'::text]));


--
-- Name: learning_seed_queue_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX learning_seed_queue_idx ON semantic_runs.learning_seeds USING btree (tenant_id, learning_scope, access_scope_digest, status, created_at, seed_ordinal);


--
-- Name: object_local_state_entry_basis_evidence_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_entry_basis_evidence_idx ON semantic_runs.object_local_state_entry_versions USING gin (basis_evidence_ids);


--
-- Name: object_local_state_entry_lineage_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_entry_lineage_idx ON semantic_runs.object_local_state_entry_versions USING btree (tenant_id, access_scope_digest, object_id, entry_id, entry_version DESC);


--
-- Name: object_local_state_entry_support_evidence_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_entry_support_evidence_idx ON semantic_runs.object_local_state_entry_support_edges USING btree (tenant_id, evidence_id);


--
-- Name: object_local_state_formation_evidence_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_formation_evidence_idx ON semantic_runs.object_local_state_effects USING gin (((formation_context -> 'model_evidence_ids'::text)));


--
-- Name: object_local_state_latest_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_latest_idx ON semantic_runs.object_local_state_effects USING btree (tenant_id, access_scope_digest, object_id, state_version DESC);


--
-- Name: object_local_state_learning_checkpoint_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_learning_checkpoint_idx ON semantic_runs.object_local_state_entry_versions USING btree (tenant_id, access_scope_digest, formation_mode, learning_sequence);


--
-- Name: object_local_state_learning_sequence_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE UNIQUE INDEX object_local_state_learning_sequence_idx ON semantic_runs.object_local_state_entry_versions USING btree (tenant_id, learning_sequence);


--
-- Name: object_local_state_supporting_evidence_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_supporting_evidence_idx ON semantic_runs.object_local_state_effects USING gin (supporting_evidence_ids);


--
-- Name: object_local_state_synthesized_basis_idx; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX object_local_state_synthesized_basis_idx ON semantic_runs.object_local_state_entry_versions USING gin (basis_state_entry_version_ids) WHERE (formation_mode = 'synthesized'::text);


--
-- Name: semantic_investigation_seed_evidence_lookup; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX semantic_investigation_seed_evidence_lookup ON semantic_runs.investigation_seed_evidence USING btree (tenant_id, evidence_id, investigation_id);


--
-- Name: semantic_investigations_open_evaluation; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX semantic_investigations_open_evaluation ON semantic_runs.investigations USING btree (tenant_id, last_evaluated_evidence_sequence, investigation_id) WHERE (status = 'open'::text);


--
-- Name: semantic_investigations_open_question; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE UNIQUE INDEX semantic_investigations_open_question ON semantic_runs.investigations USING btree (tenant_id, normalized_question, access_compartments) WHERE (status = 'open'::text);


--
-- Name: semantic_investigations_search; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX semantic_investigations_search ON semantic_runs.investigations USING gin (search_document) WHERE (status = 'open'::text);


--
-- Name: semantic_investigations_v2_resolution_search; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX semantic_investigations_v2_resolution_search ON semantic_runs.investigations USING gin (resolution_search_document) WHERE ((status = 'open'::text) AND (frontier_contract_version = 2));


--
-- Name: semantic_run_expired_leases; Type: INDEX; Schema: semantic_runs; Owner: -
--

CREATE INDEX semantic_run_expired_leases ON semantic_runs.runs USING btree (lease_until) WHERE (lease_owner IS NOT NULL);


--
-- Name: assimilation_batch_members_evidence_idx; Type: INDEX; Schema: workflow_assimilation; Owner: -
--

CREATE INDEX assimilation_batch_members_evidence_idx ON workflow_assimilation.batch_members USING btree (tenant_id, evidence_id, batch_id);


--
-- Name: INDEX assimilation_batch_members_evidence_idx; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON INDEX workflow_assimilation.assimilation_batch_members_evidence_idx IS 'Supports source-revision admission lookup of fixed-count assimilation members';


--
-- Name: assimilation_batches_status; Type: INDEX; Schema: workflow_assimilation; Owner: -
--

CREATE INDEX assimilation_batches_status ON workflow_assimilation.batches USING btree (tenant_id, status, updated_at);


--
-- Name: assimilation_jobs_evidence_status_idx; Type: INDEX; Schema: workflow_assimilation; Owner: -
--

CREATE INDEX assimilation_jobs_evidence_status_idx ON workflow_assimilation.jobs USING btree (tenant_id, evidence_id, status);


--
-- Name: INDEX assimilation_jobs_evidence_status_idx; Type: COMMENT; Schema: workflow_assimilation; Owner: -
--

COMMENT ON INDEX workflow_assimilation.assimilation_jobs_evidence_status_idx IS 'Supports source-revision admission ordering behind old-head assimilation';


--
-- Name: assimilation_jobs_status; Type: INDEX; Schema: workflow_assimilation; Owner: -
--

CREATE INDEX assimilation_jobs_status ON workflow_assimilation.jobs USING btree (tenant_id, status, updated_at);


--
-- Name: reconciliation_admission_claim_idx; Type: INDEX; Schema: workflow_reconciliation; Owner: -
--

CREATE INDEX reconciliation_admission_claim_idx ON workflow_reconciliation.admissions USING btree (tenant_id, status, lease_until, updated_at);


--
-- Name: reconciliation_scope_coverage_idx; Type: INDEX; Schema: workflow_reconciliation; Owner: -
--

CREATE INDEX reconciliation_scope_coverage_idx ON workflow_reconciliation.scopes USING btree (tenant_id, status, updated_at);


--
-- Name: reconciliation_target_claim_idx; Type: INDEX; Schema: workflow_reconciliation; Owner: -
--

CREATE INDEX reconciliation_target_claim_idx ON workflow_reconciliation.targets USING btree (tenant_id, status, lease_until, updated_at);


--
-- Name: append_receipts append_receipts_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.append_receipts
    ADD CONSTRAINT append_receipts_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: document_entitlement_acl_entries document_entitlement_acl_entr_tenant_id_source_instance_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_acl_entries
    ADD CONSTRAINT document_entitlement_acl_entr_tenant_id_source_instance_id_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, entitlement_version) REFERENCES evidence.document_entitlement_transitions(tenant_id, source_instance_id, document_key, entitlement_version) ON DELETE RESTRICT;


--
-- Name: document_entitlement_heads document_entitlement_heads_tenant_id_source_instance_id_do_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_entitlement_heads
    ADD CONSTRAINT document_entitlement_heads_tenant_id_source_instance_id_do_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, entitlement_version) REFERENCES evidence.document_entitlement_transitions(tenant_id, source_instance_id, document_key, entitlement_version) ON DELETE RESTRICT;


--
-- Name: document_head_transitions document_head_transitions_tenant_id_source_instance_id_doc_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_head_transitions
    ADD CONSTRAINT document_head_transitions_tenant_id_source_instance_id_doc_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key) REFERENCES evidence.document_revisions(tenant_id, source_instance_id, document_key, revision_key) ON DELETE RESTRICT;


--
-- Name: document_heads document_heads_tenant_id_source_instance_id_document_key_c_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_heads
    ADD CONSTRAINT document_heads_tenant_id_source_instance_id_document_key_c_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, current_revision_key) REFERENCES evidence.document_revisions(tenant_id, source_instance_id, document_key, revision_key) ON DELETE RESTRICT;


--
-- Name: document_ingest_receipts document_ingest_receipts_tenant_id_source_instance_id_docu_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_ingest_receipts
    ADD CONSTRAINT document_ingest_receipts_tenant_id_source_instance_id_docu_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key) REFERENCES evidence.document_revisions(tenant_id, source_instance_id, document_key, revision_key) ON DELETE RESTRICT;


--
-- Name: document_revision_sections document_revision_sections_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_revision_sections
    ADD CONSTRAINT document_revision_sections_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: document_revision_sections document_revision_sections_tenant_id_source_instance_id_do_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_revision_sections
    ADD CONSTRAINT document_revision_sections_tenant_id_source_instance_id_do_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key) REFERENCES evidence.document_revisions(tenant_id, source_instance_id, document_key, revision_key) ON DELETE RESTRICT;


--
-- Name: document_route_members document_route_members_tenant_id_event_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_members
    ADD CONSTRAINT document_route_members_tenant_id_event_id_fkey FOREIGN KEY (tenant_id, event_id) REFERENCES evidence.document_route_outbox(tenant_id, event_id) ON DELETE RESTRICT;


--
-- Name: document_route_members document_route_members_tenant_id_new_evidence_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_members
    ADD CONSTRAINT document_route_members_tenant_id_new_evidence_id_fkey FOREIGN KEY (tenant_id, new_evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: document_route_members document_route_members_tenant_id_old_evidence_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_members
    ADD CONSTRAINT document_route_members_tenant_id_old_evidence_id_fkey FOREIGN KEY (tenant_id, old_evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: document_route_outbox document_route_outbox_tenant_id_source_instance_id_documen_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.document_route_outbox
    ADD CONSTRAINT document_route_outbox_tenant_id_source_instance_id_documen_fkey FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key) REFERENCES evidence.document_revisions(tenant_id, source_instance_id, document_key, revision_key) ON DELETE RESTRICT;


--
-- Name: source_items evidence_source_items_head_fk; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.source_items
    ADD CONSTRAINT evidence_source_items_head_fk FOREIGN KEY (tenant_id, current_head_evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: items items_tenant_id_source_instance_id_source_descriptor_versi_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.items
    ADD CONSTRAINT items_tenant_id_source_instance_id_source_descriptor_versi_fkey FOREIGN KEY (tenant_id, source_instance_id, source_descriptor_version) REFERENCES evidence.source_descriptors(tenant_id, source_instance_id, descriptor_version) ON DELETE RESTRICT;


--
-- Name: revision_anomalies revision_anomalies_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.revision_anomalies
    ADD CONSTRAINT revision_anomalies_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: route_outbox route_outbox_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: evidence; Owner: -
--

ALTER TABLE ONLY evidence.route_outbox
    ADD CONSTRAINT route_outbox_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: memory_commit_actions memory_commit_actions_tenant_id_commit_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_commit_actions
    ADD CONSTRAINT memory_commit_actions_tenant_id_commit_id_fkey FOREIGN KEY (tenant_id, commit_id) REFERENCES memory.memory_commits(tenant_id, commit_id) ON DELETE RESTRICT;


--
-- Name: memory_outbox memory_outbox_tenant_id_commit_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.memory_outbox
    ADD CONSTRAINT memory_outbox_tenant_id_commit_id_fkey FOREIGN KEY (tenant_id, commit_id) REFERENCES memory.memory_commits(tenant_id, commit_id) ON DELETE RESTRICT;


--
-- Name: proposition_evidence proposition_evidence_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_evidence
    ADD CONSTRAINT proposition_evidence_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: proposition_evidence proposition_evidence_tenant_id_proposition_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_evidence
    ADD CONSTRAINT proposition_evidence_tenant_id_proposition_id_fkey FOREIGN KEY (tenant_id, proposition_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: proposition_links proposition_links_tenant_id_predecessor_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_links
    ADD CONSTRAINT proposition_links_tenant_id_predecessor_id_fkey FOREIGN KEY (tenant_id, predecessor_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: proposition_links proposition_links_tenant_id_successor_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_links
    ADD CONSTRAINT proposition_links_tenant_id_successor_id_fkey FOREIGN KEY (tenant_id, successor_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: proposition_objects proposition_objects_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_objects
    ADD CONSTRAINT proposition_objects_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: proposition_objects proposition_objects_tenant_id_proposition_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_objects
    ADD CONSTRAINT proposition_objects_tenant_id_proposition_id_fkey FOREIGN KEY (tenant_id, proposition_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: proposition_retirement_evidence proposition_retirement_evidence_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_retirement_evidence
    ADD CONSTRAINT proposition_retirement_evidence_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: proposition_retirement_evidence proposition_retirement_evidence_tenant_id_proposition_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_retirement_evidence
    ADD CONSTRAINT proposition_retirement_evidence_tenant_id_proposition_id_fkey FOREIGN KEY (tenant_id, proposition_id) REFERENCES memory.proposition_retirements(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: proposition_retirements proposition_retirements_tenant_id_proposition_id_fkey; Type: FK CONSTRAINT; Schema: memory; Owner: -
--

ALTER TABLE ONLY memory.proposition_retirements
    ADD CONSTRAINT proposition_retirements_tenant_id_proposition_id_fkey FOREIGN KEY (tenant_id, proposition_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: contextual_binding_support contextual_binding_support_tenant_id_binding_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.contextual_binding_support
    ADD CONSTRAINT contextual_binding_support_tenant_id_binding_id_fkey FOREIGN KEY (tenant_id, binding_id) REFERENCES objects.evidence_binding_decisions(tenant_id, binding_id);


--
-- Name: current_evidence_bindings current_evidence_bindings_tenant_id_binding_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.current_evidence_bindings
    ADD CONSTRAINT current_evidence_bindings_tenant_id_binding_id_fkey FOREIGN KEY (tenant_id, binding_id) REFERENCES objects.evidence_binding_decisions(tenant_id, binding_id) ON DELETE RESTRICT;


--
-- Name: current_evidence_bindings current_evidence_bindings_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.current_evidence_bindings
    ADD CONSTRAINT current_evidence_bindings_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: evidence_binding_decisions evidence_binding_decisions_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_decisions
    ADD CONSTRAINT evidence_binding_decisions_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: evidence_binding_decisions evidence_binding_decisions_tenant_id_supersedes_binding_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_decisions
    ADD CONSTRAINT evidence_binding_decisions_tenant_id_supersedes_binding_id_fkey FOREIGN KEY (tenant_id, supersedes_binding_id) REFERENCES objects.evidence_binding_decisions(tenant_id, binding_id) ON DELETE RESTRICT;


--
-- Name: evidence_binding_objects evidence_binding_objects_tenant_id_binding_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_objects
    ADD CONSTRAINT evidence_binding_objects_tenant_id_binding_id_fkey FOREIGN KEY (tenant_id, binding_id) REFERENCES objects.evidence_binding_decisions(tenant_id, binding_id) ON DELETE RESTRICT;


--
-- Name: evidence_binding_objects evidence_binding_objects_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_binding_objects
    ADD CONSTRAINT evidence_binding_objects_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: evidence_object_postings evidence_object_postings_tenant_id_binding_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_object_postings
    ADD CONSTRAINT evidence_object_postings_tenant_id_binding_id_fkey FOREIGN KEY (tenant_id, binding_id) REFERENCES objects.evidence_binding_decisions(tenant_id, binding_id) ON DELETE RESTRICT;


--
-- Name: evidence_object_postings evidence_object_postings_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_object_postings
    ADD CONSTRAINT evidence_object_postings_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: evidence_object_postings evidence_object_postings_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.evidence_object_postings
    ADD CONSTRAINT evidence_object_postings_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: identity_alias_support identity_alias_support_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_alias_support
    ADD CONSTRAINT identity_alias_support_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id);


--
-- Name: identity_definition_support identity_definition_support_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_definition_support
    ADD CONSTRAINT identity_definition_support_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id);


--
-- Name: identity_reference_support identity_reference_support_tenant_id_source_reference_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.identity_reference_support
    ADD CONSTRAINT identity_reference_support_tenant_id_source_reference_id_fkey FOREIGN KEY (tenant_id, source_reference_id) REFERENCES objects.object_source_refs(tenant_id, source_reference_id);


--
-- Name: object_aliases object_aliases_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_aliases
    ADD CONSTRAINT object_aliases_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: object_merges object_merges_tenant_id_source_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_merges
    ADD CONSTRAINT object_merges_tenant_id_source_object_id_fkey FOREIGN KEY (tenant_id, source_object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: object_merges object_merges_tenant_id_target_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_merges
    ADD CONSTRAINT object_merges_tenant_id_target_object_id_fkey FOREIGN KEY (tenant_id, target_object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: object_outbox object_outbox_tenant_id_binding_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_outbox
    ADD CONSTRAINT object_outbox_tenant_id_binding_id_fkey FOREIGN KEY (tenant_id, binding_id) REFERENCES objects.evidence_binding_decisions(tenant_id, binding_id) ON DELETE RESTRICT;


--
-- Name: object_outbox object_outbox_tenant_id_merge_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_outbox
    ADD CONSTRAINT object_outbox_tenant_id_merge_id_fkey FOREIGN KEY (tenant_id, merge_id) REFERENCES objects.object_merges(tenant_id, merge_id) ON DELETE RESTRICT;


--
-- Name: object_outbox object_outbox_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_outbox
    ADD CONSTRAINT object_outbox_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: object_source_refs object_source_refs_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: objects; Owner: -
--

ALTER TABLE ONLY objects.object_source_refs
    ADD CONSTRAINT object_source_refs_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: evidence_embeddings evidence_embeddings_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.evidence_embeddings
    ADD CONSTRAINT evidence_embeddings_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: evidence_embeddings evidence_embeddings_tenant_id_generation_id_fkey; Type: FK CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.evidence_embeddings
    ADD CONSTRAINT evidence_embeddings_tenant_id_generation_id_fkey FOREIGN KEY (tenant_id, generation_id) REFERENCES retrieval.embedding_generations(tenant_id, generation_id) ON DELETE RESTRICT;


--
-- Name: proposition_embeddings proposition_embeddings_tenant_id_generation_id_fkey; Type: FK CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.proposition_embeddings
    ADD CONSTRAINT proposition_embeddings_tenant_id_generation_id_fkey FOREIGN KEY (tenant_id, generation_id) REFERENCES retrieval.embedding_generations(tenant_id, generation_id) ON DELETE RESTRICT;


--
-- Name: proposition_embeddings proposition_embeddings_tenant_id_proposition_id_fkey; Type: FK CONSTRAINT; Schema: retrieval; Owner: -
--

ALTER TABLE ONLY retrieval.proposition_embeddings
    ADD CONSTRAINT proposition_embeddings_tenant_id_proposition_id_fkey FOREIGN KEY (tenant_id, proposition_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: attempts attempts_tenant_id_semantic_run_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.attempts
    ADD CONSTRAINT attempts_tenant_id_semantic_run_id_fkey FOREIGN KEY (tenant_id, semantic_run_id) REFERENCES semantic_runs.runs(tenant_id, semantic_run_id) ON DELETE RESTRICT;


--
-- Name: investigation_seed_evidence investigation_seed_evidence_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigation_seed_evidence
    ADD CONSTRAINT investigation_seed_evidence_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: investigation_seed_evidence investigation_seed_evidence_tenant_id_investigation_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigation_seed_evidence
    ADD CONSTRAINT investigation_seed_evidence_tenant_id_investigation_id_fkey FOREIGN KEY (tenant_id, investigation_id) REFERENCES semantic_runs.investigations(tenant_id, investigation_id) ON DELETE RESTRICT;


--
-- Name: investigations investigations_tenant_id_closed_by_run_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigations
    ADD CONSTRAINT investigations_tenant_id_closed_by_run_fkey FOREIGN KEY (tenant_id, closed_by_run) REFERENCES semantic_runs.runs(tenant_id, semantic_run_id) ON DELETE RESTRICT;


--
-- Name: investigations investigations_tenant_id_created_by_run_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigations
    ADD CONSTRAINT investigations_tenant_id_created_by_run_fkey FOREIGN KEY (tenant_id, created_by_run) REFERENCES semantic_runs.runs(tenant_id, semantic_run_id) ON DELETE RESTRICT;


--
-- Name: learning_seeds learning_seeds_tenant_id_learning_run_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.learning_seeds
    ADD CONSTRAINT learning_seeds_tenant_id_learning_run_id_fkey FOREIGN KEY (tenant_id, learning_run_id) REFERENCES semantic_runs.learning_batches(tenant_id, learning_run_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_effects object_local_state_effects_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_effects
    ADD CONSTRAINT object_local_state_effects_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_effects object_local_state_effects_tenant_id_semantic_run_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_effects
    ADD CONSTRAINT object_local_state_effects_tenant_id_semantic_run_id_fkey FOREIGN KEY (tenant_id, semantic_run_id) REFERENCES semantic_runs.runs(tenant_id, semantic_run_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_entry_support_edges object_local_state_entry_suppor_tenant_id_entry_version_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_support_edges
    ADD CONSTRAINT object_local_state_entry_suppor_tenant_id_entry_version_id_fkey FOREIGN KEY (tenant_id, entry_version_id) REFERENCES semantic_runs.object_local_state_entry_versions(tenant_id, entry_version_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_entry_support_edges object_local_state_entry_support_edg_tenant_id_evidence_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_support_edges
    ADD CONSTRAINT object_local_state_entry_support_edg_tenant_id_evidence_id_fkey FOREIGN KEY (tenant_id, evidence_id) REFERENCES evidence.items(tenant_id, evidence_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_entry_versions object_local_state_entry_vers_tenant_id_formation_effect_i_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_entry_vers_tenant_id_formation_effect_i_fkey FOREIGN KEY (tenant_id, formation_effect_id) REFERENCES semantic_runs.object_local_state_effects(tenant_id, effect_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_entry_versions object_local_state_entry_vers_tenant_id_predecessor_versio_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_entry_vers_tenant_id_predecessor_versio_fkey FOREIGN KEY (tenant_id, predecessor_version_id) REFERENCES semantic_runs.object_local_state_entry_versions(tenant_id, entry_version_id) ON DELETE RESTRICT;


--
-- Name: object_local_state_entry_versions object_local_state_entry_versions_tenant_id_object_id_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_entry_versions_tenant_id_object_id_fkey FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects(tenant_id, object_id) ON DELETE RESTRICT;


--
-- Name: searches searches_tenant_id_semantic_run_id_attempt_number_fkey; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.searches
    ADD CONSTRAINT searches_tenant_id_semantic_run_id_attempt_number_fkey FOREIGN KEY (tenant_id, semantic_run_id, attempt_number) REFERENCES semantic_runs.attempts(tenant_id, semantic_run_id, attempt_number) ON DELETE RESTRICT;


--
-- Name: investigations semantic_investigations_represented_proposition_fk; Type: FK CONSTRAINT; Schema: semantic_runs; Owner: -
--

ALTER TABLE ONLY semantic_runs.investigations
    ADD CONSTRAINT semantic_investigations_represented_proposition_fk FOREIGN KEY (tenant_id, represented_by_proposition_id) REFERENCES memory.propositions(tenant_id, proposition_id) ON DELETE RESTRICT;


--
-- Name: attempts attempts_tenant_id_event_id_fkey; Type: FK CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.attempts
    ADD CONSTRAINT attempts_tenant_id_event_id_fkey FOREIGN KEY (tenant_id, event_id) REFERENCES workflow_assimilation.jobs(tenant_id, event_id) ON DELETE RESTRICT;


--
-- Name: batch_attempts batch_attempts_tenant_id_batch_id_fkey; Type: FK CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batch_attempts
    ADD CONSTRAINT batch_attempts_tenant_id_batch_id_fkey FOREIGN KEY (tenant_id, batch_id) REFERENCES workflow_assimilation.batches(tenant_id, batch_id) ON DELETE RESTRICT;


--
-- Name: batch_members batch_members_tenant_id_batch_id_fkey; Type: FK CONSTRAINT; Schema: workflow_assimilation; Owner: -
--

ALTER TABLE ONLY workflow_assimilation.batch_members
    ADD CONSTRAINT batch_members_tenant_id_batch_id_fkey FOREIGN KEY (tenant_id, batch_id) REFERENCES workflow_assimilation.batches(tenant_id, batch_id) ON DELETE RESTRICT;


--
-- Name: admission_attempts admission_attempts_tenant_id_scope_id_generation_fkey; Type: FK CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.admission_attempts
    ADD CONSTRAINT admission_attempts_tenant_id_scope_id_generation_fkey FOREIGN KEY (tenant_id, scope_id, generation) REFERENCES workflow_reconciliation.admissions(tenant_id, scope_id, generation) ON DELETE RESTRICT;


--
-- Name: admissions admissions_tenant_id_scope_id_fkey; Type: FK CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.admissions
    ADD CONSTRAINT admissions_tenant_id_scope_id_fkey FOREIGN KEY (tenant_id, scope_id) REFERENCES workflow_reconciliation.scopes(tenant_id, scope_id) ON DELETE RESTRICT;


--
-- Name: attempts attempts_tenant_id_scope_id_impact_root_id_fkey; Type: FK CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.attempts
    ADD CONSTRAINT attempts_tenant_id_scope_id_impact_root_id_fkey FOREIGN KEY (tenant_id, scope_id, impact_root_id) REFERENCES workflow_reconciliation.targets(tenant_id, scope_id, impact_root_id) ON DELETE RESTRICT;


--
-- Name: targets targets_tenant_id_scope_id_fkey; Type: FK CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.targets
    ADD CONSTRAINT targets_tenant_id_scope_id_fkey FOREIGN KEY (tenant_id, scope_id) REFERENCES workflow_reconciliation.scopes(tenant_id, scope_id) ON DELETE RESTRICT;


--
-- Name: triggers triggers_tenant_id_scope_id_fkey; Type: FK CONSTRAINT; Schema: workflow_reconciliation; Owner: -
--

ALTER TABLE ONLY workflow_reconciliation.triggers
    ADD CONSTRAINT triggers_tenant_id_scope_id_fkey FOREIGN KEY (tenant_id, scope_id) REFERENCES workflow_reconciliation.scopes(tenant_id, scope_id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--

\unrestrict gOYKHW32c0DVAPXYqNVPfGQuFhVa3Sd8bRVqw7GXfmRXweelClYgnRxowCIcBf3

