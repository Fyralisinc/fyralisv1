ALTER TABLE connector_runtime.google_drive_post_promotion_work
    ADD COLUMN observed_at timestamptz;

COMMENT ON COLUMN connector_runtime.google_drive_post_promotion_work.observed_at IS
    'Immutable first-preparation time used by retry-stable post-promotion document selection';
