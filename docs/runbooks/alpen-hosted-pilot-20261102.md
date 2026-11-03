# Prepare alpen.fyralis.xyz

The chosen hostname (browser address) is `alpen.fyralis.xyz`; its HTTPS origin is
`https://alpen.fyralis.xyz`. [Scope, lifecycle and launch gates](../plans/alpen-hosted-pilot-20261102.md)
remain authoritative. These files are preparation, not an installed service or a live pilot.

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

Restore only the selected pilot database and required original/artifact files after their source
and access are confirmed. Use a dedicated PostgreSQL login with the exact required privileges,
not superuser. Configure its local Unix-socket authentication and verify schema digests against
the selected release before starting. Do not apply migrations to the original or paused dataset.
The service's read-only mode is an application/transaction restriction, not a claim that its
database login is physically incapable of writing; review database privileges separately.

## Initial read-only host

`deploy/alpen/fyralis-read-only.service.example` starts the existing company host with one
explicit operator, models disabled and company writes blocked. It is an initial hosting gate,
not the complete invited-team pilot. The existing capability pilot's named-operator router
does not by itself provide multi-user founder-product composition.

Create `/var/lib/fyralis` for durable app files; keep operator credentials in
`/etc/fyralis/alpen-operator.token` (readable only by root and the service group). Generate a
fresh random token through a private channel; never put it in Git, DNS, a URL, shell history or
this runbook. Fill `deploy/alpen/alpen.env.example` with the reviewed pilot database/tenant/
principal IDs and install as `/etc/fyralis/alpen.env`. The example socket uses peer authentication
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
per-user isolation before invitations. The service example is single-operator; do not distribute
one operator credential to a team and describe it as individual access control.

## Models, recovery and invitations

The example unit intentionally contains no inference allowance or write permission. Prepare a
separately reviewed command only after receiving the exact model budget and company grants.
The existing company launcher requires positive `--max-calls`, fresh `--receipts` and explicit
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
