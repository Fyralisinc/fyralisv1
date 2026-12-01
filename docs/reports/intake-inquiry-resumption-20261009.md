# Intake inquiries can resume in Learning — 2026-10-09

Step 1 of the company-understanding roadmap is implemented. The scientific frontier previously
required an inquiry's creating run to have a Learning seed. Ordinary intake creates inquiries
without that seed, so their questions appeared in the novelty catalog but their actual cases
were never issued for research. This was an eligibility defect, distinct from the earlier
[disproved initial-note loss](inquiry-initial-context-20261009.md).

The existing frontier now admits relevant, visible current rich inquiries directly. It uses an
intake inquiry's persisted opening focus and preserves its exact question, identity, full initial
account, latest revisions and source authority. A Learning-created inquiry still uses its
creating seed's original population, target, Learning scope and access digest. No historical
seed is manufactured and neither opening row nor frozen request is rewritten.

## Requirement -> paths -> executed proof -> limits

Requirement: creation origin must not prevent an otherwise relevant, visible inquiry from
receiving research, supported progress or closure on the same case through restart and replay.

| Boundary | Implementation and executed proof |
| --- | --- |
| Opening producer | Actual ordinary `SemanticLoop` with issued Object/Evidence handles and `TrustedAdmission` publishes an intake inquiry; its creating run has no Learning seed. The pre-change regression then fails because Discovery issues zero resumable cases. |
| Frontier producer | `_claim_frontier_chunk` in `scientific_learning.py` left-joins optional creating seed metadata and projects the existing inquiry fields. Intake focus comes from the opening; Learning population/target/scope remain seed-derived. Legacy v1 rows remain outside the rich v2 contract. |
| Shared consumers | Standalone, batched, native whole-pass and background-worker entry points consume the same typed Discovery request. Preparation loads its exact saved issued inquiry. Existing provider schemas, handles, material projection and MCP delivery require no shape change. |
| Research and progress | A fresh loop/model after ordinary later observed State selects the original inquiry. Actual local MCP HTTP selection and explicit preparation deliver the complete initial account, including text longer than 2,000 characters. Required State reads and an explanation checkpoint precede normal same-inquiry progress publication. Initial fields remain intact and later fields retain the revised account/test. |
| Supported closure | Further ordinary completed observations permit State-history Search and a supported learned-belief State publication that resolves the original inquiry. An unissued inquiry ID is rejected; selecting the exact issued ID then succeeds through the normal boundary. No duplicate inquiry is opened. |
| Recovery and replay | An injected lost acknowledgement after durable State/closure interrupts the pass. A fresh loop recovers the accepted publication without discovery or research invocation. Normal and recovered receipts replay without another model invocation. |
| Eligibility controls | Seven controls preserve opening access, cumulative private progress access, current seed Evidence visibility, relevant new-State focus, v2 richness, pending-worker exclusion and the creating Learning scope. |

96 distinct scoped cases pass in the composed qualification receipt: 86 existing cases from the
broad run, seven corrected eligibility controls and three final lifecycle cases. Scoped Ruff,
formatting, strict source typing and public contract verification pass. This is provider-free
workflow proof using controlled fixtures; it does not establish live model selection or discovery
quality, broad failure incidence, or operational deployment.

The original broad invocation was not uniformly green. Six guard fixture failures came from
source text missing the Object name required by real `bind_objects`; the corrected seven-case
control run passes. An earlier fixture also tried to read nonexistent `ContextObject.object_id`
instead of using actual issued handles. Both setup failures and the genuine pre-change
origin-restriction failure are preserved separately. The composed receipt excludes superseded
versions of the edited modules and includes their final passing cases once each.

## Read-only saved Alpen frontier

Executed the actual before/after SQL and existing projection against canonical
`fyralis_alpen_20261001_cont215` in read-only transactions, using the observed State membership
and principal from the saved `learning-depth-alpen335-20261009-01/executable-repair-01` Discovery.
The previous query returns zero candidates. The new query reaches its existing 100-row candidate
limit; 54 cases survive the saved frontier's relevance and current Evidence visibility checks,
and 16 would be issued under the existing limit. The earlier frozen Discovery contained zero.

This proves availability on the saved data. It does not rank the 54 cases by value, expose every
case simultaneously, drain the backlog or execute a Learning pass. No paid call, canonical write,
source continuation or worker dispatch occurred. Existing requests/replay keep their frozen
membership; later passes can use the new eligibility rule. The original 100-candidate/16-issued
limits and selection/research budgets are unchanged. Notes remain provisional orientation,
not factual support. New observed State relevance remains required; no Evidence-only scheduler
was introduced.

## Lifecycle, cleanup and remaining gates

Modified only the existing scientific frontier eligibility/projection at runtime. Superseded its
mandatory creation-seed join. Extended the initial-context workflow regression and added the
seven eligibility controls, a scoped plan, this report and versioned proof artifacts. Removed no
writer, reader, table or subsystem. The optional creating-seed metadata is deliberately retained
for original population/target/scope provenance, not a temporary compatibility mechanism.

Contracts, schemas, migrations, versions, configuration, dependencies, budgets and cadence have
no change. No flag, second queue, backfill or new worker exists. Historical failed bundles,
databases and receipts remain. Disposable test databases use ordinary creation, not continuation
TEMPLATE copies, so continuation pruning is inapplicable. No cleanup was postponed.

Updated current position, journey, decision and reusable lesson; appended the plan closeout.
`todo.md` has no meaningful change because this completes no separately recorded origin-neutral
implementation item and adds no explicit deferral or temporary cleanup path. Earlier historical
reports remain evidence of their own runtime and proof scope.

The next roadmap step is full-pool publication recovery. Worker startup/adoption, broad opening
quality, deep mechanisms, retention of initially unknown-payoff clues, longitudinal live
correction, comparison with a capable direct agent and production operation remain unqualified.
This turn implements only the inquiry resumption prerequisite.

Proof: [verification](../../artifacts/intake-inquiry-resumption-20261009/verification.json),
[composed tests](../../artifacts/intake-inquiry-resumption-20261009/qualified-composed.xml),
[saved Alpen eligibility](../../artifacts/intake-inquiry-resumption-20261009/saved-alpen-eligibility.json),
[runtime change](../../artifacts/intake-inquiry-resumption-20261009/runtime-change.diff),
[plan](../plans/fyralis-v1-intake-inquiry-resumption-20261009.md).
