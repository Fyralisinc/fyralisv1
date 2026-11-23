# Alpen identity continuity — 2026-10-24 local / 2026-10-25 UTC

## Requirement and diagnosis

Fyralis must keep one identity across native IDs, supported names, revisions and
retries, while allowing namesakes and retaining knowledge during correction.
The source audit found 3,262 Objects, not 59,696 entities: that larger number is
Object command receipts. Of the Objects, 2,937 came from native source records,
324 from model interpretation, and one is the company seed. Repeated meeting titles
often identify different recordings. Deleting matching names or imposing a quota
would destroy legitimate distinctions.

The observed defects were enrichment-free native import, model creation despite a
known native ID, unrestricted reinterpretation of native header spans, and current
State/Goal readers hiding merged origins. Qualification also reproduced native
identity disappearing after a real document section revision, private old labels
escaping through a public rename, stale discovery-cache reuse and concurrent
merge/authority publication.

## Isolation and authority

Branch `codex/alpen-identity-core-20261025` starts at preserved baseline `7fb7008e`:
consolidated `bcaae16b` plus all 29 dirty/untracked source files captured by hash.
Only the isolated checkout and owned test databases are changed. Main-chat notice
was delivered successfully through the binding agent's registered app context after
two root-side messaging failures. No company APIs, model contacts, original pauses,
worker allowance, immutable runtime or active Alpen rows are changed.

## Existing paths changed

| Requirement | Producers / consumers and change |
| --- | --- |
| Native identity reuse and enrichment | `objects/native_identity.py`, ordinary/Jira importers, directory IdentityService: append Evidence first, validate exact typed source proof, reuse scoped native references, add supported aliases/public Jira keys. Existing append bytes and old receipts replay unchanged. |
| Creation admission | Discovery/context/service, standalone CLI parser and shared selector wire: new contexts carry `native-and-distinct-v1`; exact native tokens are looked up independently of proposed names; known native references cannot create duplicates. New contextual native IDs retain supported references. Same-label creation explicitly accounts for issued/earlier local namesakes via `distinct_from`, exact support and reason. Old stored contexts retain their protocol. |
| Binding authority | Registry bind plus migration015: preserve native source reference provenance, reject omitted-reference retarget/unbind, allow explicit native correction and bounded body-occurrence correction. Historical native provenance is verified by matching receipt digests, never resolver labels alone. |
| Revision and privacy | Migration016 native fact support: independent native observations renew the same fact without changing semantic conjunctive support. Registry, binding, candidate context, retrieval, current State/discovery and Learning use authorized current native facts/labels. Raw historical names remain exact. Migration017 groups distinct labels before checking proofs to avoid quadratic visibility work. No global unique-name rule. |
| Knowledge continuity | One authorized Objects identity-family helper; State, Goals, inquiries, discovery, runtime/belief context and provider projection retain original entry/owner/version IDs and expose the representative. Existing origin lineages can be revised/closed; new lineages belong to the representative. No history copying or access union. Discovery uses the versioned v4 identity-family cache key. |
| Operational safety | Registry merge guards unsupported operational dependencies and legacy State. Eight actual authority/delegation/scenario/decision/capability/Request/binding/grant writers acquire the shared registry fence and reject merged-source dependencies; native-author-writing transactions take the exclusive fence first. Saved reads/replays remain exact. |

## Executed proof

All proof below is provider-free. Native PostgreSQL tests exercise actual persistence,
admission, publication, correction, restart and replay; the semantic decisions are
authored fixtures. They do not establish fresh model judgment or production reliability.

- Known Jira account duplicate → actionable rejection → same-request match → State
  publication; explicit namesake distinction → successful creation. A fresh composed
  runtime with inference forbidden replays without changing ten canonical tables.
- Exact native-key concurrency, tenant/access/cutoff controls, source014 historical
  read/invalidation, native header correction followed by a valid body binding,
  transaction rollback, saved-command and restart controls.
- Real document section revision, native label/alias cutoffs, private-to-public rename,
  current authorized context, revocation/restoration and semantic-to-native promotion.
- The rename also completes public binding and State publication, bootstrap,
  direct/relational/exact/lexical reads and vector discovery/cache. Old private labels
  enter neither returned packets nor embedding requests. Native directory renames reach
  the real Learning frontier/subject packet and replay. Independent registry/Evidence
  cutoffs retain the pre-correction identity until mapping Evidence exists.
- Current State/Goal/inquiry discovery and successful follow-on writes after merge,
  original history and IDs, origin/representative model metadata and old-label lookup.
- Actual tool-grant writer-first and merge-first races: the second operation rejects
  the unsafe change; explicit current-target correction then succeeds. Actual authority
  and Request correction rollbacks/replays also pass.
- Five small authored correction rehearsals use nine frozen original Alpen sources,
  with exact source hashes and explicit uncertainty. These are separate from the full
  current-data rehearsal below.

Named commands, failures and the final full-data results are recorded in the compact
qualification receipts under `artifacts/alpen-identity-core-20261025/`.

