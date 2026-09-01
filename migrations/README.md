# Migration convention

Each stateful component owns one directory and may change only objects in its PostgreSQL
schema. `manifest.json` fixes cross-component application order; migration filenames are
append-only and checksummed after application.

Do not edit or delete an applied migration. Correct it with a new forward migration.
Rollback means reverting the application and applying a reviewed corrective migration,
or restoring the database; the migration runner does not execute down-migrations.

Every migration must pass both an empty-database application and an idempotent replay.
The Phase 0 test creates a disposable real PostgreSQL database for that proof.
