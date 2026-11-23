# Native Goal context pagination — 2026-10-30

Follow-up: the user-authorized [complete-record page target](goal-context-record-boundary-20261030.md)
supersedes this report's strict page cap and single-record limitation. Results below describe
the preceding implementation and remain historical proof.

## Requirement and change

A valid changed response must not fail because all accumulated context cannot fit a single
hypothetical restore. The saved Alpen Gap reached37 original-source records and55 Objects;
the prior host rejected its second Search even though that actual delta fit. Its complete
snapshot still needed111,740 characters after removing all three State leads.

The native Goal owner now measures the actual response. Fitting changes retain the ordinary
single-response shape. Oversized changes, restores and correction feedback page at existing
context-field/catalog-row boundaries using the existing opaque continuation issuer. Only the
first restore page resets the client view. Context replacements and catalog upsert/remove
semantics are unchanged. The saved two-Search sequence now retains all three selected State
entries, all37 sources and all55 Objects; a full restore reconstructs the same view through
bounded pages.

This removes the hypothetical full-snapshot admission test. It does not summarize or delete
canonical source records. The existing State-excerpt/whole-lead fitting remains for its atomic
State replacement, with coverage reporting. There is no new cache framework, service, reviewer,
registry, persistent cursor, company-data migration or model contact.

## Affected paths and requirement ownership

| Boundary | Current owner and retained responsibility | Executed proof |
| --- | --- | --- |
| Read/Search/restore | `CodexCliProvider._goal_reasoning_tools`: deliver only actual changed fields/rows; record only emitted portions | Actual saved29-result source/read sequence and two Searches through MCP SDK; selected State and catalog parity with paged restore |
| Context continuation | Existing `_ReadContinuations` issues opaque same-view/scope choices; Goal provider verifies current turn and read-progress digests | Retry equality; foreign/replaced/stale scopes reject; interrupted restore redelivers unsent rows |
| Permission and original reading | Existing native authorizer rechecks originals exposed on continuation; original readers and submission keep their checks | Withdrawn permission rejects; restoring access completes; metadata creates no source-read credit; source identity/revision/body and partial-read controls pass |
| Exact-source acquisition | Existing journaled Search acquisition runs once; source body and nested context share the original response allowance | SDK successful and unavailable exact acquisition under60k, including unfinished prior context delivery; context update is preserved in both branches |
| Correction | Existing native decoder/feedback/correction allowance; feedback fields are included before sizing | Deliberate wrong citation receives actionable feedback and is explicitly corrected through the SDK |
| Publication | Existing Gap/Next native owner, version/dependency/admission checks and canonical SQL transaction | Canonical Gap/Next publication retains findings, qualifications, source links, named Maya intervention and275MB cost; Next delivery-failure variant retains committed Gap |
| Cold replay | Existing durable receipts/canonical recovery, independent fresh process | Published and post-Gap delivery-failure variants replay with0 providers,0 observed write attempts and143 unchanged scopes |
| Shared Learning wiring | Same native Goal owner and existing shared contact clock | Shared-clock handoff/replay test passes without an extra contact or allowance increase |

The in-conversation pending packet holds delivery data only. It is neither a persisted snapshot
nor a source of authority. Changed native context/read progress invalidates that continuation;
normal reads restart from only the fields actually delivered. Source-read authorization,
required original completion, citation decoding and final canonical admission remain with their
existing owners. No unconditional catalog scan is added before grounded submission.

## Lifecycle and consolidation

Added the pure `goal_context_pages.py` packer, one saved native-input fixture, SDK tests and a
small independent test-client merge helper. Modified only the native Goal method, Goal MCP
registration/issuer and its existing test clients; exported the existing turn digest through
the semantic-loop public facade. Existing semantic request/response DTOs and contract snapshot,
canonical writers, schemas, migrations, configuration, source pagination, overall time/tool/token
allowances and UI are deliberately preserved.

Removed the full-snapshot rehearsal/rejection and the duplicate context rendering during exact
source hydration. A missing exact original now retains the genuine updated context, rather than
losing it when acquisition is unavailable. All60 earlier consolidation requirements remain.
The new61st requirement pins the saved overflow, context-field/row paging, native correction,
publication and replay. The existing canonical full-flow test retains all44 assertion expressions;
two other single-packet listing assertions now check presence across delivered pages. Reviewed
input/body mappings are in `preservation-review.json`, `input-review-before-public-digest.json` and
`final-input-review.json`. Unowned source preservation is separately checked in
`unowned-code-preservation.json`.

No dual reader/writer, feature flag or temporary compatibility runtime was added. Historical
failed-run bundles, frozen runtimes and receipts remain evidence. Current small unpaged responses
retain their wire shape; the existing Goal read adds an optional continuation and oversized
responses add page metadata. Pages consume the existing tool/time/token allowance. This is not
an allowance increase or a guarantee of no additional read calls for an oversized restore.

## Executed proof

`make test-goal-context-pagination` runs consolidation preservation before the scoped native
suite. Final result: **43 passed**, including eight new cases, the retained hardening/reference/
source controls, existing source-continuation scope law and shared clock/publication handoff.
Synthetic publication is forced through a stricter32k delivery envelope; emitted pages stay
within that bound. Saved Alpen SDK replay stays within the existing100k bound. No paid/provider,
company API or embedding request is issued by this gate.

Contract snapshots, scoped typing and lint pass. Whole-repository architecture checking still
reports two pre-existing private-import violations in `shared_identity_batch.py` and
`state_review_session.py`. They are outside this change; no architecture pass is claimed.
New imports use the public semantic-loop facade. Initial failed test/setup and architecture
receipts are retained alongside their corrected results.

Proof output: `artifacts/goal-context-pagination-20261030/`, including native-gate-final XML/log,
exact-source-02 XML/log, protection receipts and the reviewed consolidation mappings. The new
Make target can rerun this scope without a paid run. It does not certify unrelated suites.

## Preservation and remaining gaps

The after receipt verifies all19,338 protected original evidence/runtime/control files, all
seven saved08 call/budget ledgers and all1,817 frozen08 files unchanged. Existing Alpen databases
were not written, copied, resumed or used for publication. Original data, frozen runtimes,
budgets and pauses remain unchanged. Test databases were empty synthetic fixtures; their exact
names/OIDs are recorded and a final catalog check confirms every completed owned fixture absent.
No Alpen copy was retired; stopped08 remains available for diagnosing its incomplete actual
Goal callback. Final free bytes and fixture-retirement evidence are recorded in protection-after.

Saved Alpen input playback proves this exact overflow is repaired at the native transport;
publication and cold replay are independently proved on synthetic canonical data. No actual
Alpen Goal publication or real-model behavior is claimed. The paused failed contact remains
failed; its receipts are not rewritten. Live first-attempt quality, whole-pass token/time
performance and production reliability remain unproven by this provider-free qualification.

A single indivisible context field or catalog row larger than a whole response is still rejected;
this patch fixes the evidenced aggregate overflow, not arbitrary unbounded scalar values. Existing
State fitting still reports omitted excerpts/whole leads. The saved retrieval false-positive
problem is unchanged and remains separately documented in the root-cause report. No retrieval
change or extra paid qualification is bundled into pagination.
