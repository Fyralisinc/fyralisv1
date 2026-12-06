# Partner-hosted SAP B1 execution and acceptance register

Date: 2026-12-05. Integration owner: master agent. Authoritative scope:
[implementation plan](../plans/sap-b1-partner-hosted-ingestion-20261205.md).
The initial execution directive was narrowed by the subsequent instruction:
**No partner selected; build and test the offline onboarding gate first.**

## Latest position — 2026-12-06

The owner subsequently authorized G1–G3 LAB closure without partner access. That work is complete
for the declared controlled-extract/manual-withdrawal profile; all 18 REAL gates remain pending.
The [updated plan](../plans/sap-b1-partner-hosted-ingestion-20261205.md),
[lab execution report](sap-b1-g1-g3-lab-20261205.md),
[independent QA matrix](sap-b1-g1-g3-qa-20261205.md) and
[operator runbook](../runbooks/sap-b1-g1-g3-lab.md) contain the current engineering state.
The G0 results below remain historical evidence, not the latest limit on offline engineering.

## Executive result

**Offline onboarding engineering: passed. Full project: BLOCKED — PARTNER ACCESS OR INFORMATION.**
The new checker rejects incomplete or contradictory declarations, distinguishes partner tasks
from required G9/G10/G11 work, and supports explicit correction without grants or provider I/O.
It emits only fixed diagnostics and never authorizes activation. A declared eligible sandbox
profile still requires the actual named partner, permission and remote proofs in G1/G8.

Feature commit `53317c6d`; independent QA integration `bd645440`. Master reviewed all three
tester reports, both complete code diffs and the import-only successor mapping. See the
[operator runbook](../runbooks/sap-b1-partner-onboarding.md),
[independent QA and exact 58-case matrix](sap-b1-partner-qa-20261205.md), and
[compact master receipt](artifacts/sap-b1-partner-onboarding-20261205/master-verification.json).

## Baseline and configuration verification

- Integration branch `codex/fyralis-saurya`; execution starts at `2d1f7b43`, a descendant
  of required implementation baseline `74e39b11`. The extra commit contains the plan only.
- Worktree was clean before execution. Preserve the existing plan commit and merged work.
- Current-session turn metadata reports `gpt-6.1-sol`, effort `high`; the actual
  collaboration tool supports `gpt-6.1-sol` / `medium` for specialists. Specialists
  receive explicit overrides with no inherited conversation configuration.
- Four concurrent slots require progressive implementation and QA waves. QA Lead
  delegates one tester at a time while the connector engineer is active.
- CI remains skipped by the human. The historical ERP 3.507275s / 2s failed gate and
  deferred reruns remain untouched. No live SAP, credentials, production access,
  model inference, service activation or recurring schedule is authorized here.

## Architecture and non-overlapping ownership

| Requirement / boundary | Actual owner / existing proof | Assignment and change boundary |
| --- | --- | --- |
| G0 profile and access classification | No partner onboarding gate exists; current config only validates one SAP resource | Connector engineer: new app gate, offline script, focused implementation tests/runbook; existing connector facade and public snapshot only for exact native validation reuse |
| Existing onboarding lifecycle | `app/source_onboarding_admin.py`, `source_onboarding_runtime.py` and native lifecycle/credential stores | Preserved; unbound sources remain inert. Offline checks never issue lifecycle transitions or grant source scope |
| G1 protocol and one-record app path | `connectors/sap_b1/types.py`, `service_layer.py`, `acquisition.py`; existing service-layer/runtime/native app tests | Same connector engineer later; no edits until G0 and sandbox access gates |
| G2 authority | `app/sap_b1_authority.py`, `sap_b1_grounding.py`, native authorization and SQL059/060; native authority tests | Security engineer later; existing authority owner retained |
| G3 capture, coverage and replay | SAP acquisition/normalization/replay, `connectors/runtime/acquisition.py`, `connectors/erp/capture.py`, `ingestion/sap_b1.py`; native acquisition/sync tests | Data engineer later; sole cursor, custody and canonical owners retained |
| G4 bounds | `SapB1BoundsV1`, transport, durable attempt slots; service-layer failure tests | Scale engineer later; no profile or allowance change now |
| G5 Collections | `app/jagadamba_staff_presets.py`, `invoice_exports.py`, native workflow stores and export checks | Domain engineer later; no second case store or unapproved field mapping |
| G6/G7 operation and release | `app/sap_b1_runtime.py`, `sap_b1_sync.py`, role process, release/migration inventory; deployment/runtime tests | Runtime engineer later; no daemon, persistence or release change now |
| G8 partner acceptance | No named partner or approved sandbox | Master + QA + actual partner/customer; blocked |
| G9–G11 conditional extensions | Synthetic ERP edge exists; no qualified SAP edge/alternate auth/additional resource contract | Evaluate after actual requirement; do not build speculatively |
| Independent verification | Existing pytest and script subprocess patterns | QA Lead owns strategy; Tester 1 owns separate G0 acceptance tests; Testers 2/3 inspect applicable data/reliability boundaries only |
| Integration and records | This register, learning records, reviewed integration commits | Master only; specialists do not edit shared tracking/learning files |

