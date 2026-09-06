# Explicit handoff live qualification — 2026-09-06

The handoff implementation passed201 focused controls but did not qualify in the live story.
B6 Assimilation retained the original stale January31 dependency. The new reviewer supplied all
three requirement fields yet marked that unchanged claim compatible by interpreting it as historical.
No repair or re-review ran. B6 committed with the old dependency version intact, violating the frozen
criterion requiring explicit historical scoping or closure of superseded current dependencies.

## Execution and evidence

- Core/runner commit: `62e1541a0ada31ea540664fa3d5cce66ea9c18ab`.
- Runtime digest: `33dc8ac93d3efdfe14a2211b2700de4fff26a6ef8d81f97c4ed999050f24eb33`.
- State-only prompt53/protocol35; sol medium,180s,zero retries.
- Exact-byte restore preflight:
  `artifacts/evaluation/changing-company-story-v2/coherence-preflight-20260906T161743Z`.
  B5 restored exactly; zero calls; named preflight DB removed.
- Live:
  `artifacts/evaluation/changing-company-story-v2/coherence-live-20260906T161823Z`.
- Preserved database: `fyralis_coherence_1dc4675ad730`.
- Final dump:504752bytes, SHA256
  `b83e09275febd328c05e37b971fd5ed812fe77f619f98c5b8e6ee1ddca4a5007`.
- B6 dump SHA256:
  `3402ccd8758d46aa0911082ed8ae6dd523d1dc29e1bfb7d7ea6d1f3080ca4c53`.

Six physical calls completed,43 inherited plus6=49 against128; no timeout or retry. B1–B5 calls were
not repeated. Source45-file manifest, previous attempt31-file manifest and current39-file manifest
verified unchanged. Versioned adjudications/archive listings appended under a new v2 manifest.
Both dump archives list successfully. Native cursor122 and six complete width20 batches are
operational evidence only: B6 is semantically failed, so the original passed B5 dump remains the
safe origin for any later authorized repair attempt.

## What happened

Call1 Reconciliation corrected A's January duration to five days without reopening approval.
Call2 Assimilation updated Orbit's accepted public target to February14 conditional on acceptance
tests, added public notification State and continued two inquiries. It kept Project dependency
entry `olste_dfdea0b335fc951dca9344d54e6ac5c7` unchanged.

Call3 coherence review returned compatible for all three selected entries. For the dependency:
`change_required` was `none`; `preserve_supported` described an attributed historical dependency;
`uncertainty` said the same dependency for February14 was not established. The reason treated the
specifically dated January31 deployment as sufficient historical scope.

The actual retained statement still says Project AAAAAA "depends on Vendor Lyra's gateway for
Customer Orbit's January 31 deployment." Its dimension is Approved delivery dependency, lifecycle
continuous, and version `olstev_f3ca020666bfee3f856fca52d5278cc4` is unchanged. The review's historical
interpretation was never expressed as a State revision. Structural checks cannot distinguish this
semantic mistake from a correct compatible assessment, so the proposal committed.

Calls4–5 answered Q6-history using real Search and newly discovered original correction Evidence;
call6 answered Q6-current. Both correctly covered five days versus the former three, wrong start
timestamp, granted approval and public conditional February14 target. Mechanical Q6 controls and
call-free answer replay passed. Those answers did not mention or repair the stale dependency.

There was no new Learning provider call, so the before-Learning review hook did not fire. Q6 calls
were already dispatched when the semantic failure was observed; an explicit stop was written and
consumed at the B6 checkpoint, with no B7/B8 execution. The original receipt retains this operator
semantic-stop failure, and separate semantic-adjudication-v1 records the diagnosis. No second attempt.

## Interpretation and remaining work

This is a false compatible judgment at the first review, not inconsistent repair instructions:
the new handoff never ran live. Generalized instructions differ from the preceding attempt, but
one stochastic comparison does not establish which wording caused the changed verdict. Do not
claim the structured fields alone solve semantic coherence.

The next semantic boundary is the meaning actually retained in State: a past date or authentic
source is not by itself an explicit historical revision of a current claim. Review must distinguish
already historical observations from superseded current meaning, and cannot substitute its own
historical reading for a needed State change. That distinction must also preserve valid dated
historical facts and permit evidenced removal; no date-keyword auto-rewrite rule is justified.

Implementation lifecycle remains as recorded in coherence-handoff report: explicit fields and prior
findings added, reason-only current handoff superseded, historical decoding preserved, no tables,
registry changes, selectors or extra retries. This turn removed only the preflight clone. Live/source
DBs, dumps, cursors, failed receipts and original main remain preserved. Journey, TODO and learnings
record the failed qualification; DEC285 remains the accepted handoff contract, without a live-quality
claim. Full story, Learning recovery, B7/B8 and production remain unqualified.
