# Cloud CLI preflight — 2026-10-28

The human asked to continue preparing the published cloud source for use. The first requirement
is a Linux CLI compatible with the actual Fyralis provider, without a new model contact or access
to original company data. Base: `ccf4d2a0`, `codex/cloud-consolidated-20261028`.

## Evidence and affected paths

The application selects bundled `0.165.0-alpha.1.2` on this Mac, while PATH selects `0.147.0`.
The exact application release is published on npm with Linux x64 and ARM64 packages. Its
`code_mode`, `code_mode_only`, shell/apps controls, structured outputs, resume and private MCP
configuration must remain available. Command producers are `providers/codex_transport.py`
and `providers/codex_cli.py`; entrypoint scripts consume `CodexCliConfig`. The private native
server is `providers/codex_search_mcp.py`. Existing focused tests cover command isolation and
successful local Search calls, explicit broadening and bearer rejection. No provider producer or
consumer is replaced by this work.

## Lifecycle and core gate

- Add one offline CLI preflight script and one bounded Linux GitHub Actions workflow. Pin the
  known application CLI release; do not change the installed Mac CLI or app's runtime defaults.
- Add a cloud setup runbook and compact executed-proof report. Update current/journey and the
  material CLI selection decision after results exist.
- Use an empty temporary CLI home and no model credentials. Execute only version/help, feature
  listing and local MCP configuration listing. `exec` is invoked only with `--help`.
- Before live hosting, prove the actual Linux binary starts, accepts the native generated exec
  arguments, exposes required resume options, checks effective feature controls and parses
  every distinct current MCP configuration lane. Then run only the existing command-isolation
  and positive local MCP boundary tests. No PostgreSQL service/copy, frontend work, broad suite,
  company/model API, allowance increase or paused-run continuation is required for this gate.
- Preserve existing CI, source/test bytes, historical receipts, branch candidates, migrations,
  account configuration and business authority. No runtime contract, schema, migration,
  dependency lock, compatibility flag, tool grant, worker or scheduler changes. No path is retired.
- The new workflow runs on this development branch only when its gate or native transport files
  change, with a five-minute job limit. Its receipt artifact has seven-day retention. This is a
  development check, not a recurring company maintenance mandate.

## Claims still requiring execution

CLI help/configuration acceptance and local SDK-to-MCP calls are separate component proofs. They
do not prove that the CLI invokes a native tool inside a real model conversation, that an actual
account can authenticate in the chosen cloud environment, or that an app interaction completes.
The signed-in model canary remains explicitly bounded and separately authorized. Cloud environment
creation, its own network/secrets access and persistent database/data selection also remain explicit.

The Mac characterization finds `unified_exec=true` even for a standalone `--disable unified_exec`.
The gate must expose that requested/reported difference, not assert that the flag enforced a
restriction. Shell/app/multi-agent settings are checked separately. No existing launcher flag,
grant or permission is changed to conceal this result; host-tool confinement remains unqualified
by a help/configuration-only check.

## Executed position — 2026-10-28

GitHub-hosted Ubuntu/x64 passes the exact pinned CLI startup/configuration gate and five scoped
native component cases. The existing private `fyralisv1` cloud environment also passes locked
installation, frontend build, preflight and focused tests. A new empty synthetic PostgreSQL 17.11
cluster passes stop/start and SQL readiness and is cleanly stopped for publication. Reviewed
install/start instructions accept baseline descendants, preserve work and allow task-authorized
coding. The environment is published with original sharing/network/secrets settings preserved.
Fresh-task restore, account/model networking and authenticated native/app execution remain
unverified; no product inference or company connection is activated. See the
[proof, retained resources and record disposition](../reports/cloud-cli-preflight-20261028.md).
