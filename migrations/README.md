# Migration convention

Each stateful component owns one directory and may change only objects in its PostgreSQL
schema. `manifest.json` fixes cross-component application order; migration filenames are
append-only and checksummed after application.

Do not edit or delete an applied migration. Correct it with a new forward migration.
Rollback means reverting the application and applying a reviewed corrective migration,
or restoring the database; the migration runner does not execute down-migrations.

Every migration must pass both an empty-database application and an idempotent replay.
The Phase 0 test creates a disposable real PostgreSQL database for that proof.

PR 1A packages the manifest and all 46 existing SQL files byte for byte inside the wheel and locks
them in `deploy/release/migrations.sha256`. `fyralis migrations inspect` reports the installed
inventory and aggregate digest; `fyralis migrations apply` executes that installed bundle using
`FYRALIS_DATABASE_URL`. The historical `scripts/migrate.py` entry point remains a compatibility
wrapper over the same implementation for current repository consumers.

The migration identity is separate from future runtime identities. It needs database-level schema
creation rights, while an administrator must provision the `vector` extension before the dedicated
migrator runs: `retrieval/001_embeddings.sql` declares that capability, but an ordinary migration
role cannot safely install it. Local release proof therefore uses the immutable PostgreSQL 16 +
pgvector test image recorded in `deploy/release/policy.json`, creates the extension as the disposable
administrator, verifies PostgreSQL/vector versions, and applies the complete bundle twice as the
dedicated migrator.

Historical migration bytes are evidence. Never edit a locked migration in place; add a new ordered
migration and deliberately update the release hash lock with review evidence.