Native data flow remains approved installation/resource → fenced acquisition and finite
attempt → Login/GET/Logout → exact raw object and confirmed publication → cursor CAS →
deterministic normalization/control/DLQ → sole Evidence coordinator → grounding/current
authorization → issued app read → separately accepted workflow mapping.

An offline onboarding report is an operator planning result before that flow. It is not
an installation grant, credential resolver, connection activation or qualification receipt.
The current four-resource, eight-record/page, 64-KiB/page, two-second-contact, 64-page
simulator profile remains unchanged. HANA/SQL labels are not engine certification.

## Approved smallest implementation and lifecycle

Master approval: add one versioned, closed offline profile/report contract in the app
owner and a small bounded JSON checker consuming it. This public contract is necessary
to turn ON-01..04 into an executable correction gate; SAP runtime config alone cannot
represent partner permission, independent identity/visibility controls or numeric targets.
Reuse `Contract`/Pydantic and existing SAP resource/root validation where appropriate.
No new dependency, persistence mechanism, migration, grant, framework or runtime integration.

Classify incomplete information, partner-blocked access, required G9/G10/G11 work and a
profile eligible only for authorized sandbox qualification. Require explicit approved
resources and independent company/environment confirmation; discovery cannot grant scope.
All required numeric targets must be finite and declared, with affirmative zero counts
distinguished from unknown. Expose actionable fixed diagnostics, not supplied values.
Do not accept passwords, tokens, cookies or arbitrary extra fields. Public output must
not echo private ticket/profile values, endpoints or source records. Read bounded input;
reject malformed/duplicate JSON rather than silently overwriting approvals.

Add: offline profile/report, checker, synthetic tests, runbook and compact QA evidence.
Modify: this register and meaningful learning records, plus the connector public facade and
public API snapshot as justified below. Supersede/retire/delete: nothing.
Preserve: existing runtime behavior, UI, role configuration, database schemas, migrations, release locks,
dependencies, active sources, historical receipts and export workflow. No temporary bridge.
Independent worktrees isolate implementation and QA; integrate only reviewed changes.
Existing repository `AGENTS.md` was read and is sufficient; no replacement guidance is needed.
The feature unit exceeds the approximate 400-line target because the full required closed
profile, bounded checker and their correction tests must ship together. Independent QA and
execution/learning records are separate integration units; no unrelated code is included.

Master review found three local strict-type errors in report literal inference, corrected with
annotations without changing either JSON schema. A scoped architecture check then found that the
new app gate imported SAP contracts privately across a component boundary. Master approves promotion
of the **existing** native config class and resource-key definitions through the connector public
facade, with their exact identity preserved and the existing config added to the public snapshot.
This is the smallest boundary-correct reuse; duplicating validation or adding an architecture
exception would not preserve the intended owner. No existing runtime config semantics change.
The facade/snapshot/parity correction is a separate reviewed integration unit. Full-tree
architecture debt is not refreshed, and old private SAP imports are outside this G0 correction.

Active organization: `/root/sap_connector` owns implementation in
`/tmp/fyralis-sap-partner-impl-20261205`; `/root/qa_lead` owns independent QA in
`/tmp/fyralis-sap-partner-qa-20261205`. Both were created with actual explicit
`model=gpt-6.1-sol`, `reasoning_effort=medium`, `fork_turns=none` settings.
The master retains schema approval, integration and final acceptance. Later engineers
are deliberately not dispatched across the unsatisfied G0/G1 dependency.

