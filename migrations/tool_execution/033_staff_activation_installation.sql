-- A new channel review can acknowledge an existing identical installation.
-- Keep the acknowledgement stable across pauses, restarts and lost responses.
ALTER TABLE tool_execution.staff_case_activation_reviews
    ADD COLUMN IF NOT EXISTS activated_subscription_id text;

DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid='tool_execution.staff_case_activation_reviews'::regclass
          AND conname='staff_activation_installation_owner'
    ) THEN
        ALTER TABLE tool_execution.staff_case_activation_reviews
            ADD CONSTRAINT staff_activation_installation_owner
            FOREIGN KEY (tenant_id,principal_id,activated_subscription_id)
            REFERENCES tool_execution.staff_case_subscriptions
                (tenant_id,principal_id,subscription_id);
    END IF;
END $$;
