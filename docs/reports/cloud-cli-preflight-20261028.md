# Linux CLI preflight — 2026-10-28

The published cloud branch now has an executed, credential-free Linux startup/configuration
gate for the CLI Fyralis actually uses. This closes the binary/argument compatibility question;
authentication, actual model-to-native-tool execution and application readback remain unqualified.

## Requirement and affected paths

The application on this Mac selects bundled CLI `0.165.0-alpha.1.2`; PATH instead resolves to
`0.147.0`. Linux must use the compatible executable and accept the real command/configuration
producers, rather than merely install an arbitrary current npm release.

`providers/codex_transport.py` produces isolated structured exec arguments;
`providers/codex_cli.py` produces eight native MCP configuration lanes and consumes resume;
`providers/codex_search_mcp.py` serves private local tools. All three runtime files remain
unchanged. The new `scripts/check_cloud_codex_cli.py` imports the actual producers and exercises
version/help, effective feature listing, native configuration parsing and resume help with an
existing empty temporary CLI home. It refuses exec without help and supplies no model credential.

`.github/workflows/cloud-cli.yml` pins the exact npm release on Ubuntu 24.04/x64, installs locked
Python dependencies and runs that preflight plus the existing positive/rejection MCP checks.
It has a five-minute bound, read-only repository permission and seven-day artifact retention.
The workflow is limited to the development branch and affected transport/gate files.

## Executed proof

[Linux run 40799552504](https://github.com/Fyralisinc/fyralisv1/actions/runs/40799552504)
completed successfully at source `a6512fdf1c1dcff3a54457dfff848d9cfd7f9671`. Its downloaded artifact
is preserved as compact [receipts and checksums](artifacts/cloud-cli-preflight-20261028/sha256.json):

- The actual Linux x86_64 binary reports `codex-cli 0.165.0-alpha.1.2`.
- Native exec arguments parse; required resume options exist; all eight generated MCP lanes parse.
- Code-mode, shell, apps and multi-agent feature reports satisfy the selected checks. The legacy
  `unified_exec` flag reports true despite the requested disable on both Linux and Mac. Receipts
  expose the discrepancy; this gate does not establish host-tool confinement.
- Five existing component cases pass in 1.490 seconds: command isolation, successful private
  Search with server reuse, explicit correction from focused to broader Search, and both bearer
  rejection variants. Positive local calls use the SDK/native MCP boundary; no model is invoked.
- Mac preflight, scoped Ruff/format, single-file mypy and the same five local cases also pass.
  Selecting the older PATH CLI first gives the exact package/`--codex` correction; selecting the
  pinned binary completes through the real startup/configuration boundary.

The original failed local probes remain in `/tmp/fyralis-linux-cli-20261028-01`; successful
receipts do not replace them. Linux ARM64 package metadata exists, but ARM64 was not executed.
The unchanged broad Current system workflow also ran and failed
([40799552492](https://github.com/Fyralisinc/fyralisv1/actions/runs/40799552492)); this focused pass
does not repair the inherited two CLI assertions or missing legacy/consolidation gates recorded
in the [source-baseline report](cloud-source-baseline-20261028.md).

## Lifecycle and remaining gates

Added only the offline script, bounded workflow, setup runbook and compact proof records. No
runtime implementation, contract, schema, migration, dependency lock, Mac installation, company
data, grant, model allowance, pause or existing CI gate was changed or retired. Temporary CLI
homes are automatically removed. No database copy, company connection, worker or scheduler was
created. External compact audit files remain for this cloud-setup handoff.

## Actual cloud environment preparation

Continued the existing private `fyralisv1` environment through its setup conversation, rather
than creating another environment. The setup report and reviewed configuration are transcribed
in [cloud-setup.json](artifacts/cloud-cli-preflight-20261028/cloud-setup.json). The actual cloud
checkout is `/workspace/fyralisv1` on the consolidated branch at `a6512fdf`. Python 3.12.14,
uv 0.12.23, Node 24.19.0, npm 11.9.0 and the pinned CLI are installed. The setup agent reports
successful locked installation, frontend build, offline preflight and the same five native
component cases; the full install script also passes a repeat run. Build has a nonfatal
chunk-size warning. These cloud setup results are separate from the directly downloaded GitHub
Actions receipts above.

Review caught reusable instructions that pinned every task to the exact tested commit and
forbade ordinary source edits. Corrected installation accepts descendants of the tested baseline,
preserves local descendant commits/dirty work and refuses switching from a dirty different
branch. Scoped branch checks pass; earlier dependency/build/tool receipts are unchanged. Normal
startup reports actual source state and follows the human's coding/branch instructions. The
repository selector was originally `main`; installation explicitly selects the consolidated
branch. Every new task must confirm its actual branch/HEAD before work rather than infer it
from the environment name or a previous setup result.

A new empty PostgreSQL 17.11 cluster is retained in that cloud filesystem for synthetic
development, owned by `agent`, under `/workspace/fyralis-cloud/pgdata`. Its mode-0700 Unix
socket uses port 55432 with no TCP listener. Only the three default databases and zero user
tables exist; SQL readiness and stop/start passed. It is cleanly stopped before snapshot
publication, with no `postmaster.pid`. Startup instructions retain its explicit readiness/start
command. This is an empty new cluster, not an original-company database copy. The prepared tools,+caches and cluster have a current consumer: future coding tasks in this private environment.

Both install and startup configuration were reviewed and saved. Privacy remains `Only me`;
public internet remains restricted to package-manager hosts with no additional domains, HTTP
secrets, environment variables, VPN or service identity added. Publication completed: the UI
confirmed, "The environment was published," and loaded a new draft based on that published
version. The [publication screenshot](artifacts/cloud-cli-preflight-20261028/cloud-published.jpg)
preserves that confirmation and surrounding settings. Do not republish the new draft merely
because it exists; future changes require their own preparation/review.

Fresh-task restore, CLI login, model-service networking and an explicitly bounded synthetic
CLI → native tool → correction → saved app readback still require their own evidence. No
product inference was invoked during setup. An offline configuration pass is not authenticated
inference, live model quality, company understanding or production operation. See the
[cloud setup runbook](../runbooks/cloud-development-20261028.md).

## Records

Current context and journey record the executed gate and cloud preparation. Decisions record the
pinned release and narrow claim; learnings record accepted legacy flags versus effective reports
and safe reusable startup. The plan and runbook carry the actual setup/handoff. No explicitly
agreed TODO deferral changed; `todo.md` remains untouched. No runtime/test contract was removed;
inherited gaps stay open. Final source-preservation checks still cover all 221 selected paths,
68 test files and 280 named functions with zero differences outside recorded documentation.