## Dependency and missing-input gates

`G0 → G1 → G2/G3 → G4 → G5/G6 → G7 → G8`.
G9/G10 join before G1 when required; G11 joins before G5/G6 when required.
The plan's detailed G3 exit also depends on G2 authority. Offline G0 engineering may pass
without satisfying the actual partner contract. No later package passes by substituting
fabricated partner information. No orchestration timeout is partner approval.

Missing: named partner/contact, private ticket, approved sandbox and opaque source/company
identity, exact B1 patch/engine/API, authorized machine authentication/network/CA route,
resource/visibility controls, records/document sizes/call/session limits, numeric import,
refresh/freshness/memory/storage/recovery targets, cutoffs/timezone, retention, maintenance,
incident and independent Finance owners, plus separately approved live request budget.

## Package register

Status distinguishes engineering progress from exit-gate acceptance. “Blocked” here
records a missing package input, not completion or an instruction to resume deferred work.

| Package | Status | Owner | Dependencies | Implementation | Tests | QA / evidence | Blocker / exact exit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G0 | Blocked (offline subset passed) | Connector + master + partner/data owner | None | Closed offline gate, checker and runbook implemented | ON-01..04 local subsets pass | QA Lead + all3testers reviewed; receipts below | Actual named partner and independent confirmations absent; full exit not passed |
| G1 | LAB passed; REAL pending | Connector + master + independent QA | G0-LAB; actual G0 for REAL | Native TLS/app path and confirmed-custody recovery verified | CON-01..05 LAB | Current lab report/source-pinned matrix | Actual SAP engine/patch/profile qualification absent |
| G2 | LAB passed; REAL pending | Security + independent QA | G1-LAB | Enabled-state native fence; audited collection withdrawal/restoration across existing lanes | AUTH-01..06 LAB subsets | Native read/claim/ACK and correction proof | Manual protocol only; actual SAP permissions/G5 publication not qualified |
| G3 | LAB passed; REAL pending | Data + master + independent QA | G1/G2-LAB | Read-only native history/control reconciliation and verified-cycle consumer | DATA-01..07 LAB subsets | Exact controls, partial/recovery/source fencing and native app proof | Actual stable extract/source history/customer controls absent |
| G4 | Blocked | Scale engineer, not yet dispatched | G0–G3 + failing complete baseline | Existing simulator bounds retained | SCALE-01..05 | Not run; historical ERP deferral preserved | No numeric partner profile or authorized scale gate |
| G5 | Blocked | Domain engineer + Finance, not yet dispatched | G2–G4 (+ G11 if needed) | Existing export workflow retained | BIZ-01..05 | Not run | No independently specified Finance semantics |
| G6 | Blocked | Runtime engineer, not yet dispatched | G1–G4 | Existing foreground sync retained | OPS-01..05 | Not run | Core not qualified; no operations profile |
| G7 | Blocked | Runtime engineer, not yet dispatched | G2–G6 | Packaging/migrations unchanged | REL-01..05 | Not run | No qualified candidate deployment or restore targets |
| G8 | Blocked | Master + QA + partner/customer | G5–G7 | None | LIVE-01..04 | No live evidence | No named partner, authorization, cutoffs or supervised period |
| G9 | Not started (conditional) | Connector/security, unassigned | G0 requires variant | None | COMP-01..04 | Not run | Need actual alternate auth/gateway requirement |
| G10 | Not started (conditional) | Edge/runtime, unassigned | G0 requires edge | Synthetic edge deliberately preserved | EDGE-01..04 | Not run | Need actual outbound-only requirement |
| G11 | Not started (conditional) | Domain/connector, unassigned | Workflow/freshness requirement | Four existing resources retained | EXT-01..04 | Not run | Need exact additional input/change requirement |

## Requirement-to-test traceability

