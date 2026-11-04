# Accepted-draft failure and 264-second host cost: causal investigation

## Findings

Both failures reproduce without a model using the exact 713-file failed runtime and recorded
Alpen choices. This is not a missing merge: every current file in that runtime manifest still
matches the tested frozen candidate. No application implementation, frozen file, schema,
migration, provider policy or allowance was changed during this investigation.

The finalization failure is a protocol defect. The host identifies an accepted proposal by a
hash of the proposal **and the complete read context**. A subsequent permitted read adds one
original to that context. Finalization silently recalculates the hash, then rejects the original
acknowledgement. The proposed changes and selected State are unchanged.

The latency has several specific causes, led by an identity-reference query doing global
visibility work before local selection, plus reuse eligibility rejecting otherwise extendable
contexts. The existing optimizations run on some transitions; these particular transitions
fall outside their eligibility. No claim that fixing one query establishes the 45-second bound.

## Correction to the preceding live report

The earlier report incorrectly said there were no native tools between accepted amendment and
final acknowledgement. The raw observer recorded **ten** tools. Tool 9 accepted the amendment at
461.482s; tool 10 read another original from 483.324s to 486.861s. The total 264.361s host-work
calculation already includes tool 10; the narrative and per-phase read listing omitted it.

That tenth tool read `h_54eab197368b363988c894e5`: the engineering Slack message allocating
security-audit findings, including strata-common, and prioritizing high/critical work. It was a
permitted original read. The host returned the source text, without a refreshed draft status or
replacement digest. The author subsequently returned its last accepted digest exactly.

## 1. Exact digest cause

The recorded native tool replay reproduced the accepted digest byte for byte:

`7ddeefcd31a9e47373e5d6c7202697428ffc2728dd5e35ad61fffdba357e2d38`

The read-only terminal reconstruction produces:

`a1ec3086b42921319f012ba442688bc9dd6d7a0ca75ba8faf7dd71c2dcac7d26`

The **only changed path is `/context/evidence`**, growing from 48 to 49 records. Payload,
trigger order, Objects, Goals, authority fields and all 64 selected State entries are identical.
A separate actual final-read probe verifies exact fresh/extended context equality and confirms
the pre-read cold context equals the accepted context. This is not a tuple-order or stale-cache
explanation, and no new canonical knowledge was written by that read.

Affected path:

- `EvidenceNavigation.read` calls `_BatchSession.read_evidence_contents`, which acquires a
  referenced original and advances the current read context.
- `StateChangeReview.stage` hashes `{payload, context: request.model_dump(...)}`.
- `StateReviewSession.finalize` copies the core, **refreshes it first**, then calls `finish` with
  the author's earlier digest. The refresh changes the expected digest before comparison.
- Native finalization runs after the author process returns. The resulting generic `ValueError`
  becomes a retryable unpublished batch, rather than actionable feedback in the active contact.
- The settled draft reader only exposes pending recovery; ordinary reads do not tell the author
  that this acknowledgement became unusable. An empty amendment can revalidate, but this hidden
  protocol obligation was not communicated at the read boundary.

Deepest cause: an immutable decision acknowledgement and a changing observation view share one
identity. Reading more is treated as changing the proposal. The final hash mismatch itself does
not establish that the newly read information invalidates any proposed change. This is separate
from the fresh source/authority/admission checks still required at actual publication.

Proof: `artifacts/alpen-digest-latency-investigation-20261028/finalization-witness.json`,
`digest-input-00.json`, `digest-input-final.json`, and `context-parity-probe.json`.

## 2. Where host time actually goes

The original live measurement remains 264.361s non-LLM host work, out of 498.131s elapsed. A
provider-forbidden reconstruction executes all ten recorded native calls in the isolated copy
and reproduces their behavior and comparable costs. Its observed sequence takes 267.813s, with
15,426 SQL executions. The reconstruction is a diagnostic replay, not new model-quality proof.

| Measured work in reconstruction | Cost | Cause |
|---|---:|---|
| Identity-reference hydration query | 106 executions / 99.759s SQL | Visibility evaluated across tenant references before joining the small requested family. |
| Full State preparation | 4 calls / 84.647s | Initial preparation plus an avoidable lookup rebuild and two post-identity rebuilds. |
| First stage / amendment | 61.781s / 65.449s | Each applies all 30 identity sources and then prepares full State; first stage eventually rejects a cheap handle typo. |
| Initial native context | 52.728s inside the startup envelope | Thirty source identity orientations plus initial State; live startup including other work was 59.457s. |
| Two Searches | 17.468s / 16.447s | Actual retrieval plus incremental State discovery/projection; these paths do use reuse. |
| Canonical stamps | 26 calls / 8.695s | Real overhead, but not the main approximately 100-second query. |

