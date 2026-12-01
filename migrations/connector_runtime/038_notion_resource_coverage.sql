-- Source-owned latest observed compatibility, never authorization or full-scope certification.
CREATE TABLE connector_runtime.notion_resource_coverage_current (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    resource_id text NOT NULL CHECK (resource_id ~ '^(page/[^/]+|data_source/[^/]+(/page/[^/]+)?)$'),
    authority_digest text NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    observation_capture_id text NOT NULL CHECK (observation_capture_id ~ '^[a-f0-9]{32}$'),
    observed_at timestamptz NOT NULL,
    observation_digest text NOT NULL CHECK (observation_digest ~ '^[a-f0-9]{64}$'),
    outcome text NOT NULL CHECK (outcome IN ('coverage_limited','supported')),
    issues jsonb NOT NULL CHECK (jsonb_typeof(issues)='array' AND jsonb_array_length(issues)<=21),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,source_instance_id,connector_installation_id,installation_generation,resource_id),
    FOREIGN KEY (tenant_id,source_instance_id,connector_installation_id,installation_generation,observation_capture_id)
        REFERENCES connector_runtime.raw_capture_attempts
        (tenant_id,source_instance_id,connector_installation_id,installation_generation,capture_id),
    CHECK ((outcome='supported' AND jsonb_array_length(issues)=0)
        OR (outcome='coverage_limited' AND jsonb_array_length(issues)>0)),
    CHECK (issues <@ '[{"surface":"block","provider_type":"audio"},{"surface":"block","provider_type":"bookmark"},{"surface":"block","provider_type":"breadcrumb"},{"surface":"block","provider_type":"child_database"},{"surface":"block","provider_type":"embed"},{"surface":"block","provider_type":"equation"},{"surface":"block","provider_type":"heading_4"},{"surface":"block","provider_type":"image"},{"surface":"block","provider_type":"link_preview"},{"surface":"block","provider_type":"pdf"},{"surface":"block","provider_type":"table_of_contents"},{"surface":"block","provider_type":"template"},{"surface":"block","provider_type":"unsupported"},{"surface":"block","provider_type":"video"},{"surface":"property","provider_type":"button"},{"surface":"property","provider_type":"files"},{"surface":"property","provider_type":"formula"},{"surface":"property","provider_type":"place"},{"surface":"property","provider_type":"relation"},{"surface":"property","provider_type":"rollup"},{"surface":"attachment","provider_type":"file"}]'::jsonb)
);
COMMENT ON TABLE connector_runtime.notion_resource_coverage_current IS
    'Bounded typed observed compatibility at verified native custody; absent observations never imply complete coverage';
