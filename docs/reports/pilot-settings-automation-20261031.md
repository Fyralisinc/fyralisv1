# App-managed pilot settings and bounded automation

Follow-up: [real serving-process save/restart and authority proof](pilot-host-settings-restart-20261031.md)
now passes provider-free. Actual browser/settings interaction and company activation remain open.

Implemented in the existing `codex/fyralis-consolidated-20261030` working tree, starting at
`bbef644acefa0cbca98d114a4e50f02f360241a9`. No new branch, live host restart, model/reviewer
contact, company-data copy, migration on company data or new Alpen batch. Other chat's Learning
work remains in the shared working tree and must not be mistaken for this feature's proof.

## Requirement → affected paths → executed proof → gaps

| Requirement | Owning paths | Executed proof | Limits |
|---|---|---|---|
| Managers edit operating limits in the app | `app/runtime_settings.py`, `product/runtime_settings.py`, `product/goals.py`, account-menu dialog/API | Exact leaf edits; validation → explicit correction → save; same-file CAS/conflict correction; private atomic storage/fault preservation; tenant/operator denial; actual browser session/CSRF and composed company-host PATCH; four frontend interaction cases | Saves apply at explicit startup, not hot reload. No deployed-browser/layout or live-pilot proof. |
| Learning automatically follows ten committed batches | Existing `BackgroundLearningWorker`, composition and finite `PilotAutomationLoop` | Native nine not-due → tenth claim → completion; restart does not duplicate; other principal does not consume batches; existing single-flight/backlog controls exercised | Coalesces backlog; single-source jobs count as one. Pilot default10; unconfigured legacy default5. No intake dispatch or live cadence observation. |
| Automation remains bounded and holds failures | Existing Work/Learning consumers; serving-host startup grants | No constructor dispatch; explicit authorization/disabled checks; finite polling; first Work/Learning failure prevents later dispatch; status-write fault holds; saved failed head remains held after restart | Admitted cycles settle after polling lifetime; not a hard wall-clock SLA. No unattended OS scheduler or worker activated. |
| Edited defaults do not rewrite recovery or spending | Migration104 frozen execution profile; worker recovery; `AskCalls`; Work preparation | Changed profile leaves running job byte-equivalent; original profile completes; failed-job profile mismatch blocks recovery; restored profile cold-replays acknowledgement without another hypothesis and retains failure history; existing allowance restart/lease checks pass; new Work caps stay below grants and old admission replays exactly | Legacy NULL-profile jobs need the old unconfigured path. Existing sealed receipt directories still reject changed host settings/allowances. |
| UI limits reach actual host consumers | `compose.py`, all three entrypoints, Product Ask, Codex CLI/MCP/API adapter and Work preparer | Actual startup with custom per-stage rounds/results, batch size/retries, native context/tool/response limits and sealed input allowance; HTTP Ask preserves configured values; native turn carries character target; SDK invalid calls count against custom tool cap and Learning exhaustion checkpoints; custom response cap rejects oversize | Structural protocol/schema ceilings remain. Models/credentials/connections/owner and physical-call grants remain explicit host inputs. |

Focused settings cohort: **24 passed in4.89s**; frontend **4 passed**, TypeScript/build passed.
The additional multioperator settings startup case passes, along with all three unconfigured
company-preview startup cases (4cases). Thus25focused settings cases have passed across these
cohorts. Scoped modules pass Ruff and mypy; architecture and contract snapshot pass.
The implementation does not qualify semantic reliability, lower failure incidence, company-scale
host latency or a complete pilot. Known Alpen correctness and Learning cost/deadline findings
remain separate work.

Existing successful native correction/publication/fresh-process cold replay plus preview startup
and allowance-restart cohort:7passed. Affected cadence/backlog/Work/Ask/native-budget controls were
also exercised. Two pending-inquiry fixture regressions identified that explicitly passing native
default frontier arguments overrode a fixture's existing bounded constructor; leave unset worker
arguments delegated to the native constructor. Both cases and composition re-executed successfully
(15cases). No prior assertion was removed. An older ingestion test could not open its absent
`artifacts/evaluation/phase9-long-horizon-v3/manifest.json`; this is an unexecuted corpus proof,
not a success or a reason to alter unrelated test infrastructure.

