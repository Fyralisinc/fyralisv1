ALTER TABLE connector_runtime.google_drive_post_promotion_work
    ADD COLUMN permission_policy_digest text
        CHECK (permission_policy_digest IS NULL OR permission_policy_digest ~ '^[a-f0-9]{64}$'),
    ADD COLUMN permission_policy_payload jsonb
        CHECK (permission_policy_payload IS NULL OR jsonb_typeof(permission_policy_payload) = 'object');

COMMENT ON COLUMN connector_runtime.google_drive_post_promotion_work.permission_policy_payload IS
    'Exact trusted permission policy frozen when post-promotion document work is first prepared';
