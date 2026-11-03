CREATE TABLE evidence.slack_threads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    workspace_id text NOT NULL,
    channel_id text NOT NULL,
    root_timestamp text NOT NULL CHECK (
        root_timestamp ~ '^[0-9]{1,20}\.[0-9]{1,10}$'
    ),
    root_source_item_key text NOT NULL,
    last_complete_observed_at timestamptz NOT NULL,
    capture_digest char(64) NOT NULL CHECK (capture_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp
    ),
    FOREIGN KEY (tenant_id, source_instance_id, root_source_item_key)
        REFERENCES evidence.source_items (tenant_id, source_instance_id, source_item_key)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.slack_thread_members (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    workspace_id text NOT NULL,
    channel_id text NOT NULL,
    root_timestamp text NOT NULL CHECK (
        root_timestamp ~ '^[0-9]{1,20}\.[0-9]{1,10}$'
    ),
    message_source_item_key text NOT NULL,
    message_timestamp text NOT NULL CHECK (
        message_timestamp ~ '^[0-9]{1,20}\.[0-9]{1,10}$'
    ),
    member_role text NOT NULL CHECK (member_role IN ('root', 'reply')),
    first_observed_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, workspace_id, channel_id,
        root_timestamp, message_source_item_key
    ),
    UNIQUE (tenant_id, source_instance_id, message_source_item_key),
    FOREIGN KEY (
        tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp
    ) REFERENCES evidence.slack_threads (
        tenant_id, source_instance_id, workspace_id, channel_id, root_timestamp
    ) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, source_instance_id, message_source_item_key)
        REFERENCES evidence.source_items (tenant_id, source_instance_id, source_item_key)
        ON DELETE RESTRICT,
    CHECK (
        (member_role = 'root' AND message_timestamp = root_timestamp)
        OR
        (member_role = 'reply' AND message_timestamp <> root_timestamp)
    )
);

CREATE INDEX slack_thread_members_order_idx
    ON evidence.slack_thread_members (
        tenant_id, source_instance_id, workspace_id, channel_id,
        root_timestamp, message_timestamp
    );
