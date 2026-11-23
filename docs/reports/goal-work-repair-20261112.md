# Goal-to-Work recovery implementation — 2026-11-12

Status: the initial native core gate passed. The approved actual trial then stopped before Work,
exposing masked Next-rule feedback. That focused native repair passes; the old full gate is now
stale and blocks dispatch. Actual-model completion, full refreshed trial readiness and frontend
remain pending. [Latest result](goal-work-model-feedback-20261112.md).

Requirement: an abstract Goal stays fixed while assessment identifies the gap, Next proposes a
bounded intervention, Work executes it under current authority, and original measured effects
feed reassessment. Operational completion alone cannot close the Goal.

| Requirement | Changed active paths | Executed focused proof |
| --- | --- | --- |
| Durable closure and independent worker progress | pursuit coordinator/store, maintenance | Lost closure response preserves achieved; revoked Goal does not abort another pursuit |
| Recover settled mistakes without replaying invalid results | proposal revision journal, native correct/replan controls, Next feedback | Corrected proposal completes; one automatic correction retains all charges; stale Work cancels and replans |
| Preserve partial and uncertain effects | canonical action journal read, partial observation/retirement receipt | Confirmed partial effects observed before reassessment; uncertain effects require original-identity reconciliation |
| Wake or expire without idle spending | existing change router dispatch/delivery, versioned wake identities | Watched valid source revision reaches reassessment; deadline stops without more model calls |
| Derive executable Next with original instructions | operations context, provider wire, original custody, preparation and authoring | Exact instruction reaches authoring and Work; revoked original blocks continuation; lookup shares tool cap |
| Qualify normal application composition | installation, both server roots, qualified CLI transport, direct Responses accounting | All pursuit stages metered; each physical request counted in host and pursuit pools; lost response blocks dispatch |
| Renew only with fresh authority | migration 013, native restart control, host-issued authorization reference | One concurrent/idempotent new admission; predecessor usage unchanged; pause and unknown usage cannot be bypassed; new admission observes a completed predecessor without repeating its effect |
| Measure business effect independently | causal onboarding fixture, native Decisions/Work/Outcome/Goal closure | Read instructions, exact Bob approvals, two configuration effects; actual 100-case failures 18 → 18 → 0 |

The causal case uses real local configuration and independent acceptance-case execution. Semantic
choices are scripted in native proof. A no-benefit first intervention forces a second assessment;
job order never supplies the metric. The normal model adapters still need a separately authorized
bounded autonomous trial. This report does not claim general autonomous or production reliability.

## Replacement and cleanup

Added typed failure/correction, original-input and retirement contracts; a normal qualified
transport; restart authority and admission lineage; migration 013; focused fixtures and proof.
Modified existing coordinator, stores, Next context/wire, preparation, normal composition and
server dispatch, shared tool metering, native HTTP controls and contract snapshot. No second
executor, scheduler, connector, business-truth store or runtime feature flag was introduced.
The baseline-relative executable-file inventory is
`artifacts/goal-work-repair-20261112/source-changes.json` (four added,29 modified,no deleted files).

Superseded invalid proposal/Next replay with revisioned correction. New pursuits reject unmanaged
child creation before adoption; separately admitted children remain external handoffs. Wake
identities include the Work ID/cycle, preventing collisions across separate approvals.

Removed the old inline gateway implementation and silent source slicing from the active path.
Moved the existing physical gateway into normal provider code and retained the old script import
surface for historical campaigns. The old ModelAllowance/whole-Goal recovery paths remain for
closed ledgers and retained jobs. Owner: Goal/Work integration. Remove only when each retained job
has explicit disposition and mapped recovery assertions; do not delete historical evidence.
Historical migrations 012 and all failed model/tool bundles remain. Migration 013 has run only in
fresh synthetic fixtures, not company databases. No deployment or company-account configuration.

Failed reproductions and setup mistakes remain under
`artifacts/goal-work-repair-20261112/`. An interrupted owned fixture database was compacted and
retired after a fresh OID/client check; its retirement receipt is retained. Normal fixture teardown
retires owned copies. Four additional empty synthetic setup databases were retired after OID/client
checks. Two setup errors (seed clock and strict JSON decoding) and an external-catalog-change stop
are retained; the successful preparation keeps its original37 preservation check and explicitly
records concurrent foreign fixture changes. None of those foreign databases was touched.
No unowned database is eligible for this cleanup.

## Qualification and remaining gates

- Focused successful native journeys, shared transport limits and recovery checks have passed.
- Seven changed core modules passed mypy; focused lint and scoped whitespace checks passed.
- Reviewed and regenerated the public API snapshot; nested consumers now include typed additions.
- Final native source-bound gate: `artifacts/goal-work-repair-20261112/core-01/proof.json` passed
  (121 checks, no skips; source and database catalog unchanged across the run).
- Additional native admission/effect recovery passed; versioned test/log hashes and core reference
  are in `admission-effect-recovery-proof.json`.
- Actual installed CLI plain/MCP loopback preflight passed through the normal qualified host:
  two synthetic loopback responses, matching host/pursuit counts, external-network refusal,
  unchanged authentication and retired private homes (`preflight.json`).
- The actual adapters install with19 requests/31 tools/1075 seconds, zero dispatch and identical
  cold native readback (`model-preparation.json`). Missing fresh authority blocks the paid mode
  before trial-directory/database/provider construction (`paid-denial.log`).
- Autonomous trial: proposed 19 new requests / 1075 seconds / 31 tools, retaining five earlier
  charges and the cumulative 24-request ceiling. This is a fresh case; explicit approval is required
  to transfer any closed remaining capacity. All prior ledgers remain closed and unchanged.
- Frontend status/control integration and testing follows qualified core model behavior, as agreed.
- Production operation, live company accounts and active company migration remain unqualified.

Meaningful records updated: current position, dated journey, recovery/admission decision,
causal/revision/wake lesson and explicit remaining qualification/compatibility TODO. No commit,
push, active-company migration, company activation or deployment was performed.

Plan: [ordered gates](../plans/goal-work-repair-20261112.md).
