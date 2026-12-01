# Learning identity review: read-only core — 2026-10-12

Requirement: revisit possible fragmentation as a distinct task inside Learning, independent of
ordinary research eligibility, while preserving Objects' consolidation authority.

Implemented `learning-identity-review-v1`. The existing Learning worker exposes
`review_identities`; `run_once` and its five-batch research cadence remain unchanged. The explicit
`review-identities` current-command action uses the existing model selection, live opt-in,
private receipts and invocation accounting. Nothing schedules this action automatically.

## Paths and behavior

- Objects' read-only reader offers up to two recently changed representatives, two rotating
  representatives and four lexical neighbors. It filters identity and alias access before
  selection, excludes merged sources, and offers authorized defining/current-binding/native-
  reference evidence. At most eight Objects imply at most 28 issued pairs.
- Learning's review session issues local Object/source/pair handles, requires one explicit
  same/distinct/unresolved judgment per pair, and retains kind disagreement explicitly. Settled
  judgments need exact delivered evidence for both Objects. Similarity never performs a merge.
- The native provider exposes only `read_identity_source` and `submit_identity_review` under
  one 16-tool ceiling. Initial sources are at most 1,200 characters each; bounded source expansion
  returns 4,000 characters with explicit continuation. Submission mistakes receive actionable
  feedback in the same conversation. A literal final completion marker and an acknowledged
  submission are both required.
- Registry version, Object metadata/access, source references, source access and initial source
  text are rechecked at issuance, source reads, submission and final return. Stale or revoked
  material cannot produce a returned accepted review. Model judgments remain provisional.
- No merge, State/Goal admission, publication, research job, review journal or new schema is
  involved. Caller-owned cursors and private invocation receipts permit explicit reruns; this
  does not claim durable reconsideration or a crash-recovery scheduler.

Affected producers were inventoried separately: source-derived definitions, existing current
bindings, aliases with their support, native references with their support, document entitlement,
and merge lineage. Existing merge/reconciliation/State/Goal/retrieval consumers are preserved;
they are not exercised as consolidation consumers by this read-only core.

## Executed proof

| Boundary | Executed result | Limit |
| --- | --- | --- |
| Final review core | 18 PostgreSQL/provider-free cases pass: known rename/abbreviation/transcription, namesakes, related systems, replacements, insufficient evidence and kind disagreement; rotation, citations, budget, source/native-reference/private-alias reads and entitlement revocation | Semantic outcomes are scripted; this is no independent model-quality or candidate-recall score |
| Actual SDK correction | An undelivered exact quote is refused; SDK source expansion supplies it; explicit resubmission succeeds within one injected provider invocation | Actual MCP/SDK mechanics, not a billed model invocation or reduced error incidence |
| Canonical preservation | Complete row snapshots of Objects, Evidence, semantic and assimilation tables are identical around successful reviews; ordinary research is not dispatched | Disposable fixtures; no original company database was opened |
| Neighboring boundaries | 64 checks pass across the reviewer, background Learning, current command, existing MCP gateway and identity correction | This run precedes the final kind/marker/issuance additions; their final 18-case core gate passes separately |
| Types/lint/contracts | Six changed runtime modules pass scoped mypy; ten changed code/test files pass Ruff; refreshed public-contract snapshot passes | Full CLI typing retains three pre-existing issues unrelated to the review action |
| Repository architecture | Scan records 22 violations in existing private/cross-component imports; no added review import is flagged | Repository-wide architecture remains failing; unrelated imports were not repaired |

Retain the first rejected fixture gates: preparation initially supplied an unsupported
`IdentitySource.author_locator` field; the corrected producer uses the actual existing contract.
A revocation fixture initially targeted an Object outside the issued bounded population; it now
targets issued support, and real document-entitlement revocation is separately executed. Preserve
all earlier logs. Strict final-marker validation additionally rejects numeric `1` as a completion
boolean. None of these proves that live identity judgments are accurate.

The original dependency imports stalled on dataless workspace package files. A temporary
environment uses CPython 3.12.13 and the exact 44 existing package versions from offline cache;
five cached archives were copied directly when resolver metadata was unavailable. No upgrade,
network download, repository dependency edit or model contact occurred.

Proof files and final source hashes are under
`artifacts/learning-identity-review-20261012/`. The contract refresh adds only
`IdentityReviewPopulation`; it changes/removes no previous snapshot contract.

## Lifecycle and remaining gates

Added the bounded reader, Learning task/session, native read-only tools and explicit command;
modified shared worker/composition/public exports and public snapshot. Removed/superseded zero
existing runtime paths. No migration, persistent review store, feature flag, second scheduler,
embedding index, model-budget change, paid call, company write or paused-worker resumption.

Live accuracy and broader candidate recall remain unqualified. Lexical neighbors and rotating
Object pages do not exhaust all pairs, especially unrelated names in separate older pages.
Only two support records per Object and eight native references are offered initially; the source
reader expands issued records, not an unissued history or whole-company search. No absence or
duplicate-free claim follows. Research/State/Goal contexts and previous review outcomes are not
added to this first source-backed core.

After a separately bounded live semantic gate, assess whether durable reconsideration/cadence is
necessary. Governed consolidation then needs end-to-end proof across Objects, State, Goals,
relationships, retrieval, access and replay. These remain the deliberately unimplemented stages
accepted with the first read-only slice; no new production activation is inferred.
