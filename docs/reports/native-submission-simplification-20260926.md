# Native submission simplification

2026-09-26. Implemented after the read-only audit of the preserved 7m45s batch.
The production Alpen v114 run remains paused and unchanged.

## Result

Keep the simpler native flow: prepare cheap identity candidates and relevant
State, let the model retrieve missing context and return a complete joint
identity/State/Goal proposal, then validate and publish on the host. A successful
proposal no longer requires a model-visible stage, review or amendment.

The frozen 19-source comparison used GPT-6 Sol/high, the same records, the same
pre-batch semantic checkpoint, two physical calls maximum, a 600-second provider
deadline and the same Search budgets. No expected outcomes were supplied to the
models. Both successful arms used one physical invocation and exact replay made
zero additional calls.

| Measure | v132 control | v133 candidate | Change |
| --- | ---: | ---: | ---: |
| Whole batch | 491.584s / 8m12s | 453.408s / 7m33s | 7.8% less |
| Provider invocation | 476.132s | 423.289s | 11.1% less |
| Input tokens | 860,800 | 425,847 | 50.5% less |
| Cached input | 750,976 | 344,576 | 54.1% less |
| Uncached input | 109,824 | 81,271 | 26.0% less |
| Output tokens | 14,033 | 13,090 | 6.7% less |
| Reasoning output | 5,734 | 4,083 | Reported separately |
| Model-visible tools | 9 | 5 | Two lookups, two Searches, one range read remain |
| Validation repairs | 0 | 0 | Both valid; control's extra amendment was voluntary |
| State versions added | 30 | 27 | Grouping differs; counts are not quality scores |
| Goal versions added | 7 | 6 | Includes revisions, not only new pursuits |
| Objects added | 6 | 7 | Named systems and participants differ |

These are observations from one pair, not a throughput or cost guarantee. Initial
prompt size increased from 170,262 to 175,842 characters; the candidate's complete
final-output schema is also larger. Savings came from fewer repeated conversation
contexts, not from making the initial packet smaller. Both retain high reasoning.

## What changed

- Native final output accepts the complete joint proposal. Existing host staging,
  canonical admission, publication and replay run once after submission. Optional
  staging remains for a concrete envelope question, recovery or correction.
  Actual invalid submissions still receive one bounded repair attempt.
- Preparation seeds every bounded exact candidate actually offered. Removed the
  first-four/24-owner slices and the separate 24-owner request veto. Seeds still
  must be unique, accessible, issued Objects in an assimilation context. Existing
  State routing remains selective; this does not dump the entire registry's State.
- Exact demand lookup issues relevant State before identity commit and saves its
  Object seeds in existing recovery JSON. Approximate candidates remain orientation.
- Native mention anchors accept a short unique exact source quote. The host finds
  its whole-token span and support; occurrence remains useful for repeated spans.
  Pending-work checks compare resolved spans, allowing equivalent anchor forms and
  correction of a malformed quote without an unrelated withdrawal ceremony.
