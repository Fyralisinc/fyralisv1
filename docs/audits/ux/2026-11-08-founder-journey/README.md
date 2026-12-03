# Fyralis — Founder journey UX audit

Started2026-11-08; evidence and final integration continued2026-11-09. **AUDIT ONLY.** No production implementation changes. This is the handoff for an expert reviewer unfamiliar with the product. It reconstructs the actual application before critiquing its conceptual model, interactions and failure behavior.

The design goal is to help an overloaded Founder/CEO understand the company, identify real constraints and personal input needs, and initiate useful work without rebuilding fragmented context. The founder initiates work; explanation and recommendation do not authorize execution. Company stage/size remains open for the reviewer. Findings distinguish this intended experience from current implementation and reasonable user expectations.

## Reading order

Begin with09 for decisions, then01 and06 for the product model,03 for complete journeys, and05 for reproducible problems. Use02/04/08 to challenge scope and proof.

| Deliverable | Purpose |
| --- | --- |
| [01 — Product Experience Model](01-product-experience-model.md) | Users, outcomes, conceptual objects, capabilities, current architecture and uncertainties |
| [02 — Surface and Interaction Inventory](02-surface-interaction-inventory.md) |60 source-inventoried surfaces,306 semantic action groups and exact control/source ownership |
| [03 — End-to-End Journey Maps](03-end-to-end-journey-maps.md) |25 identified major journeys, each with11 required elements and explicit completion gaps |
| [04 — State and Interaction Graph](04-state-interaction-graph.md) |104 meaningful states /131 representative transitions /17 regions; separate native/prototype/operator roots |
| [05 — Detailed Findings](05-detailed-findings.md) |22 adjudicated findings,15 fields each; six High /15 Medium /one Low |
| [06 — Fundamental Design Critique](06-fundamental-design-critique.md) | Root problems in attention, business meaning, view identity, custody and correction/completion |
| [07 — Prioritized Remediation Roadmap](07-prioritized-remediation-roadmap.md) | Proposed work packages, dependencies, regression risks and successful lifecycle gates |
| [08 — Coverage and Confidence](08-coverage-confidence-report.md) | Per-surface scope, actual runtime proof, state/role gaps, accessibility and performance limits |
| [09 — Executive Assessment](09-executive-assessment.md) | Fundamental problems and highest-value next decisions |

**What the numbers mean:** source inventory is broad; runtime is sampled.43/60 surfaces have some executed transition evidence and26 some adversarial evidence; none has every action/state combination qualified.150 checkpoints include34 intended width-matrix captures and are not150 journeys. Fourteen width labels did not match actual tab dimensions; only20 labels match. Actual dimensions and remaining responsive gaps are explicit in08. A passing characterization test often confirms the defect still exists. Full application qualification verdict: **Incomplete**, with observed High findings. No global “all buttons work,” WCAG, performance, model-quality or production-readiness claim.

## Evidence and reruns

Machine-readable ledgers:

- [Surface inventory](evidence/surface-inventory.json), [state graph](evidence/state-graph.json), [final coverage overlay](evidence/coverage-matrix.json).
- [Finding register](evidence/findings.json), [interaction manifest](evidence/interaction-manifest.json), [raw-result rollup](evidence/evidence-rollup.json).
- [Source baseline](evidence/source-baseline.json), [source preservation](evidence/source-preservation.json), [final validation](evidence/final-validation.json), [evidence hashes](evidence/artifact-sha256.json).
- Every browser scene has a `.jpg`, accessibility `.txt` and metadata `.json`; all except the first three native checkpoints also have a `.dom.txt`. The initial three retain full accessibility observations instead of a separate DOM snapshot. The manifest records actual action/context; a scene checkpoint can contain several actions. S20’s immediate active-element observation is explicitly transcribed in [focus observation](evidence/S20-focus-observation.json), separately from its screenshot.
- Local fixtures and built assets remain in `scripts/` and `evidence/runtime/`; raw audit logs and the initial harness timing/setup failures are retained. Initial extended fixture actor alignment is preserved in `evidence/runtime/extended-initial-fixture.js`; E09 onward uses the canonical actor. Minimal fictional Request records are not evidence of valid native contract issuance.

From the repository root, these audit-only commands reproduce the **specific** controlled probes with existing local dependencies. They do not contact company services, models or providers:

