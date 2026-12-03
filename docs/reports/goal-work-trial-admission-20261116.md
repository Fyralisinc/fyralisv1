# Scoped synthetic trial admission — 2026-11-16

Requirement: use source-bound native proof of the proposed synthetic lifecycle for trial admission,
without making it depend on the complete regression suite. Proof must remain separate from exact
spending authority; invalid evidence must stop before construction and at each native phase.

## Implementation and proof

Added `scripts/goal_work_trial_admission.py` and its focused test module. The consumer verifies the
original successful native receipts, every original source hash, required scenario branches and
fresh admission controls. Only those two new admission files may be absent from the original
manifest; any changed original source, missing required case or unqualified addition is denied.
The scoped receipt is explicitly synthetic-only and fails the full-regression proof consumer.

The actual measured admission check takes 0.13 seconds. The unchanged 58 native critical cases
and 21 source/context cases are reused, including complete unsuccessful-attempt reassessment,
both factual branches, final 32/39-source handoffs, ownership holds and canonical closure/cold read.
Nineteen fresh admission controls pass missing/failed/stale/foreign/wrong-scope/tampered evidence,
invalid native receipts, separate authority and immediate phase rechecking. The existing native
business driver is unchanged; a small scoped admission wrapper calls that same driver.

Only the current synthetic artifact entry, transport callbacks and terminal finalizer now consume
this scenario profile. All general company-host and old full-regression consumers remain unchanged.
The original prepared entry/proposal/receipt snapshots are preserved under `before-scoped-admission`.
No schema, migration, business-runtime, frontend, compatibility flag or second executor was added.
The current trial's accidental dependency on all 422 regression cases was removed; the full suite
and its admission profile were preserved for their existing consumers.

Actual current-entry controls pass 32 cases covering physical/input bounds, constructor/contact
authority and exact blue/copper Bob approval. Fresh provider-free native preparation passes Goal/
Ask admission, exact native limits and cold read; its database is retired. Actual installed-CLI
plain/MCP loopback preflight passes with two fake responses, zero provider/company contacts,
network refusal and original credential preservation. The actual paid entry rejects missing
spending authority before construction after scoped proof and preflight pass.

Evidence: `artifacts/goal-work-limit-trial-20261116/scoped-native/proof.json`, its `controls/`
receipts, `scoped-entry-controls.xml`, `cli-current/preflight.json`, `preparation.json` and
`scoped-unapproved-entry.json`. The original full-entry rejection and red missing scoped-consumer
test remain preserved; passing source-bound controls resolve that admission gap.

## Actual-model trial

The user's repeated "go for it" approved the exact fresh 40 physical requests / 1,500 seconds /
32 tools, gpt-6.1-sol/medium, 120s/contact, 20MB/4M input units. The trial is now **closed after its
first unresolved failure**, using 17 known requests, zero unknowns, eight tools and 469.798274
seconds including finalization. Unused 23 requests, 24 tools and all remaining execution capacity
are closed. No retry, allowance refill or model continuation occurred.

Actual-model proof reached native Ask admission, unmet assessment, Next, authored/compiled Work,
exact Bob approval, one confirmed blue write, independent full-cohort verification and Outcome/
fresh reassessment. Failures remained 18/100 and the Goal correctly stayed open. The second Next
made a valid Search request; native Search completed. Its following local provider turn failed
before physical request 18 was created, surfaced as `provider_call_failed`/`WorkConflict`.

The configured absolute CLI executable pin and scoped source proof still pass. The generic native
failure record does not retain the underlying exception; an exact local root-cause claim is not
yet justified. The captured provider response was HTTP 200 with settled usage, not a failed model
response. `captured-failure.json` and the original native/model receipts identify the boundary.
The next smallest missing proof is an offline replay of this exact Search-result → following
provider-turn preparation, preserving the held case and making no model requests. Scripted native
lifecycle proof and a simple CLI loopback preflight did not establish this exact continuation.
No speculative source patch was made after the stop.

The complete actual-model Goal loop remains unverified: no copper Work or second approval,
0/100 measurement, canonical closure or terminal cold read occurred. Neither scoped admission
success nor the first completed Work is reported as business achievement. Company accounts
remain disconnected, frontend deferred, old closed pools and the older held unknown untouched.

## Cleanup and preservation

`cleanup.json` confirms all 44 baseline database identities, original credentials and protected
old ledgers/dispositions are unchanged. Both native preparation databases retired. One new owned
unfinished database, `fyralis_goal_case_61a2597e05f0`/OID 668726028, remains with zero clients for
this exact failure's native diagnosis; its pursuit needs attention and its Goal remains active
at 18/100. Original model/tool/
native bundles and the source-bound scoped proof are retained. No private model home remains;
all transports are closed, all new usage settled, and the task-owned awake assertion is stopped.
Free disk: 12.63 GiB. No schema/configuration/frontend or additional runtime cleanup was introduced.
Broader autonomous and production claims remain unverified.
