CREATE TABLE connector_runtime.whatsapp_media_jobs (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    event_id text NOT NULL CHECK (event_id ~ '^[a-f0-9]{64}$'),
    media_job_id text NOT NULL CHECK (media_job_id ~ '^[a-f0-9]{64}$'),
    principal_digest text NOT NULL CHECK (principal_digest ~ '^[a-f0-9]{64}$'),
    inbound_digest text NOT NULL CHECK (inbound_digest ~ '^[a-f0-9]{64}$'),
    object_key text NOT NULL CHECK (object_key LIKE 'whatsapp/v1/%'),
    object_digest text NOT NULL CHECK (object_digest ~ '^[a-f0-9]{64}$'),
    byte_count bigint NOT NULL CHECK (byte_count BETWEEN 0 AND 268435456),
    declared_mime text NOT NULL,
    state text NOT NULL CHECK (state IN (
        'received','captured','interpreting','interpreted','published','reply_prepared','reply_published',
        'terminal_failed'
    )),
    occurrence jsonb,
    occurrence_digest text CHECK (occurrence_digest IS NULL OR occurrence_digest ~ '^[a-f0-9]{64}$'),
    interpretation jsonb,
    interpretation_digest text CHECK (
        interpretation_digest IS NULL OR interpretation_digest ~ '^[a-f0-9]{64}$'
    ),
    interpretation_profile_digest text CHECK (
        interpretation_profile_digest IS NULL OR interpretation_profile_digest ~ '^[a-f0-9]{64}$'
    ),
    usage_json jsonb,
    evidence_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
    reply_payload jsonb,
    reply_topic text,
    reply_partition integer,
    reply_offset bigint,
    failure_category text,
    provider_usage_may_have_occurred boolean NOT NULL DEFAULT false,
    lease_owner text,
    lease_expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,installation_id,installation_generation,event_id),
    UNIQUE (tenant_id,media_job_id),
    FOREIGN KEY (tenant_id,installation_id,installation_generation,event_id)
      REFERENCES connector_runtime.whatsapp_gateway_messages
        (tenant_id,installation_id,installation_generation,event_id),
    CHECK (jsonb_typeof(evidence_ids) = 'array'),
    CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL)),
    CHECK (state <> 'received' OR (
      occurrence IS NULL AND occurrence_digest IS NULL AND interpretation IS NULL
      AND interpretation_digest IS NULL AND interpretation_profile_digest IS NULL
      AND usage_json IS NULL AND evidence_ids = '[]'::jsonb
    )),
    CHECK (state NOT IN ('captured','interpreting') OR (
      occurrence IS NOT NULL AND occurrence_digest IS NOT NULL AND interpretation IS NULL
      AND interpretation_digest IS NULL AND interpretation_profile_digest IS NULL
      AND usage_json IS NULL AND evidence_ids = '[]'::jsonb
    )),
    CHECK (state <> 'interpreting' OR provider_usage_may_have_occurred),
    CHECK (state NOT IN ('interpreted','published','reply_prepared','reply_published') OR (
      occurrence IS NOT NULL AND occurrence_digest IS NOT NULL AND interpretation IS NOT NULL
      AND interpretation_digest IS NOT NULL AND interpretation_profile_digest IS NOT NULL
      AND usage_json IS NOT NULL
    )),
    CHECK (state NOT IN ('published','reply_prepared','reply_published')
      OR jsonb_array_length(evidence_ids) > 0),
    CHECK (
      (state IN ('received','captured','interpreting','interpreted','published') AND reply_payload IS NULL
        AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
      OR (state IN ('reply_prepared','terminal_failed') AND reply_payload IS NOT NULL
        AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
      OR (state = 'reply_published' AND reply_payload IS NOT NULL
        AND reply_topic = 'fyralis.v1.control.whatsapp'
        AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
    )
);

CREATE TABLE connector_runtime.whatsapp_media_allowances (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    maximum_visual_calls integer NOT NULL CHECK (maximum_visual_calls >= 1),
    reserved_visual_calls integer NOT NULL DEFAULT 0 CHECK (reserved_visual_calls >= 0),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,installation_id,installation_generation),
    CHECK (reserved_visual_calls <= maximum_visual_calls)
);

ALTER TABLE connector_runtime.whatsapp_media_allowances ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_media_allowances FORCE ROW LEVEL SECURITY;
CREATE POLICY whatsapp_media_allowances_tenant_isolation
ON connector_runtime.whatsapp_media_allowances
USING (tenant_id = current_setting('fyralis.tenant_id', true))
WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));

CREATE INDEX whatsapp_media_jobs_claim_idx
ON connector_runtime.whatsapp_media_jobs (
  tenant_id,installation_id,installation_generation,state,lease_expires_at,created_at
);

ALTER TABLE connector_runtime.whatsapp_media_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_media_jobs FORCE ROW LEVEL SECURITY;
CREATE POLICY whatsapp_media_jobs_tenant_isolation
ON connector_runtime.whatsapp_media_jobs
USING (tenant_id = current_setting('fyralis.tenant_id', true))
WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));
