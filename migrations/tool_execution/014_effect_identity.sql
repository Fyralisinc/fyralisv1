ALTER TABLE tool_execution.actions
    ADD COLUMN effect_token text,
    ADD COLUMN effect_key text,
    ADD COLUMN owns_effect boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT action_effect_owner_has_identity
        CHECK (NOT owns_effect OR (effect_key IS NOT NULL AND effect_token IS NOT NULL));

CREATE UNIQUE INDEX action_effect_owner
    ON tool_execution.actions (tenant_id, effect_key)
    WHERE owns_effect AND status NOT IN ('failed', 'cancelled_before_dispatch');
