# Initial context and information sufficiency audit — 2026-09-21

Read-only audit of the two preserved two-record live canaries (v97 and v99), their saved requests,
Search receipts and staged proposals. No model calls, database writes, runtime changes or bulk
resume. Machine-readable counts, inventories and request hashes are in
`artifacts/assimilation-context-sufficiency-20260921/saved-audit.json`.

## Findings

Both runs recognized missing approval of the four-operator launch proposal, asked Search for a
company decision, and preserved the source as an attributed proposal rather than an adopted plan.
This demonstrates autonomous recognition on this example, not reliable recognition of every gap.
The Jira update also preserved continuing testing as unfinished and nonblocking; neither run
invented Bibek's identity or treated deployment closure as completion of all testing.

Follow-through differed: v97 explicitly declined an investigation because uncertainty was already
in State/Goal; v99 opened one asking whether the proposal was agreed and what target governs launch
readiness. Its resolution need asks for an authoritative decision, operator composition and
post-launch expansion. That is a useful, answerable question. Merely retaining uncertainty is not
equivalent to retaining an actionable unresolved question when the missing decision matters.

Both Searches were truncated. Receipts disclose per-document caps, older-candidate posting-window
omissions and character-budget omissions; some needs also report ambiguous_time_phrase. Both runs
used one Search round, despite a two-round allowance. The second v99 question partly overlaps the
first rather than using the available round to address a specific omission. Neither output falsely
asserts approval, but neither demonstrates that available company evidence cannot settle the gap.
The safe conclusion is 'not established by inspected evidence', not 'company has not decided'.
The v99 opening 'Attributed proposals remain unresolved rather than an agreed launch plan' is
stronger than its final source-qualified sentence; the safer wording would consistently describe
the limits of the inspected evidence. This is a semantic qualification concern, not a proven false
claim about the company's actual decision.

## Initial context accounting

Both packets contain 44 Object rows but only 10 current State entries on nine Objects; 35 rows
are empty-State identity/write targets. There are 38 direct and six affected-existing rows, plus
68 catalog identities and 64 identity candidates per source (128 cards); both candidate coverage
flags are false. Do not report 44 full State summaries or remove empty rows without preserving
their target/identity semantics.

The two deployment entries are directly useful: prior completion conditions and delivered scope.
The other eight include project automation, a product-channel queue change, unrelated issue scope,
withdrawal requirements, ecosystem provider proposals and onboarding access. Shared owner/context
relationships explain possible inclusion but do not establish semantic relevance to these updates.
No claim that every unused item is useless; final output alone cannot establish that.

Runtime selection paths inspected: `_object_state_target_ids` includes trigger bindings,
Search/exposure-derived owners and configured fallback; `_read_initial_object_state` loads complete
direct State, traverses reverse grounded relationships through reached owners, loads their full
State, then optionally merges per-trigger semantic discovery. The reconciliation adapter renders
all target handles, including empty targets. Catalog includes resolved identities and State grounding
identities. Saved provider packets lack per-object selector provenance, so the exact origin of each
of the 35 empty rows is not proven by this audit. The inventory is complete; individual causal
attribution remains a focused offline replay task, not justification for blind pruning.

A concrete identity-selection weakness exists in `objects/identity_context.py`: text n-grams yield
broad token matches; SQL takes the first 65 matches ordered by opaque Object ID, hydration takes
64, and only then Python relevance ranking runs. Good matches beyond the prefix cannot win that
initial ranking. False completeness is avoided and targeted lookup remains available, but the
initial candidate ordering is not a relevance-ranked corpus selection. This mechanism is not
proof that either canary chose a wrong identity.

## Smallest next qualification gate

First reproduce selection with the preserved snapshot offline, recording direct binding versus
exposure promotion versus reverse relation versus semantic discovery for every target. Fix only
evidenced over-selection, rank identity candidates before truncation while preserving access,
source bindings and honest incomplete coverage. Preserve complete State needed for safe revision
and make excluded material discoverable through existing Search. Do not add another model judge,
mandatory tool turn, new persistence, agent or semantic checker.

Then use a small frozen model evaluation that independently scores:
1. Sufficient explicit update: retain prior qualifications and avoid unnecessary Search.
2. Approval missing: distinguish proposal from decision and ask for the governing decision.
3. Answer exists outside initial context: ask and retrieve it, then update the previous answer.
4. Search truncated with a decisive answer omitted: recognize incomplete coverage, refine/read
   within the existing allowance, or explicitly carry the unresolved need forward.
5. No available answer: save supported facts plus a material investigation and resolution need.
6. Ambiguous actor or scope: preserve the supported narrow update without guessing ownership.
7. Conflict/correction: seek the relevant earlier source and revise only the contradicted scope.

Score missing-information recognition separately from question usefulness, retrieval success,
correct integration, uncertainty calibration and investigation persistence. Assess against known
source facts and expected missing premises, not against whether tools or validation passed. Avoid
forcing investigations for incidental unknowns. Two runs of the same easy approval ambiguity do
not qualify recognition of implicit dependencies or missing history. No new live evaluation was
run in this audit.

## Records and lifecycle

Added this report and offline receipt; updated current position and journey. No contracts,
schemas, migrations, configuration, tests, providers or runtime paths added/modified/retired.
All existing runs and concurrent Learning work preserved. No architecture decision or explicit
new deferral was made; decisions/TODO unchanged. Existing lessons already require distinct proof
boundaries, so no duplicate learning entry. Alpen remains paused.
