# Goal application integration and real-company pilot

Authorized: user selected steps 1, 2 and 4 on 2026-09-16: integrate into local main, wire
authentication and restricted operation, and run a small real-company pilot. UI is excluded.

Main was clean at 17783168, exactly the candidate base. The reviewed Goal candidate was committed
as 9772500f and fast-forwarded into main; raw receipts remain preserved in the original Goal worktree.
New host work follows on codex/goal-application-integration and will be integrated after focused checks.

## Lifecycle before implementation

Add a minimal bearer-authenticated ASGI host and server-owned principal/Person/owner policy; wire
the existing declaration and gap adapters. Modify the current operator command to serve this host
with the existing bounded provider/receipt path. Preserve independent bounded refresh-gaps operation,
normal source ingestion, default-denied library composition, current Goal/State semantics and Learning.
There is no existing authenticated company host to supersede or retire. Remove no historical schema,
receipt or source data. Add no migration, UI, SSO system, connector credential store, background daemon
or alternate writer. Existing uvicorn dependency suffices. Add focused auth/policy/routing/CLI tests,
update public contracts and record exact integration/proof provenance.

The pilot runs only against identified real company sources and exact authorized owner/principal
scopes. Do not substitute synthetic Rook fixtures. The configured company database is currently empty;
workspace, source data and Goal choices are being established before data-plane activation. Preserve
original data using an isolated pilot snapshot where available. Use a small finite inference allowance
and record actual Search, citations, uncertainty, latency, tokens and replay. No outbound messages.

No temporary compatibility path or feature flag is added. Local loopback hosting is the initial
operator surface; a remote deployment is not inferred from this request. Lack of a verified real
workspace or human attribution is a pilot blocker, not permission to invent company intent or identity.