At the original G0 checkpoint, ON-01..04 received local declaration/classification/correction tests.
ON-02's known-record matching remains an external attestation, never an actual SAP read.
ON-03's declared controls do not prove current remote visibility. ON-04's corrected
offline profile does not prove network access. G1/G8 must independently test those claims.
Later G1–G3 LAB proof is recorded separately above; other package IDs remain unexecuted here.
Existing witnesses are mapped by behavior/source, not relabeled as REAL qualification.

## Execution evidence and final decision

Final integrated checks executed by master:

- `pytest tests/app/test_sap_b1_partner_onboarding.py tests/architecture/test_contract_snapshot.py
  -k 'not cli'`: 22 passed (19 local core/parity cases and 3 public-contract cases).
- Wrong-company rejection → explicit correction through the actual CLI: 1 passed.
- Independent network-declaration rejection → explicit correction through the actual CLI against
  main's integrated bytes: 1 passed. Run checkout selections separately to avoid duplicate conftest
  registration; no test infrastructure changed.
- Strict mypy on the 2 new runtime files, scoped Ruff on both implementations/test files, 5-file
  formatting, both changed-runtime architecture paths and staged whitespace: pass.
- The connector facade has 93 inherited Ruff diagnostics. Comparing exact rule/message/source-line
  multiplicities with `2d1f7b43` finds no additions; do not call that file lint-clean. No architecture
  baseline, CI rule or global limit changed.

Independent QA retained 67 passing cases (193.32s), three specialist reports and 10 additional
file-safety rejection probes. Module/script bytes stayed fixed during that 67-case aggregate,
but existing-class facade exports were added during execution. It is explicitly **not** a fully
frozen dependency receipt. Master and QA Lead reviewed the final import-only successor, proved
the exact native class/dictionary identities and unchanged schemas, and executed the 24 final
targeted nodes above on final integrated source. The compact receipts preserve both sets of pins
and their mapping; no old receipt is relabeled as a final-source run.

Preserved failures/corrections: missing-module baseline; 3 strict inference defects; private-import
architecture defect; interrupted/mixed-source QA runs; arbitrary test-startup watchdogs; and
misconfigured static-check/cross-checkout collection invocations. Corrections affect annotations,
public ownership or test invocation only; no runtime allowance, policy or provider retries changed.
The [QA report](sap-b1-partner-qa-20261205.md) and master receipt retain exact nodes and limitations.

The 58 acceptance IDs remain separately tracked: 4 local declaration subsets pass, 54 later obligations
remain unexecuted/blocked or conditional. No full partner G0 exit, native one-record sandbox path,
real visibility/identity, coverage, Finance mapping, scale, installed-runtime, restore, supervised
operation or partner acceptance has been qualified here. HANA/SQL and v1/v2 are declarations only.
CI, all held runs/allowances and the historical ERP performance deferral are preserved.

All four learning records receive meaningful scope/decision/evidence updates. No runtime owner or
compatibility path was retired. No database, application-model call, service, production schedule
or credential was created/used. Both owned independent worktrees were confirmed clean and retired
after integration; the final worktree catalog contains only the main working checkout. Donor
branches/commits and compact receipts preserve review custody; no branch was deleted. Original
small QA XML receipts remain temporary evidence, with compact exact-node custody committed.

Final full-project decision: **BLOCKED — PARTNER ACCESS OR INFORMATION**.
The requested offline-first engineering step is complete. The next executable delivery gate is
an actual agreed G0 profile plus separately authorized G1 sandbox scope, not unattended production.

## Git closeout

- Branch: `codex/fyralis-saurya`; base `2d1f7b43`, required ancestor `74e39b11` retained.
- Integration units: `53317c6d feat(app): add offline SAP partner onboarding gate` and
  `bd645440 test(app): verify offline SAP partner onboarding independently`, followed by the
  execution/learning-record commit containing this register.
- Pushed: no new push. PR: not opened. Existing remote and `main` remain untouched.
- Checks: scoped local behavior/static/document custody checks above; CI remains human-skipped.
- Records updated: journey, decisions, learnings and TODO, each for a concrete scope/evidence change.
- Owner action: supply an actual private partner profile and authorized sandbox scope when ready.
- Unresolved: actual partner G0 and all later qualification gates, declared unexecuted boundaries,
  93 inherited facade lint findings, CI skip and separately deferred ERP performance prerequisite.