- Known-document reads resolve the frozen document's sections. `read <URL> about
  <topic>` ranks only those authorized sections with cheap lexical orientation.
  Existing result/character budgets apply, and incomplete coverage is reported.
  An explicit section locator continues to read that section. Broad Search remains
  available and retains its existing limitations.
- Failed range reads return safe, useful mechanical feedback and produce opt-in
  diagnostic receipts. Lookup arguments/results now also use the existing receipt
  hook, closing an observability gap found during captured replay.
- Native guidance consistently requests a final joint proposal, removes required
  identity-commit/review wording and repeated success schemas, discourages needless
  pronoun bindings, and preserves company background Goals and material details.

## Every observed detour

The first candidate failed before a model call because a second request validator
still capped direct State seeds at 24. This was a host design contradiction, not a
model rejection. It is removed; a 30-owner regression retains scope checks.

The second candidate stopped after 25.074 provider seconds, 33.194 batch seconds:
the full document read made every section mandatory, then exceeded Search's
character budget. No terminal proposal or reported token totals were returned.
Source reads now provide a budgeted document scope, with topic selection and
explicit truncation. This preserves budgets instead of aborting on the whole
document. Both failed databases and receipts remain preserved.

The successful control still attempted an unissued Evidence range read, obtained a
generic tool failure, applied identity separately, staged at about 405s, received
`settled:true` at 409s, and amended at 468s. The additional interval was not a
validator repair. The candidate made no apply, stage, amend or failed-read call.
Its last range read finished near 80s; the final output arrived near 423s. Most
remaining time is model deliberation and output generation, not cheap validation.

The captured latest-code replay initially omitted the two live lookup calls and
therefore lacked their issued selectors. This was a replay-harness omission, not a
new runtime defect. A second harness attempt incorrectly treated a guarded callback
as a bound method. Both attempts are preserved. Reissuing the durable lookup names
through the real authorized lookup service reproduced the original selectors:
**zero selector substitutions were needed**. The unchanged live terminal then
published once and replayed without another model call.

## Source quality

Reviewed the full 19 incoming records, prior State/Goals, discovered passages,
accepted statements and identity proposals. This bounded review found no confirmed
false claim or wrong binding. It does not establish universal completeness.

| Source meaning | Observation |
| --- | --- |
| Jessica's migration, TriNet organization and FAQs | Both arms retained migration and organizational outcomes without requiring a personal delivery assignee; FAQ ownership remained Jessica's. Import timing and document-location uncertainty survived. This preserves the preceding v132 background-Goal fix. |
| Andrew's announcement work and Rain participation | Candidate retained drafted messaging, visuals and Andrew's Rain update on the product State and revised the existing company product Goal. Control used personal State/Goal records and included a later July Rain update. These are different supported representations. |
| Product names | Scoped meeting retrieval found Light explicitly naming oshi as formerly Alpenlabs Finance and describing the internal handover. Candidate linked the adjacent Koshi announcement context to that product; control's irrelevant Search left the naming uncertain. |
| OL specification | Candidate retained draft/signoff caveats and all five numerical structural limits. Control retained design structure but omitted the limit values. Neither treated a draft as deployed throughput. |
| BTCIO | Both retained the correction that 546-sat outputs are not permanently unspendable. Candidate retrieved the issue body, added selection/change acceptance criteria and preserved inconsistent workflow fields instead of claiming remediation complete. Control described the OL/EE starvation connection more explicitly. |
| RPC removal | Both distinguished completed ingress removal from retained DNS, invalid IAM credentials and a separate crash-looping explorer. Candidate also retained the 100–560/day noise figure. |
| Release conflicts, credit-market mechanism, verifier memory | Candidate retained the backport/ancestry mechanism, loan-claim versus borrower-collateral distinction, and attributed 761k/3.24-billion/0.021% simulation quantities. |
| Generic contribution instructions and bare acknowledgements | These stayed Evidence rather than becoming invented company State or Goals. |

Candidate Search cited genuinely relevant meeting and issue material. Its broad
fallback also returned irrelevant Slack; that weakness remains visible and is not
presented as solved by document scoping. More Goals or State rows would not by
themselves demonstrate better understanding.

## Proof and lifecycle

The reconstructed pre-batch checkpoint matches 122 State versions, 2,977 Objects
and 18 Goal versions in identity, meaning and support. Only seven regenerated
Goal publication timestamps differ from the original historical checkpoint;
both live arms cloned the exact same reconstructed database. Prefix reconstruction
used captured v131 decisions with zero model calls, not new semantic extraction.

The live candidate runtime was frozen before the final wording cleanup, explicit
section-locator refinement and lookup diagnostic hook. Latest-code captured replay
accepts its unchanged terminal once, preserves all State meanings/support, Object
identities and Goal records except publication time, and replays with zero calls.
That proves current mechanics and rendering; a new uncued live result under every
final wording change was not measured.

Final focused proof: **160 checks passed**, scoped Ruff and mypy on eleven changed
source files passed, and the regenerated public contract snapshot passed. The
repository architecture check has the same eleven import violations as the frozen
control; no new violation was introduced. The full repository gate is not claimed.

Modified runtime inventory: `shared_identity_batch`, `identity_batch`, `identity_wire`,
`codex_cli`, `codex_search_mcp`, `state_review_session`, Retrieval `postgres/query/types`,
and semantic `prompts/types`. Native prompt is v133, fresh batch contract is v13,
and the deterministic Retrieval compiler/default snapshot are v7. Ordinary State
prompt v121 and legacy/rebased/Learning execution remain distinct and preserved.
Updated focused consumers and the public snapshot. No database migration, schema,
configuration flag, worker, permanent dual path or production change was added.

Removed now: mandatory native model-visible staging/review, arbitrary candidate
seed slices/count veto, repeated native success schemas, compulsory full-document
admission and occurrence-only anchoring. Preserved: mechanical structure/handle/
access/write-scope/version checks, meaningful pending intent, existing optional
recovery/correction tools, immutable receipts and all failed/control runtimes.
No new cleanup deferral. Existing broader source/Goal quality, later correction and
full Alpen qualification gates remain open; this does not resume production.

Plan: [native simplification](../plans/fyralis-v1-native-submission-simplification-20260926.md).
Proof bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-native-simplification-01`.
Key receipts: `comparison-summary.json`, `checkpoint-proof.json`, both successful
`batch-4/result.json` and readbacks, `current-captured-replay-proof.json`,
`current-rendered-request.json`, `final-focused-tests.txt`, runtime hashes and
`architecture-comparison.json`. Historical qualification bundles are unchanged.