## Design and lifecycle

One private, typed, revisioned JSON file supplies defaults. The form derives numeric semantic
fields/ranges from `SemanticExecutionConfig`, edits four stages separately, and shows active
versus saved values and pending restart. Host-granted managers use existing sessions and CSRF.
No settings content is persisted in browser storage. Invalid/stale saves retain draft edits for
explicit correction. Host saves never dispatch work, renew allowance or mutate active defaults.

The existing worker owns committed batch counting, principal custody, frozen snapshots and locks;
the new finite loop only polls it and the installed Work worker. It cannot dispatch Assimilation.
Automation needs both an enabled startup profile and an explicit startup grant, and rejects a
Learning worker configured with a separate Goal reviewer. The Requests pilot remains Learning-only
unless a Work installation is independently supplied; current Requests entrypoint supplies none.

New Work defaults apply only during fresh preparation and are capped by existing authority.
Already admitted requests retain their old limits. Provider context target, tool limit and response
cap are read by real consumers; CLI and API Ask share the response cap. Input settings only govern
a newly explicitly admitted ledger; existing ledger/unknown-usage controls remain strict.

The first attempt to retain settings in a new running job's result was rejected by the existing
acknowledged-progress SQL constraint. Preserve that constraint: migration104 adds one nullable
`execution_profile` column instead. Existing migrations remain exact; no old result is rewritten.
Settings mismatch holds recovery without changing the row; restore original settings and use the
existing recovery path. Automatic failure custody survives a host restart and requires explicit
native recovery before automatic Learning can pass that head.

Added: settings models/service/API/dialog, finite loop, nullable profile migration, focused tests,
runbook and `test-pilot-settings`. Modified: composition, current maintenance/preview/Requests
entrypoints, worker cadence/frontier issuance, provider envelope/tool limits, Ask config issuance
and new Work preparation defaults. Public contract snapshot includes optional context target and
settings models; absent native target retains legacy serialization/digests. Removed now: duplicated
private response-size constant and its CLI/API uses, replaced by the frozen provider setting.
Preserved: authority/admission/publication/currentness checks, old defaults without a profile,
frozen requests, historical migrations, failed bundles/receipts, old explicit entrypoints and human
pauses. No temporary dual writer, deprecated store or speculative subsystem was added. No agreed
feature deferral/TODO change; migration/startup/paid qualification were not authorized by this task.

## Preservation and concurrent work

Before edits, preserved existing WIP/index/branch/head and19files under the private qualification
directory. The settings-only review of the three changed native witness inputs retained every
prior implementation/assertion; hashes and patches are in `preservation-review.json`. The static
consolidation gate passed after that review. The native publication/cold controls above passed.

While final verification ran, the other chat began additional shared Learning repair edits in
`answering/service.py`, `providers/codex_cli.py`, `providers/codex_search_mcp.py`,
`providers/learning_material.py` and `semantic_loop/capabilities.py` (and their dependencies).
`make test-pilot-settings` correctly stopped at the consolidation prerequisite's changed witness
hashes. Do not refresh those pins without their owner's implementation/assertion review. The
settings cohort ran directly against the then-current checkout and passed; this does **not** make
the final combined checkout's aggregate gate green. The other chat's working edits are preserved.

Private receipts:
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/pilot-runtime-settings-20261030-01`.
Compact preservation/settings-source receipts are also under
`artifacts/pilot-settings-automation-20261030/`. This feature owns no retained database copy:
provider-free tests use isolated synthetic fixture databases and their existing checked teardown.
Current original Alpen control remains held at next-unstarted1245; automatic continuation is false.

## Records and activation

Updated plan, Current, Journey, Decisions and the reusable Learning. TODO is unchanged because
no additional postponement agreement was made. No code was committed over the other chat's WIP.

See [startup, authority and save/recovery procedure](../runbooks/pilot-settings.md). Apply migration104
through the established authorized migration process and explicitly restart a host configured with
the settings path/manager grant to expose this feature. Enabling saved automation alone does not
authorize a worker. This task performed neither migration on company data nor runtime activation.
