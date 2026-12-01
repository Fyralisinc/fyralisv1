# Prepare alpen.fyralis.xyz

The chosen hostname (browser address) is `alpen.fyralis.xyz`; its HTTPS origin is
`https://alpen.fyralis.xyz`. [Scope, lifecycle and launch gates](../plans/alpen-hosted-pilot-20261102.md)
remain authoritative. These files are preparation, not an installed service or a live pilot.

2026-11-06 update: the read-only service example now selects a verified release and an individual
operator roster. Local implementation/qualification is tracked by the
[release/access plan](../plans/unified-release-individual-access-20261106.md). No installation,
data migration/transfer, DNS change or deployment is authorized by this runbook.

## Server and release

The human selected United States hosting. Choose a standard x86 OVHcloud Linux VPS in a US
datacenter, with availability and the specific site confirmed at checkout. The proposed starting
size is 8–12 GB RAM; measure the actual pilot database/files, receipts and WAL headroom before
selecting storage. Confirm the monthly term, renewal cost, region, disk and backups at checkout.
Nothing in this repository provisions or purchases a server.

Install a tested Python 3.12+, PostgreSQL/pgvector and Caddy. Build a reviewed release using the
locked Python/frontend dependencies and the matching migrations; do not deploy a dirty checkout
or assume the older cloud branch includes the current UI. Keep release directories under
`/opt/fyralis/releases/` and point `/opt/fyralis/current` to the reviewed release. Build the
virtual environment at its final absolute release path so changing the symlink does not move it.
The `fyralis` service identity needs read/execute access to that release; keep code root-owned.

Prepare the artifact locally with the reviewed source, installed locked frontend tooling and
`python -m scripts.prepare_company_release --output <new-absolute-directory> --release-id <id>`
under `PYTHONPATH=src:.`. It selects runtime/launcher/resource sources, builds the frontend with
that ID and writes `release.json`. The output must not already exist. It copies no database,
credentials, `.env`, provider ledger or local preview. A changed source inventory aborts preparation.
Run the frontend typecheck and focused qualification against the selected source before handoff.

Install the selected artifact's dependencies using `uv sync --frozen --no-dev` at its final path
with the tested Python version. No reinstall of the original preview environment is needed. Startup
requires the Python imports, static root, file hashes and applied migration set to match this
artifact. It refuses mixed files or another installed source tree before database service startup;
it never fixes schema history automatically. Keep the exact release/proof manifests for rollback.

Restore only the selected pilot database and required original/artifact files after their source
and access are confirmed. Use a dedicated PostgreSQL login with the exact required privileges,
not superuser. Configure its local Unix-socket authentication and verify schema digests against
the selected release before starting. Do not apply migrations to the original or paused dataset.
The service's read-only mode is an application/transaction restriction, not a claim that its
database login is physically incapable of writing; review database privileges separately.

## Initial read-only host

`deploy/alpen/fyralis-read-only.service.example` starts the existing company host with
`--operators-config` and `--release-manifest`. Each operator gets a complete native runtime/policy
pair behind the existing cookie/CSRF router. Models, embeddings, Work and company writes are
disabled; activation/spending flags are rejected before provider or database construction. Reading
a completed native answer remains supported. Reading a pending answer cannot resume it.

Create `/var/lib/fyralis` for durable app files. Review `deploy/alpen/operators.example.json` and
fill only approved existing principals, canonical Person IDs, compartments and explicit Goal read
owners. Do not infer access from a name or distribute one person's credential to a team. Keep the
roster at `/etc/fyralis/operators.json`, outside the artifact; private credentials are distinct
random bearer values of at least32 ASCII characters in separate files owned/readable by the service
identity at mode0600. Deliver them privately; never put values in Git, DNS, URLs, shell history or
this runbook. Duplicate actors/principals/credentials, foreign tenants, missing Persons and write
grants are rejected. A roster change is trusted configuration, not evidence of approval.

The existing `next_owner_object_ids` and `outcome_owner_object_ids` may explicitly select saved
Next/outcome reads, as in the example. They must be subsets of approved Goal read owners. Their
native services reuse these scopes for reads and commands; the team wrapper still blocks every
company-write POST and masks action metadata, and its provider remains disabled. No permission
to resolve, evaluate or accept work follows from these saved-read settings.

