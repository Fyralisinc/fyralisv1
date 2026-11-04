# Fresh Neon company database

The 2026-09-16 fresh-start operation creates `fyralis_company_20260916` inside the existing
Neon project. No local data is copied. The prior cloud database and local databases are preserved.

## Select the cloud database

From the repository root, load the private connection settings before running Fyralis:

```zsh
source "$HOME/.config/fyralis/use-company-database.zsh"
uv run --no-sync python scripts/run_current.py inspect
```

The loader sets `FYRALIS_DATABASE_URL` and `PYTHONPATH=src:.`. Both `run_current.py` and
`run_company_sources.py` use that database setting. Source it in each new terminal before launching
work; an already-running process retains its original database. The previous internal Goal pilot
host is not repointed because its tenant, actor and owner grants belong to its retained database.

Credentials remain outside Git under `~/.config/fyralis/`, with mode 0600 on connection files.
The connection uses the direct Neon endpoint, `sslmode=verify-full` and the existing trusted CA
configuration. Direct connections preserve the session advisory locks used by Learning.

## Qualification boundary

The two selected integration tests passed on 2026-09-16 (804.221 seconds, zero failures/skips).
Final company Evidence/Object/Goal-version counts are 0/0/0; disposable test databases were removed.

See `artifacts/neon-fresh-20260916/setup.json` for current migration count/digest and empty Evidence
verification, and `tests.xml` / `tests.log` in that directory for the bounded application checks.
Tests use newly created disposable databases in the same Neon project. Their fixture removes only
its own generated database after each test. Synthetic fixture receipts remain in `test-data`.

This checks remote PostgreSQL integration through the current application with scripted model
responses. It does not qualify live model quality, real source-account capture, continuous sync,
or production availability. The company database stays empty for the first real import.

## Lifecycle

Added: one fresh cloud database, private connection selection, and qualification receipts.
Modified: private company connection metadata/selection after successful qualification, this
runbook, and current/journey operational records. Preserved: previous private configuration backup,
prior cloud database, all local databases, previous receipts, and the running internal pilot.
Runtime code, contracts, schemas, migration files and tests are unchanged; the existing 90-migration
bundle is applied to the new database. No compatibility path, flag or deferred cleanup is added.
Only disposable test databases are deleted. No plan upgrade or new project is purchased.