Final affected-path run: 116 checks pass across native identity/binding, State/continuity,
discovery, focused/scientific Learning and document/frozen retrieval. The additional native
proof restriction → public rename → successful publication case passes after its final
assertions. The existing 200-message import gate passes (6.07s pytest call time; its native
operation asserts under12s). Seven final consumer modules pass mypy; all changed Python files
pass Ruff except seven runtime diagnostics verified unchanged from baseline. Earlier provider
wire/joint checks pass87 and the integrated core checks pass45. These counts describe scopes,
not additional semantic-quality evidence; some cases overlap.

## Lifecycle and remaining boundaries

Added three versioned Objects migrations, native admission/fact support, shared identity
family and current label projections, focused tests and compact evidence. Modified every inventoried active
native producer and affected current consumer. Removed the attempted Evidence
metadata seal/forwarding and duplicate native writer paths. Retired active v3 State
discovery caching. Preserved administrative seed registration, old directory-command
replay, all historical migrations, exact raw identities/receipts, old prepared contexts,
failed approaches and customer pauses. No frontend, new worker, feature flag, embedding
deduplicator, provider, API binding or runtime-policy change.

Historical native bindings whose original principal/reference request cannot be
reconstructed remain unqualified. Thirteen named-account pairs require full contrary
evidence review before consolidation; Kochi/Koshi/oshi remains unresolved. The sealed
export adapters retain their snapshot contract and date-scoped source instances:
continuous capture and cross-export workspace mapping are not claimed. A new frozen
runtime and separately authorized live-model gate are needed before operational
promotion; do not replace runtime-integrated-v7 or reinterpret its in-flight commands.

## Full current-data rehearsal and cleanup

Streamed a logical copy of the active database to owned
`fyralis_identity_core_20261025_01`, OID566872606, with no dump backup. The native
rehearsal corrected two exact Jira ticket duplicates and a duplicate Jira account,
then the mosaic channel header and two Alpen Jira project headers. Representative-only
reads retain exactly four affected active State entry versions and two Goal versions.
The header repairs also preserve each affected current State/Goal set; no fabricated
body occurrence or dependent rewrite was needed. Thirteen named-account candidates
remain unapplied. All 3,262 raw Object records remain; three merge edges change current
identity lookup without deleting evidence or histories.

All 26,351 Evidence, 7,287 State effects, 10,275 State entry versions, 1,679 Goal entries,
3,688 Goal versions and 178 inquiries retain identical row-set hashes. A fresh component
replays exact native enrichment, merge and header commands without changing any of
nine Object tables. Saved model/contact totals remain unchanged. This demonstrates
source-reviewed correction on real data, not autonomous model adjudication.

The fixed-owned-target script journals exact requests before mutation so failed
verification can resume through receipt replay. Preserved harness failures include late
transaction isolation and a mistaken registry method call; neither is counted as product
reliability. Final qualification, retirement and scope receipts are in the artifact directory.

The copy was retired on2026-10-25T03:46:49Z after exact OID verification and a zero-client
check, using normal DROP without disconnecting clients. Final catalog has neither its name
nor OID; no owned full copy remains. Disk availability is28GiB. Original active/recovery/review
databases retain their original OIDs; their current consumers and preservation purpose are
listed in `owned-copy-retirement.json`. No original database was dropped or written.

## Promotion and compatibility cleanup

The branch is a qualified implementation candidate, not a replacement for the active
immutable worker. Integrate its delta from baseline `7fb7008e` into the consolidated
checkout after preserving any new main work; prepare a new frozen runtime and requalify
its exact contract before continuing an in-flight conversation. Do not transplant a new
model schema into an old saved session or restart a human-paused run.

Root owns old-directory-command compatibility: selected only when the original receipt
exists, it remains until all such producers use supported native intake and a deployed
saved-receipt replay gate permits removal. Old prepared identity contexts remain readable
as historical evidence; new contexts enforce `native-and-distinct-v1`. No dual-write
system or automatic historical consolidation worker was added. The existing read-only
Learning identity reviewer remains; durable reconsideration/automatic cadence is deferred.

## Final branch handoff

Implementation commit: `c0c3179fcc4cbd8ee990201d059fc0b1b704566e` on
`codex/alpen-identity-core-20261025`. Its complete delta from preserved baseline
`7fb7008ed8845c9c2f425484800f3f58884dec57` passes `git apply --check` against
the actual dirty consolidated checkout, with zero changes applied there. See
`artifacts/alpen-identity-core-20261025/integration-check.json`. Recreate the patch
from those two commits if the temporary `/tmp/fyralis-identity-core-20261025.patch`
is no longer available. Do not replace the consolidated dirty layer with the baseline
commit or apply historical repair receipts to current data without fresh preconditions.

The main-chat preservation/branch notice was delivered earlier. The final completion
message attempt failed with the app error `'sendRequest.bind' is not a function`;
final delivery is not claimed. This report and the committed proof are the durable
handoff. No further model spend, paused-run resumption or runtime swap is authorized
by a notification or by these provider-free results.