Fill `deploy/alpen/alpen.env.example` with the reviewed pilot database/tenant and install as
`/etc/fyralis/alpen.env`. The example socket uses peer authentication
as database user `fyralis`. Replace it deliberately if the chosen server uses another socket.

Review the systemd unit on the actual Linux server before installation. Its service sandbox
allows writes only to `/var/lib/fyralis` and private temporary storage; the read-only example
does not launch a model or need access to an operator's home directory. Recheck this boundary
against all required provider/CLI/artifact paths before enabling those features.

## DNS, HTTPS and browser checks

After the VM's public address is known, create an A record named `alpen` in the `fyralis.xyz`
DNS zone pointing at that IPv4 address. Add an AAAA record only if IPv6 is configured and tested.
Check existing records before editing them. Use direct DNS initially; a CDN/proxy introduces
additional streaming/time-limit behavior that must have its own proof. Expose only HTTP/HTTPS
and the operator's restricted SSH path; keep app port 8080 and PostgreSQL private.

Install `deploy/alpen/Caddyfile` after checking it on the server:

```sh
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
```

Caddy can obtain/renew public certificates once DNS and ports 80/443 reach this server and
its certificate storage is persistent. The proxy passes the browser Origin/Cookie headers to
the loopback app and flushes streaming responses promptly. The app uses the configured public
origin with Secure/HttpOnly/SameSite cookies; do not use `--direct-local-access` behind a proxy.
See [automatic HTTPS](https://caddyserver.com/docs/automatic-https) and
[reverse-proxy behavior](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Prove on real HTTPS: HTTP redirects, valid certificate, explicit credential login, current
authorized Goal and original reading, incorrect-origin/CSRF rejection followed by successful
explicit correction, logout and restart requiring login again. Confirm source revocation and
per-user isolation before invitations. Distinct credentials select only their reviewed native
profiles; a shared credential does not establish individual access control.

## Session and roster lifecycle

Team sessions bind each request, including streams, to the context the page loaded. An old tab
cannot issue its old request under a new person's cookie. Sign out, service restart or roster
removal/credential rotation requires login again. Roster/credential changes currently take effect
through a reviewed controlled restart, invalidating all old sessions; there is no hot reload or
persistent session store. Native source entitlements are still checked freshly on reads.

An interrupted page keeps only that person's private writing in memory while locked. Signing in
as the same identity restores it; switching identity requires explicit discard review and clears
the old routes/caches. Full reload loses unsaved private text. Saved native answers/work retain
their server-side custody and fresh permission checks; they are not browser drafts.

## Models, recovery and invitations

The verified team release has no inference allowance or write permission and refuses activation
flags. A future model-enabled team slice needs its own source-bound native gate and explicit model
budget/company grants; adding a flag to this example does not enable it. The separately supported
single-operator development launcher requires positive `--max-calls`, fresh `--receipts` and explicit
feature flags. On a restart, use its `--resume-ask` with the same receipt directory and unchanged
allowance/provider/identity/origin. Preserve indeterminate dispatch receipts and investigate
them; never work around a rejected resume by creating a new allowance. Do not enable automatic
model-host restart until its actual failure/recovery behavior has passed on this host. The
capability launcher has no automatic restart/resume handoff and must remain human-operated.

Before invitations, configure encrypted PostgreSQL-aware offsite backups with WAL archiving,
plus versioned original/artifact/receipt backups. Use separate backup credentials and retain
keys outside the VM. Prove the database/files/ledgers can be restored together onto a replacement
server, with current authorized original reads and spent allowance preserved. OVH's VM images
are supplementary. The proposed 15-minute data-loss/two-hour recovery targets are not guarantees.
Add external uptime monitoring, backup-age/disk alerts and a named human response owner.

Run the actual hosted Ask -> saved answer -> original -> reconnect/restart and correction paths
within a separately authorized bounded allowance, and a measured restore/rollback drill. Keep
the deployed source revision and proof receipts. Enabling HTTPS does not qualify model quality,
latency, multi-user access, backup consistency or Alpen production operation. No service, DNS,
backup schedule, database transfer, model allowance or campaign restart is executed by this guide.
