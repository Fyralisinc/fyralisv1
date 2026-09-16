# GH-J6-local per-Repository Go snapshot admission

Date: 2026-09-16

## Outcome

The disabled Go definition path now accepts strict trusted per-Repository snapshot admission rather
than an active hardcoded public gnark Repository. Provider-free tests and a networkless exact-public
replay pass. Nothing is deployed, persisted or connected to GitHub, models or Think.

## Contract and authority boundary

`GoDefinitionSnapshotIdentityV1` binds:

- complete code-index generation ID;
- numeric Repository ID, canonical owner/name and exact commit;
- workspace-tree policy and resulting workspace digest;
- custody-receipt digest;
- pinned generic Go analyzer policy; and
- UTF-16 code-unit coordinate semantics.

Canonical sorted JSON feeds a domain-separated `gds_v1_...` identity. The analyzer cache key is
also derived from the complete snapshot, so generation, custody, content, Repository, commit or
policy changes cannot silently reuse a session.

`GoDefinitionSnapshotAdmissionV1.active` is a separate revocable decision. It does not replace
`CodeIndexAuthorityV1`, which still controls tenant, source instance, installation generation and
Repository allowlisting. The service rechecks both after waits, after restart and before returning
an ephemeral point. An injected admission is only a contract in this boundary: production must
trust it only after a governed writer verifies the custody chain.

## Adapter behavior

The process adapter validates that its cache belongs to the exact snapshot, verifies the source
workspace against the admitted tree digest, creates and re-verifies its private copy, and checks the
same snapshot on restart. The analyzer remains exactly `gopls v0.16.2` with Go 1.23.8 and the GH-J5
Bubblewrap/resource matrix. The historical gnark-specific policy fixture remains unchanged as
evidence; obsolete hardcoded Repository/workspace constants are removed, and new generic analyzer
and workspace-tree policies remove Repository identity from analyzer policy.

## Exact public replay

- Repository: `alpenlabs/gnark` (`986979814`)
- Commit: `56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`
- Workspace tree: `921a39141f72b5ec27027ea2b6e60e8f8cd0b7256535cf8c63aa061d6a8a43d8`
- Custody receipt: `a119acc7074a7ac61d32d53d2628e7312daff99a27b1543f821754f84ec20c87`
- Snapshot: `gds_v1_73897e168d233de7811b9811e72187d8fb7d98f68a13e30f4f7ed5fa9ea0cbc9`
- Session cache: `77795319d92f20d53fd934692b4560c64e0dca880afff0a49633666952c3d65c`
- Result: 5/5 frozen definition questions matched expected file/line; restart succeeded; zero
  disposable-state entries remained after close.

## Lifecycle and limits

- Added: contracts/derivations, generic immutable policy fixtures and admission security tests.
- Modified: only the disabled Go navigation core, sandbox adapter, tests and governance records.
- Superseded: active hardcoded single-gnark admission/cache shape, never deployed or persisted.
- Preserved: GH-J5 policy and evidence, pinned tools/isolation, point-only authority and every
  Evidence/Object/State/Think/deployment path.
- Deferred: admission storage and governed writer, immutable production artifact delivery, hard
  cgroup CPU/memory/PID controls, telemetry, multi-workspace lifecycle, private/deployed use, Rust,
  durable semantic edges, models and Think.

This is component plus exact-public local evidence. It is not private-provider, production-security
or operational qualification.
