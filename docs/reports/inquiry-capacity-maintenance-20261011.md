# Inquiry capacity and backlog maintenance

The current checkout now defaults to **1,000 open inquiries**, shared by ordinary
Assimilation/Goal Gap and Learning. Learning can see relevant cases after the old
100-row cutoff, rotates its existing 16-case resumption shortlist using durable
issuance history, and explicitly considers supported local answers or defeated
premises before extending a question. Complete-record citation no longer silently
selects every observation owned by the same company/Object.

This is an implemented, provider-free candidate. No live model was called, no
company database was migrated or cleaned up, and no paused worker was resumed.
The historical 100-case review remains advisory. Its 76 recommended research cases
are not a newly published pool, and the saved v38 Alpen accounts have not been retried.

## Requirement → paths → executed proof → gaps

| Requirement | Affected paths | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| Shared 1,000 default | SemanticExecutionConfig → ordinary runtime/Goal Gap writer; both Learning canonical-effect calls | Default and explicit older configuration; native publication of inquiry101; actual 1,000-case pool, capacity wait, supported closure, restart/publication recovery and zero-call replay | No deployed/long-running company operation. Explicit saved configurations retain their own values. |
| Relevant cases remain visible beyond100 | Frontier question index and resumable query → discovery validation/seed issuance | A later relevant question after100 unrelated cases is issued, corrected and resolved through actual native MCP and canonical store; all101 titles are delivered | New-State/Object relevance still bounds eligibility; this is not exhaustive semantic recall. |
| Fair bounded review opportunities | Existing learning_batches.model_request → least-recently-issued ordering, before authorized/relevant16-case selection |32 same-subject cases rotate across two discovery passes and restart; all remain open and no seed is fabricated | Issuance is not semantic review. The model may select no question. Future passes still require normal eligible State/work. |
| Model chooses research scope | incomplete_learning_reads → native provider feedback/host submission; native and shared prompts | Native complete-record read → invalid-assessment feedback → explicit correction → local settlement with omitted neighboring history, no owner-history request, and fresh replay | No new live-model latency/quality measurement; omitted records cannot prove absence. |
| Explicit selected reads remain complete | Existing source/history requests, cursors, complete material delivery and saved-context authorization | Unfinished history returns exact continuation without spending correction; actual MCP continuation completes and submits; full multi-page history/source paging, pause/resume and access controls pass | Existing transport/session allowances remain unchanged. |
| Useful uncertainty and authority survive | Existing novelty/reuse, resolve/reject/keep-open, assessment, support/access, writer and journals | Supported local settlement, unresolved resumption, duplicate/reuse controls, revocation, interrupted commit recovery, worker capacity stop/recovery and historicalv36/v37/v38 resumption pass | Autonomous selection and backlog quality still need a separately bounded fresh live gate. |

The common default lives in `semantic_loop/types.py`; Learning uses it rather than
two independent hard-coded100 values. Ordinary runtime and Goal Gap already consume
SemanticExecutionConfig, so their writer/control paths require no extra policy layer.
Saved explicit100 configurations still deserialize as100. The tenant lock and final
transactional capacity check remain authoritative.

The old SQL selected the oldest100 inquiries **before** relevance/access filtering,
then supplied at most16. Removing that prefilter prevents unrelated cases from hiding
a later relevant one. The question-title index also has no100-row/schema ceiling.
Fair ordering is derived from existing scoped discovery requests, with never-issued
cases first; no cursor table, maintenance daemon or research quota is added.
Discovery and hypothesis guidance check later corrections/answers, preserve genuinely
unresolved clues and distinguish routine task acceptance from research value. Code
does not score materiality, infer duplicates or close questions because they are old.

The live v38 counterexample confused omitted *records* in a bounded history group
with incomplete delivered *record bodies*. Remove its citation-triggered whole-owner
read demand. Explicitly started histories and requested/source scopes still require
complete paging. Full material reads, exact quotes, current support/access and all
learned-State admission controls remain. The native provider's obsolete matching
instruction was also removed; an assembled-prompt regression covers that consumer.

## Proof accounting and preserved failures

The affected suite passes124 cases. The final native prompt/client suite passes11,
overlapping five earlier cases, giving130 distinct affected successes. Additional
ordinary/Goal Gap/document-authority/replay tests pass98 of99. **228 distinct cases
pass; one unrelated existing retrieval test fails.** Lint, format, three-owned-module
strict typing, contract snapshots and migration application/replay pass.

The broader failure is
`test_runtime_loop.py::test_object_state_activates_precise_search_and_old_new_evidence_synthesis`:
bootstrap already includes the old legal-review Evidence where the fixture expects
it absent. A copied runtime with exact pre-change types/Scientific Learning bytes
and verified module origins reproduces the same assertion. This test uses
ScriptedProvider, not the changed native Learning prompt. Preserve both failures;
this change does not claim a completely green checkout or fix that separate retrieval issue.

Four new regressions all fail against the original code, exposing default100,
late-case starvation, repeated shortlist issuance and the implicit whole-history
demand. The first post-fix run preserves three test-side failures: the initial
fairness fixture tried to add the same State dimensions twice; a capacity assertion
still expected99 rather than999; and a mock still assumed citation automatically
started history. Correct the fixtures to two valid review windows and an explicit
started history cursor, then execute the successful suites above. A diagnostic
copy initially attempted to restore an uncaptured provider file; it failed before
any test/model invocation and is recorded separately.

See [test inventory](artifacts/inquiry-capacity-maintenance-20261011/test-inventory.json)
and [verification receipt](artifacts/inquiry-capacity-maintenance-20261011/verification.json).
Logs preserve the original failures and all executed suites. None of these scripted
results establish improved autonomous judgment, lower error incidence, lower live
cost or production reliability.

## Replacement and cleanup

New work uses scientific-learningv39/prompt51. Forward migration080 extends only
the contract allowlist; the manifest now has124 migrations. Wirev6, SQL shapes,
Evidence/State stores, inquiry lifecycle, worker cadence, tool/session allowances,
learned-State warrant, configuration surface, UI and dependencies remain intact.
Historicalv36/v37/v38 requests, paused contexts, receipts, failed bundles and
migrations remain supported evidence, with no rewriting or alternate writer.

Removed now: both Learning hard-coded100 caps, oldest/title100 SQL cutoffs, the
100-title schema ceiling, implicit citation-triggered owner read, unused output
argument to the read-gap helper, and stale native read-demand guidance.
Added: shared default, fair issuance query, focused gates, allowlist migration,
snapshot updates and versioned plan/report/proof. No temporary compatibility lane
or agreed cleanup deferral exists. Current/journey, the material decision and reusable
lesson change; TODO has no meaningful status change. Production migration,
canonical cleanup and fresh live qualification are unexecuted boundaries.
