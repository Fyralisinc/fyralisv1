# Google Workspace DWD provider-free qualification — 2026-11-05

## Result

The V1 shared Google Workspace DWD issuer passed one black-box read-only run against spammer commit
`9bde7e3` (which follows strict shared-authority commit `c8eead2`). One RSA service-account authority
minted subject/scoped tokens for Admin SDK Directory, Gmail, Calendar and Drive. The unchanged V1
source clients discovered 42 Directory users, admitted one active configured subject, read 100
first-page Gmail messages, one CalendarList entry and one selected Drive file with principal and
change fencing.

The durable content-free [receipt](artifacts/google-workspace-dwd-provider-free-20261105/receipt.json)
records that canonical Evidence, model egress, Think and production activation were all false.
Generated private-key and configuration files were removed after the run.

## Scope and lifecycle

- Added: bounded Directory discovery, Directory DWD composition, guarded provider-free runner,
  Calendar documented-response compatibility and immutable fixtures/tests.
- Modified: the approved DWD read-only scope set and CalendarList parsing only.
- Preserved: user OAuth, Gmail/Calendar/Drive selection, custody, persistence, canonical writers,
  retrieval, models, Think, historical migrations and prior receipts.
- Retired: no V1 runtime path. The spammer's separate per-service DWD authorities were superseded by
  one shared authority in `c8eead2`; Drive's incomplete identity/partial-response mock behavior was
  replaced in `9bde7e3`.
- Deferred: real Workspace administrator grant, live revocation/generation/quota/rejected-token
  proof, production secret delivery and DWD Docs/Sheets content hydration.

This is provider-free integration evidence, not live Google or production qualification.