```sh
web/node_modules/.bin/vitest run --config docs/audits/ux/2026-11-08-founder-journey/scripts/adversarial.vitest.config.mjs --reporter verbose
web/node_modules/.bin/vitest run --config docs/audits/ux/2026-11-08-founder-journey/scripts/reused-adversarial.vitest.config.mjs --reporter verbose
.venv/bin/python docs/audits/ux/2026-11-08-founder-journey/scripts/probe-onboarding-selection.py
```

The full audit test file now includes later AQ12/13/14 additions. Historical output is deliberately segmented: [original11 cases](evidence/adversarial-vitest.log), [saved-read retry](evidence/saved-read-retry-vitest.log), [two Goal-context variants](evidence/goal-check-context-vitest.log), [Updates return](evidence/updates-answer-return-vitest.log), [ten reused successful/denied controls with21 intentionally skipped](evidence/reused-adversarial-vitest.log). Later additions were run narrowly rather than repeating unaffected cases. No claim that the current full file was rerun as one suite follows from those separate logs.

For documentation/ledger validation only:

```sh
python3 docs/audits/ux/2026-11-08-founder-journey/scripts/render-findings.py
python3 docs/audits/ux/2026-11-08-founder-journey/scripts/build-coverage.py
python3 docs/audits/ux/2026-11-08-founder-journey/scripts/validate-handoff.py
```

The browser UI was operated with CUA on isolated local origins. Native reads used a method-restricted proxy to a schema-matched frozen saved-data host; synthetic writes were in-page fiction. [Audit host script](scripts/serve-audit.mjs) requires existing read-only preview hosts5192/5193/5194 and local web dependencies; it fails if the saved prototype snapshot is unavailable. It is not a deployment launcher. Do not point it at a write-capable company service. Browser failures/roles/delay buttons are audit artifacts, not shipped features. Recreating operator HTML via [formatter script](scripts/render-onboarding-preview.py) does not authorize actual OAuth/configuration writes.

## Independent review and corrections

The user authorized coordinated product/UX, inventory/frontend, state/architecture, adversarial QA and accessibility reviews. The primary auditor operated the browser; reviewers independently inspected source and isolated native/component paths. Reviewers could see audit evidence, so this is independent challenge, not blinded participant research.

- Coverage: [inventory challenge](reviews/inventory-coverage-challenge.md), [state/role challenge](reviews/coverage-challenge.md). Added missed operator setup and graph regions; retained untested state variations.
- Findings: [independent challenge](reviews/findings-challenge.md), [final integration challenge](reviews/final-integration-challenge.md). Withdrawn contrast allegation, intentional full-reload boundary, fake contract validity, intercepted dismissal and incorrect empty-catalog interpretations remain explicit.
- Systemic: [root-cause review](reviews/systemic-root-review.md) and final06/07. Proposed simplification must preserve the distinct native authority and completion lifecycles.

Review drafts are historical evidence of the challenge process. The adjudicated05 register and final08 coverage overlay govern where a draft predates later probes. AQ12 closed the saved-read retry investigation; AQ13 pins the implicit check-selection issue; AQ14 pins the exact detour→Updates→Return sequence. Completed onboarding mechanics use a memory-only writer, not real filesystem persistence. Final S46/E31 shortcut attempts did not provide fresh Ask/Requests axe scans and are explicitly excluded as passes.

## Preservation and remaining work

Original company records, requests, saved work, drafts, identity scopes, human pauses and allowances were preserved. The original5194 preview and user tab2 remain. Only audit-owned tabs and hosts5195/5196/5197/5198 were closed; viewport override reset. [Browser cleanup](evidence/browser-cleanup.json), [host cleanup](evidence/host-cleanup.json).

Production source hashes are checked against the audit baseline and supplemental source manifests. The large checkout already contained unrelated implementation edits; the audit did not reset, stage, commit or overwrite them. Current/journey project records receive a short audit pointer. No architectural decision was implemented, no fix was postponed by agreement, and no runtime implementation lesson required separate decisions/todo/learnings edits; the audit itself preserves review lessons and proposed work.

Remaining verification is substantive: unfamiliar-founder comprehension, true native write/correction/restart journeys, actual role withdrawal, live model/source quality, external providers/files/OAuth, physical devices/assistive technology and controlled production performance. The roadmap specifies these as future scoped gates. They are not silently treated as passes or authorization to execute.
