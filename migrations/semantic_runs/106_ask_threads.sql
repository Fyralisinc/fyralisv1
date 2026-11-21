CREATE SCHEMA product_private;

-- Private conversation membership; existing request/answer custody remains authoritative.
CREATE TABLE product_private.ask_threads (
    tenant_id text NOT NULL,
    thread_id text NOT NULL CHECK (length(thread_id) BETWEEN 1 AND 160),
    principal_id text NOT NULL,
    goal_id text,
    origin_request_id text,
    title text NOT NULL DEFAULT '',
    draft text NOT NULL DEFAULT '' CHECK (length(draft) <= 12000),
    draft_revision integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, thread_id)
);
CREATE INDEX ask_threads_owner_goal ON product_private.ask_threads
    (tenant_id, principal_id, goal_id, updated_at DESC, thread_id);
CREATE TABLE product_private.ask_thread_turns (
    tenant_id text NOT NULL,
    thread_id text NOT NULL,
    request_id text NOT NULL,
    position bigint GENERATED ALWAYS AS IDENTITY,
    PRIMARY KEY (tenant_id, request_id),
    FOREIGN KEY (tenant_id, thread_id) REFERENCES product_private.ask_threads,
    FOREIGN KEY (tenant_id, request_id) REFERENCES semantic_runs.product_ask_requests
);
CREATE INDEX ask_thread_turn_order ON product_private.ask_thread_turns
    (tenant_id, thread_id, position);
