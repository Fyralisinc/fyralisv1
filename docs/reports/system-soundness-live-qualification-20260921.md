# Soundness live qualification — 2026-09-21

## Verdict

**Failed bounded live completion.** The first selected seven-record batch timed out twice at600 seconds. Neither attempt published State or Goals. The remaining two batches were deliberately not advanced past this failed canary; completed-result zero-call replay and final semantic quality remain unqualified.

This is not a passing three-batch recovery. It does demonstrate same-session continuation, preserved interruption history, cross-receipt durable call accounting and actionable Goal correction before draft freeze. The original Alpen database and monitor remain paused.

## Frozen experiment

- Source: `fyralis_alpen_20260920_run5`; original groups21,34,39,23 Evidence records total.
- First clone: `fyralis_alpen_soundness_20260921_01`; failed clone preserved.
- Continuation clone: `fyralis_alpen_soundness_20260921_02`; preserves the same preflight, batch membership, semantic run ID and accepted identity/Search checkpoint.
- Registered migrations applied only to the clone, including workflow007. Frozen source/migration hashes verified at closeout.
- Native v93, GPT-5.6-sol medium,600-second timeout, bootstrap40000, rendered guard300000. No model downgrade, scope reduction, timeout widening or automatic bulk resume.
- One nine-call preflight; exactly two physical calls reserved/spent. Preflight SHA256: `3fcdf313e22bba833ee3372edb3648fe7a540c6ee318dc4609283163cd88e9f2`.
- Private evidence directory: `/Users/rachinkalakheti/fyralis-company-trial-alpen/soundness-live-20260921-01`; see `scope.json`, `origins.json`, `semantic-expectations.json`, `runtime-sha256.json`, both failed call bundles and `closeout.json`.

## What happened

Attempt1 corrected five identity errors before accepting the complete prefix. These included ambiguous repeated titles, unmatched quotes, an incorrectly copied target ID and incomplete novelty checking. The model searched original Evidence about operator-plan acceptance and Morpho follow-up, then staged ten changes. Review remained unsettled at the deadline.

Attempt2 restored the accepted prefix without repeating those identity rejections. It performed Search and an inquiry lookup. Goal staging rejected an unsupported grounded-object link with `goal_object_not_grounded`; the model removed the unsupported link and successfully staged its proposal. It began revising existing State but again did not settle the review before the deadline. No host admission requirement was bypassed and no terminal semantic success was fabricated.

The first draft contained an inferred operator-alignment Goal and a declared Morpho follow-up Goal. These were proposals, not saved Goals, and must not be counted as company understanding. Full final-claim entailment was not evaluated because neither attempt produced a final admitted result.

## Observed review overhead

| Attempt | Proposed changes | Review items | Distinct prior State entries | Serialized last review packet |
| --- | ---: | ---: | ---: | ---: |
| 1 | 10 | 70 | 7 | 155,599 characters |
| 2 | 10 | 75 | 10 | 153,109 characters |

A prior entry appears up to ten times because review items are generated per proposed-change/prior-entry pair. The first packet has70 such pairs from ten changes and seven entries. These are not70 distinct historical facts. Repeated full statements and Evidence substantially enlarge review responses. This is an evidenced source of overhead, not an isolated proof that it alone caused either timeout. Source interpretation, first-attempt identity repair, Search and model generation also consumed time.

Before another live attempt, examine grouping repeated entry content while preserving every required comparison and explicit model judgment. Do not automatically acknowledge comparisons, trim source meaning, skip review or weaken admission merely to obtain a passing result. No runtime optimization was implemented in this qualification turn.

## Durable verification

Read-only closeout queries establish:

- Original and both clones retain566 State versions and zero Goal versions. No new State or Goal publication occurred.
- Both clones have2941 Objects versus2937 in the original: four identity Objects were accepted as durable checkpoints. The retry did not create more. Their semantic uniqueness was not fully adjudicated, so this is not broad duplicate-avoidance proof.
- The target batch remains `retryable`, attempt1, with no terminal semantic outcome. The continuation archives the first `CodexCliTimeout` attempt record and preserves its run ID.
- All23 selected reassessment routes remain pending; only the first seven-record group was attempted. No target route is falsely marked published.
- Reservations are1/9 in the preserved first clone and2/9 in the continuation clone. Changing receipt files and cloning the checkpoint did not reset this allowance.
- Exact completed-result replay was not run: no completed target exists. The prepared replay script remains unused and is not a proof artifact.

Both physical calls timed out before their final usage event, so reported input/cached/output totals are unknown. Initial rendered-prompt estimates must not be presented as total billed tokens. Failed calls still consume two durable call units.

## Lifecycle

Added a qualification plan, private immutable runtime/preflight/call/failure/closeout artifacts, this report, and dated current/journey records. Only isolated clone databases were migrated or written. No runtime, prompt, production schema, original database, automation, default or model-setting change. No historical artifact was replaced or deleted. The failed first clone and continuation clone remain available for diagnosis.

Reusable lesson added to learnings: pairwise review counts can conceal repeated prior entries. Decisions and TODO records were not changed: there is no new architectural decision or user-agreed postponement. This qualification ends at its failed canary boundary; it does not close historical recovery or authorize broad processing.