Rows include nested work and must not be added together. SQL durations for parallel Search
workers can also exceed their wall-clock window. There was no successful publication writer in
the live attempt; completing that writer would add work rather than rescue the timing result.

### 2a. Identity SQL scopes too late

`IdentityContextReader.read` hydrates native references for each candidate page. Its recursive
family is bounded, but joining it does not force the planner to restrict references before
calling `identity_visible` and `identity_reference_visible`. The actual plan scans all **3,214**
tenant references with those nested visibility functions, then hash-joins the requested family.
Returning zero or one row therefore still costs approximately one second. The 30-source startup
and each identity rehearsal repeat this operation.

A server-read-only counterfactual materializes the existing family/reference selection **before**
running the **unchanged** authority predicates. For a real owner with a reference, exact output
is one identical row: current plan 946.723ms execution versus 0.833ms scoped execution. Client
wall times under concurrent read-only load were 1.560s and 0.001315s. A separate no-reference owner
also has identical empty results, 942.017ms versus 0.453ms execution. These are local query
witnesses, not a qualified replacement or whole-flow speed result.

This is wasted candidate work, not justification to cache permission decisions or remove them.
Proof: `reference-scope-probe.json` and `reference-scope-probe-empty-owner.json`, including plans.

### 2b. An accounting field defeats actual lookup extension

The first Object lookup changes exactly `context`, `direct_state_object_ids` and
`state_read_selections`. Within context, only `resolved_objects` and `budget_report` change.
`advance_identity_context` permits the Object additions but compares the remaining context
exactly. The changed delivery-budget receipt therefore makes it return `None`, forcing a
21.407s full preparation. This is an actual lookup/bootstrap producer, not the manually formed
root addition used in the earlier 21.0-to-8.2-second scale comparison.

The dependency is too broad: delivery accounting is being used to classify State preparation
reuse. Correctness still requires the current receipt and limits; reusing unchanged raw State
does not require pretending the receipt stayed unchanged.

### 2c. Mixed identity decisions miss the existing safe creation route

The actual proposal has two creates—Alpen repository and Obscura—and one match to existing
strata-common. `_admit_atomic_native` supplies `created_object_ids` only if **every** proposal is
a create. The match makes that test false. Normal advancement then rejects the post-identity
snapshot/rehydrated Search changes, and the creation-specific revalidation route is never tried.
Both staging attempts consequently rebuild State: 21.778s and 20.994s cold preparation.

Eligibility is based on the spelling of the whole action list instead of the actual fenced
effects and the existing current-target/metadata checks. Pure-create and already-bound match
tests do not exercise this combined transition. The existing creation route itself still needs
to prove exact fresh equivalence for this mixed case before any eligibility expansion.

### 2d. Cheap reference failure is checked after costly rehearsal

The rejected reference was `h_80cd776aa594476dd7695e3`; the issued handle was
`h_80cd776aa594476dd7695e3e`. This was one missing final character, not unavailable company data.
The correct token was present in supplied material. The model removed that reference and narrowed
the affected statement during its accepted amendment.

`StateReviewSession._stage` invokes canonical rehearsal before `StateChangeReview.stage` runs its
cheap normalization. `_admit_atomic_native` applies identity and prepares State before its own
`question_review.normalize` checks Evidence membership. Thus a known-invalid Evidence token
spends 61.781s before rejection. Schema validation catches malformed JSON cheaply; a valid string
containing an unissued token passes that earlier check. Existing cheap checks should run before
rehearsal, with actionable exact issued-reference feedback; canonical checks must remain afterward.

## 3. Why the audits missed these defects

These are specific missing test contracts, not evidence that the optimizations disappeared:

1. **The digest test blessed containment, not the native interaction.**
   `test_failed_stale_finalize_keeps_original_digest_available_for_explicit_revalidation` expects
   finalization failure after context changes and manually calls an amendment afterward. Actual
   native finalization happens outside the completed model contact. The composed gate finalizes
   immediately after the last accepted stage, so it misses a permitted later read.
2. **The scale fixture made State large while identity-reference work stayed small.** Its
   identity hydration does not contain the actual 3,214-reference visibility workload. Counters
   showed how many preparations happened, not the row population evaluated inside this query.
3. **The reuse witness did not use this lookup producer.** The controlled actual-data extension
   formed added roots without the changed bootstrap delivery-budget receipt. Actual Search
   extension is also a different path. Consequently its exact parity does not qualify a lookup
   that reboots context and changes accounting.
