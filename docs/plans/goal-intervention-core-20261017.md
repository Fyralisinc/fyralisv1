# Shared goal assessments explain useful human intervention

## Requirement and scope

The user authorizes a core fix using existing Alpen data: a person opens Home and sees which
goals need their help, why, and what action could advance them. Step 1, assimilation/historical
participant correction, is explicitly deferred in TODO. Never infer responsibility from CEO
status or mere mention. Do not write canonical participants from a personal view.

## Existing paths and lifecycle before implementation

- Extend the existing shared Goal Gap condition with evidence-supported intervention proposals:
  issued Person, need versus confirmation, why that person, proposed action and intended effect,
  priority and its basis. Assess all material people together; no person-specific prompt or writer.
- Modify the native Goal Gap schema/decoder/admission and shared read projection. Bind Person
  handles to the existing released input closure; require factual citations and issued Person kind.
  Reuse the existing immutable assessment JSON, worker, change watches, correction/recovery and
  reauthorization. No new schema, migration, queue, daemon, semantic engine or permission.
- Extend the existing personal read to discover current shared assessments involving its actor,
  without requiring a preexisting canonical participant link. This is assessed intervention only,
  not repaired ownership/participation. Reauthorize exact current Goal/assessment before delivery.
  Read from saved assessment candidates rather than walking the company catalog. Read requests
  remain model-free. Existing canonical relationship/graph reads remain useful independently.
- Modify Home's existing selector/cards and Goal details where the new contract requires it.
  Show assessed why/action/effect, evidence and dated uncertainty. Inferred pursuits remain labelled;
  a supported intervention does not adopt an inferred Goal or confer decision/send authority.
- Supersede the requirement that personal Home action eligibility always needs a canonical link
  and declared Goal. Preserve that restriction for unsupported company fallback. Historical JSON
  without intervention fields remains readable and grants no new personal relevance. Empty fields
  are omitted from historical serialization; no duplicate writer or temporary feature flag.
- Preserve original Evidence, State, Goal versions, existing assessments, failed receipts, Ask
  allowance and paused runs. No reassimilation, personal canonical backfill, external send or
  blanket assessment of the noisy catalog. Spending remains separately bounded/authorized.

## Gates

1. Native schema → actionable correction → admission → normal assessment publication → protected
   personal read with zero canonical links; another person, incidental mention, delegation,
   resolution, stale/changed/revoked inputs and repeated model-free reads are controls.
2. Use current existing Alpen sources through the same general assessment path. No authored
   result injection. First prepare the exact target/runtime and provider-free checks, then obtain
   a fresh bounded allowance if inference is required; never borrow the Ask ledger.
3. Actual Home → reason/action/evidence using saved server results, timed reads, source drilldown.
   Distinguish controlled mechanics, actual model/source quality and production coverage.

Cleanup: retire no historical migrations or receipts. Keep shared old assessment reads for
immutable history indefinitely. Any new failure remains in the proof bundle. Update current,
journey and meaningful decisions/learnings; record the explicit step-1 deferral immediately.

## 2026-10-17 closeout

The user chose implementation without live calls. Core, controlled native HTTP, Home/detail and
read-only existing Alpen checks ran; the live preparation is closed at zero. No real intervention
was authored or generated. The real Simanta result remains empty because saved assessments lack
this metadata. Goal detail lost personal guidance in the first browser pass; shared rendering now
preserves it. The active preview uses an isolated source overlay and unchanged Ask allowance.
See [executed proof, failures, cleanup and remaining gaps](../reports/goal-intervention-core-20261017.md).
