ALTER TABLE connector_runtime.google_drive_post_promotion_work
    ADD COLUMN source_authority_version integer
        CHECK (source_authority_version IS NULL OR source_authority_version >= 1);

COMMENT ON COLUMN connector_runtime.google_drive_post_promotion_work.source_authority_version IS
    'Trusted source authority revision frozen for downstream grounding and authorization';