4. **Action combinations were missing.** The large native fixture uses two creates; separate
   match modes do not combine those creates with a new match that advances bindings. It therefore
   reaches the fast branch the actual proposal cannot use.
5. **Some measurements were printed, not gated.** The composed gate records SQL counts and
   `publication_seconds`, but does not assert their total bound. It asserts higher-level cold/
   nomination/revalidation counts. One expensive allowed call can pass. The original reports
   explicitly left whole-live 45s unqualified, but those component closures were still insufficient
   for the user's complete-operation requirement.
6. **The diagnostic closeout missed a recorded event.** The tenth source read was present in raw
   timings and included in the total, but absent from the narrative. That hid the immediate digest
   trigger. Investigation must reconcile every tool ordinal and all time windows before assigning
   a host/model cause.

Earlier scope-before-expensive-projection and correction-path lessons existed. Applying them only
to the previously slow lexical function and Goal-reference errors missed this identity reader
and Evidence-reference path. More unrelated tests would not close these specific gaps.

## 4. Smallest corrective direction and decisive proof

No application fixes were authorized or made by this investigation. The smallest evidenced work is:

1. Separate acknowledgement of the exact accepted proposal from the current read/admission view.
   Validate the acknowledgement without silently replacing its identity; retain fresh current
   rights and the actual atomic writer. A read alone must not require resubmitting unchanged work.
   Do not restore an LLM reviewer or introduce another repair worker.
2. Scope the existing native-reference SQL before executing the same visibility predicates.
   Prove positive/negative/reference-merge/current-rights/cutoff results and bounded evaluated rows.
3. Extend the existing raw preparation using the actual governing scope and fenced effects.
   Preserve current budget accounting; exercise actual lookup/bootstrap accounting changes and
   mixed create-plus-match. Keep authority, old-member exactness, rollback and current metadata
   checks. Do not introduce a second cache or authority shortcut.
4. Run existing cheap Evidence membership validation before canonical rehearsal. Prove that the
   truncated handle receives useful correction and the corrected proposal publishes, preserving
   its other decisions, through the actual native boundary.
5. Make one recorded-real-data provider-free gate join all ten tool calls, late read, finalization,
   publication and cold replay. Gate phase latency, total work and SQL evaluated rows, with exact
   fresh/reused results and fault/current-rights controls. Run paid qualification only after that
   gate passes and with fresh explicit authority. No assertion here that these changes already
   satisfy 45s or prove production reliability.

Requirement → affected paths → proof → remaining gap: acknowledged draft identity is traced through
stage/amend/read/finalize and its rejection reproduces exactly; query scope is traced through the
identity reader with identical-row plan experiments; context reuse is traced through actual
lookup and mixed identity admission with recorded fallbacks. Fix implementation, successful
publication/replay after those fixes and the complete 45-second bound remain unverified.

## Custody and limitations

The disposable copy is `fyralis_diagnosis_6b3c64af990a4c41`, OID592931938, from stopped
`fyralis_subject_alpen_a3d31c9501424720`, OID590918131. Original/frozen/paused runs were not resumed;
no actual model subprocess or company transport was invoked. The diagnostic uses unchanged frozen
application source with observer wrappers, actual native MCP calls and recorded decisions. It
does not exercise paid allowance accounting. Its provider effort metadata defaulted to medium,
without a model call; the semantic config, routes, handles and accepted digest are the live ones.

The ten-tool replay initially ended in a diagnostic harness bookkeeping error: the last source
read overwrote the variable holding the accepted packet. All ten tools had completed, and the
accepted digest already matched the live one. That failure is preserved in `reconstruction.json`.
The terminal behavior was then reconstructed read-only from exact canonical member order and
accepted input. An initial reconstruction using caller rather than canonical trigger order is
preserved separately and excluded from conclusions. The final original-read probe confirms exact
fresh/extended equality. These helper corrections do not change application source or qualify a
new whole native successful flow.

`protected-preservation.json`, `company-execution.json` and `database-closeout.json` record fresh
protected comparisons, empty execution tables, compact custody, exact OID/zero-client retirement,
final database absence and free space. All model/tool/context/SQL/failure receipts remain; no full
database backup was created for retirement. No owned diagnostic copy is retained after closeout.

Only investigative scripts/receipts, this report and meaningful Current/Journey/Learnings records
change. Earlier failed evidence remains preserved. No architectural choice was implemented and
no deferral agreement was made, so Decisions/TODO require no change.
