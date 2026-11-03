# Alpen hosted pilot — 2026-11-02

## Accepted direction and immediate scope

The human accepts a low-cost OVHcloud VPS with PostgreSQL on the same machine and encrypted
offsite backups. The chosen browser address is `https://alpen.fyralis.xyz`, and the human selected
the United States for hosting. The exact US location, OVH account/server, pilot dataset, named
users/grants and model allowance are still unspecified.
Preparation does not purchase a server, change DNS, copy company data, contact a model or resume
any paused campaign. Advertised starting prices are not a checked-out monthly quote.

The first executable gate is the existing company launcher accepting the public HTTPS origin,
exchanging an explicit credential for a Secure session, rejecting an incorrect origin/CSRF,
then reading actual authorized native records after explicit correction. Keep its loopback
listener and default local-preview behavior. Reuse the existing session/CSRF and named-operator
router; do not introduce another account store or authentication implementation.

## Affected paths and lifecycle before implementation

- Add a shared HTTPS-origin argument parser, focused launcher/session regression and this plan.
- Modify `scripts/serve_company_preview.py` and `scripts/serve_capability_pilot.py` to pass an
  explicitly configured HTTPS origin and Secure cookies through their existing compositions.
  Reject public-origin plus automatic direct-local login. Record explicit origin with host
  receipts so an admitted allowance cannot silently restart under a different origin.
- Add a small deployment configuration example and handoff runbook for the chosen hostname.
- Preserve default local origins, their non-Secure loopback cookies, native authority, schema,
  migrations, existing allowance identity, grants, receipts, dirty work, frozen hosts and pauses.
- No domain contracts, schemas, migrations, frontend, model policy, dependencies or background
  scheduler change. No old runtime or evidence is superseded/deleted. Local and HTTPS launch
  settings are intentional deployment inputs, not temporary compatibility paths.

Both launcher producers feed `ProductGoalBrowserHttpApp`/`ProductBrowserSessionApp`; browser
login, CSRF-protected commands, original-source reads and `ProductOperatorRouter` consume that
origin/session configuration. Caddy must preserve browser Origin and Cookie headers. The app
listener remains private and never trusts a client-forwarded identity. The current company
launcher selects one operator; the capability pilot already has named operators, but is a
different product surface. Neither constitutes full multi-user founder-product deployment.

## Hosting shape and launch gates

Use a standard x86 Linux VM, initially about 8–12 GB RAM. Measure the selected database, files,
receipts and write-ahead-log headroom before choosing disk size; keep room for growth and
maintenance. Prefer month-to-month billing and a region approved for Alpen data. Keep Python,
PostgreSQL/pgvector and native provider versions pinned to a tested release. Build the React UI
from the same reviewed source revision. The existing cloud branch predates current local UI
changes and must not be assumed to contain them.

Caddy terminates HTTPS for `alpen.fyralis.xyz` and proxies to loopback. PostgreSQL is reachable
only by the app/maintenance identity. Retain original files, generated work, model/tool receipts
and usage ledgers on persistent storage. Use a non-root service identity and preserve receipts
across restart/deployment; no restart may mint a fresh allowance. Add encrypted PostgreSQL-aware
offsite backups with WAL archiving and file backups, then prove a complete restore. A daily VM
image is supplementary and does not establish a 15-minute recovery point. Recovery targets of
15 minutes of database loss and two hours to restore remain unproved until a measured drill.

Before inviting users, execute on the selected host: named login and source-access checks;
Ask -> saved answer -> authorized original -> reconnect/restart; permitted mistake -> feedback
-> explicit correction -> successful native command; unchanged model/embedding budget; complete
database/file/receipt restore; deployment rollback without incompatible schema reversal. Test
through actual DNS/TLS/proxy, including Ask streaming and long work. Keep synthesis fixtures,
provider-free mechanics, bounded live-model proof and actual Alpen operation separate.

## Outstanding inputs and proof

The hostname and US hosting are decided. Provisioning/data transfer and model calls await the
account/server, dataset, user identities/grants and explicit allowance. The current pass prepares
only the public-origin core and reviewable deployment files. Multi-user founder composition,
service installation, backup scheduling/restore drill, remote CLI/model execution and production
operation remain launch gates; they are not implemented or qualified by a local origin test.

## Preparation proof and current limits

The preserved before-change company launcher fails the focused native startup regression on
the unsupported `--origin` argument. Both actual parser bodies now give actionable HTTP-to-HTTPS
correction guidance. Native company composition proves conflicting direct-local login feedback
-> explicit correction -> HTTPS-origin credential login -> Secure/HttpOnly/SameSite cookie ->
authorized PostgreSQL-backed Goal reading; write rejection, CSRF correction, logout and stale
cookie rejection remain intact. The named-operator host proves both default-local and HTTPS
login -> scoped native request listing, zero provider usage and release of its allowance lease.
Existing local-preview/session and all three configured-provider startup cases pass unchanged.
Focused origin cases, affected syntax/Ruff and whitespace checks pass. See the compact
[proof and failure receipts](../reports/artifacts/alpen-hosted-pilot-20261102/proof.json).

Initial attempts stall in dataless dependency/current-source imports before entering a test.
Reuse a resident dependency environment and a local source-only snapshot with exact hashes and
filename-case checks. The first snapshot omitted the packaged signal catalog; the added check
now loads it before retrying native tests. Correct the new capability test to use its existing
helper's byte headers and the required provider selector. Preserve those failures. Retire all
four synthetic databases left by failed startup, after exact OID/zero-client/final-absence checks;
successful fixture databases retire normally. No company database is copied or mutated. Retire
the source snapshot after proof; preserve compact manifests, logs and cleanup receipts.

This is local native ASGI/database proof using the recorded dependency environment, not Linux
service installation, real public TLS/proxy, full multi-user founder composition, live model
quality, backup recovery or Alpen operation. No server, DNS record, paid call, original host,
grant, allowance or human pause is changed. Only new configuration/helper/tests/examples/records
are added or modified; no current runtime, migration, evidence or compatibility path is retired.
