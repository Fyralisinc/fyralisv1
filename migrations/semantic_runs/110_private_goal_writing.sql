-- Unsent writing is private, never company evidence or execution authority.
CREATE TABLE product_private.goal_writing (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    writing_key text NOT NULL CHECK (length(writing_key) BETWEEN 1 AND 700),
    goal_id text NOT NULL,
    record jsonb NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, writing_key)
);
