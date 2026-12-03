# Recognize unit equivalence without verifying the underlying report

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`; baseline `2bea73d6`.

The [saved real-model bill inquiry](artifacts/human-question-value-live-20261112/negative.json)
treated “tonnes” as an unspecified ton type. The shared prompt's blanket prohibition on inferring
a metric/short ton did not distinguish an ambiguous label from a known unit name. A focused
rendered-native-prompt regression failed before the change because the positive rule was absent.
[Original failing regression](artifacts/unit-equivalence-20261112/before.json).

## Requirement → affected paths → change

Tonne, metric tonne and metric ton name the same 1,000 kg unit, including plurals. Recognizing that
definition does not verify a source reading or delivered quantity. Bare “ton/tons” remains ambiguous
without source clarification; company convention or a nearby bill cannot silently resolve it.

- **Modify:** shared source-claim guidance consumed by intake/State, repair, Learning discovery,
  standalone/batched/native hypotheses, human inquiries and Ask; native source-support assessment
  gives the same positive/negative distinction. An alias alone needs no human confirmation or
  unresolved research need. Comparable reported figures may be compared without claiming a
  verified shortage, cause, approval or payment.
- **Supersede:** the blanket unit-inference prohibition and current prompt pins. Answer v89,
  State-only v127, inline State v149, Learning prompt v80 and native author v10 identify the change.
  Protocols and Scientific Learning runtime v51 stay unchanged.
- **Preserve:** immutable originals and historical receipts, attribution and scope, current authority,
  pauses and closed allowances. Completed v9 native author receipts remain current-authorized
  historical reads; unfinished v9 commands stop before model dispatch instead of reauthoring.
- **Add:** focused rendered-policy and native correction/confirmation/recovery cases. No converter,
  unit registry, dependency, queue, schema field, migration, product UI or company-data repair.
  The public API snapshot changes only the default prompt-version label. No temporary flag or
  duplicate authoring path is introduced; historical decoding is intentional retention.

## Executed acceptance

**50 focused checks pass against identical before/after sources**, covering:

1. The rule reaches all 17 actual supported prompt rendering paths. Existing ambiguous-ton,
   source precision, attribution and human follow-up assertions remain.
2. Four authored unit cases (`tonnes`, `metric tonnes`, `metric tons`, bare `tons`) traverse actual
   StateReviewSession staging, unsupported assessment, explicit correction, stale-assessment
   rejection and typed reconciliation parsing. Known aliases support the reported 1.5-tonne
   comparison; bare tons stays unresolved until a later explicit source confirmation. Original
   uncertainty and unknown approval/payment survive. No unit-only inquiry is manufactured.
3. Native source assessment → publication → human reply/correction → cited read and cold recovery
   still works. Current author pins and publication/replay/fault controls pass; completed/pending
   v9 receipts separately prove historical read versus pre-provider hold.

[Source-bound focused results](artifacts/unit-equivalence-20261112/focused-proof.json).
Contract, architecture, scoped prompt typing and lint checks pass. `make consolidation-check`
passes; only reviewed version pins/witness fingerprints and changed-file hashes were updated.
Existing assertions/guards remain, and the previous-author fixture adds v9 cases.
[Static checks](artifacts/unit-equivalence-20261112/static-checks.json),
[reviewed preservation mapping](artifacts/unit-equivalence-20261112/reviewed-mapping.json).

Two wider checks reproduce on unchanged baseline source: the runtime synthesis test expects the
old `signal-types-v15` catalog while the existing catalog is v16; full shared-identity-module typing
has an existing optional-key error. They were not repaired or made blockers for this unit fix.
Their original/current failures remain preserved; neither wider check is claimed passing.
[Baseline evidence](artifacts/unit-equivalence-20261112/preexisting-checks.json).

This proves current prompt coverage and authored native lifecycle behavior, **not fresh autonomous
model correction**. No paid calls ran, no prior ledger reopened and no application-wide/browser
suite was added. The previous full live-dispatch proof is stale for these changed sources; a future
model run needs current passing admission and separate fresh spending authority. Historical failed
model output remains unchanged. Test databases use existing isolated fixtures with OID/client-safe
retirement; no study/company copy is retained.

Records: current position, dated journey and the behavioral decision are updated. The existing unit
lesson already states this distinction, so no duplicate lesson is added. No postponed cleanup or
TODO status change is introduced. Verification stops at the focused passing gate.
