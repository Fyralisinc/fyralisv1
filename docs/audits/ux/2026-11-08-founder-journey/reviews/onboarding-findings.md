# Optional trial onboarding — targeted post-save probe

2026-11-08. Audit only. This is the separately launched disposable source-onboarding interface, not the current founder App. No production code changed. No real OAuth, provider, operator host, credentials/vault, installation-configuration file write, DB, capture, ingestion, activation or model call was used.

## ONB-01 — Successful selection returns to the same unchecked form without completion feedback

| Field | Assessment |
| --- | --- |
| Severity | Low: optional one-time operator journey, recoverable by inspecting generated files; no lost configuration or activated source is established |
| Abstraction | C journey completion / E state representation / G feedback / H trust |
| Affected user and journey | Consenting trial operator selects discovered Slack conversations and Notion pages, saves disabled configuration and needs to know what was saved and what happens next |
| Confidence | Confirmed native handler/service behavior with fictional typed discovery and an in-memory writer; actual filesystem persistence and browser post-submit behavior untested |
| Primary mechanism | Save-result acknowledgement is discarded; page renders discovery only, with no selected/saved-state projection |
| Location | `src/fyralis/app/trial_onboarding_http.py:114-135,171-205`; `src/fyralis/app/trial_onboarding.py:131-180`; native writer `src/fyralis/app/source_onboarding.py:129-171` |

**Intended experience:** the optional trial runbook tells the operator to select allowed resources, save configurations that remain `enabled:false`, review/activate protected copies separately, then stop the disposable service and tunnel (`docs/runbooks/slack-notion-source-trial-v1.md:84-95`). It does not specify a reusable settings editor or require rehydrating saved choices into an editable form. The newer company handoff explicitly says the onboarding web UI is not required (`docs/runbooks/company-slack-notion-handoff-v1.md:3-7`).

**Reasonable expected experience:** after a successful save, the operator receives an unambiguous completion cue identifying the saved resource subset and disabled state, or a clearly marked one-time completion view. This is a feedback expectation, not an invented requirement for mutable source configuration.

**Observed:** ONB-P01 uses the actual `TrialOnboardingWebApp.handle` and real `TrialOnboardingService.save_selection`/typed configuration builders. A valid discovered Slack subset and Notion page are accepted with303, and the actual service emits both exact selected-ID payloads with `enabled:false` into a memory-only writer. Following the native redirect with GET returns200 and HTML that is byte-for-byte identical to the pre-save page. All three checkbox instances are unchecked. Revisiting the page does the same. There is no success/selected-subset/path/next-step receipt in the response.

Submitting that now-unchecked form with an empty body yields the native plain400 `resource selection failed safely`; the previously captured disabled payloads remain. Explicitly selecting the original subset again succeeds303. This proves a positive save path and bounded correction, rather than only a rejection. It does not show that a different saved configuration can be edited safely.

**Producer → consumer → store trace:**

1. `POST /selection` checks operator cookie, exact Origin/content type and bounded form body, then calls `save_selection` (`trial_onboarding_http.py:114-135`).
2. The real service validates selected IDs through the native builders and calls `write_private_contract` for disabled installation configurations; its return value includes output paths (`trial_onboarding.py:135-180`; `source_onboarding.py:25-102`).
3. The HTTP handler ignores that save result and redirects to `/` without a success marker (`trial_onboarding_http.py:131-135`).
4. `snapshot()` returns only discovery inventories. It does not read saved configuration files or retain selected IDs (`trial_onboarding.py:131-133`).
5. `_home()` emits all discovered checkboxes without `checked` and no completion receipt (`trial_onboarding_http.py:171-205`).
6. The actual private writer is intentionally idempotent/write-once: an identical existing payload returns; different existing bytes raise `TrialOnboardingError` (`source_onboarding.py:151-155`). It is not a mutable settings store.

**User impact:** a successful setup looks like the original unsaved state. An operator may be unsure whether the selection worked, submit the now-empty form and encounter a generic failure, or try to change the subset even though the underlying writer deliberately rejects different bytes. The observed failure is completion/readback clarity. It is not evidence of unsaved selection, data loss, source access expansion, automatic capture or activation.

**Reproduction with isolated native boundaries:**

1. Run the audit script below; it seeds only the already-discovered boundary with typed fictional inventory.
2. Bootstrap a synthetic operator session through the real handler, then GET the native home HTML.
3. POST one discovered private Slack conversation and one Notion page with the correct synthetic session/Origin/content type.
4. Inspect the captured real builder outputs: exact selected IDs and `enabled:false`; status303 with Location `/`.
5. GET the redirected page and revisit. Compare exact HTML to before; every checkbox remains unchecked, no acknowledgement appears.
6. Submit an empty selection, observe400 and unchanged captured payloads. Explicitly submit the original subset again; observe303.

```sh
.venv/bin/python docs/audits/ux/2026-11-08-founder-journey/scripts/probe-onboarding-selection.py
```

**Evidence:** [rerunnable isolated probe](../scripts/probe-onboarding-selection.py), [statuses, captured typed payloads, parsed checkboxes and source hashes](../evidence/onboarding-selection-probe.json), [exact native before HTML](../evidence/onboarding-selection-before.native.html), [exact native after HTML](../evidence/onboarding-selection-after.native.html). The storage writer is the only replaced service boundary; its replacement captures payloads in memory and never touches the fake absolute output path. The real filesystem writer's idempotence/conflict rule is inspected in source, not executed by this probe. No HTTP listener or actual provider transport is involved.

**Recommended remediation:** communicate the successful one-time result: saved resource summary/output filenames, explicit disabled status and the next review/stop step. If the product deliberately keeps a one-shot flow, show completion rather than implying editable saved settings. Rehydrate checkboxes only if the UI also makes the immutable/write-once constraint clear; simply making them look editable could create a new mismatch.

**Tradeoffs and dependencies:** retain exact discovered-resource allowlists, private credential references, disabled installation state and safe different-bytes rejection. A useful completion projection must not imply source capture/ingestion has run or that configuration save grants execution authority. Supporting editable source selections would be a separate requirement and lifecycle, not an automatic consequence of this finding.

**Verification strategy:** use the real native handler/service/store in a disposable provider-free fixture: selected subset → save → visible exact disabled-state receipt → revisit; empty/wrong selection → actionable correction → success; identical retry idempotent; different-byte output conflict preserves prior file and explains next action. Actual private-file durability and browser/cookie behavior remain separate gates. External OAuth consent/discovery needs its own authorization and is unexecuted.

## Scope conclusion

ONB-P01 establishes the native response/readback mismatch through the implemented handler and service, while qualifying the one-shot intent and simulated storage boundary. It does not establish an underlying persistence defect. The narrow acceptance gap is whether the operator can recognize successful completion without leaving the page to inspect files. The primary audit may retain this as an optional-operator finding rather than inflating the main founder-product defect count.
