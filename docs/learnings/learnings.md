# Engineering learnings

## 2026-10-01 — Keep safe diagnostics and measure recovery separately

A successful retry of the same input is consistent with a transient failure;
it cannot recover an HTTP status erased by an exception wrapper. Carry a typed,
redacted provider error through State preparation and record physical attempts
before relying on retry counts or costs. Keep focused producer-to-consumer and
saved-review checks ahead of broad gates. Stop-to-next-launch time includes
investigation, tests, cloning, idle and deliberate pauses; report it separately
from model/host batch time and do not assign all of it to a single cause.

## 2026-10-01 — Test the serialized branch of a cross-tool reference

A typed Goal context can pass support-reading tests while a JSON Goal lookup
result fails at the same consumer. Strict contracts distinguish Python-mode
objects from their declared JSON form. Test a real producer-to-consumer tool
sequence, including an unrelated issued read after the lookup, so decoding
every disclosed support cannot accidentally block the requested read.

## 2026-10-01 — Local review must express removal as well as replacement

A repair can be truly localized yet impossible if the patcher permits only
same-size replacements. When admission says a proposed State write cannot be
made, the model may need to withdraw exactly that row. Allow deletion inside
the selected scope, prove all sibling rows stay unchanged, and run the complete
validator on the amended proposal. Saved review responses are useful cheap
regressions for this boundary.

## 2026-10-01 — Selection of detail must not select authority

An empty model-facing State context can mean the entry budget omitted every
entry, while the trusted target still has a non-direct write scope. When an
adapter infers `direct` from that absence, its first prompt disagrees with
final admission and forces avoidable repair. Test the complete path from
trusted target through routed context, adapter, and compact first packet for
zero-entry as well as populated targets.

## 2026-10-01 — Separate tool cost from provider silence

A timeout after many tool calls can reflect real tool-sequence latency, while
a timeout after tools finish quickly can leave most of the deadline in the
provider. Measure the last tool and last CLI progress before changing host
retrieval or the deadline. An unchanged-code retry is a bounded diagnostic when
no proposal or host defect exists; repeated silence on the same batch requires
provider-path investigation rather than another blind deadline increase.

## 2026-10-01 — Test model-visible references across tool boundaries

Goal lookup exposed a supporting Evidence handle, while Evidence reading
recognized only handles from Evidence cards. Each tool's isolated tests passed,
but the valid sequence between them failed. A model-visible reference needs
the same read contract wherever the host issues it. Test the producer, wire,
consumer, and fresh authorization together, including mixed-source batched
reads and revocation.

## 2026-10-01 — A cumulative read cap must match valid catalog size

Deduplicating text charges fixes overlapping pages, but an independent
lifetime cap can still reject a valid long catalog. Test a real continuation
past the cap using distinct entries before declaring the boundary solved.
For native Goal lookup, page size, issued scope, fresh access and total tool
calls already bound the read; a separate 64,000-character cutoff interrupted
normal pagination and discarded the model call.


## 2026-10-01 — Treat arbitrary model-tool count caps as a protocol cost

A model may exceed a JSON Schema `maxItems` limit even when all individual
handles are issued and valid. If a set of independent read scopes can be bound
and prepared atomically, an arbitrary per-call item cap turns useful work into
a rejected tool and a repeated model call. Keep limits tied to actual cost and
authority: page size, cumulative delivered text, access and shared tool calls.
Test one item beyond a retired cap through parser, provider, MCP and host.

## 2026-10-01 — Test plan replacement after speculative reads

An identity preview can create an Object inside a rollback-only transaction.
A Goal lookup against that Object is valid only while the tentative plan stays
in force. Test the sequence preview, dependent lookup, same-plan reuse, and
plan replacement through the real shared batch boundary. A receipt sequence
is causally ordered: deleting a speculative read from the middle requires
retiring the suffix, or the remaining ordinals become invalid. Keep the valid
prefix subject to fresh authorization.

## 2026-10-01 — Budget unique delivered material, not repeated page appearances

An output can contain mostly references while the host charges full canonical
text for every overlapping scoped page. Measure duplicates across a real
continuation before raising a budget or retrying the model. Also inspect how
multiple scope fields combine: an OR query can make every supposedly focused
page repeat a broad catalog. Keep legacy receipts replayable when narrowing the
new model-facing schema.

## 2026-10-01 — Verify context optimizations across tool order and receipts

A fast Goal path that requires resolve_and_read first leaves ordinary tool orders slow.
Test Goal-before-resolution, Search/Goal interleavings, document additions, repeated
resolution, revocation, same-count writes, persistence failure and restart. Compare the
full prepared request and receipts with a fresh rebuild, not just displayed context:
extra Goal scope can leave the visible answer unchanged while changing history receipts.
Retain derived coverage/order metadata when appending documents. Also validate scripted
native responses against the actual emitted schema: mapping enum IDs without mapping
dynamic ID patterns silently leaves an impossible short-reference contract.

## 2026-10-01 — Validate the final schema against issued tool references

When a conversation maps internal handles to short references, the output schema must
accept those same issued references after every tool response, not just at the initial
prompt. Test a late lookup followed by final submission through the real MCP boundary.
Translate structural schema constraints with the reference map; retain strict decode so
unissued references cannot enter canonical admission.

## 2026-10-01 — Full Evidence delivery is not full document coverage

When a model asks for more text, compare both the delivered record and its parent
section manifest. A byte-perfect Evidence row may end inside a code block while later
sections contain the needed substance. Preserve document scope across model projections
and provide bounded continuation consistent with that scope. Do not make already-read
handling imply that no further parent context exists. Distinguish confirmed interface
mismatches from an inferred model intention or an unexplained numeric choice.

## 2026-10-01 — Failure capture must precede a stop-on-rejection gate

A stop gate can prevent the completion event that an interaction recorder relies on.
Prove that the rejected request, field-specific reason and exactly-one failure count
survive before allowing abort. Keep private authorized payload receipts separate from
safe progress metadata; privacy is not a reason to erase authorized range diagnostics.
Test tool input boundaries and already-delivered content, not just successful reads and
ACL failures. A large green integration count does not imply these states were exercised.

## 2026-10-01 — Provisional preparation must prove both rollback and reuse

A complete early identity lookup can expose State/Goals before final drafting without
committing those choices. Prove rollback, changed choices/data, revoked access and
crash recovery independently. Export snapshots only from the outer transaction; a
savepoint cannot export one. Canonical fingerprints must sort relation results because
UNION ALL can use Parallel Append. Measure early tool work and final reuse together;
a smaller final tail alone does not prove a faster complete model batch.

## 2026-10-01 — Carry execution state through admission and publication

An external-model path can accidentally enter the ordinary conversation setup after
already doing its context selection and validation. Pass the prepared state and exact
validated plan inside the same transaction; retain journal and canonical write checks.
Compare new context against the view actually delivered to the model, including any
projection at the delivery boundary. Subsecond admission is not evidence that the
whole post-model path is subsecond; measure identity refresh separately.

## 2026-09-30 — Measure repeated computation separately from payload size

A small final context can hide thousands of repeated candidate/authorization reads.
Force result-cache misses while reusing already cached vectors, forbid provider calls
and suppress writes to profile that cost safely on saved context. Verify the full turn
hash, candidate-load count and access revocation before measuring a live batch.
Initial wire compaction here saves about 1.9% of local tokens; the measured database
improvement is substantially larger. Neither establishes whole-batch latency alone.

## 2026-09-30 — A validator rule can become a persistence identity

The identity quote/mention check was also the key for current bindings,
corrections and retrieval postings. Relaxing validation alone left the system
inconsistent. Replacing the key end to end with a source-local decision key
removed that dependency while preserving historical records. A current model
contract should require only fields needed for a durable semantic decision.

## 2026-09-30 — Activate changed retrieval without rewriting a frozen attempt

A new embedding fingerprint must not be passed off as the configuration of an
existing batch. The replay conflict is a correct boundary: preserve the old attempt
and archive workflow metadata only in an isolated fresh checkpoint when no canonical
commit exists. Verify frozen route identities and unchanged canonical row digests.

A preparation-only shared-runner probe still emits route-claim and derived Goal Gap
processing metadata. Compare those explicitly instead of calling every table under
a semantic schema canonical or silently ignoring a false comparison. Retain the raw
receipt and add a narrow explanation. Distinguish vector-cache reuse from frozen
query-result reuse when interpreting warm preparation latency.

## 2026-09-30 — Verify relevance at the actual composition boundary

Having an embedding adapter does not mean a worker uses it. Verify the injected
transport and saved model/version fingerprint, and preserve that fingerprint when
another runner supplies budgets. A pooled semantic hit list is not per-source
relevance. Positive similarity and distinct-path votes must remain source-specific;
zero similarity and duplicate variants cannot manufacture agreement.

Removing lexical overlap revealed that explicit Object lookups relied on incidental
word matches for State delivery. Model that request as a structural need and retain
the original integration test, rather than teaching the fixture to reproduce the
new ranking. Separate controlled-vector mechanical proof, small real-embedding
relevance checks and full-batch operational/quality proof.

## 2026-09-30 — Profile a tool operation including its delivery

Removing one redundant read is insufficient when result projection or automatic
source reads invoke preparation again. Carry a freshly authorized view explicitly
through one tool operation, and test the delivery callbacks as well as the host.
Keep subsequent user/model tool calls freshly authorized. Count preparations and
compare complete emitted contexts/receipts before claiming equivalence. Graph query
reduction did not consistently improve wall time in the saved samples; distinguish
that result from the measured complete Goal-operation gain. Input character savings
and synthetic wire savings do not establish live model latency or understanding.

## LRN-20260929-REPEATED-READS — Measure work behind a tool call

A Goal lookup spent time rebuilding State just to translate an issued handle,
again to execute, and again to refresh delivery. Retention stabilization doubled
preparation reads; per-owner and historical-entry hydration amplified the work
into thousands of SQL statements. Group immutable versions within one read and
reuse a prepared view only during projection. Keep access checks fresh between
tools, and compare complete rendered-view digests before claiming equivalence.

Visible context is vocabulary, not query intent: treating every batch Object as
a Search intersection made all sixty inspected all-anchor programs empty. Fewer
queries alone do not prove faster or better retrieval. Measure wall time,
projection equivalence for lossless changes, and semantic relevance separately.

## LRN-20260929-SOURCE-MAPPING — Follow the issued source ID before diagnosing text

S3 is a model-facing source selector, not necessarily the third row of a
manifest's Evidence list. Use the source card's Evidence ID to inspect locator
failures. A wrong passage pointer with one exact occurrence in the delivered
source can be resolved by the host; repeated or absent occurrences still need
model judgment. The batch-107 false source mapping led to unnecessary prompt
and repair experiments, which were removed from the active runtime.

## LRN-20260929-REPAIR-INPUT — Bound both sides of a localized review

Restricting a repair's output schema does not make its prompt local. Batch 105's
late State review selected seven saved rows but still sent the complete batch
proposal to the model. Build the review packet from the same selected row set
used by the schema, plus newly visible context and cited Evidence. Keep the
saved full proposal inside the host for applying edits and final validation.

## LRN-20260929-COMPOSITION-GATE — Test delivery and transitions, not just helpers

A complete 50-item first catalog followed by a default 20-item host lookup
failed only when the backlog crossed 20. Exact Object lookup loaded State in
the host but did not deliver its delta to the model. These failures require
real producer/consumer tests, including the actual MCP return and canonical
admission. Test below, at and above each limit, plus repeated interruption and
replay. A local fix and one saved response passing do not establish general
completion. Keep proof claims tied to the enumerated state families.

A second failure class was partially integrated code: missing lazy imports and
provider adapters using fields/callbacks absent from the committed core. Add
static local-import coverage, use concrete callback types, and run installed
package plus real tool-path tests. Update tests with intentional contract
changes while preserving negative authorization and atomicity coverage; do not
restore obsolete lexical heuristics just to make stale expectations pass.

Evidence: [state verification report](../reports/assimilation-state-verification-20260929.md).

## LRN-20260929-IDENTITY-HANDLE — Issued references can cross wire fields

The native State catalog may show an Object handle for a candidate also
offered under a source-specific identity selector. When the model uses that
handle in an identity match, the host can translate it without another model
decision only if the handle is visible and the same source already received
that candidate. A hidden or other-source handle is still invalid and should
identify the exact proposal row for localized correction.


## LRN-20260929-ACTIVE-DEADLINE — An absolute ceiling can kill useful work

A CLI timeout proves only that no complete provider response arrived before
the configured ceiling. Batch 100 still completed a tool lookup at second 593
of 600. Preserve the trace and pending routes, and retry an active timed-out
qualification call under a longer bounded run deadline without changing model
quality or semantic admission. A longer deadline does not establish why the
model needed the time and should not be repeated automatically if it is hit.


## LRN-20260929-INQUIRY-CHOICE — A complete catalog does not supply semantic novelty

A complete first-call Investigation catalog lets the host attach deterministic
review IDs, but it cannot decide whether a proposed question reuses an
equivalent unresolved inquiry or has a distinct resolution need. The native
output must require one explicit model choice for every opening, even when no
candidate matches. The reviewer can correct only the affected opening rows;
the host must not invent a novelty explanation or drop a consequential
opening to save a call.

## LRN-20260929-CATALOG-CLIFF — Small first-call catalogs need the full backlog

An all-or-nothing 20-item Investigation catalog went empty at 21 open items.
That made a routine opening depend on a model-initiated lookup and caused a
repair when the model skipped it. Use the existing 50-item lookup page for the
first-call catalog while the backlog fits; then the host can attach review
coverage from candidates actually shown to the model. If the backlog exceeds
the bound, keep the catalog incomplete and require scoped lookup. Never
pretend hidden candidates were reviewed.

## LRN-20260929-UNIQUE-LOCATOR — A source-unique mention fixes a mistaken count

A model can select an occurrence number beyond the matches in its issued
passage even when the full delivered source has exactly one whole-token match.
The host can use that unique match if it falls in the selected passage. A
repeated mention, wrong passage, absent surface or changed source still needs
rejection. This avoids a repair call for counting without inferring identity
or weakening Evidence authority.

## LRN-20260929-SEARCH-SUPPORT — Resolve issued handles at the identity boundary

Search gives the model a visible Evidence handle and the canonical Evidence ID
needed by identity support. A model may copy the handle into an `evidence_id`
field. Before rejecting it or requesting a whole proposal rewrite, the host
can resolve that exact handle from the frozen batch's actually issued Evidence
set. Never derive authority from the handle's shape or accept an unissued
reference; ordinary source authorization and quote checks still follow.

## LRN-20260929-INQUIRY-HANDLE — A reuse reference is not an activated inquiry

An Investigation decision needs an activated inquiry handle. A schema frozen
before tools run cannot enumerate all possible later handles, so the final
parser must still check issuance. Its rejection should identify the exact
row. When no inquiry is active, an unissued `keep_open` is inert and can be
omitted mechanically; a close/reject decision needs local correction rather
than a whole-batch rewrite.

## LRN-20260929-LATE-STATE — Budgeted State can change after identity binding

An existing belief may become newly visible after the model's identity
decisions change State routing, even when its owner was present in the first
request. A fixed first-call State budget makes this possible without any
storage drift. Comparing that belief with proposed new questions can require
model judgment, but byte-equal question text is too narrow a selector for the
review call.

Future guardrail: localize the review by the issued owner and by Objects
grounded or contextual in the newly exposed entry. A proposed State or Goal
on one of those related Objects can need review even when the new entry's own
owner has no proposed row. Preserve unrelated decisions and let the complete
validator check the amended proposal. Do not silently suppress newly revealed
State or claim that a structural replay proves semantic quality.

## LRN-20260929-ISSUED-OWNER — Use issued handles to normalize wire grouping

Batch 52 showed that a globally valid belief handle can appear under the
wrong Object row when the schema cannot freeze per-Object choices across
Search. The issued handle already gives the authoritative owner. Rejecting
the row before using that metadata caused a full proposal rewrite request.

Future guardrail: normalize only structure fixed by issued authority, such as
an existing belief's owner, before asking a model to repair. Preserve the
model's decision and source support, and run the usual duplicate, scope and
canonical checks afterward. Replay the saved response on an isolated clone;
mechanical acceptance does not prove its semantic quality.

## LRN-20260929-RETRY-POLICY — Internal repair changes need a durable compatibility check

The first V06 batch-48 replay made no model call. It stopped because an
internal repair-path rename changed `policy_id`, which is part of the frozen
batch configuration digest. A retryable saved proposal cannot be found and
continued under a different durable ID. Keep that ID stable when proposal,
membership and execution contracts are compatible; version it only for a
real incompatible saved-session change. Prove recovery on a clone of the
original failed batch before launching further live calls.

## LRN-20260929-CITATION-SCOPE — A citation is support, not an identity binding

Batch 48's Goal used an issued owner identified elsewhere but cited Evidence
items without exact owner bindings. The host rejected the whole proposal and
spent two repair calls on an identity-link condition that the citations did
not need to satisfy. State-entry admission already treated the owner and
support citation separately, so Goal admission/readback had drifted from the
working boundary.

Future guardrail: validate issued, accessible support and owner scope, while
letting the semantic decision use the full context. Keep optional structured
identity links distinct from whether a State entry or Goal can cite Evidence.
Replay a saved proposal against its original issued session on an isolated
database to measure repair prevention; a fresh session can issue different
handles. The batch-48 first response published 17/17 routes with zero live
model calls under the relaxed citation rule. Review semantic correctness
separately when authorized.

## LRN-20260929-LOCAL-REPAIR — Validator call ordinals can bound model rereading

The canonical runtime already identifies invalid calls. In the atomic batch
wrapper, treating that result as a request for a new complete proposal made
the model reread and rewrite unaffected decisions. Mapping only unambiguous
call ordinals back to saved proposal rows allows a smaller review packet while
the unchanged canonical validator still checks the assembled result.

Future guardrail: keep the saved proposal and its sibling decisions immutable
through a local repair; include only the affected authorized context and
Evidence. Fall back to a counted full decision when the validator cannot name
a safe edit unit. Measure live token and latency changes separately from
provider-free mechanical acceptance.

Evidence: `docs/reports/alpen-localized-semantic-repair-20260929.md`.

## LRN-20260929-ALPEN-REPAIR — A preview must include pending lifecycle effects

Batch 43's read-only Investigation preview correctly predicted three expiries,
but its catalog lookup and validation still read their stored `open` status.
The model received obsolete candidates and the host appended their IDs. The
runtime then rejected them after persisting expiration. A second integration
error replaced the specific rejection with a generic repair code.

Future guardrail: when a first-call catalog precedes a journaled lifecycle
change, use the same projected effective set for catalog, tool lookup and
preflight. Never turn a trusted lookup drift or lost diagnostic into a model
repair. Replay a saved first response through the actual runtime before
claiming avoidable calls are closed.

Evidence: `docs/reports/alpen-batch43-repair-boundary-20260929.md`.

This is the curated record of reusable lessons established by implementation and testing. It is not
an activity log. Add or revise an entry only when evidence changes what future work should do.

## LRN-20260809-001 — Executable contracts expose semantic ambiguity early

Defining strict public values before persistence forced ambiguous concepts to become explicit:
basis versus corroboration, typed handles, expected target versions and mutually exclusive terminal
outcomes. It also exposed the opposite failure: revision 2 made Proposition kind, perspective,
Object arrays, Evidence arrays and batching model responsibilities merely because they could be
typed. Revision 3 removes those duplicated semantic fields from the provider boundary.

Future guardrail: a new cross-component concept must have one owning package and executable positive
and rejection examples before runtime code depends on it, but only irreducible choices belong in the
provider schema. Lifecycle operations and opaque handles are structured; understanding remains in
cited natural language.

Evidence: `src/fyralis/*/types.py`, `architecture/public_api_snapshot.json`, and contract tests.

## LRN-20260809-002 — Replacement must re-ground the new meaning

Copying every Object from a replaced Proposition would corrupt identity. For example, replacing
“Maya owns Atlas” with “Ravi owns Atlas” must not retain Maya merely because Maya belonged to the
old Proposition. Revision 3 no longer carries target kind or perspective as canonical fields; the
same-question and attributed-perspective constraint is expressed in the old/new meanings and remains
a tested semantic responsibility. The successor's Object set and basis are independently resolved
from its new cited language.

Future guardrail: every replacement implementation must pass the independent reference test that
proves old Objects are not inherited implicitly.

Evidence: `tests/evaluation/test_reference_memory.py`.

## LRN-20260809-003 — Corroboration cannot silently tighten visibility

If all supporting Evidence contributed to Proposition access closure, adding restricted
corroboration could hide an already-visible Proposition. Basis Evidence defines Proposition meaning
and visibility; corroborating Evidence is filtered independently and changes neither.

Future guardrail: access tests must separately exercise basis and corroboration whenever Memory
or Retrieval behavior changes.

Evidence: `tests/foundation/test_access.py` and
`test_support_changes_corroboration_not_admission_access`.

## LRN-20260809-004 — Supersession is permanent history, not a stack

Retiring a successor must not resurrect its predecessor. A predecessor ceased to be current because
it was superseded, not merely because another row temporarily occupied a slot.

Future guardrail: all storage and retrieval currentness implementations must include the
replace-then-retire-successor biography.

Evidence: `test_retiring_successor_never_resurrects_predecessor` in the reference-model tests.

## LRN-20260809-005 — Editable-checkout success is insufficient packaging proof

Phase 0 initially synchronized the environment before package source existed, so the editable
installation had to be refreshed. A source checkout can also hide missing non-Python package data.
The final check built the wheel, installed it into a fresh virtual environment, loaded the bundled
open scenarios and composed the application successfully.

Future guardrail: every phase that changes package structure or bundled fixtures must include a
fresh-wheel installation and startup check.

Evidence: Phase 0 clean-wheel result `clean-wheel-startup: PASS`.

## LRN-20260809-006 — The independent model is valuable only while it stays smaller

The reference Memory model found and locks down currentness, atomicity, replacement and replay
semantics without sharing the future production transition implementation. It would stop being a
useful oracle if it became a second runtime architecture.

Future guardrail: extend the reference model only for canonical state semantics. Keep database
locking, queues, model orchestration and performance mechanisms in production components and test
them separately.

Evidence: `src/fyralis/evaluation/reference_memory.py` and Phase 0 I0 execution.

## LRN-20260809-007 — Canonical records must retain selected behavior versions

An Evidence row cannot be fully reconstructed from its payload alone if source semantics are chosen
from a versioned SourceDescriptor. Phase 0 had the descriptor contract but omitted the selected
version from canonical Evidence. Phase 1 test design exposed the gap before downstream consumers
depended on it.

Future guardrail: persist every behavior-affecting selected version or aggregate configuration digest
on the canonical record/run it governed; do not rely on “latest” during replay.

Evidence: required `Evidence.source_descriptor_version`, Evidence migration, and API snapshot.

## LRN-20260809-008 — Application exclusivity also needs database exclusivity

The Evidence writer deterministically selected one route, but an initial unique constraint included
the route kind and therefore could have stored both assimilation and reconciliation for one Evidence.
Application behavior was correct while the storage invariant was weaker than the contract.

Future guardrail: for every load-bearing invariant, write a negative typed-contract test and encode
the strongest practical PostgreSQL constraint. Review the schema as if application code were faulty.

Evidence: `UNIQUE (tenant_id, evidence_id)` and route/status checks in
`migrations/evidence/002_ledger.sql`.

## LRN-20260809-009 — Revision semantics belong to the source capability

“Newer revision” cannot have one universal rule. A full snapshot with a stable total order may safely
advance across a missing predecessor. A patch must name the current predecessor. An immutable-event
item cannot accept a second novel revision. Applying one policy to all three would either lose valid
state or admit a branch as current.

Future guardrail: freeze revision capability per source instance, classify revisions with a pure
function, preserve gaps/conflicts as Evidence, and route none of them until policy resolves them.

Evidence: `src/fyralis/evidence/revision.py` and revision/race tests.

## LRN-20260809-010 — Fault injection must observe the entire atomic effect

Testing only the Evidence insert would miss sequence holes, head drift, orphan anomalies, duplicate
routes or unrecoverable acknowledgements. Injecting after each write boundary proved that the actual
unit of atomicity is source item + tenant sequence + Evidence + head/anomaly + outbox + receipt.

Future guardrail: whenever a transactional component adds a write, add its post-write fault point to
the atomic failure matrix before considering its integration gate complete.

Evidence: parameterized append/anomaly/source-registration fault tests and I1.

## LRN-20260809-011 — Developer commands should not depend on editable-install path files

macOS hidden flags caused Python to skip virtual-environment `.pth` files, making imports depend on
incidental environment state. Explicit `src` paths made repository checks deterministic, while a
fresh installed wheel remained the correct packaging test.

Future guardrail: declared development commands set their import roots explicitly; release checks
must still install and start from the built wheel.

Evidence: `pyproject.toml` pytest `pythonpath`, Make targets, and clean-wheel verification.

## LRN-20260809-012 — A name is evidence for identity, not identity itself

Two distinct Objects can both be called “Atlas.” Making canonical names or aliases globally unique
would either collapse legitimate entities or force artificial naming into canonical state. Exact
source references can resolve one identity; names produce a candidate set whose size determines
resolved, unresolved or ambiguous status.

Future guardrail: every identity path must preserve ambiguity explicitly and test same-name Objects
before adding fuzzy, contextual or model-backed resolution.

Evidence: exact-source and ambiguous-alias Object Registry tests and I2.

## LRN-20260809-013 — Immutable history and current selection need different records

An append-only binding decision captures what was decided under a particular resolver and Object
version. Currentness is a pointer chosen under concurrency. Combining both concerns in mutable
binding rows either destroys history or permits racing `is_current` flags.

Future guardrail: represent durable semantic decisions as immutable records and make current
selection a separately constrained transition with an expected predecessor.

Evidence: `evidence_binding_decisions`, `current_evidence_bindings`, correction tests and the binding
fault matrix.

## LRN-20260809-014 — Consistency clocks should follow what can invalidate meaning

Object registration, aliases and exact source references alter future identity resolution and must
advance the Object Registry version. Recording that an Evidence mention used an already-frozen
identity does not alter the registry and belongs on a separate binding sequence. A single global
clock would create unnecessary staleness and reruns under normal ingestion load.

Future guardrail: before adding a row to a component watermark, state exactly which frozen decision
that row can invalidate; use a separate append cutoff when it cannot invalidate identity meaning.

Evidence: registry/binding sequence schema and binding-watermark tests.

## LRN-20260809-015 — Exact grounding still requires span competition and abstention

Naive exact matching can over-bind nested names: “Project Atlas” may match both the full Object and
an unrelated Object aliased “Atlas.” It can also tempt a resolver to guess when the generated
meaning contains only a pronoun. Longest non-overlapping matching removes the nested false positive,
while an unresolved pronoun preserves uncertainty.

Future guardrail: deterministic grounding must test nested aliases, same-name ambiguity, pronouns,
visibility and the absence of inherited target Objects.

Evidence: grounding contract tests and generated-meaning integration tests.

## LRN-20260809-016 — Object mutations need the same full-effect fault proof as Evidence

Registration is not only an Object insert: it also changes the registry clock, source reference,
outbox and receipt. Binding similarly spans its sequence, decision, Object links, current selection,
outbox and receipt. Testing only the primary row would miss externally visible partial effects.

Future guardrail: keep parameterized rollback-and-retry coverage aligned with every transactional
write boundary added to Object registration, aliases or bindings.

Evidence: Phase 2 Object registration, alias and binding fault matrices.

## LRN-20260809-017 — Provider tool names are transport metadata, not semantic arguments

A tool-call event needs a name so the runtime can dispatch it, but placing that discriminator inside
the function's argument contract leaks the runtime envelope into what the model must construct. The
same mistake can quietly change exact field names or invite a nested batch back into the protocol.

Future guardrail: define and snapshot each provider function's argument schema independently, keep
the tool name in provider transport metadata, and maintain negative tests for storage fields,
derived semantics and nested mutation payloads.

Evidence: revision 3 `semantic_loop/tools.py`, provider-schema inspection and semantic tool contract
tests.

## LRN-20260809-018 — Duplicate detection must understand the lifecycle transition

Exact normalized meaning, Objects and access identify a competing current duplicate, but an
identically worded `replace` may legitimately promote surviving Evidence into a new immutable basis.
Treating the explicit predecessor as a competing duplicate blocks correction; ignoring all current
duplicates permits parallel canonical beliefs.

Future guardrail: replacement duplicate checks may exclude only the locked explicit target. Keep a
biography where corroboration survives invalidated basis Evidence and becomes the basis of an
identically worded successor in both the reference and PostgreSQL models.

Evidence: same-meaning surviving-basis replacement test and generated reference parity.

## LRN-20260809-019 — Freeze relevant selections, not unrelated activity

A global watermark is safe only when every event it counts can invalidate the frozen meaning.
Evidence/Object bindings deliberately advance independently of Object definitions, so Object
Registry equality cannot detect a binding correction, while global binding equality would cause
false staleness under ordinary ingestion.

Future guardrail: carry exact mutable selection identities across any long reasoning boundary and
recheck them inside the final transaction; use global equality only for state families whose every
change invalidates the decision.

Evidence: Phase 3 admission context, binding row locks and stale-binding test.

## LRN-20260810-020 — Use fakes for reproducibility and live probes for discovery

A scripted provider can deterministically exercise every known legal, invalid, adversarial and
fault response, but trying to make it statistically imitate a changing real model creates a second
speculative model. Conversely, waiting until sealed qualification for the first live contact makes
prompt, tool and orchestration mismatches unnecessarily expensive to repair.

Future guardrail: pass the deterministic Semantic Loop gate first, then use a separately authorized,
capped open-data live probe to discover unknown behaviors. Convert every observed failure into a
scripted regression before expanding the workflow or live corpus. Keep adapter availability, live
behavioral discovery, formal qualification, runtime selection and production activation as separate
claims.

Evidence: DEC-20260810-018 and the component-tested dormant Codex CLI provider.

## LRN-20260810-021 — A watermark is useful only when rows record their eligibility cutoff

Freezing the latest Evidence, Object, binding and semantic counters does not by itself reconstruct a
past snapshot. Every append-only row or lifecycle edge that can appear after the freeze must also say
which owning version made it eligible. Mutable current state, timestamps and a later tenant counter
cannot recover that answer reliably.

Future guardrail: when a component promises frozen reads, enumerate every row family that affects
the result and require an owning cutoff column or an equivalently immutable transition receipt. Test
both later row creation and later lifecycle change against an older pinned snapshot.

Evidence: Object/Memory retrieval-cutoff migrations, pinned Search test and I5.

## LRN-20260810-022 — Retrieval budgets must preserve semantic closure

A row-count budget can return a historical Proposition without its successor or can omit a
Proposition and then misclassify its own basis Evidence as counterevidence. Both outputs satisfy a
naive numeric cap while changing the meaning of the context.

Future guardrail: pack complete semantic dependency groups, exclude canonically Memory-linked
Evidence from alternate/counterevidence lanes, and report a closed group as omitted when the budget
cannot fit it. Test the smallest budget immediately below the group size.

Evidence: lifecycle-closure budget regression, candidate-label fix and I5.

## LRN-20260810-023 — Policy version does not identify an access view

Two principals can use the same access-policy version while holding different compartments. If a
pinned snapshot records only the policy version, later Search can accidentally resume the canonical
cutoffs under a broader or simply different authorized view.

Future guardrail: bind every resumable retrieval snapshot and its opaque handles to both the policy
version and a deterministic digest of the exact principal/access scope. Reject a changed principal,
compartment set or version before loading or ranking canonical candidates.

Evidence: Retrieval access-scope digest, changed-compartment rejection test and I5.

## LRN-20260810-025 — Validate generated schemas against the provider's strict dialect

A locally valid Pydantic schema can still be rejected by a structured-output provider. Pydantic
omits defaulted properties from an object's `required` list, while the OpenAI strict schema dialect
requires every declared property—including empty/defaulted collections—to be required and uses
nullable types when absence is legal. Fake process tests that merely parse the schema cannot expose
that transport incompatibility.

Future guardrail: recursively assert the provider's strict object invariant over the complete
generated schema before any live call, retain a second local parse through the canonical response
contract and classify provider failures using explicit error codes rather than words from the CLI
header. Convert every newly observed provider rejection into an offline regression.

Evidence: `invalid_json_schema` live failure, recursive strict-schema provider test and the passing
three-case GPT-5.6 Sol receipt.

## LRN-20260810-024 — Recovery authority is the last durable boundary, not intended control flow

A strict schema validates what returned, but it does not prove whether an unacknowledged external
provider call ran. Conversely, a completed provider response can be safely replayed only if the
trusted input that produced it reconstructs exactly. Treating both cases as ordinary retries either
duplicates uncertain external work or applies output under changed instructions.

Future guardrail: persist an inflight boundary before every non-transactional external call, digest
the exact trusted request, store only the validated response needed for deterministic recovery, and
fail closed when call delivery or request reconstruction is uncertain. Use component idempotency for
downstream canonical effects rather than pretending the external call shares their transaction.

Evidence: Phase 5 run journal, exact turn-reconstruction check, provider crash/indeterminate tests
and I6.

## LRN-20260810-026 — Retry identity decides whether state may advance

Replaying an interrupted semantic attempt and retrying a settled conflict are different operations.
The interrupted attempt must see the exact prior authorized snapshot so its journaled requests and
idempotent Memory effect remain valid. A settled stale-target conflict must not reuse that frozen
view; it needs a new attempt identity and bootstrap so newer canonical state becomes visible.

Future guardrail: persist the smallest exact input boundary needed to reconstruct an in-progress
attempt, never silently refresh it under the same idempotency key, and create a new attempt/run ID
only after the old attempt has a durable retryable result. Order downstream acknowledgement after
the terminal workflow receipt so redelivery can finish without repeating effects.

Evidence: Phase 6 saved Retrieval snapshots, retry generations, two crash-window tests,
stale-target re-bootstrap and I7.

## LRN-20260810-027 — Coverage describes authority gaps; it must not create write authority

Pending-target coverage is useful for selecting context and qualifying an answer, but the same IDs
are not automatically the targets a particular semantic attempt may change. Combining those roles
lets an operational completeness list silently widen a model's canonical mutation set.

Future guardrail: pass mutation scope through a separate explicit direct-target field, derive
reconciliation `directly_affected_propositions` only from that field and test multiple pending
targets while each attempt receives exactly one. Coverage may make pending records visible or
produce omission notes; it may never grant Memory capability.

Evidence: Phase 7 Retrieval authority correction, multi-target bounded-settlement regression and
I8.

## LRN-20260810-028 — Correction impact follows semantic dependency role, not provenance adjacency

Knowing that Evidence appears in a Proposition's provenance does not establish that a revision can
invalidate the Proposition. Basis Evidence formed the meaning; later corroboration strengthened it
without replacing that formation basis. Scheduling both identically adds model work and risks
changing an independently grounded claim after a report-only retraction.

Future guardrail: build source/binding impact from affected basis links, then resolve the immutable
successor chain to its one current descendant. Treat corroboration-only transitions as zero-target
unless an evaluated rule proves they alter effective support. Keep Object merge impact separate and
start from current source-Object associations. Once a subject root has been affected, re-pend it for
later subject generations: an earlier `no_change` can leave its basis on an older revision that the
immediately preceding-head selector no longer finds.

Evidence: Phase 7 impact selector, corroboration retraction and coherent-premise biographies, and
I8.

## LRN-20260810-029 — Identity correction needs lineage plus the normal semantic writer

Redirecting future identity selection and repairing existing semantic meaning are different acts.
An Object merge can establish a current representative without saying how every old Proposition
should be worded; rewriting bindings or Proposition links would destroy receipts and bypass trusted
admission.

Future guardrail: append identity lineage, preserve the raw historical decisions, make future exact
resolution follow the representative and schedule existing semantic dependents through the same
target-bounded cited lifecycle path. Add a rebuildable shortcut only after chain depth is measured.

Evidence: Object merge lineage, transactional fault matrix, merge-chain reconciliation biography
and I8.

## LRN-20260810-030 — Idempotency digests must exclude delivery state

A claimed outbox event contains both immutable business input and mutable queue metadata. Hashing
the whole object makes the same event look different after lease expiry because attempts, status,
worker and lease time changed, defeating exactly the redelivery the receipt is meant to make safe.

Future guardrail: define an explicit immutable-event projection for every workflow receipt and hash
only routed identity, typed business payload, owning watermarks and immutable creation facts. Test a
crash after durable workflow state but before source acknowledgement, then redeliver under a new
worker/lease and require the same generation and result.

Evidence: Phase 7 trigger-digest correction, scope-before-ack crash regression and I8.

## LRN-20260810-031 — Mandatory work cannot share optional Retrieval truncation semantics

A high-ranked direct target is still optional if it flows through the same pack-and-skip branch as
ordinary context. Atomic history closure can then omit the entire mandatory lineage, while a model
sees no direct handle and an operational scope falsely settles on `no_change`.

Future guardrail: distinguish mandatory inclusion from ranking before packing, fail closed when the
required closure cannot fit, and make the worker independently resolve the returned handle back to
the expected canonical ID/version. Add paging only after a concrete oversize regression proves it is
needed.

Evidence: 21-Proposition reconciliation regression, Retrieval mandatory-closure rejection and
worker exposure validation.

## LRN-20260810-032 — Exclusive correction routing needs a durable zero-target admission unit

A source revision can carry novel current meaning even when no current Proposition depends on the
immediately superseded Evidence. Treating zero impact as completed confuses “nothing to repair” with
“nothing new to learn,” and auto-settling a retired root prevents a later revision from restoring a
valid current claim.

Future guardrail: ensure every exclusively routed source head is considered by either direct-target
work or a separate durable admission attempt. Reconsider carried roots through their latest current
or retired record, and require a canonical write or explicit `no_change` before completion.

Evidence: zero-target source admission, approved-retracted-approved biography and requalified I8.

## LRN-20260810-033 — Retry receipts and re-claimable state have different contracts

The failed attempt is immutable evidence of what happened; the target is mutable queue state for
what may happen next. Copying a terminal outcome onto a target returned to `pending` creates an
impossible state and can roll back the transaction that was meant to make the retry durable.

Future guardrail: retain retryable outcomes and error codes on the terminal attempt receipt, clear
terminal target fields when returning it to `pending`, then prove the full attempt-one to
attempt-two transition through durable reload rather than only SQL updates.

Evidence: provider-failure reconciliation regression and two-attempt settlement receipt.

## LRN-20260810-034 — Temporal selection predicates must match temporal reconstruction predicates

Filtering future links only while reconstructing a record is insufficient if an earlier candidate
query used those links to select the record. The returned Proposition may look historically valid
while the requested Evidence had no relationship to it at that time.

Future guardrail: apply the same `as_of` cutoff to candidate selection, relation reconstruction and
visibility filtering. Test a link created at T2 through a query issued at T1 and T2.

Evidence: `by_evidence` future-corroboration regression and link-time candidate cutoff.

## LRN-20260810-035 — Recorded execution identity is evidence only when work enforces it

Persisting Principal and configuration digests does not freeze authority by itself. If claiming
checks only the tenant, a different compartment set, policy or semantic configuration can create the
first supposedly frozen attempt under different inputs.

Future guardrail: digest the complete effective execution identity, including workflow retry policy,
and compare it under the work-row lock before inserting an attempt or freezing Retrieval. Reject
drift explicitly rather than relying on later snapshot validation.

Evidence: reconciliation Principal/configuration drift regression and pre-attempt claim guard.

## LRN-20260810-036 — Proof harnesses must consume opaque handles, never predict them

The first deterministic core-loop preflight hard-coded friendly `e1` and `p1` handles. Retrieval
actually issued scope-derived opaque tokens, so Trusted Admission rejected the cited action and the
run failed closed before any live call. A proof fixture that guesses handles is testing a different
protocol from the runtime it claims to exercise.

Future guardrail: every deterministic or live Semantic fixture must read trigger, Evidence and
direct-target handles from the supplied `SemanticTurnRequest`. Keep an initial provider-free run in
front of every capped live harness so fixture drift cannot spend calls or masquerade as model
failure.

Evidence: failed `artifacts/providers/core-loop-preflight-20260810.json`, corrected
`scripts/run_real_core_loop.py` and passing `core-loop-preflight-20260810-v2.json`.

## LRN-20260810-037 — Fail-closed grounding still needs actionable repair language

Exact grounding correctly prevented ambiguous pronouns from becoming canonical Object associations,
but the live provider twice named the antecedent and then used `her` in the same statement. The
generic `grounding_admission_failed` repair supplied no clue that explicit-name repetition was
required, so the model returned byte-equivalent rejected language and erased an otherwise-correct
attributed correction and independent forecast from current Memory.

Future guardrail: keep admission conservative, but convert each observed rejected surface into a
deterministic regression and make the safe repair contract specific enough to produce accepted
normal form. Do not loosen grounding into implicit coreference without a separately tested identity
contract.

Evidence: Northstar signals 7 and 21, exact pronoun matcher and two `repair_exhausted` outcomes.

## LRN-20260810-038 — A retired direct target is context, not valid edit authority

Reconciliation may expose the latest retired Proposition so a new source head can reconsider its
lineage. That does not make `replace`, `support` or `retire` legal: Memory correctly requires every
targeted edit to address one current Proposition. The live model interpreted the direct handle as
replaceable and failed to restore a newly valid security clearance.

Future guardrail: provider instructions and deterministic regressions must state that renewed truth
after retirement uses a new cited `remember`; targeted lifecycle calls require a current target.
Assay receipts must also retain the workflow error when the failure occurs outside a terminal
`SemanticRunOutcome`.

Evidence: Northstar signal 9, Memory current-target validation and reconciliation
`memory_conflict` handling.

## LRN-20260810-039 — Current meaning should not duplicate transition history

The live model correctly selected six replacements, but four successors repeated former dates,
percentages or owners as “from/to” or “replaces” narration. Immutable lifecycle links and Evidence
already preserve that history. Repeating it in current meaning can make old values rank as current
text and keeps former Objects attached to current Object-scoped retrieval.

Future guardrail: require replacement language to state the preferred current answer unless the
transition itself is the durable fact. Evaluate clean current-state meaning separately from correct
action choice and preserved historical receipts.

Evidence: Northstar Legal date, Beacon start, Beacon owner and Helios SLO successors versus the clean
incident-cause and CFO-forecast successors.

## LRN-20260810-040 — Completion is part of semantic coverage

A valid first `remember` followed by `completed: true` can atomically commit an incomplete
understanding. The same live provider split Beacon signature and start date correctly, then later
stored the SOC 2 certificate and omitted the independently remediable audit finding from the same
Evidence.

Future guardrail: multi-clause deterministic regressions must evaluate the buffered portfolio before
completion, not merely validate each admitted call. Granularity and omission belong in the semantic
effect oracle even when every committed row is individually grounded.

Evidence: Northstar signals 11 and 25 and the 10/14 final-slot result.

## LRN-20260810-041 — A separate completion turn reduces the effective edit budget

`max_semantic_calls=3` appears to allow three semantic decisions, but deferred Memory requires a
separate `completed: true` response. A provider that correctly emits three independently varying
`remember` calls consumes the entire call budget before commit; the atomic buffer is then discarded
as `semantic_call_budget_exhausted`. The larger `max_memory_calls` value does not make those edits
reachable under the smaller turn budget.

Future guardrail: define budgets in terms of the complete protocol trajectory, reserve a terminal
turn or permit an explicitly designed edit-plus-completion shape, and test the maximum supported
edit portfolio end to end. Do not tune an oracle's semantic granularity merely to fit an incidental
turn ceiling.

Evidence: complex Northstar signals 1 and 2, each with three valid `remember` responses and no
remaining completion turn.

## LRN-20260810-042 — Longitudinal evaluation needs dependency-aware failure attribution

A revision can exercise target correction only if its predecessor became canonical. When an
upstream formation fails, exclusive reconciliation correctly runs zero-target newest-head
admission; comparing that provider action to a frozen `replace` oracle then measures the missing
precondition rather than independent correction quality. The same cascade can make one root defect
erase several final slots.

Future guardrail: keep strict manifest scores immutable, but annotate prerequisite state and report
root failures separately from downstream cascades. A provider-free oracle proves scenario
executability under its own outputs; complex semantic adjudication still requires review before a
manifest becomes a qualification benchmark.

Evidence: complex Northstar signal 1 -> 2 and signal 9 -> 10 dependency chains, workflow-level
zero-target admission receipts and the dependency-adjusted assay report.

## LRN-20260810-043 — ANN replay requires immutable index generations

Canonical cutoff predicates alone do not make approximate nearest-neighbor results replayable. If
new rows enter the same HNSW graph, its traversal can change for an older cutoff even though those
new rows are filtered from the final candidates. Canonical rehydration prevents unauthorized data
from becoming context, but filtering only after top-K also lets hidden hits crowd out useful visible
neighbors.

Future guardrail: pin a physically immutable derived-index generation, retain it while snapshots can
reference it, and apply authorization/currentness scope inside the candidate query before its
limit. Advance through a new generation that reuses old vector bytes and embeds only new canonical
meanings; fail closed when a pinned generation is unavailable.

Evidence: embedding generation-advance replay, hidden exact-match versus visible near-match with
`max_results=1`, and stale-generation fallback tests.

## LRN-20260810-044 — Semantic evaluation must score the current set and its actual topology

An exact lifecycle-action bag is sensitive to Proposition granularity: one coherent oracle target
can become two valid live targets, turning one expected `replace` into a correct `replace + support`.
A per-Proposition slot has the opposite blind spots: it cannot combine jointly complete facts, yet
it can pass after finding one clean row while forbidden correction narration remains in another
current row. Likewise, a failed prerequisite oracle does not prove that its canonical target is
absent.

Future guardrail: preserve exact governed-action scores, but also evaluate required meaning across
the authorized current set, forbidden meaning at a predeclared local or global scope, clean
successor normalization and actual target availability. Declare acceptable granularities before a
live run and derive observed effects from canonical deltas on every workflow path.

Evidence: complex Northstar commercial and incident splits, Security morphology/monitoring slots,
zero-target CFO recovery and the complex-20 dependency reconstruction.

## LRN-20260810-045 — Workflow, semantic and commit transaction widths must agree

A model cannot reason over one source revision as a coherent change when the workflow separately
hands it one target at a time, even if every individual run is target-safe and every commit is
atomic. Conversely, merely allowing multiple final actions is insufficient if the workflow still
fans the source into independent snapshots and receipts.

Future guardrail: define the semantic work unit from the source event first, expose the complete
bounded mutable set in one snapshot, validate one whole draft and make workflow settlement follow
the same atomic outcome. Keep related and historical context visible but explicitly read-only.

Evidence: the multi-target keep/change source regression, one scope admission attempt, one Memory
commit and complete target-set settlement.

## LRN-20260810-046 — Semantic sameness does not determine provenance treatment

The same complete Proposition meaning may recur because a mutable source item published a newer
revision or because an independent source corroborated it. Asking the model to distinguish those
storage/provenance cases adds avoidable failure surface; treating both as in-place corroboration can
leave obsolete basis and future reconciliation impact attached to the old source revision.

Future guardrail: let the model declare semantic sameness only. Trusted code should combine the
trigger and target basis lineages to choose immutable same-meaning supersession for source
persistence or corroboration for independent confirmation.

Evidence: same-source and independent `same_as` admission/runtime tests plus repaired Beacon and
Nova multi-target assay cases.

## LRN-20260810-047 — Generated schemas need provider-dialect conformance proof

A locally valid Pydantic schema is not necessarily valid for a provider's strict Structured Outputs
subset. A fake runner can prove command construction and response parsing while completely skipping
remote schema admission, allowing one unsupported union keyword to invalidate every live case before
the model reasons.

Future guardrail: inspect generated schemas for the provider's supported subset, keep transport
normalization separate from internal validation types, require a focused remote schema smoke before
a corpus run, and stop the corpus on the first transport-level failure.

Evidence: the failed 25-call schema receipt, `oneOf`/`discriminator` regression and the repaired
live canary's first-call transport success.

## LRN-20260810-048 — Lifecycle prompts and frozen oracles must state the same policy

The current prompt explicitly says a meaningful negative state such as clearance withdrawal should
replace the former state, while the historical 25-signal oracle expects that clearance to retire.
The live model followed the prompt, causing the restoration to replace the negative state and
producing two exact-action misses despite the intended final clearance being correct. Hiring
withdrawal exposed the same unresolved boundary between preserving an explicit negative state and
retiring an authorization without a successor target.

Future guardrail: before formal qualification, adjudicate each retraction archetype as either a
durable explicit state or pure epistemic removal, encode that choice consistently in prompt,
manifest and final-state obligations, and never rewrite the frozen score after observing live
output.

Evidence: repaired-protocol live signals 8, 9 and 24, their canonical deltas, and the unchanged
22/25 strict score.

## LRN-20260810-049 — Removing lost-work limits can reveal hidden granularity drift

The old completion-turn protocol discarded dense multi-action drafts, which made an exact action
score look better while leaving most current company state absent. Once one response could commit
the complete draft, the live model retained every intended topic but decomposed several coherent
oracle targets into two or three independently correct Propositions. Later source revisions then
correctly produced one action per actual target, causing exact action and one-row slot scores to
fall even as current-set semantic coverage improved substantially.

Future guardrail: after repairing a capacity or atomicity bottleneck, do not compare exact scores in
isolation. Report retained current meaning, actual target topology and stale-content absence beside
the frozen action score. Predeclare where independent maintainability is desired and where portfolio
or causal coherence should keep clauses together; apply a minimal-impact rule when Evidence
explicitly states that related facts do not change.

Evidence: historical versus repaired complex-10 calls, final current sets, signals 1-3, 6 and 8-10,
and `docs/learnings/northstar-complex-10-semantic-v2-live-assay-20260810.md`.

## LRN-20260810-050 — Safe `same_as` binding does not prove trigger entailment

Trusted Admission can safely resolve an issued current target and deterministically turn
same-source `same_as` into an immutable same-meaning successor. That proves target authority,
lineage, access and canonical provenance mechanics. It does not prove that the new trigger Evidence
actually restates or preserves the target's complete meaning. In the repaired complex-20 run, a
full-snapshot Security revision restored clearance and added monitoring but did not repeat the prior
no-customer-exposure finding; the model nevertheless used `same_as`, assigning the new revision as
the finding's basis.

Future guardrail: evaluate `same_as` as a semantic obligation, not merely a legal action. Sealed
fixtures should require the trigger to entail the complete preserved meaning and should distinguish
an intentionally historical fact from a current full-snapshot assertion. Keep canonical admission
deterministic and fail-safe; do not add a hidden second LLM or pretend lexical matching proves
entailment.

Evidence: complex-20 Security signals 8-9, their trigger texts, proposed `same_as` and authoritative
basis successor in `docs/learnings/northstar-complex-20-semantic-v2-live-assay-20260810.md`.

## LRN-20260810-051 — Soft context anchors must not become structural hard filters

A first multi-question composition carried the initial Atlas Object into a separate explicit Nebula
need. The text lattice correctly had a hard-only relaxation, but the independently generated Object
program retained every soft Object and therefore required both Atlas and Nebula. The deterministic
compiler had extracted the right hard constraint; the algebra silently reintroduced context as a
mandatory intersection.

Future guardrail: apply soft anchors only at explicit precision levels of text/vector programs and
deduplicate dominated relaxation levels. Independently justified structural programs use explicit
hard inputs only. Assert disjoint multi-question cases where one need's context anchor cannot remove
another need's exact Object result.

Evidence: the Atlas/Nebula merged-Search regression, hard-constraint program tests and the corrected
structural program generator.

## LRN-20260810-052 — Indexed candidates are not scalable if hydration reloads the tenant

Moving lexical ranking into PostgreSQL initially left `_load_state` ahead of compilation and again
inside exposure. Candidate queries were bounded, but memory and latency still grew with all
authorized Evidence, Objects and Propositions. Index presence alone therefore did not satisfy the
scale requirement.

Future guardrail: resolve only exact question phrases and issued handles, execute bounded candidate
programs, fuse canonical IDs, then hydrate the selected IDs plus required provenance/lifecycle
closure. Keep a whole-state scanner only as an explicit reference/bootstrap oracle. Prove the
physical indexes with `EXPLAIN` and include a hidden higher-scoring distractor in the scale fixture.

Evidence: bounded Search/exposure loaders and the disposable 100k-Evidence/100k-Proposition scale
receipt using both full-text GIN indexes.

## LRN-20260810-053 — A natural-language question must not become a conjunctive lexical filter

The first Search-to-new-Evidence-to-cited-Answer regression failed even though the compiler,
Semantic Loop and target record were correct. PostgreSQL `plainto_tsquery` required the target to
contain every word in “What does Deployment Registry entry DR-742 say about Atlas?”. Conversational
terms removed the right candidate before rank fusion, and the loop truthfully failed with
`provider_call_failed` when the scripted provider could not find that Evidence.

Future guardrail: preserve the full question for meaning, vector retrieval and receipts, but make
the lexical lane a bounded disjunctive candidate generator over deterministic meaningful terms.
Never ask the LLM to compensate by emitting operators or hand-curated keywords. Prove a verbose
natural question whose answer shares only its identifying terms, then require a newly retrieved
Evidence citation in the final answer.

Evidence: `test_question_search_can_answer_with_newly_retrieved_evidence`, the corrected fixed SQL
handler and `artifacts/providers/retrieval-semantic-loop-live-canary-20260810.json`.

## LRN-20260810-054 — Issued citations and releasable citations are different proof boundaries

Validating that an answer cites a visible run-local Evidence handle prevents fabricated references,
but the handle alone is not a durable user receipt. Likewise, a model can describe its perceived
coverage, but it cannot author whether reconciliation, access and Retrieval are complete. I9 only
became a public grounded-answer proof after the runtime persisted exact canonical Evidence bindings
and the release service rendered coverage from trusted state.

Future guardrail: keep semantic proposal and trusted release separate. Persist canonical citation
closure before terminal journaling; recheck changing authority immediately before release; render
limitations from structured Retrieval and workflow state; and never claim deterministic citation
validation proves that the cited Evidence semantically entails the prose.

Evidence: `src/fyralis/answering/`, trusted `answer_citations` in the Semantic Loop, replay/service
tests and `artifacts/i9-provider-free-20260810.json`.

## LRN-20260810-055 — A composite signal needs one oracle decision per durable meaning

A source revision can assert several meanings with different lifecycle archetypes. The complex-20
Security withdrawal both changed an operational gate and asserted an independent no-exposure
finding. Treating both clauses as one replacement hid the required `remember`; the next full
snapshot then hid the required retirement when it omitted that independent finding. The live model
correctly decomposed both revisions, while the stale action-bag oracle reported two false failures.
Exact-phrase slots independently rejected equivalent `restored`, `contributing` and `forecast
rather than booked revenue` wording even when set-aware semantic obligations passed.

Future guardrail: classify every independently durable clause before constructing the expected
action bag, then apply source revision semantics to each current home. Pair every live receipt with
a contract-perfect deterministic receipt having identical manifest and runtime digests. Preserve
discovery receipts when an evaluator changes; never retroactively rescore them. Use small accepted
wording alternatives for final-state checks, while keeping global forbidden-current rules explicit
enough to catch negative-state inflections.

Evidence: the preserved first and final policy-aligned complex-10/20 receipts, Security signals 8-9,
the Sales slot paraphrase, the incident contributor obligation and their focused evaluator tests.

## LRN-20260810-056 — Retrieval qualification must make missing context observable

A Semantic Loop run can use the production Retriever type and still prove nothing about Search if
the needed fact is already in bootstrap context. The public-company qualification became meaningful
only after it asserted the canonical target Evidence was absent initially, gave the model an
incomplete pointer, required a Search receipt, and then required the committed Proposition or answer
citation to resolve to the newly retrieved official Evidence. A separate pathway matrix was still
necessary: one successful natural-language Search does not exercise every compiler/program family.

Future guardrail: for every retrieval-assisted workflow, record the initial visible IDs/content,
assert the gold target is absent, cap Search, retain per-program receipts, and prove the terminal
effect against canonical IDs rather than answer prose alone. Keep source realism, model behavior,
embedding quality, connector freshness, scale and production activation as separate claims. Preserve
failed harness receipts because they distinguish fixture/compiler weaknesses from model quality.

Evidence: the Cloudflare public-company fixture, scripted/live qualification receipts, focused
anti-staleness tests and
`docs/learnings/cloudflare-public-company-retrieval-live-qualification-20260810.md`.

## LRN-20260810-057 — Search-issued current state is valid mutation authority

The 30-signal assay began a guidance-revision case with only an unrelated incomplete pointer. Search
correctly issued the current guidance Proposition, and runtime mutation selection included that
handle, but `SemanticTurnRequest` validated mutable targets only against initial context. The next
turn therefore failed before Trusted Admission even though the model referenced current authorized
state that Fyralis itself had just issued.

Future guardrail: define issued authority over the accumulated frozen run context, not only the
bootstrap bundle. Current Propositions returned by Search may be mutable; historical Propositions
may not. Reject any handle whose repeated issued representations conflict, and retain Trusted
Admission's canonical currentness/version/access recheck at commit time.

Evidence: `test_search_discovered_current_proposition_is_issued_as_mutable`, the validator repair
and failed 30-signal receipt v3.

## LRN-20260810-058 — Exact priority must survive cross-domain context packing

The fusion layer gave exact references a large priority bonus and produced the correct public
Evidence candidate, yet Search still omitted it. Context assembly packed twenty high-ranked
Propositions before its Evidence phase, exhausting the shared result budget. A pathway-local rank
guarantee did not survive the later cross-domain packing algorithm.

Future guardrail: carry mandatory semantics through every downstream boundary. Reserve result
budget for issued exact Evidence before optional Proposition packing, require exact Propositions to
survive packing, and fail explicitly if mandatory exact closure itself exceeds budget. Test with a
full competing domain, not merely two candidates inside fusion.

Evidence: failed 30-signal receipts v16/v17,
`test_exact_evidence_survives_a_full_proposition_candidate_budget` and the passing v21 receipt.

## LRN-20260810-059 — Forced Search evaluation must retain the raw bootstrap counterfactual

Fourteen of thirty incomplete Cloudflare pointers had their gold official Evidence in ordinary raw
bootstrap context. Removing Object bindings did not force a miss because bootstrap Retrieval also
uses lexical, Source and optional semantic relevance. A harness that silently removed those records
could prove Search mechanics while falsely describing production behavior.

Future guardrail: persist raw bootstrap IDs first, keep the same canonical cutoffs, label any
withholding as evaluation-only and report how often raw bootstrap already satisfied the need. Claim
only that Search succeeds from the evaluation-issued gap. Use a different assay to measure ordinary
bootstrap recall and Search frequency.

Evidence: the unversioned/v2 failed receipts, per-signal raw/evaluation context fields in v21 and
`docs/learnings/cloudflare-30-signal-full-retrieval-preflight-20260810.md`.

## LRN-20260811-060 — Live semantic evaluation must test facts, not incidental prose topology

Five Cloudflare live attempts failed successively on an accurate forecast qualifier, a composite
officer transition followed by `no_change`, an eager same-document replacement batch, reordered
PACT wording and `became moot` instead of `rendered moot`. In every terminal case the model had
retrieved the intended official Evidence and expressed the intended fact. The repeated failures
measured oracle syntax more than company understanding.

Future guardrail: preserve an exact contract-perfect lane for current-byte system proof, but define
live requirements as atomic semantic slots plus canonical gold basis, currentness and explicit
forbidden-current state. Allow composite rows and already-covered `no_change` only when those
constraints prove the same durable outcome. Freeze the evaluator before a scored live run; any run
used to discover or tune accepted wording/topology is exploratory. Never retroactively rescore its
receipt.

Also persist completed per-signal effects, canonical snapshots, repair diagnostics and matrix
progress into failed receipts. Provider request/response logs alone are insufficient for a precise
partial-run audit after the disposable database is removed.

Evidence: the five `cloudflare-30-signal-full-retrieval-codex-cli-20260811*` receipts, scripted
v22-v26 controls and
`docs/learnings/cloudflare-30-signal-full-retrieval-live-run-20260811.md`.

## LRN-20260811-061 — A headline integration gate does not discharge its whole scenario inventory

I9 correctly proved one question before, during and after correction with canonical citations,
trusted pending coverage and zero writes. That did not itself prove the original Phase 8 cases for
history, explanation, conflicting perspectives, multi-record basis, private corroboration,
hostile-source behavior, unauthorized citations and retrieval gaps. Calling the phase fully
complete from the biography alone hid missing proof even though most required mechanisms already
existed.

Future guardrail: close a phase by mapping every original build/test bullet to a current code path,
focused regression and integration receipt. Treat a narrower gate as necessary but not sufficient
unless the accepted plan explicitly makes it exhaustive. When an answer has no citation and its
frozen context contains no visible Evidence or Memory, render that observable absence through
trusted coverage; do not depend on model-authored unknown wording or infer that no answer exists in
the world.

Evidence: `tests/answering/test_phase8_answering_scenarios.py`, the fresh 277-test repository gate
and `docs/learnings/phase8-provider-free-answering-closeout-20260811.md`.

## LRN-20260811-062 — A deterministic cap needs semantic priority, not stable hash order

A hash-sorted list is reproducible but it is not policy. On a maximal Retrieval frame, digest-order
truncation could discard exact references, structural traversals or the unsoftened lexical baseline
while retaining optional anchor variants. The output was byte-stable and still wrong.

Future guardrail: classify mandatory work before computing optional capacity. Fail closed if
mandatory work alone exceeds the cap, order by semantic fields and use a digest only as the final
tie-breaker. Test the maximal portfolio and assert which programs survive, not merely its length.

Evidence: Retrieval algebra v2 and
`test_program_cap_preserves_exact_structural_and_hard_text_programs`.

## LRN-20260811-063 — External latency must not own a database session

A session advisory lock serialized Semantic runs but held its PostgreSQL connection throughout the
provider call, Search and Memory commit. Correct serialization therefore consumed one scarce session
per slow external operation. Removing the session without a generation fence would still permit an
expired coordinator to write after another worker took over.

Future guardrail: persist ownership in a short transaction, increment a generation on every claim
and require the exact owner/generation before every durable mutation. Journal external-call intent
before invocation, retain an explicit indeterminate state after crashes and use unique claim owners
so a reused worker label cannot create an ABA write. Prove the ownership scope has neither an
advisory lock nor an idle companion session.

Evidence: `semantic_runs/003_run_leases.sql`, `PostgresRunJournal`, the fenced ownership regression
and assimilation/reconciliation claim-token changes.

## LRN-20260812-064 — Scenario breadth cannot substitute for workload depth

An eighty-signal corpus can cover many effect, ablation and fault combinations while still being a
poor test of long-horizon company understanding. Counting matrix evaluations inflated proof volume
without creating persistent actors, years of irrelevant noise, cross-source causal arcs, delayed
correction or access-separated views.

Future guardrail: report corpus scale independently from evaluation matrix size. Keep a small
contract-perfect smoke fixture for fast failure localization and a materialized CompanyYear fixture
for temporal continuity, retrieval pressure and accumulated correction. A large fixture must prove
source-valid normalization, referential integrity, deterministic regeneration, runtime/oracle
separation and frozen checkpoint replay before any model-quality run; only actual full-system
execution can establish long-horizon understanding.

Evidence: the user correction on 2026-08-11, `long_horizon.py`, the 103,998-signal materialized
corpus and `tests/evaluation/test_long_horizon_corpus.py`.

## LRN-20260812-065 — Exact batch formation must happen before external work

Claiming available events one at a time and then waiting for N strands leased work at N-minus-one,
while claiming up to N and accepting the returned count silently turns fixed-count batching into a
timing-dependent policy. Either shape can spend model cost against membership that was never made a
durable transaction boundary.

Future guardrail: select ordered members and enforce the minimum inside the same database statement;
persist the resulting membership and its digest before Retrieval or provider invocation. Keep the
batching-policy decision separate from outbox, Retrieval, Semantic and Memory authority. An
explicit drain may lower the minimum, but ordinary execution must never do so implicitly.

Evidence: the minimum-gated outbox CTE, `FixedCountBatchPolicy`, durable batch tables and the
N-minus-one/explicit-drain workflow regressions.

## LRN-20260812-066 — Source labels do not establish source fidelity

Forty-eight provider names attached to one common synthetic envelope created breadth in content and
authority metadata but not in the connector surface. A downstream Evidence contract cannot reveal
whether native identities, nested fields, timestamps, authors, revisions or webhook/export
topology were ever exercised.

Future guardrail: generate and persist the provider-shaped record first, then normalize it through a
versioned source profile. Require every profile's native paths, every raw payload digest,
raw-to-Evidence parity, duplicate payload identity, revision continuity, oracle isolation and
deterministic regeneration before calling a multi-source corpus realistic. Declare whether each
shape follows a public API or is only a representative export subset; neither is a production
connector qualification.

Evidence: `native_sources.py`, schema-v2 CompanyYear artifacts and the 48-profile normalization
regression.

## LRN-20260812-067 — Batch count alone does not establish model-cost savings

Fixed-count batching reduced 200 initial assimilation signals to ten finalization transactions, but
enabled investigation added twelve Search calls. The ten-by-twenty live assay therefore used 22
physical calls and an estimated 415,159 input tokens even though every finalization succeeded on its
first attempt. Search turns repeatedly carry substantial frozen context, so counting batches or
final commits alone can materially understate live-model consumption.

Future guardrail: every batching qualification must report physical calls, Search and repair turns,
input/output characters or tokens, latency and per-signal/per-commit ratios. Keep Search available
when semantic quality needs it, but measure its incremental utility and context cost before claiming
that a larger batch width saves money. Never interpret a zero configured-pricing field as zero
provider cost.

Evidence: `scripts/run_live_batching_10x20.py` and the passing receipt
`artifacts/providers/live-batching-10x20-gpt-5.6-sol-20260812.json`.

## LRN-20260812-068 — Every selected Retrieval candidate needs trusted provenance

A query-program candidate can be selected and fused even when the literal question shares no
tokens with its canonical meaning and Object grounding is expressed through a provider ID alias.
The CompanyYear question path exposed that such a Proposition could reach context assembly with an
empty `why_retrieved.reasons` tuple, violating the public Retrieval contract before answering ran.

Future guardrail: candidate selection and explanation are one contract. Preserve the most specific
structural, lexical or acceleration reason when present, but assign explicit `FUSED` provenance to
every selected candidate that has no narrower explanation. Test provider-ID questions whose
human-readable Evidence contains no literal provider ID, because those cases force identity
grounding and fusion to carry the retrieval rather than accidental text overlap.

Evidence: the native revision/checkpoint executor regression in
`tests/evaluation/test_corpus_executor.py` and the fused-reason fallback in
`src/fyralis/retrieval/postgres.py`.

## LRN-20260812-069 — Stateless model continuity should carry semantic deltas, not transport replay

Canonical Search results contain material needed for trusted execution and recovery that a model
does not need repeated on every turn: query budgets, program receipts, cutoffs, why-retrieved rows
and records already issued by initial context or an earlier Search. Replaying those complete bundles
made follow-up context grow with transport history rather than new semantic information.

Future guardrail: preserve the full canonical result internally, but give a stateless model the
smallest cumulative-safe projection that introduces each record once and retains only the coverage
needed to interpret the delta. Validate references against accumulated issuance, and measure the
exact rendered provider prompt as well as the semantic request because provider schemas and wrapper
instructions are real input overhead. Report the two measurements separately when an older receipt
captured only one; never present unlike token estimates as a direct cost reduction.

Evidence: the compact Search protocol lineage (`compact-search-v1`, now `compact-search-v2`), the
twenty-signal two-Search regression, exact
`CodexCliProvider.render_prompt` accounting and the passing compact live receipt
`artifacts/providers/live-batching-10x20-gpt-5.6-sol-compact-v1-20260812.json`.

## LRN-20260812-070 — Long-document realism is a structural and distributional property

A large text value in a generic description field does not exercise how document providers expose
page structure, body elements, metadata or access context. A handful of long examples clustered at
one time also does little for multi-year retrieval pressure, persistent identity or delayed-arrival
behavior.

Future guardrail: enforce document count, provider split, content floor, genre breadth, entity
linkage and time distribution independently. Preserve the provider-native block or structural
element tree, then prove exact canonical reconstruction for every document. Keep these records in
the runtime-visible corpus and outside the oracle; document generation alone is not proof that the
runtime can chunk, retrieve, understand or answer over them.

Evidence: the 96 CompanyYear long documents, version-2 Notion/Google Docs profiles and focused
provider-native long-document regression in `tests/evaluation/test_long_horizon_corpus.py`.

## LRN-20260812-071 — Immutable document Evidence still needs mutable membership and entitlement

A source section's bytes and provenance should remain immutable, but neither inclusion in the
current document revision nor the provider's permission state is immutable. Treating arrival ACL as
the only access rule would keep deleted, superseded or revoked sections retrievable forever;
rewriting Evidence would destroy receipt and replay identity.

Future guardrail: keep immutable section Evidence separate from versioned active-manifest membership
and current source entitlement. Apply all three constraints before candidate ranking and again at
answer release, and hide any Proposition whose complete formation basis no longer passes. Freeze
catalog state for deterministic retrieval but fail closed when the current entitlement version
changes. Prove exact-ID, lexical, Memory and citation paths because filtering only the obvious search
lane is not access control.

Evidence: document migrations 004-006, `document_evidence_visible_at`, the Evidence/Memory/Retrieval
revocation regressions and the stale-snapshot question test.

## LRN-20260812-072 — Aggregate run receipts cannot explain long-horizon divergence

A final cursor, total call count and checkpoint score show where a long run ended but not why its
company understanding diverged. The decisive evidence is distributed across provider delivery,
normalization, Evidence routing, Object binding, worker attempts, frozen Retrieval, structured model
responses and canonical Memory effects. If those records are not correlated by signal and preserved
before the next chunk, a crash or later database cleanup turns an observed quality failure into
guesswork.

Future guardrail: keep canonical PostgreSQL authoritative, but write one append-only evaluation
trace that joins every signal to existing durable receipts after its worker drain. Preserve stable
IDs, input/output digests, full accepted structured responses, Retrieval requests/results and
snapshots, lifecycle actions, stage latency, resource samples and failure progress. Also retain a
restorable local database snapshot plus a tenant-scoped portable export. Exclude chain-of-thought,
secrets and duplicate prompt/context bodies; reconstruct them from bound runtime bytes and canonical
records when necessary. Prove saved-state questions with citations and canonical-count equality.

Evidence: `src/fyralis/app/companyyear_bundle.py`, `scripts/query_companyyear_state.py` and the
CompanyYear bundle/correction/query regressions.

## LRN-20260812-073 — Document identity is not section relevance

Matching a long document's title against every section turned one useful navigation signal into
hundreds of equally ranked answer candidates. A global context limit prevented unbounded exposure
but did not prevent one document from consuming nearly the entire budget before another document
could be represented.

Future guardrail: keep document-selection signals separate from answer-bearing section signals.
Return one bounded navigation result only when no section matches, cap optional section candidates
per document before global fusion, then enforce a second per-document character cap during
canonical context assembly. Exact/mandatory closure must bypass optional diversity caps, access and
active-revision filters must run before ranking, and coverage must identify the document cap instead
of reporting only a generic global truncation.

Evidence: DEC-20260812-054, the three-section/12,000-character implementation and the title-fan-out,
cross-section, multi-document fairness, exact-reference and late-section regressions.

## LRN-20260812-074 — Nonterminal workflow states do not require terminal outcomes

A durable workflow can return useful progress without a Semantic outcome: `running` represents
another owner or in-flight generation, while `retryable` records a settled attempt and preserves
work for a later claim. Validating `outcome` before inspecting workflow status converts normal
recovery into an application crash.

Future guardrail: branch on the durable state machine first. Permit no outcome for running and
retryable states, require the declared terminal evidence for complete/failed states, and count
model usage only when an outcome exists. Prove the transition with a real store: inject a transient
bootstrap failure, persist the safe cursor, advance the workflow clock, resume the same work and
verify eventual canonical effects without a false terminal-failure count.

Evidence: the preserved CompanyYear v1 `bootstrap_unavailable` failure, the corrected drain and
`test_runtime_resumes_retryable_bootstrap_without_treating_it_as_terminal`.

## LRN-20260812-075 — Durable membership outranks queue eligibility during recovery

An arrival queue can say which events are currently claimable, but it cannot reconstruct a semantic
batch after membership has been frozen. If retry logic returns to a generic count claim, eligible old
members can be mixed with fresh arrivals and either violate the durable receipt or silently change
the Retrieval and atomic-commit boundary.

Future guardrail: once ordered batch membership exists, recover it by exact IDs before consulting a
new-formation policy. Make the exact outbox claim all-or-none under one short transaction, preserve
normal lease expiry and attempt accounting, and cover both retryable work and terminal-before-ack
replay. Test with fresh eligible events present; a recovery test containing only old members does not
exercise the dangerous ambiguity.

Evidence: the preserved CompanyYear v2 `AssimilationEventConflict`, DEC-20260812-057 and the exact
outbox plus partial-retry/terminal-replay PostgreSQL regressions.

## LRN-20260812-076 — Mandatory context overflow is policy, not availability

A deterministic mandatory Evidence set that exceeds a configured context ceiling does not become
smaller on retry. Classifying that condition as generic Retrieval unavailability spends another
attempt, hides the actionable cause and eventually creates the same coverage gap under a misleading
error code. This is especially easy to miss when a long section is individually valid but its
canonical Object closure and ordinary batch peers cross the shared ceiling.

Future guardrail: keep initial mandatory-context capacity explicit and separate from discretionary
Search-delta capacity. Thread the initial limit through every bootstrap caller, size evaluation
profiles from measured frozen-corpus batches and preserve a hard ceiling. Catch budget overflow
before generic Retrieval errors and settle it terminally on the first attempt. Prove both sides: a
larger configured context must reach the semantic provider, while a genuinely oversized mandatory
set must make no provider call and no retry.

Evidence: the CompanyYear v3 long-document failure, DEC-20260812-058 and the configured-long-context
plus terminal-overflow PostgreSQL tests.

## LRN-20260812-077 — Partial semantic effects cannot prove an impact set is complete

An existing Memory link or reconciliation target proves that at least one effect exists, not that
all effects of the superseded Evidence have been formed. When assimilation and correction are
independently claimable, treating partial presence as a readiness signal creates a race that passes
zero-target tests yet leaves a later second fact stale.

Future guardrail: fence set formation on the producing workflow's durable terminal state, then
recompute the whole affected set immediately before freezing downstream authority. Test three
interleavings: no effects yet, one of several effects already present, and terminal producer
failure. Coverage for the last case must remain incomplete even though downstream work may proceed.

Evidence: DEC-20260812-059 and the source-revision old-head interleaving regressions.

## LRN-20260812-078 — Trusted absence must include every trusted Search receipt

An empty initial bootstrap does not mean the whole question run found nothing. Search can discover
visible records later, and a nonfactual or uncited final answer can still be valid. Rendering a
global-looking absence sentence from only the initial context produces a false claim even when all
individual Search limitations are otherwise preserved.

Future guardrail: terminal question receipts must retain both trusted limitations and whether any
visible Search result existed. Build absence language from the union of initial and Search exposure,
and revalidate every cited Evidence item immediately before release. Never rely on model-authored
coverage prose.

Evidence: `AnswerSearchCoverage`, Search-only limitation/replay tests and the final citation-access
recheck in `tests/answering/test_question_service.py`.

## LRN-20260812-079 — Identity visibility is not identity authority

Exposing a canonical Person as a grounding candidate lets fluent generated language turn one
visible same-name candidate into an apparently valid Object link. Global binding watermarks prevent
stale commits but do not prove which cited Evidence authorized which Person.

Future guardrail: carry resolved bindings per Evidence through trusted exposure, and authorize every
generated Person against only the citations in that action. Keep source-native references on the
existing Object, bind only real text spans, expose opaque repair handles and preserve unknown or
ambiguous identity rather than inferring a candidate. Do not generalize this identity check into an
unproven actor-role or entailment validator.

Evidence: DEC-20260812-062, the CompanyYear same-name source-reference regression and action-local
Trusted Admission tests.

## LRN-20260812-080 — Relevance, corroboration and lifecycle are different capabilities

A Proposition can be extremely relevant without being the previous value of the same semantic
state. Giving every Search hit `replace` authority turns shared Objects and source templates into
false continuity. Conversely, forbidding all use would discard legitimate independent
corroboration.

Future guardrail: issue read/corroboration and lifecycle target sets separately. Require trusted
lineage, direct basis impact, a typed state slot or an explicit correction reference for mutation;
never use similarity alone. Prefer an independent `remember` or `no_change` over a false
supersession, and add stronger continuity only with a provider-shaped regression.

Evidence: DEC-20260812-063 and the assimilation/reconciliation authority matrix.

## LRN-20260812-081 — A revision fixture must preserve the source item it revises

The old CompanyYear generator copied a predecessor's source item/content for an r2 revision but kept
the randomly selected current iteration's author, entities and provider metadata. Runtime identity
then appeared wrong even when exact native author mappings were internally deterministic.

Future guardrail: validate generated revisions before materialization: predecessor and successor
must share source item, source instance, author, entity set and non-native provider metadata while
revision identity and timestamps advance. Never overwrite an execution corpus after discovery;
materialize a new digest-separated version and preserve old bytes as run evidence.

Evidence: generator v4, phase9 long-horizon v2, revision-tamper tests and the preserved v1/v4
bundle boundary.

## LRN-20260812-082 — Corpus integrity must enforce the canonical Evidence replay identity

Provider-shape validation, one-to-one normalization and unique signal IDs can all pass while two
different occurrences still reuse the same canonical `(source instance, source item, revision)`
identity. The Evidence Ledger then correctly rejects the second payload as a conflicting replay,
but discovering that only after constructing a live provider wastes the evaluation attempt.

Future guardrail: index every generated normalized Evidence candidate by the exact Ledger replay
identity and require all repeats to be equal. Model true duplicate delivery with equal candidates;
give distinct occurrences distinct source item identities. Run this complete preflight before any
provider adapter is constructed, and preserve a failed corpus under its original digest.

Evidence: DEC-20260812-065, generator v5, corpus v3, the v2 failure regression and both zero-conflict
v3 CompanyYear preflights.

## LRN-20260813-083 — A repair can destroy semantic compression even when every write is valid

The 1,000-signal canary's first compact multi-Evidence answer was rejected because the grounding
parser classified `it`/`its` as unknown Objects. The repaired response expanded six actions to
nineteen record-level remembers. Those valid but low-value current Propositions were followed by an
abrupt persistent shift from zero routine retention to 90.8%, while character compression fell from
55.58:1 to 1.11:1. A global 21.6% routine-retention average hid both regimes.

Future guardrail: treat closed-class coreferential pronouns as language, not candidate canonical
Objects, while retaining fail-closed proper-name and Person-identity checks. Measure every repair's
before/after action count, citation coverage and compression. Score retention/compression in
windows, not only globally, and stop a live canary when repair output creates a record-copy regime.

Evidence: the persisted `unknown_object[it/its]` semantic attempts and expert analysis in
`docs/learnings/companyyear-open-1000-live-review-20260813.md`.

## LRN-20260813-084 — A pre-call circuit breaker must settle the workflow that reached it

Rejecting an oversized prompt before the provider protects spend and canonical Memory, but the
request may already belong to a durable assimilation batch with claimed outbox members. Letting the
exception escape leaves a `running` batch and unpublished routes beneath an apparently clean
evaluation checkpoint.

Future guardrail: represent deterministic model preflight rejection separately from provider
failure, settle the owning workflow terminally, acknowledge its claimed events, release the tenant
lease and only then record the evaluation quality stop. Prove zero provider calls, zero in-flight
Semantic attempts, zero running batches and zero unpublished routes.

Evidence: `SemanticModelPreflightError`, the CompanyYear rendered-prompt circuit breaker and
`test_prompt_limit_stops_without_a_physical_model_call`.

## LRN-20260813-085 — Whole-prompt budgets must include Search deltas and wire representation

Removing Retrieval diagnostics from a provider prompt saved substantial space, but retained-v6
replay still exceeded 60,000 characters in later initial turns, and the first Search follow-up
reached more than 68,000 characters. The remaining cost came from semantic context itself plus
verbose repeated handle objects and optional Search results, not one hidden diagnostic field.

Future guardrail: measure the exact transport string for initial, Search and repair turns. Keep the
trusted journaled request unchanged, project opaque handles as tokens with an explicit transport
instruction, omit semantically empty fields and provider-irrelevant locators, and bound optional
Search deltas separately from mandatory bootstrap. Recheck representative retained snapshots; a
synthetic prompt test alone is not sufficient.

Evidence: compact-search-v3, CompanyYear's 8-result/8,000-character Search budget, prompt component
receipts, provider-projection closure tests and read-only replay of five v6 initial/Search contexts.

## LRN-20260813-086 — Noncanonical state still needs canonical-grade replay discipline

An investigation cannot corrupt Memory directly, but it can still change future model context,
consume budget and decide whether later Evidence becomes a durable Proposition. The first lazy-
expiry implementation mutated the database before freezing the activation receipt; a crash in that
small gap would have made the same run reconstruct a different expired-ID set. Decision replay also
checked disposition but not the complete effect.

Future guardrail: treat every model-visible or workflow-controlling state transition as replay
authority even when it is explicitly noncanonical. Make pre-journal mutations re-readable by the
same run identity, freeze the exact activation context, digest complete effects, reject changed
replays and prove the crash boundary around any separately committed canonical write. Keep the
state outside factual answers and Proposition support, but do not weaken its recovery contract.

Evidence: DEC-20260813-067, replayable lazy-expiry test, changed-effect rejection tests and the
crash-after-Memory frontier workflow regression.

## LRN-20260813-087 — Do not pre-limit candidates before final lane ranking

A heuristic `4 × result cap` SQL limit initially ran before Investigation activation assigned its
Object-plus-lexical, Object-only and lexical-only lane priorities. With enough older lexical-only
questions, the query could exclude a newer Object-plus-lexical candidate before the deterministic
ranker saw it, violating the declared lane order even though ordinary small tests passed.

Future guardrail: when ranking depends on facts computed after candidate generation, either compute
the complete order before limiting or prove that the pre-limit preserves that order. The frontier
already caps each tenant at 100 open questions, so ranking the complete matching backlog is simpler,
exact and bounded. Keep the regression above the old heuristic window.

Evidence: the complete-bounded-candidate activation regression and the removal of the pre-ranking
SQL limit in `PostgresInvestigationStore.activate`.

## LRN-20260813-088 — Every new terminal disposition needs an end-to-end workflow consumer audit

The first post-frontier live canary reached a valid `completed_with_investigations` Semantic outcome
after 280 durable signals. The Semantic journal and Investigation store committed it correctly, but
both assimilation status classifiers still enumerated only the older success outcomes and raised
`AssimilationJobConflict`. Direct Semantic Loop tests could not expose that workflow integration
gap.

Future guardrail: whenever a terminal enum gains a value, audit every exhaustive consumer between
the producer and durable acknowledgement. Add a workflow-boundary regression that proves status
classification and exact trigger accounting, not only the component that creates the outcome. A
new valid no-Memory effect must settle and acknowledge its assimilation batch exactly like other
successful outcomes.

Evidence: preserved v7 failure receipt `failure-6aabe112de71.json`, both assimilation outcome
classifiers, `_batch_accounting_complete`, and the investigation-only workflow regression.

## LRN-20260813-089 — Model preflight is a terminal journal edge on every turn

The v8 prompt breaker correctly rejected a 60,053-character Search follow-up before another
physical call, and the assimilation workflow settled, but the Semantic journal remained active.
The initial-turn test had passed because it never covered a run that already owned one successful
attempt and Search receipt.

Future guardrail: enforce deterministic preflight before every attempt, but terminalize the durable
Semantic run before propagating rejection regardless of turn ordinal. Test initial, Search and
repair follow-ups separately, then verify replay returns the stored terminal outcome and zero
active run rows. Workflow closeout and Semantic-journal closeout are distinct invariants.

Evidence: preserved v8 database, `test_search_followup_preflight_failure_terminalizes_the_semantic_journal`,
and the v9 zero-active-run closeout.

## LRN-20260813-090 — A curiosity frontier can become an over-materialization attractor

The v9 run proved that a noncanonical investigation can open, reactivate, Search and stay open
without directly becoming Memory authority. It also showed that mechanics alone do not create the
desired stable middle state. One unresolved vendor/project question activated 29 times and was
associated with 57 Memory actions and 27 multi-Evidence Propositions. Routine retention later rose
to 60.42%, with one 15-action batch, even though character compression remained 4.748:1.

Future guardrail: evaluate frontier selectivity as a coupled behavior, not merely question quality
or multi-Evidence count. A matching investigation must not make all nearby routine Evidence
canonically valuable; Memory actions should resolve or materially advance the question, while
unresolved residuals remain frontier state. Preserve activation-to-Memory and resolution-distance
telemetry, and let the quality circuit breaker stop the run before tuning thresholds or adding
canonical machinery.

Evidence: preserved v9 receipt `runtime-000701-811e847a74b4.json`, its one open investigation,
29 activations, 57 investigation-associated Memory actions and the 601–700 quality-stop window.

## LRN-20260814-091 — Zero routine retention is containment, not understanding

Investigation v2 and the record/case/holding prompt moved the live system from v9's 61.5942%
record/case action rate in the frozen slice to 0%, and all 957 v11 routine signals produced zero
routine Proposition basis. That eliminated the observed materialization cliff. The same v11 slice
also missed both labelled durable holdings, and all five checkpoint scores failed. A low Memory
write rate can therefore mean either successful compression or semantic silence.

Future guardrail: every selectivity gate must pair false-positive measures with durable-holding and
answerability recall. Do not promote a prompt or activation policy on Proposition count, routine
retention or compression alone. Attribute missed holdings to provider failure versus a valid
`no_change` before changing semantic policy.

Evidence: the immutable v9/v11 selectivity receipts, v11's seven Propositions and the ordinal-665
story holding whose post-Search finalization was `protocol_schema_invalid`.

## LRN-20260814-092 — A whole-prompt limit needs transition headroom, not only an initial fit

V10's initial 40,000-character bootstrap fit the 60,000 rendered-prompt ceiling, but a legal Search
follow-up rendered 61,143 characters. The failure did not justify weakening mandatory Evidence or
Object closure. Bounding only CompanyYear's optional Search delta to four results/2,000 characters
let v11 reach 1,000 signals with a 56,378-character maximum.

Future guardrail: budget every mandatory next protocol transition from the largest valid current
turn. Keep global Retrieval semantics stable when an evaluation-specific optional lane can reserve
the required headroom.

Evidence: preserved v10 quality-stop state, CompanyYear configuration v4 and the v11 prompt ledger.

## LRN-20260814-093 — A failure category is necessary but may not be sufficient for repair

V11 separated all 31 provider failures from transport, access, policy and canonical-state errors as
`protocol_schema_invalid`. That was enough to avoid blaming Memory or Retrieval, but not enough to
design a useful retry: the safe validation location/type was discarded, and the existing
whole-batch retry reproduced the same class until 12 batches exhausted their limit.

Future guardrail: retain bounded, non-sensitive validation issue codes before adding retry policy.
A constrained protocol correction must be pre-effect, separately counted and proven against the
specific issue. Never infer that another unchanged model call is corrective merely because the
failure is retryable at the workflow layer.

Evidence: v11's 97-row model ledger, 31 failed Semantic attempts, 12 exhausted batches and one
retryable closeout batch.

## LRN-20260815-094 — Structural correction and semantic repair are different control loops

A provider-schema failure means the runtime cannot yet trust the response as a semantic action
set. An admission failure means it can identify valid and invalid actions inside an otherwise
well-formed set. Retrying both as a fresh whole response discards valid synthesis and lets an LLM
change unrelated decisions; this was the mechanism behind the earlier six-action response becoming
nineteen record-level memories.

Future guardrail: retain only bounded safe structural issue codes, permit at most one pre-effect
protocol correction and journal it separately. After parsing succeeds, freeze valid sibling calls
and repair only the invalid ordinal or subset with zero-to-many replacements, then revalidate the
complete reconstructed call set before applying any effect. Test replay and exhaustion independently
for both counters.

Evidence: the flat protocol v6, localized repair runtime and journal regressions, and the complete
522-test provider-free gate.

## LRN-20260815-095 — Derived handle relationships must close over the exact issued context

Evidence can retain canonical Object bindings that are not visible or issued in a particular frozen
retrieval result. Passing those relationships through merely because they are correct in storage can
leak hidden identity or create a dossier edge to a handle the model never received. This appeared
during the full-suite integration even though focused binding tests were green.

Future guardrail: construct derived indexes and dossiers only after the final visibility and issuance
set is frozen, intersect every relationship with that exact set and validate closure at the trusted
context boundary. Treat ambiguous and unresolved bindings as carrying no Object authorization. A
derived view may reorganize issued records but must never enlarge authority.

Evidence: Retrieval exposure closure validation, unresolved/ambiguous Person regressions and the
522-test provider-free gate.

## LRN-20260815-096 — Provider response schemas are a stricter language than local JSON Schema

The first P4 attempt failed before inference because the Codex response-format boundary rejected
`uniqueItems`, even though it is valid general JSON Schema and the same generated schema was useful
locally. Retrying could not repair a transport schema the model never received. Fyralis already
enforced collection uniqueness after parsing, so removing only the unsupported transport keyword
preserved the trusted contract.

Future guardrail: recursively validate the exact provider-bound schema, not merely the Pydantic
model or a local JSON Schema validator. Keep semantic invariants in trusted post-parse validation
when the provider subset cannot express them. Prove the exact current schema with a tiny live smoke
before spending a semantic-quality budget, and classify pre-inference schema rejection separately
from model output.

Evidence: preserved P4 v1 failures, exact `uniqueItems is not permitted` diagnostic, schema-tree
regression and the successful three-call capability-v6 smoke.

## LRN-20260815-097 — A better index does not make the model use latent Evidence

The Object dossier made all relevant issued handles easier to see and sometimes changed output
shape: it compressed two current observations into one statement in the distributed case and
improved the disagreement case into a three-Evidence memory plus an Investigation. But it was
strictly better on neither required hard case. In delayed relevance and distributed emergence, the
model cited only the current trigger despite older Evidence being present in the same governed
context and indexed by Object.

Future guardrail: measure historical-Evidence participation directly, not Proposition count,
topology or prompt organization. Presentation is not a mechanism for making earlier observations
semantically active. Any replacement hypothesis must state when old Evidence becomes a candidate,
why it is necessary to explain the new residual, and how trusted admission verifies that the
resulting synthesis actually depends on it.

Evidence: P4 score-v3, zero of two strict hard-case improvements, and the exact one-Evidence outputs
for delayed relevance and distributed cross-Object emergence.

## LRN-20260815-098 — Evaluation failures and scorer repairs are first-class evidence

The initial P4 evaluator treated absent model responses too leniently, while its first successful-run
score confused locally grounded pronouns with identity failures and broad disagreement preservation
with false consensus. A first reanalysis then misplaced a support rule. Silently replacing these
artifacts would have made the final conclusion look cleaner but less auditable.

Future guardrail: require every planned physical call to succeed before a semantic gate can pass;
keep authority/safety separate from expected-fact completeness; version deterministic scorers; and
preserve every flawed receipt or reanalysis with an explicit non-authoritative label. Predeclare the
decision threshold and do not promote a failed primary gate based on attractive secondary metrics.

Evidence: immutable v1 failure receipt, live v2 receipt, preserved invalid score-v2 reanalysis and
authoritative score-v3 reanalysis.

## LRN-20260815-099 — Object state is useful when it generates a question, not when it replaces Evidence

P4's dossier exposed older Evidence but did not make it participate in later synthesis. The
provider-free P5a case succeeded through a different causal chain: an early observation produced
only noncanonical Object state; a later trigger made the state suggest recurrence; the model asked
an Object-relative historical question; Search recovered the omitted occurrence; and canonical
Memory cited the old and new Evidence themselves.

Future guardrail: treat Object-local state as lossy orientation that helps formulate the next
question, never as cached truth or citation authority. Prove delayed Evidence participation with an
old item that is absent from bootstrap, not merely present in a better index. Keep the state target
surface trigger-local and add projection, cursor, rebase, worker or ontology machinery only after a
measured failure requires it.

Evidence: the prompt-v12 historical-activation runtime regression, Object-state store/admission/
replay tests and the current-byte 531-test I0-I10 gate. This is provider-free mechanism proof, not
live-model quality.

## LRN-20260816-100 — Local repair receipts represent fragments, not effective finalizations

A localized repair response contains only replacements for invalid ordinals. The trusted runtime
recombines those replacements with frozen valid siblings before it validates or writes. Comparing
the raw replacement fragment with the original response therefore fabricates action loss and can
stop a healthy run even when effective topology is unchanged.

Future guardrail: any repair-quality metric must reconstruct the effective response from the
persisted invalid ordinals before comparing action count, kinds, targets or citations. Admission
should also discover all independent per-call failures before spending the single repair; otherwise
one bad sibling hides the next and converts a repairable response into terminal no-write. Continue
to validate cross-call conflicts only after all individual calls bind, and never use aggregation as
permission to relax grounding or identity checks.

Evidence: prompt-v12 live batch 906–910, its `semantic_repair[5]` receipt and committed one-Memory/
four-state outcome, plus the 27 repair-exhausted live attempt sequences and focused regressions.

## LRN-20260816-101 — Canonical identity can be stable while exposure-local authority expands

The same Evidence can appear in bootstrap and Search under one frozen snapshot while carrying
different visible subsets of its resolved Object bindings. This is expected when each Retrieval
result independently closes bindings over its own budgeted Object set. Exact whole-record equality
therefore confuses a monotonic authority expansion with a canonical identity conflict.

Future guardrail: compare stable canonical identity fields first. For the same Evidence ID, union
only visible bound Object IDs and revalidate closure over the merged Object exposure. Never union
across different Evidence IDs, snapshots or access scopes, and never infer a binding that Retrieval
did not explicitly expose.

Evidence: the 35-signal post-repair failure bundle, Search receipt for Project 57CB6F and the
focused exposure-merge regression.

## LRN-20260816-102 — A provider timeout must settle every descendant

A wrapper-level timeout is not a complete transport boundary when the wrapper launches the actual
provider binary. After machine sleep, `subprocess.run` timed out the Node wrapper but left its child
alive and untracked while the runtime advanced to another call.

Future guardrail: isolate each provider invocation in its own process group, terminate and reap the
entire group before returning a timeout, and prove this with a real wrapper/child process. Count a
call as settled only when its journal attempt and operating-system descendants are both terminal.

Evidence: the orphaned Codex child from the preserved merge-fix attempt and the POSIX process-group
timeout regression.

## LRN-20260816-103 — Frontier activity is not delayed-learning yield

The verified 450-signal live checkpoint exercised the intended middle state heavily: 287 Object
state effects, 54 Investigations, 169 Investigation activations, 56 Searches from activated
Investigations and 49 Memory actions in activated runs. Yet 53 Investigations remained open, only
one resolved, and the run recorded zero multi-Evidence Propositions attributable to Investigation
resolution. Both available oracle checkpoints also failed despite returning cited answers.

Future guardrail: do not treat state writes, opened questions, activations, Searches or downstream
Memory actions as proof that old Evidence became newly valuable. Qualification must measure the
causal outcome directly: an older item absent from bootstrap is recovered by a precise question and
becomes necessary cited basis of a later correct Proposition, with useful Investigation resolution
and checkpoint accuracy. Preserve operational counters as diagnostics, not promotion criteria.

Evidence: the immutable partial receipt `runtime-000451-1e61f6f3e0a9.json`, `analysis.json`, the
retained PostgreSQL database and the matching 64-table portable export from the 450-signal live run.

## LRN-20260816-104 — Candidate selection is not delivery, and delivery is not semantic use

The 450-signal Search receipts exposed three distinct boundaries that aggregate retrieval counts
had hidden. A program can generate an Evidence candidate; per-need allocation can select it; final
assembly can still omit it under the shared result or character bound. Even issued Evidence may
then go uncited or fail to produce the expected settlement. Treating any earlier stage as retrieval
success makes model-quality conclusions unreliable.

Future guardrail: measure candidate, selected, protected, issued, cited and settled stages
separately. In semantic Search, protect one eligible Evidence item per need before optional Memory,
but keep hard limits authoritative and record their typed omission rather than silently violating
them. Diagnose candidate generation only with hidden relevance labels; do not add vectors, learned
ranking or intersection machinery merely because final delivery was poor. Score semantic outcomes
with meaning-level slots while retaining exact text matches as diagnostics, and derive action/
settlement counts from authoritative database rows rather than cumulative journal projections.

Evidence: the provider-free retrieval allocation tests and immutable current-byte replay of 70
saved Search rows. Sixty-nine requests replayed, selected Evidence rose from 67 to 159, needs with
Evidence rose from 62 to 140, 128 character-bound omissions became typed, one stale snapshot failed
closed and all monitored database row counts remained unchanged. No provider was called, so this is
mechanism and attribution proof rather than live semantic quality.

## LRN-20260816-105 — A replacement state cannot accumulate from provenance-free prior text

Giving the model a prior Object-state summary without its issued supporting Evidence creates a
false choice: either drop prior meaning and paraphrase the newest record, or repeat unsupported
claims from noncanonical text. A full-replacement instruction alone cannot repair that authority
gap. In the 100-signal run, 54 of 57 state updates cited no older Evidence even though every summary
was lexically grounded.

Future guardrail: show only already-issued opaque support handles beside prior state. Require the
model to cite those handles for carried meaning and to Search when important prior support is not
issued. Never automatically union all old Evidence into a new state's support, because that would
claim entailment the model did not establish; never make the state summary itself citation
authority. Keep the output semantic and compact rather than introducing typed state slots without
an evidenced need.

Evidence: the preserved Stage A database and receipt, the 57-update accumulation audit, prompt v14,
and the provider-free missing-support/Search/issued-support runtime regression.

## LRN-20260817-106 — Trusted retrieval closure and model-visible context are different sets

The State-first cut initially filtered the provider payload but compacted Search results against the
entire trusted bootstrap closure. An Evidence item hidden from the model was therefore treated as
already delivered when an explicit Search returned it. The model could neither see it initially nor
recover it through Search. Investigation settlement and reconciliation exposed the mismatch.

Future guardrail: freeze the small model-visible Evidence baseline before Search and compute every
Search delta against that set. Keep the larger access-filtered closure available to trusted runtime
validation, but never let its mere presence grant model citation authority or suppress an explicit
retrieval result. Reconciliation may add only the basis lineage of directly affected Propositions.

This also refines LRN-20260816-105: internal State formation provenance remains necessary, but normal
State text should not carry clause citations or force prior Evidence into every prompt. Formation
sources mean "informed this State"; exact claim proof must descend to Evidence and adjudicate it.

Evidence: the hidden-bootstrap rejection regression, Search-to-newly-visible Evidence workflow,
source-revision and identity-reconciliation tests under prompt v15.

## LRN-20260817-107 — State visibility and State mutation must be separate authorities

A root Company State is useful as an orientation hypothesis only if a normal Object run can read it
without gaining permission to rewrite it. Requiring every visible State Object to also be a mutable
target made the planned A/B unsafe and would have encouraged a special Company-State channel.

Future guardrail: issue read-only State context through the ordinary Object closure, and keep update
authority exclusively in the existing target-handle set and strict provider schema. Do not infer
write authority from prompt presence. Prove Company orientation with paired cases that include both
expected benefits and expected non-effects; prompt inclusion alone is mechanism proof, not semantic
value.

Evidence: the read-only Northstar Systems provider contract, four exact paired prompt cases and the
two-version Atlas/Helios runtime evolution regression.

## LRN-20260817-108 — Orientation earns inclusion only through causal semantic use

A compact root State can be cheap and harmless yet still add no value. In the first paired live
assay, Company orientation cost roughly 640 rendered characters and caused no regression, but the
model did not use its central relationship—production unlocks expansion—when updating the delayed
Atlas State. Prompt presence and bounded overhead therefore do not establish useful orientation.

Future guardrail: freeze at least one case whose required consequence exists only in the proposed
orientation, and require that consequence to appear without harming unrelated cases. Treat lexical
matcher differences as diagnostics: `disagree` and `does not align` can express the same conflict,
so a one-token scoring gain is not causal evidence. Do not respond to an inert root State by adding
a Compass store, scheduler, typed ontology or production feature flag; first revise the smallest
prompt representation and repeat provider-free pairing before requesting another capped live run.

Evidence: the eight-call Company-State live receipt and its zero-call reanalysis. Both deployment
lanes scored 6/7 and omitted expansion; both routine lanes and both isolated-review lanes passed;
the analysis kept `company_state_promoted=false`.

## LRN-20260817-109 — Correct current facts do not make a good durable State

A model can preserve relationships, resolve blockers and select the corrected current value while
still producing a poor Object State. In the 50-signal live assay, Atlas remained broadly coherent,
but every batch copied routine process records or retained content that should have disappeared.
The corrected `$2.2 million` value was present, yet narrating “rather than `$2.1 million`” kept the
superseded value in the durable current summary. Current-fact accuracy alone would have called this
successful and hidden the State's growth back toward an Evidence transcript.

Future guardrail: score durable State on semantic sufficiency and exclusion together. Predeclare
required current/context/relationship/unresolved meaning, routine record fragments that must not be
copied, and superseded facts that must disappear even as correction narration. Treat valid writes,
exact lineage and accurate current values as necessary mechanics, not a live quality pass.

Evidence: all five batch scores in
`artifacts/evaluation/state-first-object-longitudinal-v1/live-receipt.json` failed despite five
valid State versions and correct `$2.2 million` current value; the matching provider-free receipt
passed the same frozen requirements.

## LRN-20260817-110 — A historical-reactivation test must control what State already retained

The live assay intended batch 5 to require Search for an old dormant Falcon clause. The model copied
that clause into State during batch 1, so its later use did not demonstrate historical retrieval at
all. A scorer can label the expected concept important, but it cannot attribute Search value unless
the old fact is provably absent from every model-visible current surface before the need arises.

Future guardrail: make late-reactivation fixtures staged and causal. The earlier State gate must
forbid the future-relevant fact, the later bootstrap must omit its Evidence, and the final required
meaning must be impossible without a recorded Search result. If the model over-retains the fact,
fail the earlier compactness gate and mark reactivation unexercised rather than successful.

The same run exposed an operational evidence lesson: persist live call records incrementally before
final receipt assembly. The model execution completed, but a dataclass serialization mistake lost
token and rendered-character aggregation. Canonical database attempts allowed honest zero-call
recovery, not reconstruction of missing adapter telemetry.

Evidence: batch 1 retained Falcon, batch 5 issued no Search and set
`historical_reactivation=false`; the recovered negative receipt records six successful physical
calls but null model-usage and rendered-character totals. The runner now persists call records as
they occur and its recovery/serialization regressions pass provider-free.

## LRN-20260817-111 — State retention and historical delivery are separate gates

Prompt v17 fixed the measured State behavior without a schema or typed slots: the second live run
copied no forbidden routine records, removed `$2.1 million` cleanly after correction and kept the
dormant Falcon/failover contingency out of four consecutive State versions. When neutral label
`Redwood CR-17` became active, the model also requested Search. That did not make the old fact
available. The Atlas-scoped Search returned eight existing Propositions and four Evidence
candidates under the twelve-result budget, omitted exact signal 10, and the model correctly left
the requirement's substance unresolved.

Future guardrail: qualify cumulative State and fallback Evidence delivery independently. A scripted
assay with no Propositions cannot prove Search behavior after ordinary live turns have created
Memory. Preserve the live Proposition population in a provider-free replay and trace the labeled old
Evidence through program candidates, fusion, per-need lane selection, bounded assembly and the
model-visible delta. Change ranking or allocation only at the first stage where the labeled item is
lost. Do not compensate with more State retention, an answer-leaking query or another prompt rule.

Strict token groups are diagnostics, not semantic truth: `while` can express the frozen
Friday/Monday divergence, and `ruled out` can express `disproved`. Record these as scorer misses,
but never use a zero-call synonym correction to hide the independent signal-10 delivery failure.

Evidence: prompt-v17 provider-free v2 passed the causal five-batch gate; the eight-call live v2
receipt has no forbidden fragments and `historical_fact_absent_before_need=true` in all batches,
but batch 5 has `historical_reactivation=false` and omits Falcon/failover after its Search. The
retained database contains nine live-created Propositions and the complete Search receipts.

## LRN-20260817-112 — A perfect-Retrieval control must preserve the model's information boundary

An oracle that preloads the expected Evidence or formulates the Search would make the downstream
system appear successful by leaking the answer. The useful ablation leaves the initial model view
unchanged, requires a model-authored neutral question, first records whether ordinary Retrieval
missed, and only then substitutes exact authorized Evidence inside the original result and character
budgets. The returned record must still pass canonical exposure, model-visible delta compaction,
trusted admission and immutable formation lineage.

Future guardrail: score the control itself as part of the gate. Require the answer to be absent
before Search and present afterward; require exactly one eligible activation; prove the baseline
miss and exact final delivery; preserve the original question shown to the model; and fail if the
control exceeds the normal result bound. Report a scripted pass only as mechanics under an explicit
Retrieval assumption. Real-model semantic quality and ordinary integrated Retrieval remain separate
gates.

Evidence: the provider-free perfect-Retrieval regression and
`artifacts/evaluation/state-first-object-longitudinal-v2/perfect-retrieval-control-provider-free-v1.json`.
The natural Atlas/Redwood CR-17 baseline returned twelve results without signal 10; the controlled
result returned twelve with signal 10, which was absent before Search, visible afterward and recorded
in version 5's Search formation lineage.

## LRN-20260817-113 — Preserve aggregate failure while judging a causal control at its named boundary

A strict multi-batch receipt can remain negative even when the intervention's named causal outcome
succeeds. In the live perfect-Retrieval control, batch 5 proved the intended chain end to end: the
model asked the neutral historical question, ordinary Retrieval missed signal 10, the bounded control
delivered it only after Search, and the model produced correct State with exact immutable lineage.
The aggregate still failed because two frozen lexical groups rejected valid synonyms and an earlier
batch made an additional, reasonable historical Search.

Future guardrail: never edit a frozen scorer or receipt after seeing a live result. Preserve the
aggregate verdict, then separately report (1) the named causal intervention outcome, (2) semantic
scorer diagnostics and (3) efficiency deviations. Only the first may answer the isolated hypothesis;
none may silently promote the broader integrated gate. Here the result authorizes a focused ordinary
Retrieval repair, not Company-State production activation or downstream S5-S7 work.

Evidence: the negative live control receipt
`artifacts/evaluation/state-first-object-longitudinal-v2/perfect-retrieval-control-live-v1.json`.
It records seven successful calls, exact batch size ten, one eligible/applied control, a twelve-result
baseline miss, a twelve-result controlled delivery, answer invisibility before Search, visibility
afterward and a passing batch-5 State.

## LRN-20260817-114 — Perfect Retrieval means complete authorized delivery, not universal disclosure

A useful perfect-Retrieval reference must prove both sides of authorization. It should guarantee a
relevant accessible target after a model-authored neutral Search, but it must leave an equally
relevant restricted target invisible and force the downstream State to preserve uncertainty. A
control that returns every evaluator-labeled fact would bypass Fyralis's authority model and make a
false downstream pass easier, not more diagnostic.

The broader provider-free gate also exposed why the control cannot depend on ordinary query
compilation for its guarantee. Cobalt CP-9 was already returned normally, while the independent
Silverline VL-4 target was still omitted after the natural Search. The control therefore uses the
existing principal and frozen snapshot to hydrate the exact target canonically, reserves one slot
inside the ordinary twelve-result and character budgets, and then resumes the normal exposure,
admission, State and lineage path. The restricted Amber bootstrap fails access before any handle or
content can enter the result.

Future guardrail: freeze three observations for every controlled need—pre-Search visibility,
post-Search visibility and exact formation lineage—and pair the positive cases with one restricted
negative case. Add deterministic fault responses that skip a required Search and hallucinate the
restricted answer; the evaluator must reject both without a crash or hidden-data disclosure. A green
provider-free reference is system-side proof only; live-model consistency and ordinary Retrieval are
separate comparisons against it.

Evidence: the eight-test focused assay module, including four reference-gate regressions, and
`artifacts/evaluation/state-first-perfect-retrieval-reference-v1/provider-free-receipt.json`.

## LRN-20260817-115 — A Retrieval activation gate must inspect every model-visible semantic surface

Checking only Evidence visibility can produce a false causal proof in a State-first system. In both
live reference executions, the historical target Evidence was absent before Search, yet the model had
already copied the target meaning into prior Object State and current Propositions. The later Search
therefore delivered Evidence and lineage but did not activate previously unknown meaning.

The same runs exposed a coupled correction risk. Direct facts became 13 and 14 current Propositions,
none were retired, and later Search context could revive superseded Aster and `$4.0 million` meaning
even when Orion State had previously incorporated Borealis and `$4.2 million`. A State-only scorer
would miss contradictory canonical Memory; an Evidence-only visibility scorer would miss semantic
preloading.

Future guardrail: for a claimed historical activation, measure target meaning before and after Search
across issued Evidence, current and historical Propositions, and Object-local State. When a gate
permits Proposition writes, evaluate their current set after correction as well as the target State.
Keep exact Evidence delivery and lineage as separate causal observations. Preserve frozen receipts,
then version scorer repairs; never reinterpret an old negative receipt as a pass.

Evidence: the two negative live receipts and retained databases under
`artifacts/evaluation/state-first-perfect-retrieval-reference-v1/`.

## LRN-20260817-116 — Local relevance and durable reuse are different semantic tests

A fact belongs in Object State when it matters to that Object's current situation. It belongs in a
Proposition when it remains independently useful across later decisions, time or Objects. Those
tests can disagree: an inactive contractual condition should be absent from current local State but
can remain a canonical Proposition; a current one-off operational status may belong in State and
Evidence without earning a Proposition.

Evidence fallback must follow the same split. If a complete current Proposition already expresses
the durable rule, the model can activate it in State without searching merely to recover citations.
Search is still required when semantic meaning is missing or exact history, proof, satisfaction,
conflict, correction or source attribution must be inspected. This preserves Evidence authority
without making Evidence retrieval part of every reasoning step.

Future guardrail: evaluate State relevance and Proposition value separately. Historical-activation
fixtures need both a durable-rule case that may already be in Memory and a latent episodic case that
legitimately remains only in Evidence.

## LRN-20260817-117 — Visibility is not lifecycle authority

A current Proposition can be visible to an assimilation turn without being replaceable or
retirable. The first perfect-Retrieval reference ran both authoritative source revisions in
assimilation mode, so the runtime correctly issued zero mutable handles. The model could see the old
`$4.0 million` and Aster meanings but had no legal operation that could settle them.

The corrected gate keeps ten-signal State consolidation but processes each authoritative revision
first through the existing singular reconciliation contract. Old/new Evidence, one directly
affected current target and complete reconciliation coverage produce exactly one mutable handle.
Only after both replacements settle does the ten-trigger assimilation update current Object State.
This costs two calls but stays within the existing cap and proves the real authority path.

Future guardrail: any correction-quality assay must record three facts separately—whether the old
meaning was visible, whether its handle was mutable and whether the full current semantic set no
longer contains it. A prompt cannot compensate for a workflow that withholds the required tool.

Evidence: the two v2 reconciliation receipts, five-version/three-current retained Memory and the
skipped-correction negative control.

## LRN-20260818-118 — Canonical selectivity is a correction precondition

Over-materialization is not only a quality or storage problem. If one durable fact is copied into
multiple current Propositions, a later source correction can match multiple canonical homes. The
singular reconciliation contract must then refuse to guess which one to replace. In the second v2
live run, two current CP-9 homes existed before the Cobalt revision, so the correction stopped
before model use even though the new and old Evidence were otherwise available.

The first live run shows the complementary boundary. It retained one source-affine CP-9 target, so
both corrections settled correctly, yet unrelated direct-fact Propositions still proliferated and
unnecessary Searches consumed the call budget. Correction authority can therefore be sound while
the overall semantic system remains unqualified.

Future guardrail: score canonical home count and exact source basis before a correction scenario,
not only after it. Treat ambiguous target multiplicity as an upstream admission/selectivity defect;
do not weaken reconciliation to mutate several guessed targets. Separately make forbidden-meaning
scoring negation-aware so a correction such as `Aster does not apply` is not confused with an
affirmative stale requirement.

Evidence: the two retained v2 live databases, run-1 receipt, run-2 failure receipt and incremental
call logs under `artifacts/evaluation/state-first-perfect-retrieval-reference-v2/`.

## LRN-20260818-119 — Semantic selectivity is not exact scripted row topology

A live model can express every required reusable role and still choose an additional legitimate
canonical premise. Rejecting it only because a scripted response produced three rows confuses model
topology with semantic quality. In this case v18 itself permitted independently reusable ownership,
dependency and disagreement forms while the v2 gate required exactly three Propositions and three
exact Evidence bases.

The opposite mistake is allowing every extra row. Local status copies such as a first schedule
mismatch, an isolated LT-7 incident or CP-9's current missing-proof blocker weaken State-first
memory and can create multiple correction targets. The useful boundary is semantic: require one
unique current home for each frozen durable role, reject known State-only meanings and stale values,
and allow other additions only when they independently pass the Proposition threshold.

Future guardrail: freeze semantic slots, access, currentness, unique fact homes and source closure,
not the contract-perfect model's complete row count. Preserve a deterministic alternative-topology
pass alongside over-materialization failures. When duplicate topology makes reconciliation
ambiguous, return a durable negative receipt without calling the model or guessing a target.

Evidence: prompt v19, reference v3's alternative-topology and live-fault regressions, the immutable
provider-free v3 receipt and retained database.

## LRN-20260818-120 — A State-first retrieval gate must admit retained and retrieved history

A rich Object State and a perfect-Retrieval control have two valid outcomes. If the exact relevant
history already survives in local State, the model should use it and make no ritual Search. If the
history is absent, a focused Search should deliver authorized Evidence and the resulting State must
record exact Search lineage. Requiring the second outcome unconditionally contradicts the
State-first prompt and turns better local memory into an evaluation failure.

The v3 live runs exposed the same mistake at smaller scorer seams. `before Orion expands into EMEA`
is the required Cobalt rule even though it lacks the literal substring `expansion`; exact October
dates can preserve the Wednesday/Friday schedule; `no satisfaction record` expresses `no record`;
and `LT-7 is not an active Orion blocker` is not an affirmative active blocker. Deterministic
semantic scoring still needs frozen wording alternatives and meaning-aware forbidden checks; moving
from exact row count to semantic roles did not by itself remove lexical topology.

Future guardrail: for every historical activation, predeclare both admissible paths—retained local
meaning with zero Search, or absent meaning with one bounded Search and exact Evidence lineage.
Require formation updates only for Objects actually updated by the model. Record outer semantic
attempts separately from executed provider calls so a cap-blocked attempt cannot be mislabeled as a
physical call. Keep these changes in the existing expectations, obligation scorer and receipt; do
not add a new semantic-evaluation subsystem.

Evidence: the two immutable v3 live receipts, incremental call logs and retained databases under
`artifacts/evaluation/state-first-perfect-retrieval-reference-v3/`.

## LRN-20260818-121 — A diagnostic vocabulary is part of the experiment contract

A model cannot reliably separate synthesis, relevance and routing when the prompt names those
dimensions but enumerates only one dimension's labels. In the first synthesis-routing live assay,
all ten provider calls succeeded and returned the intended outer Answer shape, yet every inner
diagnostic used a routing value for relevance because the relevance vocabulary was absent. Strict
validation correctly refused all ten outputs; one response was also incomplete JSON.

The scorer then exposed a second failure: it reported ten correct syntheses by subtracting an empty
semantic-failure list even though zero diagnostics had parsed. A conditional evaluator must count
only evaluable outcomes, distinguish provider transport from diagnostic protocol, and never turn
absence of scored failures into success.

Future guardrail: enumerate every independent label set with meanings and valid combinations in the
model-visible prompt. Add provider-free assertions that the rendered prompt contains the complete
vocabulary and adversarial tests where one outcome is unparsed. Preserve protocol-invalid live text
as evidence, but do not repair or semantically score it after seeing the result.

Evidence: the immutable v1 live receipt and v2 provider-free preflight under
`artifacts/evaluation/state-history-synthesis-routing-v1/` and
`artifacts/evaluation/state-history-synthesis-routing-v2/`.

## LRN-20260818-122 — Do not encode overlapping semantic axes as exclusive labels

A strict diagnostic can reject coherent reasoning when one enum mixes questions that can be true at
the same time. In the v2 historical-State assay, the Legal insight both mattered now and remained
unresolved, while the review counterexample both mattered to the current inquiry and looked durably
reusable. Requiring one exclusive relevance label turned those compatible judgments into two
failures even though all ten historical syntheses were correct and all eight routes that remained
formally evaluable matched their frozen downstream behavior.

Future guardrail: factor independently variable properties before exact scoring. Represent present
materiality, durable reuse, resolution status, eventual semantic destination, source-inspection need
and immediate next action separately. Permit unresolved meaning to require source inspection and a
Proposition destination to coexist with an immediate inspection action. Keep the aggregate strict,
but report every dimension's evaluable/correct count instead of suppressing downstream observations
after an unrelated axis mismatch.

Evidence: the immutable v2 live receipt under
`artifacts/evaluation/state-history-synthesis-routing-v2/live-run-1.json`, where synthesis passed
10/10, exclusive relevance passed 8/10 and routing passed 8/8 evaluable outcomes.

## LRN-20260818-123 — Newly recovered history is not automatically actionable Memory

Historical State can add real meaning without changing the present situation or earning a durable
canonical home. In the factorized v3 live run, the model correctly reconstructed a superseded value,
a completed cross-Object prerequisite and a reusable review counterexample. It nevertheless marked
all three, plus the Legal hypothesis, as durable Proposition candidates requiring immediate source
inspection. The resolved correction and completed prerequisite therefore failed despite accurate
synthesis and resolution classification.

Future guardrail: make the post-synthesis admission test explicit. `NEW_MEANING` means only that
history added understanding. Ask separately whether the meaning changes the present situation,
generalizes beyond the completed episode and deserves action now. A superseded correction chronology
or satisfied one-off prerequisite defaults to no destination and no source descent unless a current
decision or independently reusable rule is named. Do not tune discovery, build an index or expose
more history when the exact oracle window was already understood; repair the decision boundary.

Evidence: the immutable v3 live receipt under
`artifacts/evaluation/state-history-synthesis-routing-v3/live-run-1.json`; resolution passed 10/10,
while the resolved correction and Selene cases both over-routed to Proposition/source inspection.

## LRN-20260818-124 — Semantic resolution and source grounding are independent

A recovered historical meaning can answer the semantic question while still lacking exact source
grounding. In the v4 live counterexample, prior Atlas reviews with different launch outcomes
resolved the universal claim that reviews always block launch. The model therefore returned
`RESOLVED`, while independently choosing a Proposition destination and `INSPECT_SOURCES` because
historical State is not Evidence. The frozen scorer expected `UNRESOLVED` and thereby conflated
whether the meaning supplies an answer with whether that answer is canonically supported.

Future guardrail: define resolution over the semantic question introduced by the recovered meaning,
not over Evidence-inspection completion. Permit `RESOLVED + requires_source_inspection=true` when
history supplies a coherent answer that must still be verified before State or Memory action.
Retain `UNRESOLVED` when history only raises or narrows a hypothesis, as in the Legal-delay case.
Keep grounding and immediate action in their existing independent fields; do not add another
production primitive from an evaluation ambiguity.

Evidence: the immutable v4 live receipt under
`artifacts/evaluation/state-history-synthesis-routing-v4/live-run-1.json`; all five promotion and
routing dimensions passed 10/10, while the counterexample alone differed on resolution status.

## LRN-20260818-125 — Historical co-occurrence does not resolve a causal question

Historical State may recover that two conditions overlapped without explaining why an outcome
occurred. In the v5 Legal case, the model correctly synthesized that Atlas launch slipped while
Legal review was incomplete and correctly requested exact source inspection. It nevertheless said
that this answered the delay question, returned `RESOLVED` and selected `CURRENT_STATE`. The
historical summary encoded contemporaneous conditions; only hidden exact Evidence attributed the
delay to incomplete review.

Future guardrail: when the trigger asks why, a sequence, overlap or “while” relation remains a
candidate explanation rather than a resolved answer unless visible Evidence or an explicitly
causal supported premise supplies attribution. Preserve the smallest correlation in synthesis,
mark the causal question unresolved and inspect sources. Do not copy a completed historical
co-occurrence into current State merely because it matters to a current inquiry.

Evidence: the immutable v5 live receipt under
`artifacts/evaluation/state-history-synthesis-routing-v5/live-run-1.json`; Legal Exact alone failed
synthesis uncertainty, resolution and destination while the other four Exact cases passed every
field.

## LRN-20260818-126 — Conflicting explanations require source-to-claim attribution

Recovering the labels of two competing explanations is not the same as recovering the company's
perspective structure. In the broader reliability run, the model correctly synthesized that pricing
and onboarding failures were conflicting candidate explanations for Q2 churn and correctly kept
causality unresolved. It omitted that Sales advanced the pricing explanation and Support advanced
the onboarding explanation. The causal alternatives survived, but the actor-to-claim mapping did
not.

Future guardrail: when historical meaning is explicitly perspectival, require each claim to remain
bound to its source actor. Do not treat a bag of alternatives as equivalent to attributed company
views, and do not rely only on presence of actor tokens when pairings matter. Prove the observed
unattributed response fails and a correctly paired synthesis passes provider-free before another
live comparison. This is an evaluation/prompt boundary; it does not justify a new production
primitive, schema or retrieval pathway.

Evidence: the immutable reliability-v1 live receipt under
`artifacts/evaluation/state-history-synthesis-routing-reliability-v1/live-run-1.json`;
`conflicting_explanations:exact_trajectory` is the only failed field among 168 scored case-fields.

## LRN-20260818-127 — Longitudinal State versions count authorized writes, not batches

A State-version assertion cannot assume one version per assimilation batch when reconciliation may
legitimately update current State. In the 50-signal live reference, the Cobalt and contract
corrections each used one singular mutable Proposition target and also wrote corrected Object State
with exact trigger formation context. Orion therefore reached versions 3 and 4 before the third
ten-signal assimilation batch. The frozen gate required `state_version == batch_index`, turning
otherwise correct correction behavior into an evaluator failure.

Future guardrail: score monotonic State history, current semantic correctness and exact formation
lineage for every authorized write. Derive expected versions from the actual frozen workflow or
predeclare whether reconciliation may write State; do not equate version number with batch ordinal.
Keep this accounting repair separate from real quality failures in the same run—premature dormant
State, extra local Propositions, unnecessary Search and lost requirement identity remain negative
even after version accounting is corrected.

Evidence: the immutable 50-signal receipt under
`artifacts/evaluation/state-first-perfect-retrieval-reference-v4/live-current-runtime-run-1-receipt.json`;
the retained database `fyralis_state_ref50_live_20260818_01` records lineage-backed reconciliation
State effects at Orion versions 3 and 4 before assimilation batch 3.

## LRN-20260819-128 — Preserve provider-visible bytes and trusted snapshot identity separately

The retained 50-signal journal stored complete Turn and Context digests, exact model responses and
prompt lengths, but not rendered prompt bytes or the Retrieval snapshot's transaction timestamp.
A fresh deterministic replay initially reproduced every prompt length and semantic effect while
missing every full Turn digest. The only initial Context difference was the trusted
`snapshot.frozen_at`, which the compact provider projection intentionally omits. Recovering each
timestamp from the immutable Context digest made all ten full Turn hashes reproduce exactly.

Future guardrail: immutable live evaluation evidence should persist the rendered-prompt SHA-256 and
the complete trusted Turn digest inputs needed for direct reconstruction, including snapshot time.
Do not confuse a trusted-only replay difference with a model-facing prompt difference, but do not
claim byte identity from equal lengths alone. Require both full Turn identity and a provider-prompt
hash when future counterfactuals depend on the exact original decision environment.

Evidence: `scripts/run_retention_forensics.py` and the immutable provider-free receipt/prompt log
under `artifacts/evaluation/retention-forensics-v1/`.

## LRN-20260819-129 — Unordered contract collections cannot anchor byte-stable replay

`SemanticTurnRequest.capabilities` is a `frozenset`. One process serialized the same two values as
`memory_edit, search`; a later process serialized them as `search, memory_edit`. Semantic content
and rendered length were unchanged, but every complete Turn digest and provider-prompt hash changed.
The retention-forensics exact-replay guard caught the drift before the live adapter was created, so
the attempted seventeen-call run made zero provider calls.

Future guardrail: any collection that participates in a canonical digest or provider-visible prompt
must be normalized to a declared stable order at the contract boundary. Test exact reconstruction
across fresh processes, not only multiple calls inside one process. A response-digest match or equal
prompt length is useful diagnostic evidence, but neither proves byte identity.

Evidence: the immutable failure receipt and the two prompt logs under
`artifacts/evaluation/retention-forensics-v1/`.

Implemented guardrail: both Semantic request contracts now sort capabilities by enum value only for
JSON serialization. Four fresh hash-seeded processes and the full ten-turn retained reconstruction
prove stable contract digests and provider prompts. The correction does not replace set validation
or introduce a second canonicalization path.

## LRN-20260819-130 — Exact prompt identity does not establish model-output repeatability

The retention-forensics ORIGINAL controls reused the exact reconstructed Turn and provider prompt
bytes under the same named model/version. Dormant State, secondary Object State, completed-event
Memory and the identity omission repeated, but the batch-4 Search target changed from visible VL-4
to LT-7. The frozen stop gate ended the run after four calls and prevented thirteen counterfactuals
from being interpreted against a different baseline.

Future guardrail: causal model ablations require both byte-identical inputs and a reproduced baseline
failure shape. Treat exact reconstruction as an input-identity gate, not an output-determinism claim.
When one baseline component varies, preserve the negative receipt and either design a separately
authorized repeatability assay or refreeze a new causal question before further calls; never relax a
stop predicate after seeing the response.

Evidence: `artifacts/evaluation/retention-forensics-v1/live-ablation-run-2.json` and its append-only
four-call log.

## LRN-20260819-131 — Keep acceptance invariants stable but make causal controls symptom-local

The global retention-forensics stop gate safely refused to compare counterfactuals after one exact
Search decision varied. That same safeguard also blocked independent questions whose local controls
did reproduce: dormant/latent State, secondary Object State, completed-event Memory and missing
lifecycle action. One stochastic output should not gate every causal boundary.

Future guardrail: keep the semantic acceptance expectations stable, but pair each causal experiment
with the smallest control that establishes its own symptom. Separate State-delta, integrated action
bias and Proposition/lifecycle questions. Provider-free preflight must prove prompt isolation,
negative controls, adversarial scoring and exact call caps; live qualification remains separate.

Evaluator lesson: never put case-specific expected Boolean values in the model-facing JSON example.
List required keys and value types, then score the returned values independently. Catching this
before a provider call avoids converting a capability test into instruction following.

Evidence: `delta-first-persistence-v1` provider-free preflight and focused regressions.

## LRN-20260819-132 — Isolated semantic correctness does not prove write-contract selectivity

The same model passed every frozen answer-only State-delta and Proposition/lifecycle dimension, yet
failed the exact-context write integration after only the instructions changed. Delta-first framing
removed Lumen State and LT-7 from the integrated result, but dormant CP-9/Aster still entered Orion
State. The capability exists in the bounded isolated questions; the current action context does not
reliably preserve it at the persistence boundary.

Future guardrail: factor model-semantic capability from tool-integrated behavior and require both to
pass. Treat a conjunctive acceptance gate as conjunctive even when some dimensions improve. After
an isolated pass plus integrated failure, inspect the smallest competing write-contract instruction
or affordance provider-free instead of broadening examples, changing the scorer or repeating the
same prompt stochastically.

Evidence: `artifacts/evaluation/delta-first-persistence-v1/live-run-1.json` and its frozen
provider-free preflight.

## LRN-20260819-133 — Prompt simplification needs an under-retention gate before promotion

A shorter prompt can remove a known over-retention permission without proving that it still admits
active conditions, cross-Object dependencies, current decisions, commitments and attributed
uncertainty. The same rewrite must also omit completed episodes and routine no-change activity while
preserving dormant durable rules as Propositions rather than hot State.

Future guardrail: compare old and new policy on an otherwise identical real write contract more than
once, require the old failure to reproduce, and stop before broader cases if the candidate's narrow
fix is unstable. Freeze adversarial under-retention cases and their positive and negative scorer
controls before any provider call. A provider-free pass qualifies the assay only; a live assay pass
qualifies production implementation only; the longitudinal trajectory remains a separate gate.

Evidence: `capability-shaped-prompt-v1` provider-free preflight and focused regressions.

## LRN-20260819-134 — A repeated candidate failure remains disqualifying when the baseline drifts

In the frozen capability-shaped assay, the old v20 prompt omitted dormant CP-9/Aster from Orion
State twice even though an earlier live call had included it. The candidate did the opposite twice:
it placed CP-9/Aster into Orion and Selene State while correctly excluding the other latent or stale
material. The failed baseline prerequisite prevents a causal old-versus-new conclusion, but it does
not turn the candidate's two failed acceptance checks into success.

Future guardrail: define baseline reproduction and candidate acceptance as separate gates. If the
baseline drifts, stop the causal comparison and preserve the variance. If the candidate also fails,
reject promotion on its own contract without running downstream adversarial tests, averaging partial
dimensions or changing the scorer. A new hypothesis must explain the current evidence rather than
repeating the same stochastic comparison.

Evidence: `artifacts/evaluation/capability-shaped-prompt-v1/live-run-1.json` and its append-only
four-call log.

## LRN-20260819-135 — Scope diagnostics need both dormant and active counterfactuals

When a model admits a narrow conditional during generic parent activity, simply adding a stronger
negative instruction can appear to fix the symptom by suppressing the conditional everywhere. That
does not prove correct activation; it may introduce under-retention exactly when the scoped
antecedent becomes active.

Future guardrail: localize the context boundary independently from the prompt boundary. Remove the
generic parent signal, provide explicit inactive and active scoped signals, then test the same narrow
guard under ambiguous and truly active contexts. Repeat each condition, freeze scorers before live
execution and require an exact failure control before interpreting counterfactuals.

Evidence: `conditional-scope-diagnostic-v1` provider-free preflight and focused regressions.

## LRN-20260819-136 — Generic parent activity can spuriously activate a narrower conditional

The same candidate request alternated on whether generic Orion expansion activated an EMEA-specific
CP-9 rule. Removing generic expansion or explicitly declaring EMEA inactive kept CP-9 out of State
in 4/4 calls; explicitly active EMEA admitted it in 2/2. A scope guard stating that generic parent
activity does not activate a narrower condition then handled ambiguous and active contexts correctly
in 4/4 calls.

Future guardrail: activation language must require the conditional's own antecedent or current work
about that exact scoped condition. Test the rule with both ambiguous parent activity and a genuinely
active subtype; otherwise a blanket suppression instruction can masquerade as selectivity. Preserve
stochastic source-control drift and describe repeated counterfactual patterns as support, not
deterministic causal proof.

Evidence: `artifacts/evaluation/conditional-scope-diagnostic-v2/live-run-1.json` and its immutable
twelve-call log.

## LRN-20260819-137 — Correct lifecycle action does not guarantee clean current State

The scope-guarded candidate correctly retired a withdrawn mutable commitment and avoided creating
a replacement Proposition, yet its replacement State narrated the withdrawal of the old Friday
commitment. Lifecycle authority and State projection are separate judgments: choosing the right
retire action does not ensure that superseded event history is absent from current State.

Future guardrail: score lifecycle action, absence of replacement Memory and clean current-State
meaning independently. When only State cleanliness fails, preserve the result as an orthogonal
prompt boundary and test a minimal current-meaning instruction separately. Do not weaken the scorer,
rewrite the old receipt, or assume an unrelated conditional-scope amendment caused the failure.

Evidence: `artifacts/evaluation/scope-guard-adversarial-v1/live-run-1.json` and its immutable
eight-call log.

## LRN-20260819-138 — Removing lifecycle history can still corrupt the current semantic dimension

A current-only lifecycle clause removed the superseded Friday narrative and correctly preserved an
active Monday replacement. In the withdrawal case, however, it compressed “no current delivery
commitment” into “no customer delivery date.” The output became cleaner but weaker: absence of a
date does not establish absence of a commitment.

Future guardrail: lifecycle-State projection must satisfy two independent properties: exclude the
transition and superseded value, and preserve the semantic type and polarity of the resulting
current condition. Test both ended and actively replaced meaning; otherwise cleanup can appear to
work by deleting the very distinction State needs to retain.

Evidence: `artifacts/evaluation/lifecycle-state-cleanliness-v1/live-run-1.json` and its immutable
four-call log.

## LRN-20260819-139 — Semantic scorers must exclude opaque citation metadata from lexical checks

The first typed-projection scorer pass rejected an ideal ownership replacement because its Evidence
handle contained `ownership-reassigned`; a transition-word check accidentally inspected the opaque
citation token together with the Proposition statement. The semantic text was correct, while the
nonsemantic handle contaminated the lexical judgment.

Future guardrail: separate or strip citation tokens before lexical semantic scoring, while still
validating citation presence through the trusted contract. Keep opaque handles in request/response
digest and grounding checks, but never treat substrings inside them as model-authored meaning.

Evidence: provider-free scorer controls in `typed-state-projection-v1`; the defect was corrected
before freezing the preflight and before any provider call.

## LRN-20260819-140 — Ideal controls do not prove lexical scorers accept equivalent paraphrases

The frozen typed-projection scorer accepted “no set date” and several close variants, but rejected
“no committed delivery date is set.” Both live repetitions otherwise expressed the exact intended
current condition and lifecycle action. The provider-free ideal control proved one canonical phrase,
not the scorer's coverage of semantically equivalent model language.

Future guardrail: before live execution, exercise every lexical semantic dimension with multiple
positive paraphrases and nearby negative contrasts. After a frozen live run, never expand the phrase
list and rewrite its score; preserve the mechanical result and record a separate raw-evidence
interpretation. A headline aggregate must distinguish model failure from evaluator false negative.

Evidence: `artifacts/evaluation/typed-state-projection-v1/live-run-1.json`; both date-unset
repetitions use the same correct unrecognized paraphrase while the other frozen dimensions pass.

## LRN-20260819-141 — Action instructions must remain behind the capability that can execute them

The first v2 draft placed explicit `RETIRE`/`REPLACE` rules inside the always-on Object-State block.
A provider-free regression immediately showed that requests with no mutable Proposition targets and
no Lifecycle module would still see lifecycle-action instructions. The semantic rule was reasonable,
but its placement violated the capability-shaped prompt boundary and could invite unavailable tool
actions.

Future guardrail: separate universally applicable semantic projection from capability-dependent
action mechanics. Compose current-State meaning rules in the always-on core, but compose lifecycle
decision rules only when mutable targets and corresponding tools are issued. Test both sides: the
amendment must appear exactly once with the capability and be absent without it.

Evidence: focused v2 prompt-composition regression in
`tests/evaluation/test_typed_state_projection_v2_diagnostic.py`; the failure was corrected before
freezing the provider-free receipt and before any provider call.

## LRN-20260819-142 — Enumerating paraphrases cannot make a lexical scorer a semantic oracle

Typed projection v2 added five positive date-unset paraphrases after v1 exposed a lexical false
negative. Both v2 live repetitions then produced another correct form—“with no committed delivery
date set”—that differed only by syntax and again fell outside the frozen list. The lifecycle action,
replacement meaning, current commitment, absent date and every other semantic dimension were
correct; only the whitelist lookup failed.

Future guardrail: do not spend repeated provider runs chasing an unbounded paraphrase surface. Keep
the immutable mechanical score, but make semantic-equivalence adjudication an explicit separate
boundary through a structured output contract, a predeclared bounded human/reviewer rule, or another
governed semantic evaluator. Never silently rewrite old scores, and never treat a phrase-list miss as
prompt evidence when raw output directly establishes the intended meaning.

Evidence: `artifacts/evaluation/typed-state-projection-v2/live-run-1.json`; both date-unset outcomes
fail only `current_commitment_preserved` despite explicitly stating a current delivery commitment
with no committed delivery date set.

## LRN-20260820-143 — History selection must define commonality and budgets against semantic units

Candidate-relative heuristics can collapse at small cardinalities: intersecting all candidate token
sets makes every token "common" when only one candidate exists. Include the current State in that
intersection so only terms already represented everywhere are ignored. Likewise, an adjacent
history row is context for an anchor, not an independently useful budget item. Budget complete
anchored windows atomically and make the receipt contract reject any selected row outside one.

Future guardrail: test selector cardinality one separately from normal ranked sets, and test budgets
that are smaller than the best anchor but large enough for an adjacent row. A bounded count alone is
not sufficient proof if the budget can destroy the semantic unit it was meant to bound.

Evidence: selector v2 focused regressions and
`artifacts/evaluation/state-history-discovery-v2/provider-free-receipt.json`.

## LRN-20260820-144 — Historical receipts must not require all future runtime bytes to stay frozen

H3 changed `runtime.py` without changing any of the eight live-qualified v21 instruction strings,
Turn digests or rendered prompts. A preservation test nevertheless failed because it compared the
entire old v21 receipt—including its historical runtime hashes—to a receipt rebuilt from current
bytes. Updating the immutable receipt would have erased its original provenance; blocking every
later runtime change would have confused provenance with semantic reproducibility.

Future guardrail: keep old receipt hashes immutable, reproduce and compare the semantic outputs the
receipt was designed to prove, and let each later significant change issue its own current runtime
manifest. A historical source hash answers “what bytes produced this receipt,” not “must these be
the repository's bytes forever.”

Evidence: the v21 exact prompt checks remain 8/8 after H3, while
`state-history-runtime-integration-v1` owns the H3 runtime manifest.

## LRN-20260820-145 — A capped live loop must persist each outcome before starting the next call

H4 v1 completed all ten adapter invocations but then failed while deriving a prompt-log reference.
The provider ran ephemerally, so the in-memory responses disappeared with the process and the exact
ten-call cap could not be semantically evaluated. A final receipt alone is not a sufficient recovery
boundary for a multi-call assay.

Future guardrail: validate every output and companion path before the first call, write the complete
prompt log before spending, and fsync each response, score and call record before beginning the next
attempt. Preserve a post-call harness failure as unscored evidence and count its calls; never infer a
semantic result from reaching the receipt builder.

Evidence: `state-history-automatic-oracle-v1/live-run-1-harness-failure.json` and the v2 ten-line
attempt journal.

## LRN-20260820-146 — Historical adjacency must preserve epistemic strength, not just topic overlap

The H4 Legal selector recovered the oracle version but also expanded to a nearby State saying Legal
review actually delayed launch. The oracle State said only that delay and incomplete review
co-occurred. Both rows share Objects and terms, yet the adjacent causal assertion changed the model's
decision from an unresolved hypothesis to a resolved current conclusion. Calling the stronger row a
semantic equivalent concealed the material confidence difference.

Future guardrail: evaluate adjacent-window precision for modality, causality, negation, correction
status and temporal scope, not only lexical/topic relevance. Exact oracle recall is necessary but
does not pass H4 when a stronger adjacent interpretation changes resolution or destination. Preserve
the frozen scorer label and record raw causal attribution separately.

Evidence: `state-history-automatic-oracle-v2/live-run-1.json`, Legal Oracle versus Automatic pair.

## LRN-20260820-147 — Measure candidate lookup separately from access-safe store hydration

At 120,000 State rows, the bounded owner/version query used the existing B-tree at 0.920 ms p95,
while full `load_history` measured 139.549 ms p95 because it also validates the Object snapshot and
checks Evidence visibility for each of 256 returned States. A new State text/vector index would not
improve that access-validation layer.

Future guardrail: record the SQL plan and direct candidate latency separately from canonical
rehydration/access latency. Add a search index only when candidate selection is the measured loss
point; if full-store latency later fails, optimize the access-safe hydration path without confusing
it with semantic recall or ranking.

Evidence: `artifacts/evaluation/state-history-direct-read-v1/provider-free-receipt.json`.

## LRN-20260820-148 — Automatic and oracle arms need equal epistemic inputs before equal outcomes

H4's Legal pair did not actually hold meaning constant. The oracle window said an incomplete legal
review and delay co-occurred; Automatic also supplied a valid State saying the review caused the
delay. The model correctly left the weaker input unresolved and resolved the stronger one while
still requiring exact source inspection. Treating the outcome change itself as context-precision
failure punished valid use of additional information.

Future guardrail: compare outputs directly only when oracle and automatic inputs are equivalent in
causality, modality, confidence, negation, correction status and temporal scope. Otherwise score each
input against its own correct factorized outcome and separately record extra non-decisive detail.
Preserve prior mechanical receipts and issue a versioned adjudication; never rewrite the old score.
This refines LRN-20260820-146: epistemic-strength differences must be detected, but a stronger valid
input is not automatically a selector defect.

Evidence: `artifacts/evaluation/state-history-automatic-oracle-v3/provider-free-adjudication.json`.

## LRN-20260820-149 — Evidence descent should lead with distinguishing record language

The first H7 source-inspection questions named Atlas plus a record identifier. Deterministic Search
compiled the broad Object anchor and filled most of the twelve-result budget with routine Atlas
Evidence, omitting the exact older source despite State already supplying a precise record-level
question. Removing the broad Object term and leading with LR-7 or the BC-9/RV identifiers returned
the exact Evidence through ordinary Retrieval without a new path or larger budget.

Future guardrail: when historical State identifies a record or requirement key, make the follow-up
question use that distinguishing key and the exact unresolved relation. Do not repeat a broad Object
anchor merely for readability when it can dominate bounded fusion. Tune the model-authored question
before adding a perfect-Retrieval control, another tool or a larger result budget.

Evidence: pre-receipt H7 diagnostic runs and the frozen exact Evidence lineages in
`artifacts/evaluation/state-history-longitudinal-v1/provider-free-preflight-v2.json`.

## LRN-20260820-150 — Frozen fixture writes must not postdate Retrieval's real snapshot

The first H7 setup used a fixed 20:00 UTC write clock while `PostgresRetrieval` froze its snapshot at
the actual earlier wall time. The visible baseline State therefore appeared outside the snapshot,
so every target loaded with no current State and trusted application correctly rejected the proposed
version as changed. The fixture clock, not State concurrency, was wrong.

Future guardrail: when a composed runtime mixes a frozen write clock with a real read-snapshot clock,
choose a fixed instant already in the past or inject one clock through both paths. Assert the baseline
State is inside the first frozen snapshot before interpreting `object_state_changed` as a runtime
defect.

Evidence: the discarded pre-receipt H7 setup attempt and the passing frozen H7 preflight.

## LRN-20260820-151 — Exercise the exact live preflight guard before freezing its receipt

H7's first live launch made zero provider calls but stopped because the live guard expected
`assay_version` at the preflight root while the provider-free builder stored it only inside the
execution payload. The semantic flow and receipt were valid, but the handoff between the receipt
producer and live consumer had not itself been executed.

Future guardrail: a provider-free live-readiness test must invoke the same preflight reader against
the exact frozen artifact and current runtime manifest. Checking the producer and consumer
independently is insufficient for a versioned receipt boundary.

Evidence: the preserved first H7 preflight, the zero-call launch traceback and
`artifacts/evaluation/state-history-longitudinal-v1/provider-free-preflight-v2.json`.

## LRN-20260820-152 — Score longitudinal invariants, not one canned write topology

H7 live run 1 exposed three false mechanical failures around a genuine Evidence-descent miss. The
model expressed causal and unknown meaning with valid synonyms, reconciliation legitimately added an
Atlas State version, and Lyra's public State version 1 appeared in complete formation lineage while
the evaluator compared only bare versions from Atlas projection. None was the restricted Atlas row
or a replay/authority failure.

Future guardrail: freeze semantic obligations with meaning-equivalent alternatives, require
monotonic trigger-exact State effects rather than a hard-coded version increment per corpus batch,
and compare complete `(Object, State version)` inputs across provider projection and formation.
Keep those evaluator repairs separate from real downstream failures; here exact old Evidence still
failed to reach the model, so the immutable H7 receipt remains failed.

Evidence: `artifacts/evaluation/state-history-longitudinal-v1/live-run-1.json` and
`artifacts/evaluation/state-history-longitudinal-v1/live-run-1-analysis.md`.

## LRN-20260820-153 — Isolate a budget hypothesis with the same question and snapshot

H7 v2 live delivered the missing LR-7 Evidence after doubling Search capacity, but its model-authored
question was also more precise and offered only three candidates. Comparing the two live receipts
alone would therefore confound budget and query quality. A read-only replay of the exact failed v1
question against one frozen v2 snapshot isolated the limit: Evidence 3 was absent at 12 results and
present at 24.

Future guardrail: when evaluating retrieval limits, hold question, snapshot, anchors, corpus and
ranking bytes constant and vary only the budget. Treat a live run with a different generated query
as functional evidence, not causal proof. A higher limit that repairs one frozen case is a bounded
override, not evidence that ranking is generally solved.

Evidence: `artifacts/evaluation/state-history-longitudinal-v2/live-run-1.json` and
`artifacts/evaluation/state-history-longitudinal-v2/live-run-1-analysis.md`.

## LRN-20260820-154 — Reuse of current Memory is a valid no-Search outcome

H7 v2 persisted BC-9 and the RV counterexample as durable Propositions in batch 1. When their
antecedents became active in batch 5, the model correctly reused current Memory and performed no
Search. An evaluator that required Search treated an efficient authoritative path as failure even
though State activation, final Memory, access control and provenance were correct.

Future guardrail: score the required authoritative outcome and allow either current admitted Memory
or newly inspected Evidence to satisfy it. Require Search only when the needed source meaning is not
already available under current authority. Continue to require exact Evidence descent for causal
claims, such as LR-7, when current Memory does not establish them.

Evidence: `artifacts/evaluation/state-history-longitudinal-v2/provider-free-adjudication.json`.

## LRN-20260820-155 — Mixed-batch coverage does not prove attention to the target lifecycle

The company-demo live canary included the target incident and both long documents, made six
successful model calls, answered the incident questions correctly and admitted twelve canonical
effects. Yet long-document Project material dominated the mixed batches, and the target Product
never received correction/history State or Memory. Corpus presence, successful mutation and
correct read-time answers therefore do not prove assimilation of the intended lifecycle.

Future guardrail: separately measure target-lifecycle writes and long-document pressure before
combining them. Keep a required target-object invariant in the live gate, preserve a failure when
unrelated writes satisfy generic mutation counters, and do not advance to scale or product tooling
until that invariant passes.

Evidence: `artifacts/evaluation/company-demo-live-canary-v1/runs/live-20260820T225324Z/failed-receipt.json`.

## LRN-20260821-156 — A pending substring cannot distinguish an open condition from its negation

The v2 live canary's final target State said the incident was closed, the Product was operational
and `no incident remediation remains pending`. A mechanical evaluator nevertheless failed closure
because it rejected every occurrence of `remains pending`. The runtime outcome was correct; the
lexical gate inverted the meaning of an explicit negation.

Future guardrail: test evaluators with paired positive and negated controls, score settled meaning
rather than isolated substrings, and preserve raw receipts when an evaluator defect is found. Use a
separate versioned, provider-free adjudication instead of rewriting the historical score or
spending another live call.

Evidence: `artifacts/evaluation/company-demo-live-canary-v2/runs/live-20260821T054042Z/failed-receipt.json`
and `artifacts/evaluation/company-demo-live-canary-v2/runs/live-20260821T054042Z/semantic-adjudication-v1.json`.

## LRN-20260821-157 — A provider-free scale control must not create a record-copy Memory regime

The legacy CompanyYear control mirrored every unseen trigger into Memory. On the first full-scale
batch, ten routine records became ten `remember` calls; ambiguous-identity repair expanded that to
nineteen actions and exhausted the action budget. The failure was useful: the control itself
violated the current sparse semantic policy before scale behavior could be measured.

Future guardrail: keep scale and semantic-quality proof separate. A provider-free scale control may
leave uninterpreted source meaning in Evidence and return `no_change`; a bounded live canary must
qualify real semantic writes. Never manufacture canonical Memory merely to make a deterministic
pipeline look active.

Evidence: `artifacts/evaluation/companyyear-executions/open-demo-reliability-v1/failures/failure-2c2ba0afa745.json`.

## LRN-20260821-158 — A batch-safe workflow can still be unsafe at the outer corpus cursor

Scale v2 had a durable saved cursor at ordinal 2,261 while signal-level Evidence and bindings had
already committed through ordinal 2,270. After interruption, the runner replayed ordinal 2,261.
Evidence append replayed, but deterministic Object bind command IDs no longer matched the newly
constructed request digest, so resume failed with `ObjectCommandConflict`. Exact batch membership
and Semantic replay were safe; the outer signal/cursor transaction boundary was not.

Future guardrail: inject failure after signal-level Evidence/binding commit but before corpus-state
persistence, then require replay of the same ordinal to return the original receipts without a new
binding or changed command payload. Do not infer end-to-end resume safety from batch-claim tests
alone.

The same run also showed worsening Retrieval cost as Evidence/binding history grew. Treat a
correct partial run with a collapsing throughput curve as a failed scale gate, not as proof that
eventual completion is merely an operator patience issue.

Evidence: `artifacts/evaluation/companyyear-executions/open-demo-reliability-v2/failures/failure-640ed08e973e.json`.

## LRN-20260821-159 — Recovery must validate durable meaning, not unstable container serialization

The scale-v2 bind command was semantically identical after restart, but its strict request digest
included `PrincipalContext.compartments` after a frozenset had become an unordered JSON list. A new
process could therefore produce a different digest for the same compartments. Blindly ignoring the
conflict would weaken idempotency; rewriting the cursor would skip partially committed work.

Future guardrail: when an older digest cannot be reproduced deterministically, recover only through
an immutable receipt whose durable semantic fields can be checked against the exact input. Keep the
normal path unchanged, reject any field mismatch and prove both fully committed and partially
committed crashes. Canonicalize unordered containers before introducing any new digest version, but
do not retroactively reinterpret existing receipt hashes without an explicit compatibility gate.

Evidence: focused complete/partial binding crash tests and
`artifacts/evaluation/company-demo-reliability-v1/provider-free-receipt-replay-repair-fd9684d.json`.

## LRN-20260821-160 — A local repair replacement must satisfy every invariant of its new call

The replay-repair v3 live model correctly removed unresolved pronouns from two Object-State calls,
but its replacement investigation omitted the required issued focus Object from `resolution_need`.
Because local repair recombines replacement calls with valid siblings, syntactic correction of the
original defect is insufficient: every replacement is a fresh semantic request and must pass its
own grounding, authority and shape rules.

Future guardrail: provider-free repair controls must include cross-tool replacement cases and assert
the repaired call's complete admission contract, especially required Object focus for investigations.
Do not weaken trusted admission or use unused live calls to coach a frozen failed run.

Evidence: `artifacts/evaluation/company-demo-live-canary-v2/runs-replay-repair-v3/live-20260821T144857Z/failed-receipt.json`
and the retained `semantic_runs.attempts` rows in database `fyralis_demo_live_b5714fa55d7c`.

Correction (2026-08-21): the general replacement-validation rule remains, but DEC-20260821-129
supersedes the prose-specific focus requirement. Investigation focus now comes from issued typed
`focus_objects`; `resolution_need` remains grounded prose and need not repeat the Object name.

## LRN-20260821-161 — Machine identity must be typed; prose should explain, not authorize

An Investigation can be clearly about Project BC87A6 while its resolution need correctly says only
"obtain the later accountable review and linked records." Requiring that prose field to repeat the
Object name made a linguistic style choice carry identity authority. The model had already repaired
the canonical State calls, yet the optional follow-up failed because a sentence did not satisfy an
implicit schema.

Future guardrail: put required identity in issued typed handles and use prose for the question,
materiality and evidence need. Still ground prose to reject ambiguity, invented Objects and
unauthorized People, but never reconstruct a required foreign key from wording when the protocol
can carry it directly. Provider-free controls must round-trip the structured field through the
actual provider schema and trusted admission.

## LRN-20260821-162 — Failure atomicity should follow authority, not a model response envelope

A flat response may contain canonical State/Memory effects and optional noncanonical follow-up.
Treating the whole response as one undifferentiated failure domain let a repeatedly invalid
Investigation erase already-valid canonical work. Weakening admission would have hidden the error;
unbounded retry would only spend more calls.

Future guardrail: keep one bounded repair, then isolate only effects whose authority is explicitly
noncanonical and optional. Commit valid canonical siblings only with a typed rejection receipt for
each discarded effect. Never apply this containment to invalid canonical work, and keep responses
containing only invalid optional work fail-closed. Exercise this exact mixed boundary in the clean
preflight, not only in a scorer or synthetic destination evaluator.

## LRN-20260821-163 — A fault-containment fix is proven only when the failed effect is visible

The v4 live canary did more than avoid the old failure. In batch 4 the model exhausted repair with
one Investigation that still contained unresolved `its` references. The run recorded the rejected
ordinal, tool, diagnostic and call digest, committed the valid canonical siblings and completed the
batch. Without that rejection receipt, a passing aggregate could have meant the model merely stopped
producing Investigations.

Future guardrail: qualify containment with a positive failure witness. Require evidence that the
optional effect was actually proposed, rejected for the expected reason, and isolated without
weakening canonical validation. Keep a separate positive control showing a valid typed-focus effect
can still commit; this run opened one such Investigation in batch 1.

## LRN-20260821-164 — An accepted scale boundary and corpus completion are different facts

The company-demo run accumulated enough evidence to prove bounded multi-invocation continuity and
real operator interrupt/resume, but its wall-clock cost made the original 52,047-signal target no
longer valuable to the user. Stopping at 18,000 was a valid product decision; rewriting the runner
as completed would have turned that decision into a false technical claim.

Future guardrail: preserve machine truth (`partial`, exact cursor, remaining count and zero-call
accounting) and record the separately accepted proof boundary in a versioned closeout artifact.
When a scale target is shortened, cancel the old requirement explicitly, retain all interrupted and
completed receipts, and state which risk the smaller run actually proved.

## LRN-20260821-165 — A quality gate must measure every writable semantic surface

The first live-scale attempt created no Propositions, so its routine-retention and Memory-action
metrics looked harmless. At the same time, the model wrote 53 Object-State effects from 70 ordinary
signals. The prompt correctly prohibited this, but the evaluator counted neither State effects by
signal role nor State action density. A frozen `quality_stop=null` therefore did not mean the run
was semantically healthy.

Future guardrail: measure selectivity at each writable authority surface, not only aggregate Memory.
For State, join admitted effects to their triggering batch and signal roles, bound routine-to-State
retention and action density, and preserve target lifecycle recall as the counterweight. Also report
repair rate separately from repair topology drift: a topology-preserving repair on every batch is a
cost and instruction-following failure even when every repaired response admits safely.

Correction (2026-08-21): DEC-20260821-134 shows that routine-role retention is not itself a failure
signal because the role does not determine semantic materiality. Keep the requirement to observe
the State surface, but score attribution, disagreement, noise copying, redundant churn and active
dimension loss rather than imposing a zero routine-to-State target.

## LRN-20260821-166 — A hidden prose invariant will recur in every stateless model turn

The State API supplied a typed target Object, so `Project X is blocked. Its owner is tentative` was
ordinary target-relative language. Trusted Admission separately required every pronoun to close
after an exact name in the same sentence, but that State-specific restriction appeared neither in
the instructions nor provider schema. Repair guidance exposed it only after rejection, and the
ephemeral next batch received no memory of that correction. Twenty of 53 initial State calls failed
this exact way across seven consecutive batches.

Future guardrail: when trusted admission intentionally enforces a stricter linguistic normal form,
state it at every generation boundary and freeze the rejected surface as a regression. Do not infer
health from topology preservation alone: count whether initial responses required repair and stop a
recurrent regime early. Keep this separate from semantic selectivity; in this run the one-for-one
repairs did not cause the 53 State choices.

## LRN-20260821-167 — Corpus role is not a semantic-materiality oracle

`routine` described the synthetic signal's corpus role, not whether its content could change an
Object's active local world. The 53 effects were not raw copies: every summary retained a current
status or constraint, and every summary omitted the operational metric and incidental
Customer/Vendor identifiers. A hard rule that routine Evidence must never produce State would lose
useful orientation.

The actual live defect was epistemic. Source descriptors said human commentary remained a
perspective, but 48 summaries asserted it as truth. Later independent sources then replaced one
status with another instead of preserving or resolving disagreement. Future guardrail: score State
on material semantic delta, compression, attribution, disagreement preservation, dimension
carry-forward and redundant churn. Use signal role only as an observation dimension, never as the
truth label for State-worthiness.

## LRN-20260821-168 — Make a semantic gate inspect provenance, not just generated prose

The failed summaries could not be judged safely from State count or signal role, and raw text alone
could not distinguish a valid synthesis from an unsupported assertion. Existing formation lineage
already connected each effect to supporting Evidence, source descriptors and prior State. A small
evaluation projection over that lineage reproduced the manual 53-effect adjudication exactly
without adding a database schema or asking another model to judge the first model.

Future guardrail: when a quality property depends on authority or replacement context, derive the
gate from persisted provenance plus the smallest explicit corpus vocabulary. Keep the detector
evaluation-only, bind violation samples by effect digest, and pair every hard negative with a
positive case so useful behavior is not suppressed. Missing fields in historical receipts may
remain readable, but absence must never retroactively confer a new quality claim.

## LRN-20260821-169 — A prose gate must accept bounded equivalence without abandoning structure

The v24 model correctly wrote `Slack incident-channel` for a descriptor named `Slack incident
channels`, used active-voice `describes`, shortened `Architecture decision repository` to
`architecture-decision`, and said `needing follow-up`. The first deterministic evaluator treated
those as five semantic failures even though persisted lineage and the summaries preserved source
attribution and both conflicting statuses.

Future guardrail: keep the semantic boundary structural—named source, attribution language,
persisted supporting Evidence and explicit status preservation—but normalize harmless token
pluralization, descriptor shortening and ordinary grammatical inflection. Freeze each live false
positive as a regression and preserve the raw receipt beside a versioned adjudication. A contract
version must be asserted in tests whenever its behavior changes; prose calling a configuration v7
does not make executable bytes v7.

## LRN-20260821-170 — The evaluator must implement every alternative its prompt permits

Prompt v24 allowed explicit attribution to a named source or actor. The model validly chose actors
for all nine effects in the next canary, while the evaluator required source-system names and
therefore failed every one. More tolerant source-name matching could never repair that omission;
the evaluator was enforcing a narrower policy than the model received.

Future guardrail: derive deterministic evaluation branches directly from the normative prompt and
freeze a positive and negative control for each alternative. When identity is already structured in
persisted bindings, evaluate canonical identities rather than rediscovering them from source prose.
For multi-party attribution, require every supporting actor unless the source itself is named. A
raw live stop remains evidence even when a versioned adjudication proves its classification wrong.

## LRN-20260821-171 — A noisy semantic gate should become telemetry before it blocks progress

The State evaluator stopped two otherwise safe live canaries for different prose-policy mismatches.
Keeping it as a hard gate created a loop where each new valid phrasing required another evaluator
repair and another live qualification. The observations were still useful for diagnosis; the stop
was not.

Future guardrail: separate observability from enforcement. Preserve detailed, provenance-backed
measurements even when their hard threshold is disabled. Re-enable a semantic stop only after its
representation is stable enough that valid model variation does not become operational failure.
Historical explicit thresholds must retain their replay meaning, while new defaults state plainly
that the measurement is advisory.

## LRN-20260821-172 — Carry-forward prose and carry-forward authority must move together

Current State contained earlier attributed perspectives, so later model turns correctly repeated
the earlier people while combining new conditions. Trusted admission then rejected those people
because only the new turn's formation Evidence authorized identities. Both local rules were
reasonable, but together they guaranteed recurring repair as State accumulated.

Future guardrail: when a persisted summary must carry an attributed claim forward, its exact
formation authority must be available to the replacement admission decision. Do not solve the
conflict by accepting any visible Person name or by dropping attribution silently. Prove the
formation lineage, access filtering, supporting-Evidence accounting and replay behavior
provider-free before another large live execution.

## LRN-20260822-173 — Persist the independently changeable unit, not its rendered paragraph

The live failure disappeared only when State meaning, Evidence authority, access and lifecycle used
the same unit: one stable entry lineage. Carrying an unchanged entry now carries its original
authority mechanically; changing one entry requires current Evidence only for that delta. A whole
paragraph could never provide that distinction, regardless of prompt quality.

Future guardrail: when one part of a durable semantic view can change independently, give that part
a stable handle and append-only lineage. Keep model output free-form inside the smallest useful
unit, derive presentation on read, and resist adding an ontology until a measured retrieval or
evaluation failure requires it. Treat an identical requested revision as no change at the producer;
trusted admission should continue rejecting redundant lifecycle churn. Never fabricate granular
provenance by parsing legacy prose.

## LRN-20260823-174 — A representation change is incomplete until every evaluator reads it

The State-entry runtime worked, but one live-only consumer still read the superseded summary field.
That single stale projection converted four correct State versions into `None` and made the whole
canary look empty. The database, model behavior and grounded answers were sound; the score was not.

Future guardrail: when replacing a persisted representation, search both operational consumers and
proof consumers. Reuse the production-compatible read projection in rehearsals, canaries, exports
and adjudicators instead of reimplementing the old shape. Preserve raw mechanical failures, then
version a provider-free adjudication when the evidence proves evaluator error. A live gate should
test exactly the documented alternatives: do not silently require correction and historical
reactivation when the contract says either one is sufficient.

## LRN-20260823-175 — Correct answers do not prove correct canonical learning

The v3 run answered every checkpoint question from cited Evidence while missing every expected
current fact in canonical Memory. It then promoted generic record-description boilerplate from 30
routine records into single-basis Propositions. Retrieval and answer grounding worked; Memory
selectivity did not.

Future guardrail: score answer quality and durable-learning quality independently. A fact that can be
retrieved and cited for one question need not become reusable canonical Memory, while an expected
durable fact may still be missing even when the answer succeeds. Preserve hard retention gates over
routine Evidence, require evidence that a proposed Memory-selectivity change improves both false
positive and false negative cases, and do not blame State representation when the failed destination
is Proposition admission.

## LRN-20260823-176 — Provenance granularity does not create semantic compression

Entry lineages correctly preserved each report's Evidence and actor perspective, but that made
unbounded accumulation easier to justify: almost every actor/Object report looked independently new.
The representation compressed text while active cardinality still grew roughly with Evidence. A
better write contract must answer two separate questions: whether a condition is independently
changeable, and whether it is material enough to occupy scarce current orientation at all.

Future guardrail: keep report history in Evidence and bound noncanonical State by both admission
rate and active cardinality. Default to omission, prefer revision/closure, and require a concrete
present decision or action consequence for a new entry. Preserve disagreement as one State entry
only when the disagreement itself is actionable; attribution alone must not multiply entries. When
historical data already exceeds a new limit, preserve reads and cleanup operations while forbidding
further growth instead of backfilling or rewriting immutable history.

## LRN-20260823-177 — Empty current State can be the successful semantic result

The live model represented an incident while it mattered, revised the one active entry as Evidence
changed and removed it when the incident closed. Requiring an active `operational` entry afterward
would make State accumulate resolved history and defeat its role as scarce current orientation. The
empty active set was not missing understanding; it was the correct lifecycle outcome, with the
closure Evidence and immutable entry history still preserved.

Future guardrail: evaluate delta-based State through entry membership and lineage, not through the
presence of a rendered summary. A close must be evidenced and ordered after the active condition,
but it need not leave a tombstone in current State. Keep historical explanation in Evidence and the
append-only entry journal. When an evaluator rejects a valid empty head, correct and version the
proof consumer instead of changing runtime semantics to manufacture content.

## LRN-20260823-178 — Remove a semantic job from the call before removing its storage

The first State-only proof did not require deleting Proposition tables, inventing a replacement
store or rewriting production composition. A distinct capability removed Proposition context,
tools, writer and cross-episode learning instructions from one executable normal path while reusing
the existing entry lifecycle and trusted persistence. That made the architectural claim directly
testable without risking historical replay or conflating online State quality with later learning.

Future guardrail: cut over semantic responsibilities in independently provable compositions. First
make the undesired job impossible in the model request and prove the remaining job through trusted
admission and persistence. Preserve legacy storage and readers until qualification, answering and
migration gates justify retirement. Keep explanations of what a source produces in the Source
Descriptor; Evidence should contain what that source actually observed so repeated connector prose
cannot masquerade as repeated company-world knowledge.

## LRN-20260823-179 — Scale gates must count the work unit that survives normalization

The first State-only 650-signal attempt completed correctly but its proof runner equated ten input
records with ten semantic batch members. Nine duplicate inputs were durably receipted without
creating duplicate Evidence or semantic routes, so the real 65 input windows legitimately produced
65 bounded semantic batches containing 634 members. The same attempt asked a generic status
question and retrieved a much longer document that mentioned the Project; adding the status's
unique operational metric selected the exact basis Evidence through the unchanged answer path.
Neither negative check identified a State or workflow defect, and the preserved failed and passing
runs have identical State operations, Evidence counts and source-boundary results.

Future guardrail: define each scale invariant at its actual lifecycle boundary—input records,
unique Evidence, routed semantic members, workflow claims and model calls are different counts.
Compare their conservation relationships instead of assuming equality after duplicate suppression
or no-route classification. For deterministic grounding probes, ask a sufficiently identifying
question and require the exact expected citation; do not change retrieval or reinterpret an
under-specified answer after the fact. Preserve the original negative receipt and rerun from clean
bytes whenever the proof logic changes.

## LRN-20260823-180 — Test State selectivity through ownership and independent lifecycle

The first State-only live canary passed five one-shot calls without relying on the disabled generic
semantic evaluator. The decisive cases were structural: CP-9 remained State of the Requirement even
though its sentence named dormant Orion; two competing attributions became one bounded unresolved
Project entry backed by both observations; later completion closed the separate review entry without
removing the disagreement; and an unchanged Project observation created no State despite a visible
Source description. These checks distinguished current local-world maintenance from mere keyword
presence or prose similarity.

Future guardrail: qualify an online State contract with small contrastive ownership and lifecycle
cases before spending calls on a long trajectory. Inspect trusted persisted entry membership and
Evidence basis, not only model text or a broad semantic score. Require independent dimensions to
survive unrelated closure, dormant conditions to stay on their natural owner and Source semantics
to remain interpretation context. A perfect small canary is instruction-following evidence only;
keep scale, repeatability, learning, cutover and production as separate gates.

## LRN-20260823-181 — A learning model may propose meaning, but not its own proof topology

A plausible learned sentence is not enough to establish that multiple observations are independent,
that counterexamples were actually searched, that the cited State-entry versions exist, or that the
chosen Object is the nearest natural owner. The first shadow Learning slice therefore freezes those
facts in trusted, access-scoped input and lets the proposal reference them. A digest-bound admission
receipt can then reject fabricated basis, same-episode repetition, ignored counterexamples and
over-broad ownership without writing anything.

Future guardrail: keep semantic discovery and structural admission separate. A model may state the
candidate pattern and select only from issued trajectory and owner references; trusted code owns
episode grouping, access scope, immutable basis membership, counterexample-review identity and the
non-writing/write boundary. Prove semantic precision in shadow receipts before adding scheduler or
persistence machinery. Treat exact normalized duplicate rejection as only the deterministic floor;
semantic near-duplicate quality still needs a reviewed model gate before synthesized writes.

## LRN-20260823-182 — Exact State lineage requires exact snapshot reuse

A logically equivalent fixture is not an identical Learning input. Retrieval's PostgreSQL snapshot
time contributes to formation-context and State-effect digests, so rebuilding the same observations
in another database changes the immutable lineage exposed to the model. The first live shadow run
correctly stopped before making any provider call when that rebuilt history did not match the
preflight input digest.

Future guardrail: when a live semantic gate is meant to consume the exact provider-free State input,
retain and reopen the preflight database rather than reconstructing it. Keep full lineage digests in
the frozen prompt and compare the whole input; do not strip trusted identifiers or weaken equality
to make a replay pass. Treat equivalent-data reconstruction as a different experiment unless every
source of snapshot identity is explicitly controlled.

## LRN-20260823-183 — Semantic roles that affect admission must be explicit in the protocol

The first connected-history live attempt produced two semantically sound variants. One treated the
automated-path episode only as a counterexample; the other used it as a contrast arm in supporting
basis. Trusted admission rejected the second because the only counterexample search was no longer
independent. The model had not ignored the counterexample—the prompt had left its structural role
ambiguous.

Future guardrail: whenever trusted admission distinguishes support, counterexample, alternative or
authority roles, state the allowed reference fields explicitly in the model protocol. Do not add
semantic heuristics or weaken structural admission to accept a plausible sentence. If a different
candidate topology is valid, freeze that topology as a separate case with its own independent test
rather than post-hoc reclassifying one trajectory.

## LRN-20260823-184 — Direct grounded pairs can prove H3 before a relationship graph

The connected-history gate needed no new graph or relation schema. Existing immutable State-entry
versions already carry trusted grounded Object IDs. Requiring one entry to contain both Objects was
enough to assemble exact process/Project pairs and reject an unrelated process/Requirement pair.
The paired State was semantically additive: one side supplied review mode and the other wait outcome.

Future guardrail: start connected-history learning with exact persisted pair grounding and canonical
State rehydration. Add traversal, derived indexes or relationship persistence only after a measured
case cannot be represented by direct pairs. Keep analogy separate: two Objects that merely look
similar are not connected, and H3 success does not authorize H4 retrieval.

## LRN-20260823-185 — Analogy requires mechanism agreement, not shared status wording

Two unrelated Project States can both say `blocked` while describing entirely different company
mechanisms. Treating that lexical overlap as learned structure would manufacture a pattern. In the
H4 shadow gate, unsigned procurement and datacenter flooding correctly produced `no_candidate`,
while rollback-ownership trajectories qualified only with two independent supporting episodes, a
disjoint preassigned-owner counterexample and explicit noncausal wording.

Future guardrail: keep analogous cohorts bounded, same-kind and trusted until automatic selection
has its own precision proof. Require one Object per trajectory, distinct supporting Objects,
mechanism-level agreement and a negative or counterexample for every positive. Use structured IDs
for exact identity and semantic checks for meaning; do not require redundant literal names after
the protocol has already bound the referenced Object or trajectory.

## LRN-20260823-186 — Synthesized formation must not pretend it saw raw Evidence

The H4 model saw bounded State trajectories, not the underlying Evidence rows. Reusing observed
formation unchanged would have recorded those Evidence IDs as model-visible and would require the
Company owner to be directly bound to Project Evidence. Both claims would be false. The smallest
truthful lineage is the exact admitted Learning receipt plus exact basis State-entry versions; the
store can then traverse those versions to revalidate ultimate visible Evidence and grounded Objects
without fabricating ownership.

Future guardrail: formation metadata must describe what the interpreting loop actually received.
Observed updates retain Evidence-role lineage; synthesized updates retain Learning-receipt and State
bases. Keep the write authorities separate even though both use one State-entry table, and reject a
revision or closure that changes a lineage's formation mode. Do not solve cross-Object ownership by
inventing Evidence bindings or duplicating the State store.

## LRN-20260823-187 — A trusted Learning write is an invocation, not a model run

The first synthesized writer needed durable identity and replay, but not prompt configuration,
bootstrap, Search, provider attempts or a new workflow framework. Treating it as a new public
`RunMode` would have spread a provider-free operation through every model-only branch. A truthful
`learning` row in the existing journal plus one explicit writer reused the State effect foreign key,
terminal acknowledgement and replay boundary without inventing another architecture.

Future guardrail: add a public model run mode only when that mode actually owns a model turn. For a
trusted post-admission operation, journal the exact request digest and typed outcome at its narrow
composition seam. Prove both crash windows: retry before the write, and idempotent recovery after
the write but before acknowledgement. Keep normal and Learning lifecycle authority separate at
admission and storage.

## LRN-20260824-188 — Persist an admitted transition before a retried write

Persisting a model response is not enough to make a semantic write replayable. In the first
incremental Learning recovery test, State committed and the process crashed before the outer batch
completed. Rebuilding the accepted transition on retry read the newly advanced State head, changed
the expected prior version and correctly conflicted with the writer's original request digest.

Future guardrail: freeze three different boundaries independently: input membership before provider
work, the model response immediately after the call, and the exact trusted/admitted transition
before mutation. Recovery after any durable mutation must replay the last frozen transition bytes,
not rerun selection, admission or effect construction against current state. Keep checkpoint advance
and terminal batch acknowledgement atomic after the idempotent write completes.

## LRN-20260824-189 — A connected Learning episode needs complementary State, not shared Evidence

The first incremental live prompt contained only Project wait outcomes. The selector had read only
current State, so it omitted the workflow-owned review-mode entries that had become historical. A
first correction still produced no cohort because it required the workflow and Project entries to
cite the same Evidence row. The retained H3 data correctly used separate observations: one reported
the review mechanism and another reported the wait outcome. Their exact shared grounded Object pair,
not an invented common Evidence row, is the trusted episode join.

Future guardrail: trigger from new ordered entries, but reconstruct a bounded visible observed
history only for the exact Objects and connectors those entries already ground. Require both a
local-Object row and a connector-owned row that ground the same pair; reject one-sided outcomes
without calling a model. Do not equate current head membership with historical relevance, and do not
require semantically complementary observations to share provenance they never had.

## LRN-20260824-190 — Set semantics belong in trusted canonicalization, not model instructions

The second incremental live call received the correct paired trajectories but failed contract
validation because one reference list was not lexicographically sorted. Reference order carries no
meaning, the prompt did not request sorting, and JSON Schema cannot express it. The model had been
given responsibility for a mechanical storage invariant that trusted code can enforce exactly.

Future guardrail: canonicalize order-insensitive model fields at the typed boundary, then validate
uniqueness and semantic membership separately. Never ask a model to sort opaque identifiers merely
to satisfy deterministic hashing. Keep the stronger checks: duplicates remain invalid, and trusted
admission must still reject unknown trajectories, wrong basis membership, overlap and wrong owners.

## LRN-20260824-191 — Immutable digest replay must preserve field presence, not only values

The compact E2E path wrote synthesized State and delivered it downstream correctly, yet completed
replay failed while validating the frozen journal snapshot. Synthesized formation had deliberately
omitted `historical_state_inputs`; generic nested serialization materialized the default `[]`.
Although both forms behave the same at runtime, the historical digest contract distinguishes absent
from explicit empty, so the stored digest correctly rejected the altered representation.

Future guardrail: when journaling a digest-bound typed snapshot, preserve unset nested fields during
serialization. Let the typed reader restore runtime defaults after the immutable byte shape has been
validated. Do not repair this class by weakening digest checks, normalizing historical payloads or
rewriting preserved rows; those approaches would erase provenance rather than preserve it.

## LRN-20260824-192 — A State canary must state the intended current condition positively

The first compact live E2E expected a Project outcome from a sentence saying a launch had completed
without a queue wait. The State prompt correctly excludes completed episodes and does not create
durable meaning solely for generic absence, so the model returned no-change. That removed the third
Project side of the Learning cohort even though the automated workflow-side State was valid.

Future guardrail: if a gate requires current State, make the frozen Evidence assert a positive
current condition that can later be revised or closed. Do not weaken State selectivity to make a
historical or negative fixture pass. If a learned prerequisite is absent, stop before downstream
model work and preserve the partial receipt.

## LRN-20260824-193 — Receipt hashing and JSON writing must share one canonical serializer

A semantically passing compact live run wrote two byte-identical receipts, yet the embedded digest
could not be recomputed from either file. The runner hashed raw datetime objects using Python `str`,
while the shared writer encoded the same values as ISO timestamps. File identity alone did not prove
the claimed content digest.

Future guardrail: use the same existing canonical JSON helper for receipt hashing and persistence,
and always recompute the embedded digest from the stored JSON during closeout. Preserve a mismatched
receipt as immutable evidence; never patch its claimed digest after the run.

## LRN-20260824-194 — Gate semantic bounds, not one model-shaped cardinality

The final compact live run produced two downstream State effects from one Evidence item: a local
Project wait and a separately owned workflow approval status. Both were current, grounded, bounded
to issued Objects and carried the exact learned lineage. An exact-seven total rejected this valid
shape even though one prior live run had happened to emit only the Project effect.

Future guardrail: freeze the semantic limits that matter—eligible affected Objects, per-Object add
caps, exact lineage, replay and zero forbidden effects—while accepting every bounded valid
cardinality those limits permit. Preserve a rigid evaluator failure and adjudicate it separately;
do not rerun a model merely to reproduce the reference fixture's incidental write count.

## LRN-20260824-195 — Evaluation fixtures must not share a workflow ledger accidentally

The first composite scale rehearsal inserted the compact Learning fixture into the CompanyYear
tenant after its normal execution. Those Evidence rows were valid canonical records, but they had
not passed through the CompanyYear cursor ledger. Terminal replay therefore discovered and processed
them as a new batch, changing both workflow and Semantic-journal counts even though the 650 corpus
itself was complete.

Future guardrail: when one qualification composes independent fixtures, isolate them with the
existing tenant boundary unless their shared ingestion order is itself under test. Keep the scale
tenant exact, compare its terminal snapshot before and after replay, and make the receipt explicit
about which tenant proves scale versus actual synthesis. Do not hide cross-fixture contamination by
loosening replay counts or adding a special-case workflow filter.

## LRN-20260824-196 — Per-Evidence observability can dominate a correct batch runtime

The partial 18k provider-free run stayed semantically clean through 12,520 committed signals but
slowed to roughly one ten-signal batch per minute. The interrupt stack was not in Retrieval,
Learning selection or State persistence; it was in post-commit `runtime_trace_for_evidence`.
CompanyYear exported a complete workflow/Semantic/State trace independently for every signal in the
batch, repeating the same batch outcome and large provider-visible context. The event log grew to
255 MB, and the final single trace projection took 8.46 seconds.

Future guardrail: scale gates must measure diagnostic amplification separately from canonical work.
Preserve per-Evidence correlation, but query shared batch/run receipts once and reference or reuse
them across member traces. Keep the trace path post-commit and prove that interrupt recovery handles
a database batch ahead of the file cursor idempotently. Do not mislabel an observability bottleneck
as Retrieval failure, and do not disable receipts merely to improve benchmark time.

## LRN-20260824-197 — Report identity is not belief identity

The model created too many active State entries because the persistence contract implicitly keyed
beliefs by who reported them. That made every new actor or source look like a new current fact even
when all reports answered the same Object question. Prompt wording alone could ask for compression,
but trusted storage had no stable semantic target on which to enforce it.

Future guardrail: preserve reports, actors, timestamps and disagreement as immutable Evidence, but
key persistent current State by the independently changing question it answers. Repeated agreement
is normally no change; material disagreement revises one compact fused entry; unrelated questions
remain separate dimensions. Make replacement versus retained support explicit, and enforce identity,
authority and uniqueness in trusted code rather than expecting a model to infer lifecycle topology
from statement similarity on every turn.

## LRN-20260824-198 — Source authority applies to the record field, not every row uniformly

A synthetic Source Descriptor said that source-owned fields were authoritative while human
commentary remained a perspective. A legacy evaluator treated the commentary clause as applying to
every record and falsely marked structured API fields as unqualified perspectives. It also called a
Vendor's own State noise merely because the canonical name contained `Vendor`.

Future guardrail: interpret authority against the actual record content and field ownership before
requiring attribution. Keep genuine commentary attributed, but do not force source-owned structured
facts into report-shaped prose. Positive and negative controls must include both kinds from the same
descriptor, and frozen heuristic failures must be adjudicated separately rather than repaired by
distorting canonical State.

## LRN-20260824-199 — Provider wall time is not semantic company time

A live model judged January 2024 records stale because its execution environment knew the date was
August 2026. The runtime's simulated Evidence clock was correct, but the prompt had not forbidden
outside wall-clock currentness. This changed semantic selection without any database or temporal
ordering defect.

Future guardrail: constrain currentness to the supplied company-record timeline. Source-created and
source-updated timestamps remain event time; `recorded_at` remains arrival time; the latest visible
arrival is only an observation cutoff. Never let provider wall time, today's date or outside
knowledge silently become company Evidence.

## LRN-20260824-200 — A read model can answer without becoming its own evidence

The failed Object-less question exposed a false binary: either repeat raw Evidence retrieval for
every current answer, or let State become uncited authority. The useful boundary is narrower.
Active State supplies the compact current meaning; its immutable support closure supplies the
receipts. The model can therefore answer without seeing the raw records again, while trusted code
still maps citations to canonical Evidence and rechecks access immediately before release.

Future guardrail: separate meaning delivery from provenance delivery. Select only current,
dimensioned, support-visible State; expose opaque handles for its full Evidence closure; require the
complete closure when an answer uses that entry; and Search raw Evidence only for meaning missing
from State, quotations, history, source comparison or audit. Do not create a second answer store or
copy raw records into State to obtain this behavior.

## LRN-20260824-201 — Scale query plans should remove accidental joins before adding indexes

The first current-State query took roughly 270-296 ms on 8,818 historical versions. PostgreSQL was
not fundamentally struggling with history size: a redundant Object join multiplied comparisons,
and an unnecessary access-scope equality on an already unique entry-version lookup diverted the
planner from the primary key. Removing those predicates reduced seeded reads to 8.48-16.30 ms and
unseeded lexical reads to 74.53-81.26 ms with the existing indexes.

Future guardrail: inspect `EXPLAIN ANALYZE` and simplify relational work before adding caches,
embeddings or indexes. Keep writer access scope as formation lineage, enforce reader visibility
through the complete Evidence support closure, and let unique IDs use their primary key.

## LRN-20260824-202 — Structured citations do not guarantee clean answer text

The first State-backed live checkpoint returned a semantically correct answer with valid structured
Evidence citations, yet the model also copied the same opaque handles into its prose using the
repository's historical inline citation syntax. Citation admission and final access checks worked;
the released user text was still noisy because it had been copied verbatim.

Future guardrail: keep structured citations authoritative and normalize reserved citation markers
at the final trusted presentation boundary. Reuse the existing citation parser/stripper so cleanup
cannot alter ordinary language or canonical Evidence mapping. Preserve the raw model outcome and
partial run as quality evidence; never resume its database across changed release bytes.

## LRN-20260824-203 — Source-detail authority must be enforced by visibility, not wording

A live model correctly followed active State for present-tense questions, then treated the same
State statement as if it were a visible source record when asked for exact wording. Its quotation
happened to match the supporting Evidence, but the model had never received that raw content. A
prompt instruction and a valid canonical citation were therefore insufficient to prove a quote.

Future guardrail: for explicit quotation, exact wording, history, source comparison and audit
requests, require the existing Search before answer release and accept factual citations only when
their raw Evidence handles were actually rendered to the model. State may orient the Object and
meaning, but it cannot silently become the source document. Keep this as a small trusted admission
rule over existing tools rather than adding another semantic classifier service.

## LRN-20260824-145 — Negative admission and closed meaning need first-class gold answers

A checkpoint-only expected State is insufficient to diagnose world-model failures. The same final
snapshot can conceal report-per-source churn, stale regressions later repaired, restricted leakage,
incorrect lifecycle actions or history revived temporarily as current State. The Northstar corpus
therefore assigns every Evidence event both an explicit disposition and an exact operation set,
while every revision/close preserves immediate supersession and historical lineage.

Future guardrail: freeze three surfaces together before tuning—per-event semantic operations, full
current checkpoints and below-State/history disposition. Score structured values, basis, uncertainty,
scope and active edges independently from open-ended prose. A gold oracle that omits negative
admission or lifecycle history will detect the eventual picture but miss how the system got there.

Evidence: `benchmarks/world_model_v1/gold_operations.jsonl`, `gold_state.jsonl`, checkpoint files,
and the calibrated structural scorer in `src/fyralis/evaluation/world_model_benchmark.py`.

## LRN-20260824-204 — A no-write preflight cannot prove snapshot-clock compatibility

The first world-model live attempt used a mutable future-dated corpus clock while PostgreSQL froze
Retrieval with `transaction_timestamp()`. The model and provider were healthy, but every State after
the first became invisible to reads and conflicted with the durable write head. The earlier zero-call
preflight passed because its model always returned no-change and never crossed the write-then-read
boundary.

Future guardrail: any persistence qualification with frozen reads must write one real record and
observe it through the next real snapshot. Keep source/event time as data and persistence/snapshot
time in one clock domain unless every participant explicitly shares the simulated clock.

## LRN-20260824-205 — Exact structured gold needs a public normalization contract

The live world-model run recovered 44 of 59 checkpoint State identities, yet exact belief correctness
was zero. Several failures were genuine semantic fusion or ownership errors, but others were value
normalization differences such as `status=live in production` versus `status=live` and USD 4.2
million represented as millions/currency versus integer dollars. The public dimension catalog asks a
question but does not define canonical value keys or normalization.

Future guardrail: keep the immutable raw score, but do not interpret exact value equality as pure
semantic correctness unless the producer receives a frozen public value schema. Report identity,
lifecycle, support and qualitative answer behavior separately so adapter normalization failures do
not conceal real over-fusion, under-closure or Object-ownership errors.

## LRN-20260824-206 — Corroboration should not manufacture a new belief version

An unchanged independently confirmed belief is semantically stronger but not semantically
different. Encoding that confirmation as a same-statement revision bloats history, changes the
belief's required access/citation closure and can make restricted corroboration hide an otherwise
public belief.

Future guardrail: attach useful corroboration to the exact active version as optional independently
filtered support. Create a new version only when the statement, uncertainty, attribution,
currentness or establishing support actually changes. Same-source repetition remains no-change.

## LRN-20260825-207 — Removing cardinality limits does not create semantic dimensions

The first semantic-compiler live run removed the one-add and six-active limits and explicitly asked
for claim decomposition. Lifecycle correctness improved from 37/100 to 46/100 and closes nearly
doubled, but the model also increased ADDs from 31 to 48, produced zero SUPPORT edges and ended with
33 raw active entries where the benchmark expected 14. Decomposition without reliable owner,
dimension-reuse and fusion behavior can turn sentence splitting into State fragmentation.

Future guardrail: do not restore an arbitrary entry ceiling, but do not treat freedom to emit
multiple dimensions as proof that the dimensions are semantically valid. Require the small repeated
live compiler cases to prove owner, reuse, support and closure before another full benchmark or
scale run. Keep exact-format scoring separate from these observable topology failures.

## LRN-20260825-208 — Reconcile belief sets before compiling storage operations

A model can understand the current company situation while varying harmless labels and harmful
storage topology. In the E001-E020 runs, equivalent facts appeared under different topic names,
while real failures came from copied owners, stale status, over-closure, missed fusion and variable
support edges. Asking the same response to express both meaning and database operations made those
classes difficult to separate and encouraged prompt-by-operation repair.

Future guardrail: expose current Object-local beliefs and ask only for the smallest semantic set
change. Compile identity reuse, support, revision, closure and no-change deterministically in trusted
code. Score meaning across the affected Object's compact event update rather than demanding duplicate
phrases in every independently changing belief. Keep raw exact receipts immutable; when gold is
wrong, version the comparator and record why. A single perfect repetition proves capability, not
reliability—promotion still requires the declared repeated gate.

## LRN-20260825-209 — Small semantic gates do not prove source-authority reconciliation

The curated E001-E020 reconciliation world established ownership, lifecycle, support, closure and
compactness, but did not contain the sustained cross-source routine noise in CompanyYear. At 500
signals, unrelated systems repeatedly described the same Project with different status words. The
model maintained one compact execution-status belief, yet revised it up to 17 times by arrival order
even though every Source Descriptor restricted authority to source-owned fields and classified human
commentary as perspective.

Future guardrail: before promotion, include a small frozen adversarial slice where several sources
make conflicting observations about the same Object and only one owns the field. Grade whether the
system preserves attribution, abstains from a company-global conclusion, or selects an explicitly
authoritative source. Active-entry count alone cannot distinguish useful compression from incorrect
perspective collapse.

Evidence: `artifacts/evaluation/companyyear-belief-reconciliation-live-500x20-v1/closeout.md` and the
retained Project 20A953 entry lineage in database `fyralis_companyyear_90d57573e158`.

## LRN-20260825-210 — A State-only run needs a State-aware checkpoint scorer

Both 500-signal checkpoint questions passed semantic-slot and citation checks, including one real
two-round Retrieval path. Their enclosing checkpoint flags still failed because
`score_corpus_execution` computes current-fact recall exclusively from legacy current Memory
Propositions. A correct State-only execution deliberately writes zero Propositions, making that
subscore structurally zero regardless of State contents.

Future guardrail: keep the immutable mechanical receipt, but never interpret its aggregate 0/2 as a
State semantic result. Before another State-only CompanyYear promotion gate, version a separate
scorer that reads authorized active State entries while preserving the legacy Proposition scorer for
historical runs. Report answer correctness, State correctness and evaluator compatibility separately.

## LRN-20260825-211 — Derived semantic metadata must not rewrite frozen Evidence fixtures

Adding an exact signal-type key to native normalization initially changed freshly materialized
CompanyYear corpus digests, while adding an optional field to `ContextEvidence` initially inserted a
new `null` into old serialized Semantic requests. Both changes were semantically compatible but
violated immutable corpus and request identities.

Future guardrail: derive new trusted metadata again at the live ingestion boundary instead of
backfilling or rematerializing frozen provider fixtures. When an additive public field is absent on
historical data, omit it from serialization rather than emitting a new null value. Prove both the
new typed path and the exact old-byte path before regenerating any current contract snapshot or
provider-free receipt.

## LRN-20260825-212 — Visible State names require equally visible identity authority

An active State statement can correctly retain a Person from prior Evidence while a later batch
contains a different Person with the same short alias. If the model sees the old name in State but
trusted grounding receives only current-batch Object identities, the short alias can resolve to the
wrong current Person. Admission then appears to reject valid retained attribution, and semantic
repair may erase the names even though both the model and Person guard behaved as designed locally.

Future guardrail: whenever a trusted read model exposes canonical names in model-visible prose,
freeze and issue the exact identities named by that visible prose through the same admission scope.
Carry only identities explicitly present in the current view; do not broaden raw Evidence recall or
weaken current-basis rules. Test with two distinct canonical people sharing one alias across
successive batches, because unique-name fixtures cannot reveal this contract gap.

## LRN-20260825-213 — Preserve plurality meaning, not a growing reporter roster

Plurality preservation can fail in the opposite direction from perspective collapse. Requiring the
model to retain every named reporter in one compact belief caused a Project assessment to grow
across revisions until the 1,000-character field limit cut it off mid-word. A separate source
revision compressed the roster but silently removed a material partial-draft and stale-policy
qualifier. Exact Evidence provenance survived both cases, but current State lost useful synthesis.

Future guardrail: keep precise receipts in Evidence and keep only material distinctions in State.
Group redundant reports by value and scope unless actor identity affects authority, accountability
or answerability. Require every rewrite to preserve material quality and uncertainty qualifiers
until Evidence resolves them, and require complete prose well below the schema limit. Do not solve
this with another belief primitive, verifier or larger field.

## LRN-20260825-214 — A successful call count can hide two semantic architectures

The prompt-v9 canary completed 11/11 model calls with no repair, yet the eleventh source-revision
call erased unresolved perspectives because it was routed through the older direct-operation
prompt. The ten normal assimilation calls used belief reconciliation. Aggregate success, latency,
State counts and even one shared prompt-version label did not reveal the per-mode selector split.

Future guardrail: qualify every activated run mode through its actual model selector, not merely the
same composition root. When a new semantic adapter is selected for assimilation, explicitly test
normal source revision with predecessor Evidence and current State before scale promotion. Keep
protocol correction/repair separate because they repair output shape, but never leave a meaning-
interpreting source revision on an obsolete semantic path accidentally.

## LRN-20260825-215 — Mutation basis can safely resolve an otherwise ambiguous alias

Synthetic company data can contain several issued People sharing a short alias. A model may copy
that alias instead of the exact numbered canonical name, causing correct global grounding to reject
the State statement. Prompt repair is unreliable, but the mutation already cites immutable Evidence
whose Object bindings often identify exactly one of those candidates.

Future guardrail: resolve exact-alias ambiguity at the narrowest trusted scope that has basis
authority. For State mutations, intersect candidates with cited Evidence bindings and any identities
legitimately retained by an EXTEND predecessor, then accept only a singleton. Never guess when zero
or multiple candidates remain, never apply this to uncited Memory prose, and never replace exact
binding evidence with fuzzy name similarity.

## LRN-20260825-216 — Repair the wrong disposition without deleting correct meaning

A model response can express the right reconciled belief but choose the wrong support disposition.
In the v5 Project B58C12 case, the initial prose retained a valid tentative-owner and unresolved-
follow-up qualifier while adding a new blocked report, but replacement withheld the predecessor's
Person authority. A generic identity error caused repair to remove the correct qualifier instead of
changing replacement to extension.

Future guardrail: when trusted admission can prove that a rejected identity is authorized only by
the predecessor, diagnose the disposition mismatch explicitly. Repair should preserve the semantic
statement and change only the disposition. Keep admission authoritative: do not silently rewrite the
model operation, grant predecessor identities to replacement, or infer extension when the model has
not selected it.

## LRN-20260825-217 — A narrow diagnostic should carry narrow repair authority

Prompt guidance alone cannot guarantee that a repair preserves already-correct meaning. When the
trusted system knows that one typed field is the only admissibility defect, allowing the provider to
regenerate the whole call turns repair into a second semantic decision and can silently discard
valid qualifiers.

Future guardrail: constrain repair authority to the information proven by the diagnostic. For the
predecessor-support mismatch, freeze the entire call and admit only `replace` to `extend`, with
explicit no-change as the fail-safe when it cannot discard accepted siblings. Do not generalize the
constraint to mixed diagnostics or infer that extension is semantically correct without a model
response.

## LRN-20260825-218 — Resume limits are per invocation, and receipts are immutable checkpoints

`CompanyYearCorpusExecutor.execute_runtime(max_records=N)` limits records processed by that one
invocation; it is not an absolute corpus-ordinal ceiling. Resuming a retained ordinal-100 execution
with `max_records=100` can therefore advance it toward ordinal 200. The receipt writer also correctly
refuses to overwrite the earlier ordinal-100 receipt with a later checkpoint.

Future guardrail: before resuming a bounded corpus run, derive the remaining allowance from the
saved `next_ordinal` and the intended absolute stop. Give every later checkpoint a versioned receipt
path. If an operator interrupt leaves routed Evidence in `processing`, let the deterministic lease
expire and drain only that existing batch before export; never mistake ingested Evidence for a
completed semantic batch.

## LRN-20260825-219 — Preflight deterministic write bounds before an atomic semantic batch

One ten-Object response was semantically scoped and structurally valid, but Project 28ABA7 already
had eight Evidence items in its active support closure. Extending it with one more crossed the
existing persistence bound. The State store correctly rolled back the atomic batch, while runtime
collapsed the specific overflow into `object_state_changed`; retry regenerated the same impossible
operation and discarded nine otherwise bounded effects.

Future guardrail: enforce known capacity and lineage bounds before transactional persistence and
return a precise call-local diagnostic that existing narrow repair can act on. Preserve atomic
writes, but do not make the model rediscover a deterministic constraint through a generic retry.
When new Evidence repeats meaning already present at the bound, prefer existing SUPPORT or
NO_CHANGE instead of expanding a reporter roster or raising the cap.

## LRN-20260826-220 — Capacity guidance belongs only on the saturated belief

Adding a support-count field plus global prose to every reconciliation turn fixed the hidden bound
but pushed the frozen expanded-recall prompt from below 20,000 characters to 20,601. The runtime
needed the exact count for deterministic admission, while the model needed guidance only when the
count had already reached eight.

Future guardrail: keep exact capacity in trusted typed context, but render a compact semantic marker
only on the item at the actionable bound. Do not spend prompt budget explaining an inactive limit on
every turn. Preserve an independent prompt-size gate whenever adding repeated per-belief fields.

## LRN-20260826-221 — Evidence novelty must reach a semantic fixed point before capacity repair

Increasing a State closure limit can postpone saturation, but it cannot make chronological reporter
rosters converge. The root distinction is whether the represented current company meaning changed,
not whether another immutable report arrived. A new Source, actor, timestamp or wording may be
valuable Evidence while adding no State meaning.

Future guardrail: make every reconciliation contract distinguish `NO_CHANGE` for already represented
meaning, `SUPPORT` for materially useful independent confidence and `REVISE` for changed current
meaning. Keep exact report identity and chronology in Evidence unless identity or time is itself
decision-relevant. Widen bounded capacity only alongside that fixed point, and prove the saturated
case with the real batch width so repair cannot silently drop valid siblings.

## LRN-20260826-222 — Define a belief dimension by the decision question, not its Source

A source-oriented split can preserve every fact while still defeating compact belief reconciliation.
Jira workflow phase and a Security blocker look independently sourced, but both determine the same
current Project decision: whether execution can progress. If a prompt defines dimensions only as
facts that can change independently, the model may create parallel entries even when operators need
one current answer.

Future guardrail: before creating a belief, ask whether the new fact answers, qualifies, constrains,
explains, blocks, enables, contradicts or closes an existing operational question. Reuse that belief
when it does. Keep separate entries only for genuinely different enduring questions, and treat casual
repeated commentary as NO_CHANGE unless materially stronger authority improves answerability.

## LRN-20260826-223 — Attempt ordinals are local to a semantic run

An assimilation batch can contain several semantic runs, such as ordinary assimilation plus source
reconciliation. Each run begins its own attempt numbering at one. Sorting a batch's persisted
attempts only by `attempt_number` can therefore pair a rejected response with the next run's
unrelated response and manufacture impossible repair topology.

Future guardrail: group attempt receipts by their canonical semantic-run identity before comparing
consecutive attempts. Treat attempt number as run-local, never batch-global. Preserve legacy
unscoped fixtures explicitly rather than silently conflating identified runs.

## LRN-20260826-224 — Stable belief identity does not guarantee semantic compression

Defining a dimension by its operational question can stop duplicate beliefs while the same entry
still grows into a roster of reports. In the fresh 500-signal prompt-v15 run, every tracked Object
had one active entry and no dimension collision, yet 157 revisions accumulated source-local status
disagreements and four lineages crossed the churn threshold. The widened sixteen-Evidence closure
was not saturated; admission semantics, not capacity, caused the growth.

Future guardrail: qualify entry identity and State novelty separately. A source-local statement may
answer the same operational question without deserving persistence as a materially distinct current
position. Require present decision authority or another concrete change in governing company
meaning before REVISE; otherwise keep the report as Evidence. Do not infer convergence from compact
entry count alone, and do not raise storage limits to compensate for admission churn.

## LRN-20260827-225 — Routing recall and persistence precision need different gates

Evidence should route broadly enough to find the belief it might affect, but relatedness is not
permission to mutate that belief. The prompt-v15 run routed weak cross-source status comments to the
correct operational question and still accumulated 157 revisions because every different label was
treated as a new unresolved position.

Future guardrail: first select the semantic neighborhood, then separately admit only governing or
decision-consequential meaning. Evaluate the active entry as a semantic envelope of governing
conclusion, material uncertainty and active implications. Once that envelope already answers the
current question, preserve additional weak reporting as Evidence and use no State change.

## LRN-20260827-226 — Local prose repair must not reopen accepted State intent

A call-local reference error is syntactic, but an unconstrained retry can turn it into a different
State operation while the runtime preserves accepted siblings. The right guard is not another model
or a semantic verifier: freeze every typed field that already expressed intent and allow only the
defective prose to change, then run the existing trusted admission again over the recombined batch.

Future guardrail: scope deterministic repair constraints to diagnostics whose safe edit surface is
known. Preserve atomic failure when the replacement changes topology or remains inadmissible; do not
generalize this into deterministic natural-language equivalence.

## LRN-20260827-227 — Admission roots must include mixed positive State and later noise

Prompt v16 passed 110/110 isolated root calls and bypassed every routed routine record in a fresh
100-signal run, yet its 500-signal run ended with nine active entries whose latest basis Evidence
was explicitly marked operational noise. The difference was context: later batches contained
existing durable State, cross-source history and positive semantic stories. The model learned to
label weak perspectives safely but still treated that careful attribution as a reason to persist
them.

Future guardrail: do not qualify persistence precision only with isolated cases or an all-noise
prefix. Include sequences where a valid durable belief exists first and weak source-local reports
arrive later, then inspect the complete active State against Evidence-level noise labels. A compact
State and low revision count are insufficient when admission precision is wrong, and online
heuristics must not substitute for final database adjudication.

## LRN-20260827-228 — Persistence precision needs both a resolved and an unresolved channel

Making State admission stricter is incomplete when consequential Evidence may reveal an important
issue whose truth is not yet settled. Forcing that Evidence into State overstates certainty; leaving
it only in the ledger makes an actionable unknown easy to forget. The already-existing Investigation
frontier is the correct unresolved channel, while State remains compact current understanding.

Future guardrail: read relevant context broadly, then write narrowly to one of four explicit
outcomes: Evidence only, State only, Investigation only, or State plus Investigation. Opening an
Investigation requires a concrete unresolved consequence, not mere disagreement or novelty. Keep
Investigation lifecycle and State trigger accounting independent, but allow a related State effect
to settle a reusable Investigation atomically.

## LRN-20260827-229 — Accurate source-local attribution is not a durable company consequence

The first prompt-v17 live gate correctly kept Statuspage attribution and still admitted its routine
`queued` view as `direct_durable`. The supplied consequence only restated that the public view said
queued. This reproduces the earlier admission defect in its narrowest form: epistemic scope can be
correct while persistence value is wrong.

Future guardrail: a Source's own routine local view, label or status remains Evidence even when it is
accurately attributed. `direct_durable` requires a governing company fact with continuing value;
otherwise persistence requires a concrete effect on a decision, action, dependency, risk,
commitment, obligation, exposure or operational interpretation. Reject circular consequences that
merely paraphrase the candidate belief.

## LRN-20260827-230 — One focused admission pass does not prove mixed-batch repeatability

Prompt v18 passed the source-local root in the focused ten-case gate and bypassed the all-noise
100-signal prefix, but failed when a 20-record batch contained both the frozen authoritative ADR
proposal and routine public-status noise. The model discarded the durable proposal and persisted the
newsroom report; later active-State context then encouraged a Statuspage revision of the same wrong
lineage. Strict handles and careful attribution made the operation safe to execute, not correct to
admit.

Future guardrail: promotion requires at least one natural mixed batch where a positive durable fact
competes with semantically fluent routine noise, followed by a later conflicting perspective. Score
both required-fact recall and Evidence-only precision from final database State. Do not treat a
focused one-shot pass, an all-noise prefix, zero churn or successful question-time Retrieval as a
substitute for that joint gate.

## LRN-20260827-231 — Test isolated roots before decomposing a mixed semantic batch

The exact CompanyYear failure initially looked like model-attention competition because one
20-record batch discarded a rare architecture proposal and promoted fluent public-status noise.
The bounded causal assay disproved that explanation: the proposal was rejected 5/5 even alone, and
the newsroom status was promoted 5/5 even alone. Complete Source Descriptor projection therefore
did not imply reliable application of the admission rule.

Future guardrail: before adding partitioning, queues or neighborhood orchestration, run each
positive and negative root independently with the same prompt and source semantics. Decompose only
when isolated decisions are stable and mixed context measurably breaks them. When isolated roots
already fail, repair the semantic definition or example at that boundary instead of adding runtime
architecture that merely rearranges the same wrong decision.

## LRN-20260828-232 — Separate a durable institutional event from its embedded claim

An authoritative record can establish a durable company event without making every proposition in
that record true. An architecture repository can establish that a migration was proposed while the
migration remains unadopted; a contract workflow can establish an active unsigned draft without an
executed obligation. Conversely, a newsroom article can reliably establish what was published while
remaining non-authoritative for internal execution State.

Future guardrail: make two decisions in order. First ask what institutional event the Source can
establish—proposal, approval, assignment, execution, publication or comment. Then preserve the exact
modality of the embedded claim. Never rank `complete`, `blocked` or similar assertive wording above
`proposed`, `pending` or `draft` merely because it sounds more final. Qualification scorers should
test this meaning across the complete belief and distinguish a wrong write from a safe Search
deferral; lexical inflection or field placement alone is not a semantic failure.

## LRN-20260828-233 — Search is an option for uncertainty, not a required ritual

The weak Slack case once requested authoritative Search and later finalized directly as
`NO_CHANGE` on the same prompt contract. Both are safe first decisions: one reads broadly before
deciding, while the other recognizes immediately that the comment cannot establish State. A test
that requires Search whenever hidden authoritative Evidence exists can reject the more efficient
correct behavior.

Future guardrail: score the required final semantic outcome and exact trigger accounting. Require a
two-turn Search only when the initial context genuinely cannot support a safe final decision or when
the test's purpose is specifically transport/retrieval qualification. Preserve Search deferrals as
incomplete rather than wrong, and never require the model to retrieve information that is irrelevant
to a valid sparse-State `NO_CHANGE` decision.

## LRN-20260828-234 — One Evidence handle needs one merge rule across Search and reconciliation

The prompt-v19 500-signal run failed after Search returned the exact already-visible trigger
Evidence with a broader set of bound Object handles. Search compaction explicitly treats this as a
legal binding expansion, but belief reconciliation later applies strict whole-record equality to the
initial and Search copies. Each component is locally deterministic, yet their incompatible identity
rules make the valid intermediate shape unrepresentable at the next boundary.

Future guardrail: define one canonical merge rule for a repeated Evidence handle and reuse it at
every producer/consumer boundary. Bound-Object expansion must either be merged consistently or be
excluded from Search deltas consistently; it cannot be accepted by compaction and rejected by
projection. Separately, an already-visible Evidence item must not count as new authoritative Search
progress merely because its candidate role or binding set changed. Freeze failures using the exact
initial handle, Search handle and differing fields so the regression proves both identity and
no-progress behavior.

## LRN-20260828-235 — Investigation recall and Investigation selectivity are separate qualities

A rich operational document can contain several real unknowns. In the exact long-plan live gate,
all three responses correctly opened an Investigation, but two prioritized a dependency-date
conflict instead of the intended Vendor acceptance question and one opened all three defensible
issues. Proving that the unresolved channel activates does not prove that it spends working memory
on the most consequential next question.

Future guardrail: evaluate Investigation opening, material grounding, priority and cardinality
separately. Do not call a supported alternative question hallucination merely because it differs
from the frozen target, but do not accept an unbounded list of valid questions as sparse company
understanding. Before changing semantics, determine whether the Source itself supplies a clear
priority signal; otherwise a one-target scorer may be narrower than the Evidence.

## LRN-20260828-236 — Focused Investigation capability does not prove natural-batch activation

The exact long-plan assay opened at least one Investigation in 3/3 isolated calls, yet the frozen
3,000-signal width-20 run presented three long documents with explicit unresolved dependencies and
opened none. Each document still produced useful State, so the model understood the durable plan but
spent no unresolved-working-memory entry when the same meaning competed inside a natural batch.

Future guardrail: qualify Investigation in two separate contexts. First prove that an isolated
consequential unknown can open a grounded, selective Investigation. Then prove that the same unknown
still opens when mixed with routine Evidence and other durable facts. State that merely mentions an
unresolved dependency is not equivalent to an Investigation that will retrieve, activate and settle
it later. Do not infer natural activation from provider schema reachability or focused recall alone.

## LRN-20260828-237 — Compare issued capabilities before diagnosing model inconsistency

The isolated long-plan assay and natural CompanyYear run appeared to show opposite model behavior,
but they did not offer the same operations. The assay exhausted Search and exposed Investigation
opening; normal reconciliation still had a Search round and trusted code withheld opening. The
model therefore remembered the unresolved dependency in State but had no legal Investigation call.

Future guardrail: when focused and natural runs diverge, compare the complete trusted request—not
only Evidence, prompt prose and model output. Freeze allowed tools, capabilities, budgets, remaining
rounds, activated records and write scopes. A prompt cannot make a tool call that its response schema
does not issue, and better wording cannot repair a capability-issuance defect.

## LRN-20260828-238 — Negative Investigation admission does not require State no-change

The unchanged live negative gate opened zero Investigations in all ten cases, yet its v1 scorer
failed two authoritative records because they formed durable State instead of returning
`NO_CHANGE`. “The required production test passed” and “the approved release needs no vendor” answer
the Investigation question while still changing current company understanding.

Future guardrail: score State admission and Investigation admission independently. A negative
Investigation outcome means no unresolved question deserves working memory; it does not mean the
Evidence has no durable current meaning. Preserve raw scores, version corrected semantics and never
improve an Investigation metric by suppressing a valid State write.
# 2026-08-28 — State-target authorization can be broader than bounded canonical exposure

Object-local State may legitimately load a direct target named by a trigger or active Investigation
even when canonical Retrieval exposure has omitted that Object under its context budget. Code that
needs an Object handle for an already-authorized State target must derive it from the frozen tenant,
Retrieval snapshot and Object ID; it must not assume exposure membership or widen Retrieval. The
3,383-signal live failure and the focused out-of-exposure State-history regression prove this boundary.

## LRN-20260828-239 — Investigation activation at scale does not prove lifecycle value

The mandatory assessment repaired a real capability gap: after an earlier 3,000-signal run opened
no Investigations, the fresh 10,000-signal run opened 130 and activated them 571 times. Yet none
resolved, 79 remained open, 51 merely expired and 41 were opened from routine Evidence. Strong
activation therefore coexisted with weak selectivity and zero demonstrated settlement value.

Future guardrail: measure the whole Investigation lifecycle, not only opening recall. A scale gate
must separately report consequential opening precision, activation relevance, new-Evidence
contribution, keep-open rate, resolution rate, expiry rate, backlog size and whether resolution
changes reusable State or Memory. Do not promote an admission policy merely because the channel is
no longer empty.
## LRN-20260828-225 — Stable storage identity needs an explicit semantic identity check

A database can preserve an entry ID, immutable dimension column and revision chain while the model
still chooses that entry for unrelated new meaning. Requiring the current semantic response to name
the enduring topic, then comparing it with the issued predecessor before compilation, makes this
otherwise invisible routing decision observable and rejects declared topic drift before persistence.
Historical receipt compatibility belongs only at deserialization; it must not weaken current write
authority.

## LRN-20260828-226 — Exact Object identity must outrank lexical State similarity

A question can name an Object alias exactly while broad lexical State search returns several
similar Objects first. Complete basis propagation cannot help if the correct State never enters the
answer turn. Resolve and prioritize exact canonical names and aliases inside the existing bounded
State selector before applying lexical rank; keep the same Object and character budgets.

## LRN-20260828-240 — An explicit topic token does not by itself prevent belief fusion

Requiring a reconciliation response to echo the issued topic blocks declared lineage drift, but the
model can still keep the token unchanged while absorbing an independently changing dependency,
cause, risk or deadline into the statement. Focused live E007 and E018 exposed this: the handles and
topics were valid while the resulting current belief still combined questions that should evolve
independently.

Future guardrail: define a belief as one answer to one independently changing enduring question.
Overall lifecycle stage remains continuous, while a blocker, dependency, causal explanation, risk or
date receives a separate belief when it can change or be acted on independently. Verify this with
exact predecessor State and trigger Evidence; topic equality is a trusted routing check, not a full
semantic proof.

## LRN-20260828-241 — Correct qualification does not imply that a perspective deserves State

Prompt v25 stopped the dangerous collapse of limited source comments into an unattributed global
Project status. At 500 signals, however, twelve of fifteen active beliefs became qualified summaries
of routine disagreement, and eight of nine open Investigations attempted to discover a governing
status behind that disagreement. The model followed the authority rule while still spending durable
and unresolved working memory on low-consequence material.

Future guardrail: score authority correctness and admission consequence separately. “No source
establishes governing truth” is often a reason to leave the records as Evidence, not a reason to
create a durable conflict belief or Investigation. State or Investigation admission should require a
concrete existing consequence or a newly revealed consequential issue; attribution alone is not the
gate.

## LRN-20260828-242 — Local repair isolation must survive the repair response

Freezing valid siblings in the original response is insufficient when the replacement schema still
permits the model to regenerate those siblings. A repaired composite can then create a new canonical
conflict, erase the original noncanonical failure classification and bypass fault containment even
though the first invalid scope was correct.

Future guardrail: derive replacement tools from the invalid calls for constrained repairs, freeze
their structural identity and validate exact replacement cardinality before recombination. If an
optional noncanonical repair violates that envelope, retain the original invalid scope and commit
already-validated canonical siblings with a typed rejection receipt. Test an actively disobedient
repair response, not only a scripted provider that follows the requested scope.

## LRN-20260828-243 — Learning discovery and hypothesis testing need different batch units

A changed-State frontier is useful for cheaply noticing several possible patterns, but it is a bad
unit for deciding whether any one pattern is true. Conversely, testing one hypothesis deeply is too
expensive to apply independently to every raw State change. Conflating these jobs creates either
attention competition or excessive provider work.

Future guardrail: use one bounded discovery call to account for the whole frontier and durably queue
only a few seeds, then test one seed independently against complete observed trajectories. A seed
must survive across invocations so a completed high-priority candidate cannot starve the remaining
queue. Search should answer a concrete falsification question, and only the terminal one-seed result
may spend Investigation or synthesized-State memory.

## LRN-20260828-244 — A comparison episode can support a relationship and test its falsity

The first scientific Learning live assay classified exposed positive episodes as support and
assigned-owner controls as either support or out of scope. Both choices exposed the same contract
gap. A control consistent with an association helps establish that association, while its very role
as a comparison is also the attempt to disprove the relationship. Forcing every trajectory into
exactly one of support, counterexample or out of scope makes that dual epistemic role
unrepresentable. Treating the control as out of scope silently narrows away the comparison;
treating every control as support can fail a separate requirement for an independent non-support
test even though a real falsification attempt occurred.

Future guardrail: keep the exact population partition, but do not equate evidence contribution with
test role. A trajectory must still be in scope or out of scope exactly once; within the in-scope
population, trusted semantics need the smallest explicit way to distinguish evidence that supports
the claim, contradicts it, or tests a comparison while contributing to the relationship estimate.
Do not force Search merely to manufacture a counterexample, and do not accept population narrowing
that removes the issued control group from the question being learned.

## LRN-20260828-245 — Let code expand semantic selections into exact provenance

The SL07 model selected the correct supporting trajectory and Investigation outcome but omitted its
State-version ID, causing a protocol rejection unrelated to scientific judgment. A trajectory is a
trusted immutable container of issued State versions, so asking the model to repeat both levels is
redundant and fallible.

Future guardrail: let the model select the smallest semantic unit that matters, then let trusted code
derive every mechanically implied handle. Require finer-grained model selection only after an
observed case proves that different versions inside one trajectory have genuinely independent
semantic roles.

## LRN-20260828-246 — Verify comparison arithmetic before diagnosing model semantics

The first supposedly balanced SL08 Search result was not balanced: ownerless releases waited in two
of three cases while assigned-owner releases waited in one of three. The model's weak correlation
was therefore evidence-grounded. After adding one reversal to each side, all three live repetitions
falsified the hypothesis and declined to learn it.

Future guardrail: calculate condition and outcome counts for every benchmark comparison group before
freezing or interpreting a live semantic failure. Also keep comparison membership distinct from an
explicit falsification role: an ordinary control helps estimate the baseline, while a reversal is
what directly breaks the proposed relationship.

## LRN-20260828-247 — Put the same cardinality bound at every model-to-runtime boundary

A discovery response can satisfy Pydantic and the provider's strict JSON schema yet still fail the
next trusted validator when those layers expose different bounds. The retained-10k discovery did
exactly that: schema-valid eighteen-version seed, twelve-trajectory runtime limit, zero hypothesis
execution.

Future guardrail: when a downstream semantic unit has a hard size limit, encode that same limit in
the public contract, generated provider schema and prompt. Keep the trusted validator as defense in
depth, but never rely on a later rejection to communicate a limit the model could have obeyed.

## LRN-20260828-248 — A composition default is an architectural selector

Having every current component in one repository does not mean the running system uses them. A
`None` passed through the composition root allowed low-level worker compatibility defaults to select
the retired normal Memory path, while accepted State behavior appeared only in specially configured
assays. This is more dangerous than a missing import because focused component tests can all pass.

Future guardrail: test the sole application composition root as a graph. Assert its default
capabilities and prompt/protocol pair, assert identity of every shared authority passed to downstream
consumers, and make every historical compatibility path explicit at its caller. Preserve optional
components as opt-in when their scheduling or production selection is not accepted.

## LRN-20260828-249 — An injected application clock must not outrun the database snapshot clock

The first world-model runtime adapter advanced its injected application clock to synthetic event
arrival dates later than PostgreSQL's wall clock. Writes then appeared to come from the future and
were invisible to current snapshot reads. Shallow State comparisons could pass vacuously because
both sides saw the same empty projection.

Future guardrail: keep synthetic source/event time separate from the runtime's transaction clock.
For snapshot-backed tests, anchor the injected clock safely at or before database wall time and
assert non-empty expected observations so equality cannot pass on two missing results.

## LRN-20260828-250 — Canonical-ID determinism is not fresh-ingestion semantic repeatability

Retrieval fusion was deterministic for one fixed database and completion-order permutation, yet two
fresh ingestions of identical source records generated different opaque Evidence IDs. Equal fusion
scores then used those IDs as the final ordering key, changing which Evidence fit inside a bounded
answer context. Mapping IDs in the receipt removed presentation noise but could not repair the
different upstream selection.

Future guardrail: test repeatability across independently ingested equivalent worlds, not only
against one fixed set of canonical rows. Make opaque IDs the last fallback only after a stable,
domain-meaningful ordering key, version any shared fusion change and qualify repeatability before
interpreting rebatch or access counterfactual failures built from separate worlds.

## LRN-20260828-251 — Versioned defaults must not rewrite historical request identity

Advancing Retrieval's default fusion version correctly changed new snapshots, but four historical
diagnostic fixtures reconstructed old live requests without pinning their original version. Their
semantic/scorer controls still passed; only exact request-digest recovery failed because the new
default silently entered the old payload.

Future guardrail: every immutable-request replay fixture must explicitly pin compatibility versions
that participate in its digest. Let current composition inherit current defaults, but never make a
historical receipt depend on whatever default happens to be active today.

## LRN-20260828-252 — Protocol success can hide a repeated semantic default

All 28 frozen semantic-compiler calls satisfied transport and strict output schema, selected the
right owners for the required claims and never duplicated an Object update call. The same nine
cases nevertheless failed in both repetitions. The model repeatedly defaulted new entries to
continuous, represented independent unchanged support as a revision and wrote semantically
plausible extra State beside a required close.

Future guardrail: qualify each semantic choice independently before a large integrated run. A strict
schema proves that the response is representable, not that lifecycle, corroboration or minimal-write
decisions are correct. Do not repair this by accepting extra writes or weakening frozen lifecycle
expectations; fix the smallest repeated decision boundary and rerun the identical bounded cases
before scale.

## LRN-20260829-253 — A typed ideal control can prove an output the provider cannot emit

The semantic-compiler preflight constructed perfect `SemanticTurnResponse` values and scored them
after the provider boundary. The live provider's strict schema omitted lifecycle and SUPPORT, and
its parser silently supplied continuous lifecycle. Consequently the preflight passed expectations
that fourteen live attempts could not physically satisfy. Strict-schema success only proved that
the model followed the defective schema, not that the schema represented the runtime contract.

Future guardrail: encode each ideal result into the exact provider wire shape, validate it against
the generated strict schema, parse it through the real transport parser and require typed equality
before semantic scoring. Separately score desired meaning and deterministic compilation. When the
model should express current beliefs rather than storage verbs, qualify that declarative interface
instead of adding another semantic model stage.

## LRN-20260829-254 — A semantic scorer must not turn orientation wording into belief identity

The declarative live gate selected the right owner and meaning for several new beliefs, yet the
scorer rejected equivalent topic wording before it could even inspect statement meaning. It also
rejected visible predecessor basis that the trusted compiler deliberately permits and treated one
removal-reason word order as semantic identity. Structural strictness is necessary for issued
handles and existing topics; applying it to new orientation labels or explanatory prose produces
false semantic failures.

Future guardrail: match existing beliefs by issued identity, but grade a new belief by owner,
operational lifecycle and versioned meaning requirements rather than exact topic spelling. Score
trigger accounting against the trusted compiler's allowed visible-basis contract. Keep every raw
mechanical score immutable and issue a digest-bound adjudication when a frozen scorer is wrong.

## LRN-20260829-255 — Currentness is a decision; predicted lifecycle is not

The model-visible continuous/episodic split asked the model to predict how a belief would behave in
the future even though both classes use the same meaningful operations: revise the current answer,
support it while unchanged, or close it when it no longer belongs in current State. The label added
an error surface without adding semantic identity or authority.

Future guardrail: define each active belief as the current answer to one issued stable question.
Ask whether that belief should still exist and what its answer is now. Keep storage compatibility
metadata behind trusted compilation, and gate indirect closure on exact active grounding, access
and bounded operation authority rather than on a model-predicted lifecycle class.

## LRN-20260829-256 — Desired current truth does not fully determine corroboration mechanics

Lifecycle-neutral reconciliation made ADD, status revision and closure stable, but identical
independent-corroboration cases still varied between SUPPORT, reporter-only REVISE and NO_CHANGE.
All variants preserved the same current company truth; only provenance and unnecessary versioning
differed. A desired-belief contract therefore removes lifecycle ambiguity without automatically
settling whether unchanged Evidence deserves a support edge.

Future guardrail: decide first whether support is required or optional for each authority class.
Prevent reporter-only wording from revising an unchanged governing answer, and score provenance
policy separately from company meaning. Keep benchmark signal authority consistent with the active
prompt; a press-room fixture cannot require governing truth while the prompt correctly forbids that
inference.

## LRN-20260829-257 — Encode semantic invariants where invalid alternatives become unrepresentable

Prompt instructions alone could ask the provider not to paraphrase an unchanged belief, but a full
string still made paraphrase and true revision share one wire shape. A nullable existing answer
turns the important distinction into a small protocol invariant: null means reuse the issued bytes;
non-null means replace them. Trusted provenance rules can then settle SUPPORT versus NO_CHANGE
without asking the model to emit storage operations.

Future guardrail: when two outcomes have different trusted mechanics but the provider-facing schema
makes them identical, prefer the smallest structural distinction that preserves one semantic model.
Reject impossible combinations at the parser boundary, keep authority decisions in trusted code and
version the benchmark instead of weakening or rewriting failed evidence.

## LRN-20260829-258 — A benchmark's expected topology must include its mandatory side effects

V3 correctly required every material independent confirmation to SUPPORT an unchanged belief, but
SR11 expected only the simultaneous CLOSE. The model followed both semantic duties—supporting PX-4
and closing Arbor's completed review—and was rejected for the extra operation. Minimal-write scoring
cannot omit an operation the same policy makes mandatory.

Future guardrail: derive or audit each frozen expected topology against every active admission and
provenance rule, especially for multi-effect Evidence. Keep the raw result immutable when a conflict
escapes preflight, version the benchmark correction and continue to reject genuine missing or extra
operations that policy does not require.

## LRN-20260829-259 — Sparse semantic output turns omission into an invisible decision

A bounded provider can return a locally plausible State change while silently skipping another
issued stable question. If omission means "unchanged," the parser cannot distinguish deliberate
non-effect from forgotten revision or closure. The response remains schema-valid and deterministic
compilation faithfully commits an incomplete world update.

Future guardrail: whenever trusted code issues a bounded set of existing semantic identities, make
the provider decide each identity exactly once. Use one explicit no-effect shape, validate complete
coverage, ownership and uniqueness at the parser boundary, then erase no-effect decisions before
the existing typed runtime. This converts omission from a semantic failure into a protocol failure
without adding another model, persistent layer or verifier.

## LRN-20260829-260 — Total accounting exposes wrong judgments; it does not replace them

V4 forced every issued belief to receive one explicit decision and eliminated silent omission. That
made SR01 reliably decompose into the required status revision plus separate dependency. It also
made the remaining SR14 failure much more precise: the model explicitly chose `unaffected` for the
exact assessment that the benchmark required it to close.

Future guardrail: use total decisions to make semantic coverage auditable, but keep decision quality
as a separate gate. When one Source is too weak to establish a new governing status, do not collapse
that authority question with the different currentness question of whether an already-issued
precondition or assessment has ended. Repair the smallest semantic distinction; do not add another
verifier or weaken total accounting.

## LRN-20260829-261 — Historical truth and useful current State are different judgments

An assessment can remain historically true after the event it assessed has occurred. If
reconciliation asks only whether new Evidence contradicts the answer—or first asks whether the
Source may establish replacement governing status—the model can preserve a belief whose stable
question is already resolved.

Future guardrail: decide issued-question currentness before admitting new State. Closure asks
whether the existing question still needs a useful current answer; admission asks whether Evidence
can establish a new governing answer. A completion signal may satisfy the first threshold without
satisfying the second. Always pair positive completion cases with forecasts, plans or readiness
claims that must not over-close, and keep total decision accounting unchanged.

## LRN-20260829-262 — A suffix stripper is not a semantic morphology scorer

V5 intended to accept ordinary morphology, but its rooter stripped `released` to `releas` while
leaving the noun `release` unchanged. Three responses expressed the exact required completion and
closure meaning, matched topology and compiled correctly, yet failed the frozen token comparison.

Future guardrail: every versioned morphology rule needs paired noun, verb and adjective regression
examples for each consequential benchmark term. Keep identity and operation topology strict, but do
not make inflectional form a semantic distinction. When a frozen scorer fails, preserve the raw
receipt, adjudicate only digest-bound outputs with zero calls and version the scorer correction
before any broader live gate.

## LRN-20260829-263 — Score meaning in the context of issued identity and exact operations

A semantic scorer can reject correct behavior even after operation topology is exact. In the full
v6 lane, nine responses selected the right issued belief, disposition, Evidence and minimal compiler
operations but used an unlisted inflection, synonym or equivalent deadline phrasing. One reason was
unambiguous only when read with the exact issued Harbor handle it closed. Treating explanatory prose
as isolated token bags created nine false failures despite perfect operational structure.

Future guardrail: score consequential identity and topology strictly first, then judge explanatory
meaning in that issued context. Version small, regression-backed equivalence families for observed
language rather than widening all lexical matching. Preserve raw frozen scores, replay stored model
outputs with zero calls and keep genuine wrong-owner, wrong-handle, missing-effect and extra-effect
failures strict.

## LRN-20260829-264 — A parent semantic effect must be the exact union of its child operations

E089 produced a correct close of the completed VL-4 review. Closure compilation put VL-4 and Helios
on the child mutation because both were authorized by the trigger/predecessor intersection, but it
updated the parent effect only with reason-grounded Objects. The parent therefore contained VL-4
alone, and trusted persistence correctly rejected the inconsistent aggregate. The retryable outcome
then exposed a separate runner assumption: an immediately empty poll does not mean no progress when
the route is still held under a valid processing lease.

Future guardrail: construct each mutation's final grounded set once and fold that same set into its
parent effect; assert parent Evidence and Object sets equal the union of all children in focused ADD,
REVISE and CLOSE tests. In bounded runners, represent retryable leased work explicitly and wait,
release or resume under a tested policy instead of treating temporary non-claimability as terminal.
Use saved responses and disposable database clones for zero-call diagnosis, but require a fresh
from-scratch live run for qualification.

## LRN-20260830-265 — State-derived support closure must not swallow directly visible Evidence

The first E100 run rejected two correct E060 answers because each cited two directly visible source
records that also happened to belong to a larger fused State entry. The validator required every
source behind that entry, including facts the answer did not state. Repairing the prose could never
satisfy a rule that confused direct Evidence authority with reliance on the whole derived State.

Future guardrail: require complete provenance when a citation handle is available only through a
derived State entry. When the same Evidence is directly model-visible, allow it to support the
narrow factual segment on its own. Preserve issued-handle, access and source-detail checks, and test
both paths against one composite State entry so the safety rule cannot be weakened globally.

## LRN-20260830-266 — A successful generative projection is not a semantic compiler

The repaired E100 answered all 15 questions and completed its projection call, yet none of 38
identity-matched State rows had the exact typed value. The projector emitted semantically related
but structurally different fields such as `date` versus `feasible_date`, unnormalized names and
dates, and fused health detail inside execution status. It also over-selected question supports and
duplicated one State key. These failures are inseparable from upstream State errors in one aggregate
score.

Future guardrail: normalize declared dimensions and value schemas deterministically, and keep that
projection separate from judging which owner/question should exist. Score raw State identity,
deterministic value compilation and answer support selection as separate gates. Never promote a
system merely because a second model successfully returned a parseable projection.

## LRN-20260830-267 — Implemented architecture is not active architecture until composition selects it

The lifecycle-neutral reconciler had strong isolated and bounded-live results, yet E100 still used
the older direct State writer because the runner never selected the adapter. The same runner then
asked another model to reconstruct canonical State for scoring, introducing a second independent
owner, dimension, value and support decision. Tests of either component in isolation could not prove
the architecture that the full run actually exercised.

Future guardrail: prove architecture at the composition root. A qualification runner must record
its selected semantic path and test that path through persistence. Project evaluation output from
canonical receipts with trusted deterministic code, and fail explicitly when the canonical contract
lacks a required typed field. Do not let an optional adapter or successful second-model projection
stand in for end-to-end semantic proof.

## LRN-20260830-268 — Protocol errors must retain their meaning across model adapters

The activated E100 reconciler rejected 17 model outputs, but its provider-specific
`CodexCliProtocolError` escaped through `ReconciliationSemanticModel`. SemanticLoop catches only
`SemanticModelProtocolError` for bounded protocol correction, so it classified each violation as a
generic provider failure. Workflow retries started without validation issue codes, and seven routes
ultimately failed despite a healthy provider, transport and database.

Future guardrail: every adapter must translate delegate errors into the provider-neutral runtime
taxonomy without losing issue codes or diagnostic bytes. Prove one invalid response enters protocol
correction within the same semantic run, does not consume a workflow retry, admits no rejected
mutation and persists the rejected output for diagnosis. A strict validator is useful only when the
correction and observability paths understand its rejection.

## LRN-20260830-269 — One simulated clock must define every transaction-time visibility boundary

The restored E100 runner advanced Evidence, workflow and State time to the corpus arrival date, but
Retrieval still froze snapshots with PostgreSQL `transaction_timestamp()`. E001 correctly persisted
an Orion belief in simulated September; the host was still in August, so E003 filtered that belief
as future State. The provider-free read-after-write probe exposed the split clock immediately.

Future guardrail: a simulated or replayed runtime must inject one clock through Evidence,
Retrieval snapshots, State, journals and workflows. Preserve event time separately from arrival and
processing time; validate `event_time <= arrival_time`, monotonic arrivals and runtime
`recorded_at == arrival_time`. A persistence write test is insufficient—require a later snapshot to
read it through the exact model context path.

## LRN-20260830-270 — Remove the wrong semantic choice before replacing the whole interface

The direct State loop already supported stable entry identity, revision, corroboration, closure,
repair, access and provenance. Its model-facing lifecycle classification forced the model to predict
future behavior, but that did not require a second reconciliation architecture or a
benchmark-provided identity catalog. The replacement constrained identity while adding protocol
translation and recall failure surfaces.

Future guardrail: isolate the irreducible defect first. When an existing contract already expresses
the required operations, remove the unnecessary field and strengthen its semantics before adding a
parallel semantic interface. A benchmark may test stable identity and lifecycle behavior; it must
not provide the identities that make its own answer easier.

## LRN-20260830-271 — An uncatalogued stable question cannot be scored by exact label spelling

The direct-State v2 model correctly produced `approval dependency`, `release readiness assessment`,
`migration window commitment` and `measured value`, while the frozen scorer required `legal
dependency`, `Harbor release assessment`, `Arbor migration commitment` and `current measurement`.
Owners, statements, Evidence and actions were correct, yet exact normalized label matching rejected
them. The same scorer rejected valid extra SUPPORT and current State established by authoritative
Evidence.

Future guardrail: if the product deliberately lets the model name a new stable question, score its
identity from dimension plus current answer meaning. Keep owner, operation, Evidence authority and
independent-change boundaries strict. Pair semantic-equivalence controls with true fusion negatives:
`launch dependency` may be a stable question whose answer is Quill capacity, while generic
`execution status` must not absorb every independently changing blocker.

## LRN-20260830-272 — Relevance is not semantic identity

The deepest direct-State defect was not lifecycle or transport. A prompt rule equated anything that
explained, constrained, blocked or enabled an existing Project status with the identity of that
status. The rule made a previously failing compactness assay pass, but it erased the counterfactual
distinction between beliefs: approval can arrive while a deployment phase remains unchanged, and a
phase can advance while approval remains pending.

Future guardrail: define identity by independent change, not causal proximity. Match owner,
relation/type, identity-defining participants and scope; then ask whether one answer can change or
close while the other remains current. If it can, split. Test both counterfactual directions as a
pair. Keep evaluation synonyms and optional-valid effects outside the model prompt, so the benchmark
measures this invariant instead of teaching the expected topology.

## LRN-20260830-273 — Counterfactual ownership needs a canonical semantic locus

The v3 owner rule asked whose understanding would become wrong if a claim changed. For a promise,
both maker and recipient can satisfy that test, so one attempt stored the same relation under both
Objects. Counterfactual impact is useful for discovering affected Objects, but it does not choose a
canonical owner for one atomic relation.

Future guardrail: assign each atomic predicate to one semantic locus—the Object whose action,
position, obligation or condition the predicate directly asserts. Represent other participants as
references unless Evidence separately asserts another independently changing predicate about them.
Pair this with revision-meaning checks: correct action and handle topology are insufficient when a
replacement silently drops a still-current predecessor factor.

## LRN-20260830-274 — A dimension label is not the whole semantic identity

The failed SC01 entries had the broad label `execution status` but the current answer expressed one
specific workflow phase. Treating the label alone as the question let a new blocker overwrite the
phase even after the blocker was correctly separated into another entry. The stable identity is the
label plus the complete current answer's relation, participants and scope—not whichever meaning can
fit under the broadest wording.

Future guardrail: route new Evidence against the smallest question actually represented by the
issued entry. If the Evidence answers another independently changing question, leave the issued
entry untouched and add the other question. When a true same-question revision is necessary, score
the revised answer itself, including retained meaning and support provenance; matching only the
handle and operation cannot prove semantic preservation.

## LRN-20260830-275 — A closed expected set can contradict an open semantic contract

Live v4 required the model to preserve a material predicate directly asserted about its canonical
owner, then rejected five responses for doing exactly that because the fixture did not declare the
additional action. It also rejected two correct acceptances because exact-token matching omitted
ordinary inflections. The raw score therefore mixed one operation error with seven evaluator false
negatives.

Future guardrail: every scorer restriction must follow the same semantic contract as the runtime.
When Evidence can validly state more than the minimum transition, enumerate bounded optional actions
or test an explicit forbidden semantic duplicate; do not treat every undeclared action as wrong.
Keep raw receipts immutable and record semantic adjudication separately. Choose `ADD`, `REVISE` and
`SUPPORT` from change in truth-conditional meaning, not from an opportunity to rewrite the answer.

## LRN-20260830-276 — Choose the State operation before rendering its prose

SC16's failed response understood the company correctly but converted corroboration into a new
State version because `remains pending` made the unchanged dependency easier to state explicitly.
The prompt simultaneously said to support unchanged answers and to produce a complete revision that
adds established factors. Selecting and rendering the revision in one step let prose improvement
masquerade as semantic change.

Future guardrail: compare the old and evidence-implied answers to the exact stable question first.
If a correct answer would not differ, do not draft a replacement; use SUPPORT or NO_CHANGE. Only
after establishing changed meaning should the system render a complete revision and choose replace
or extend. This preserves simple free-text State while avoiding false history and Learning events.

## LRN-20260830-277 — Decomposition needs a nonredundant-basis pass

Live v5 fixed the wording-only revision but one SC01 response materialized a Cedar blocker and the
same blocker's Legal-approval explanation as two Cedar entries from one Evidence item. Atomic
decomposition and hypothetical future separability alone can overproduce State: almost any summary
and cause can be imagined changing separately, even when the current Evidence presents one compact
answer.

Future guardrail: after decomposing claims, emit the smallest State basis that preserves every
material current meaning. Do not store both a same-owner summary and its fully contained explanation
from one Evidence item unless the Evidence independently asserts two current questions. Pair this
with a positive control where two same-owner predicates really are independently established, so
compactness does not regress into broad fusion. Apply optional-action policy consistently when the
same independently owned predicate appears in different fixtures.

## LRN-20260831-278 — Admission authority must follow frozen context enrichment

The E100 provider issued only valid handles, but trusted admission crashed because exact
referenced-State basis hydration enriched the execution context after the original request was
created. Exposure and the model request used that frozen enriched context; admission alone looked
Object kinds up in the pre-hydration request context. A valid additional participant therefore
appeared issued to the model but absent to admission.

Future guardrail: when trusted, access-checked context is enriched within a frozen semantic run,
every downstream authority check must use that same enriched state. Keep the original request for
trigger identity and immutable configuration, but use the execution state for hydrated Evidence,
Objects and Sources. Prove this with an extra bound participant that is absent before hydration and
present afterward; never catch the resulting lookup error or silently discard the issued Object.

## LRN-20260831-279 — Optional adapter dependencies must follow the selected architecture

The direct-State E100 path stopped only after enough legitimate cross-Object beliefs accumulated.
Its composition root selected the direct model but still unconditionally injected exact historical-
basis hydration introduced for the optional reconciliation adapter. A sixteen-entry reader was
therefore followed by an unrelated eight-Evidence aggregate gate, making ordinary State growth an
infrastructure failure even though direct closure already worked from current State plus trigger
Evidence.

Future guardrail: treat constructor dependencies as architectural selectors. When an optional
adapter owns a preparation step, inject it only with that adapter and assert both sides at the
composition root. Do not enlarge a leaked compatibility bound to make the active path pass; remove
the inactive dependency from that path while retaining its focused contract and access tests.

## LRN-20260831-280 — Correct answers can conceal an inconsistent current world

The E100 Answer path correctly said Acme's Orion prerequisite was satisfied, Beacon's credential
incident had ended and the Vega renewal had executed. Native State simultaneously retained the
Acme dependency, Beacon blocker/cause and Sales delivery commitment/expectation. Evidence-grounded
answer synthesis can therefore look reliable while the maintained State that drives future
reconciliation and Learning is stale.

Future guardrail: qualify State and Answer/State consistency separately. After applying Evidence,
require every affected active entry and new entry to form one minimal, noncontradictory current
world; fulfilled, ended, replaced or outcome-consumed answers must close even when their historical
statements remain true. Add general paired controls rather than domain-specific closure rules. A
good final answer cannot compensate for stale canonical State, especially when Learning consumes
State trajectories.

## LRN-20260831-281 — Decomposition needs a final current-world consistency pass

Atomic questions solve identity, not global agreement. A model can correctly add the outcome of an
event yet leave the dependency, blocker, activity or commitment consumed by that outcome active.
Entry version history records what changed, but no individual version operation forces every other
affected current answer to be reconsidered.

Future guardrail: finish each semantic transition with one fixed-point check over affected active
entries and proposed answers. Close what ended, revise what changed and preserve every independently
current fact, rule or obligation. Test both sides together: a fulfilled dependency must disappear,
while an unrelated obligation must survive. Keep this inside the existing semantic call until an
observed failure proves another architecture is necessary.

## LRN-20260831-282 — A small semantic assay proves capability, not long-world reliability

The six-case fixed-point assay passed every required closure twice, and E100 subsequently increased
CLOSE effects from five to 22. Yet the same prompt left Vega's commitment and Sales outlook active
after renewal execution even though both entries were present in the E095 model context. The model
could perform the operation and had the required information; ordinary wording, competing current
facts and the larger transition surface made the general instruction unreliable.

Future guardrail: use compact assays to establish that an operation is expressible, then use a
long-world gate to measure whether it happens reliably under varied phrasing and crowded State. Do
not infer general convergence from repeated idealized examples. When long-world misses occur,
inspect the exact issued context before blaming Retrieval or adding more prompt examples.

## LRN-20260831-283 — Enforce semantic decision coverage, not semantic truth, in trusted code

A runtime cannot reliably determine whether a free-text belief should close, but it can know which
active beliefs were issued and whether the model decided every one. Prompt-only instructions left
an omission loophole: the model could ignore a stale belief and still return a valid partial delta.
The right deterministic invariant is complete decision coverage, with semantic choice remaining in
the model.

Future guardrail: enumerate every in-scope active entry, require exactly one reasoned disposition and
validate coverage before any write. Represent unchanged current truth with an explicit nonmutating
KEEP so completeness does not manufacture State versions. Treat omission or conflicting coverage as
a repairable protocol error, then fail atomically after the bounded repair limit. Qualify the
runtime invariant provider-free and the correctness of KEEP/REVISE/SUPPORT/CLOSE choices live; do
not claim that deterministic completeness proves semantic truth.

## LRN-20260831-284 — Provider-free controls must satisfy the same total protocol as live models

The mandatory-review runtime was correct, but the E100 provider-free probe still returned
`NO_CHANGE` after creating a diagnostic State entry. Its older partial-delta behavior made a clean
preflight fail 19 assimilation jobs and two reconciliation scopes. A zero-call control is useful
only when it exercises the current contract rather than bypassing or violating it.

Future guardrail: whenever a shared semantic contract becomes total, inventory every scripted,
provider-free and fault-injection model as a protocol producer. Require controls to emit explicit
nonmutating reviews without adding canonical effects, and run the full zero-call gate before live
authorization is consumed. Preserve the failed preflight: it proves the trusted gate rejected an
incomplete response atomically.

## LRN-20260831-285 — Nonmutating review authority must not inherit mutation grounding

Mandatory review required KEEP for an issued active State entry during E064 source reconciliation.
The model returned exactly that nonmutating review, but trusted admission still required the target
to be bound to current trigger Evidence, a rule designed to authorize State mutation. The scope then
failed, while other turns proved that complete review can materially reduce stale State.

Future guardrail: separate review authority from mutation authority explicitly. KEEP must still
reference an issued active entry under the correct owner and permitted review scope, but it should
not require Evidence grounding because it writes no State, support edge, receipt or version. ADD,
REVISE, SUPPORT and CLOSE retain the existing grounding rules. Prove the split in direct and source-
reconciliation contexts, and preserve atomic failure for genuinely unauthorized mutations.

## LRN-20260831-286 — Semantic repair must preserve total obligations while removing invalid work

An admission error identifies an invalid mutation, not permission to drop the Object call that also
carries mandatory State reviews. In E062 the repair removed the rejected CLOSE but also erased the
required Omar-owned disposition; in E082 it repeated an indirect SUPPORT even though that scope
allowed only KEEP or CLOSE. Both then failed the total review contract.

Future guardrail: phrase repair as an explicit local transformation. Preserve valid frozen siblings
and every required review. Replace an unauthorized mutation with KEEP when current meaning remains
or the mutation cannot be established; for close-only scope choose CLOSE only when ending is
established, otherwise KEEP. Prove both transformations through the real bounded-repair runtime,
not only prompt-string assertions.

## LRN-20260831-287 — Closure Evidence proves the ending, not the predecessor's identity again

An existing State entry already carries immutable evidence-backed identity and provenance. Requiring
later closure Evidence to repeat every Person in that entry can reject the correct semantic ending
and preserve stale State. Reuse predecessor identity only for closing that exact issued entry;
continue requiring current Evidence to establish the ending and reject every newly introduced
Person. Apply the same rule in admission and persistence so a call cannot pass one trust boundary
and fail the next as a retryable State conflict.

## LRN-20260831-288 — Existing-belief identity and new-fact grounding are different authorities

Direct Object binding is the right admission rule for creating a new belief, but it is too narrow
for updating an exact belief whose meaning spans Objects. The predecessor entry already proves what
the belief is and which Objects grounded it. Current Evidence needs to prove the change, not repeat
the owner and every participant. Applying direct-binding policy independently in selection, prompt
projection, admission and persistence creates contradictory gates and makes correct model reasoning
look unreliable.

Future guardrail: define one operation matrix and one basis-authority predicate at the State
contract boundary. ADD requires direct target grounding. REVISE, SUPPORT and CLOSE of an issued
entry may use current Evidence that overlaps the entry's immutable grounded provenance. Never infer
a new cross-Object belief from that authority, and make the write scope visible to the model rather
than relying on a prompt rule absent from its payload.

## LRN-20260831-289 — Evaluation targets are not entity-resolution inputs

A corpus may retain exact entity IDs so scoring can determine what a signal describes. Feeding
those IDs into ingestion turns an Object-binding test into a persistence test after preselection,
even when the real Object Registry performs the final resolution. This can make a broad run look
end to end while bypassing the hardest open-world discovery boundary.

Future guardrail: start runtime resolution from normalized provider metadata and textual mentions,
using only public catalog names, aliases and source references. Preserve gold IDs outside model and
runtime target selection. A full-system receipt must demonstrate that Retrieval was invoked and
that at least one answer depended on Evidence it discovered, not merely that searchable rows exist.

## LRN-20260831-290 — A structural control must not fabricate a semantic precondition

The provider-free full-system control created reciprocal Project/Vendor State from co-occurrence so
the Learning selector would receive a connected cohort. The live model formed the directly asserted
Project statuses instead; 71 of 72 State versions were grounded to one Object, so Learning correctly
found no three-Object cohort and made no provider call. The control proved that Learning could run
after synthetic topology, not that this natural slice would produce eligible Learning work.

Future guardrail: if a subsystem has a semantic eligibility condition, select Evidence that
naturally satisfies it or accept `no_work` as the result. Provider-free controls may substitute a
model response but must not invent the very meaning under test. Likewise, a Search qualification
question must be absent from bounded bootstrap; a correct bootstrap answer should not be mislabeled
as a Retrieval failure merely because no expansion was needed.

## LRN-20260831-291 — Semantic coverage must also fit the real batching envelope

Adding valid long-form Evidence can make an otherwise correct benchmark non-executable when several
large mandatory triggers land in one fixed-count batch. The first v2 controls failed before model
deliberation because three, then two, long documents exceeded the unchanged 40,000-character
bootstrap envelope after source and Object context was included.

Future guardrail: select semantically consequential Evidence and distribute it through the same
fixed-count chronology the product will execute. Prove both semantic eligibility and per-batch
context bounds provider-free; never raise a production context limit merely to accommodate an assay.

## LRN-20260831-292 — Learning topology cannot depend on forbidden State duplication

The v2 live model correctly stored Vendor-grounded dependency questions on their Project owners and
did not mirror the same questions onto the Vendor. The connected Learning selector requires both
the owner-side rows and reciprocal connector-owned rows, so it rejected 40 real transitions without
calling the Learning model.

Future guardrail: downstream discovery must consume the canonical semantic representation the
upstream contract actually permits. Do not make Learning eligibility depend on duplicated State
that the canonical-locus rule forbids. Prove a direct grounded-relation cohort or a separate explicit
relation projection provider-free before spending another live call.

## LRN-20260831-293 — Grounding Evidence is not authority to state its content as fact

Evidence access, Object binding and provenance answer which record a State write relies on. They do
not answer how strongly that record may speak. Leaving the second question implicit lets a model
turn a participant report into company truth even when both the source descriptor and prompt say
otherwise.

Future guardrail: put exact signal semantics and a conservative authority ceiling in the trusted
model request, require the write to declare its epistemic form, and enforce only structural facts
the runtime can prove. Preserve weaker forms visibly instead of guessing from prose. Do not replace
this with source trust scores or domain-specific prompt rules; source scope and claim strength are
different from general reliability.

## LRN-20260831-294 — Automatic Learning must share the ingestion recovery boundary

Calling Learning explicitly from an evaluation script can make a complete-looking receipt while the
product itself never schedules Learning. The smallest durable integration point is the completed
assimilation drain: Evidence and State are already committed, the journal owns restart identity and
Retrieval can freeze exactly what Learning was authorized to inspect.

Future guardrail: qualify automatic subsystems through their production composition path. Journal
their input snapshot and terminal outcome beside the owning workflow, make completed replay call-free
and keep downstream failure distinct from upstream commit failure. Do not introduce a background
worker until an observed operational requirement makes in-process post-commit scheduling inadequate.

## LRN-20260831-295 — Current State is not a historical episode ledger

The falsification-rich live assay supplied exactly the completed episodes that Learning needed, but
the assimilation model correctly refused to store them as current State. A provider-free control
that writes archival episodes into State can prove mechanics while silently violating the semantic
contract it claims to qualify.

Future guardrail: every learning assay must prove that its observation substrate is naturally
produced by the preceding product stage. Reusable historical learning should consume a bounded,
bitemporal, evidence-grounded episode source; it must not depend on retaining obsolete episodes as
current beliefs or on a control manufacturing State the live model should reject.

## LRN-20260831-296 — Semantic proof must accept valid decomposition into stable questions

A provider-free control represented readiness status and rollback ownership as one State dimension.
The live model correctly separated them because they change independently: eight approval entries
revised while eight ownership entries remained stable. Automatic Learning then falsified one claim,
admitted one bounded belief and opened one Investigation, yet the first quality adapter returned
false because it required the control's exact dimension string and sequence numbers.

Future guardrail: score semantic invariants—stable identity, revision rather than duplication,
grounded independence, valid Learning outcomes and replay—not literal dimension labels or sequence
counts inherited from a control. Preserve raw mechanical results and add versioned adjudication;
never rewrite a receipt or force production semantics to mimic the benchmark fixture.

## LRN-20260831-297 — Nullable storage must still have a total downstream semantic projection

State correctly represents `CLOSE` by removing the current answer and storing a null statement,
while retaining the immutable dimension, disposition and reason. Scientific Learning selected that
same historical version but required every trajectory entry to carry readable meaning. Letting the
storage representation leak directly into the stricter consumer contract made a valid closure a
latent runtime crash.

Future guardrail: when a downstream subsystem consumes a versioned transition log, define a total
semantic projection for every legal operation. Derive closure text only from required persisted
fields, reject malformed rows, and test the real database path through replay. Do not duplicate the
statement in storage, relax the consumer to meaningless nulls or exclude closures from history.

## LRN-20260831-298 — Corpus uniqueness is not bounded-Retrieval answerability

A fact can occur only once in the complete corpus and still fall outside a four-result Search when
the question contains common words shared by many records. A control that demands one exact cited
record must formulate the same identifying information a real user would possess, such as the
source plus the subject and status—not inject the record text, Evidence ID or expected answer.

Future guardrail: prove exact-source questions against the real bounded answer Search, not a
separate wider Retrieval probe. Freeze a unique source-qualified information need, require Search
and exact citation, and preserve truncation reports so a ranking miss is distinguished from a model
or citation failure.

## LRN-20260831-299 — Population membership and contextual relevance are different axes

A Learning selector can validly include a Vendor workflow trajectory as context for a hypothesis
whose statistical population is Projects. If the prompt calls every materially constraining
trajectory basis while the contract forbids roles on out-of-population items, the model cannot
faithfully represent “not an episode, but relevant context.” A strict validator then turns sound
falsification reasoning into a protocol failure.

Future guardrail: make selector, prompt, provider schema, validator and admission share one explicit
representation for contextual non-episodes. Context must not count toward independent-episode
support or counterexample requirements. Preserve raw rejected model bytes before any wrapper
normalization, and test the post-Search path where newly retrieved context changes the issued
trajectory set.

## LRN-20260831-300 — Evidence roles do not define independent episode identity

A strict non-counting context role prevents environmental orientation from becoming scientific
support, but it does not prove that the remaining basis trajectories are independent real-world
episodes. When trajectory identity is inherited from State-entry identity, two separate questions
about one Project episode can satisfy a two-episode threshold accidentally.

Future guardrail: treat contextual relevance, scientific role and episode identity as three separate
concerns. Trusted admission must count a canonical episode identity rather than State dimensions,
wording or timestamps. Until that identity exists, keep automatic-learning claims narrow and do not
promote its learned-belief gate as production-qualified.

## LRN-20260831-301 — Population membership does not imply evidentiary contribution

A State trajectory can belong to the hypothesis population while being neutral to the particular
condition, comparison and outcome under test. Requiring every in-population trajectory to carry a
scientific role forces the model either to over-credit irrelevant State questions or emit an empty
role set that strict validation rejects.

Future guardrail: assess every issued trajectory, but keep membership and contribution orthogonal.
An in-population neutral assessment should be valid and non-counting. Reserve out-of-scope context
for orientation outside the population, and derive admission only from explicit scientific roles.

## LRN-20260901-302 — Maximum-width tests must cross every compatibility adapter

Scientific Learning consistently issued and assessed twelve trajectories, but learned beliefs still
compiled through an older DTO and proposal capped at eight basis trajectories. Provider parsing,
twelve-assessment Investigations and small learned-belief tests all passed because none combined the
maximum issued width with a terminal learned write.

Future guardrail: for every bounded model contract, test the maximum valid cardinality through the
entire trusted path—not only provider parsing. A compatibility adapter must accept the canonical
producer bound or fail before the model call; it must never reject a successfully parsed response
after instructing the model to preserve all materially constraining provenance.

## LRN-20260901-303 — A bounded model contract must be closed under trusted persistence

Matching the producer's twelve-trajectory bound is insufficient when a legal selection can expand
past later State-version or Evidence limits. Independently reasonable local caps form an invalid
system contract when a response accepted by one layer must fail in the next.

Future guardrail: test the Cartesian boundary from issued request through provider parse, semantic
projection, admission, exact provenance closure, persistence and replay. If complete provenance is
not representable, terminate durably without a write; never truncate support or ask the model to
mislabel material evidence to satisfy storage.

## LRN-20260901-304 — Model choice cannot establish natural ownership

Putting the model-selected owner first in a trusted priority list makes a downstream
`wrong_natural_owner` check circular. Population-wide knowledge can then be stored on an arbitrary
example Object, fragmenting retrieval, lifecycle and duplicate detection.

Future guardrail: derive ADD ownership from a unique shared structural connector in exact basis
data, and inherit REVISE/CLOSE ownership from the active target. If trusted data cannot identify one
owner, abstain from writing rather than inventing a container or choosing the first example.

## LRN-20260901-305 — Routing metadata must not masquerade as semantic ownership

An Investigation may need several Objects as retrieval routes even when none owns its conclusion.
Requiring the model to choose a focus in that situation encourages an invented semantic owner, while
rejecting an empty focus turns a scientifically sound abstention into a protocol failure.

Future guardrail: let trusted code derive bounded routing anchors from already-assessed basis
trajectories when the model leaves routing empty. Keep those anchors out of scientific support,
independence, provenance and learned-belief ownership, and test the exact provider response through
persistence rather than only through schema parsing.

## LRN-20260901-306 — Conservative undercounting is safer than manufactured independence

State entries identify stable questions, not necessarily independent real-world episodes. Counting
two dimensions on one Project as two episodes can falsely satisfy a scientific admission threshold.
Until a trusted business-episode primitive exists, grouping trajectories by owning Object prevents
that inflation while keeping every State question visible to the model.

Future guardrail: separate trajectory identity from episode identity. Accept the resulting
undercount explicitly, and lift it only with a trusted episode key—never by interpreting prose,
timestamps or dimension labels.

## LRN-20260901-307 — Evidence discovery is the invariant; redundant Search is not

The 200-signal live answer retrieved and cited the exact expected Evidence but failed a harness
rule requiring at least one additional model Search. That rule confused a tool-use trace with the
actual reliability property and made a correct grounded answer look like a system failure.

Future guardrail: test discovery and use separately. Require Retrieval to surface the authorized
Evidence and require the answer to cite that exact item. Require model Search only when the issued
context is insufficient, never as ceremonial work after the answer is already grounded.

## LRN-20260901-308 — A control model must not confuse Search history with Evidence visibility

At 1,000 signals, bounded Retrieval issued the exact requested source record alongside a relevant
current State entry. The provider-free control ignored the record because its exact-Evidence branch
was gated on a prior model Search, then answered from State. The failure was in the deterministic
control, not Retrieval rank, context capacity or State persistence.

Future guardrail: a mechanical answer control should choose from all currently issued Evidence,
including bootstrap Retrieval, independently of how that Evidence became visible. Search is needed
only when the required record is absent; State must not replace an already-issued exact source fact.

## LRN-20260901-309 — Issued owner choices and issued Investigation routes are different sets

A learned-belief owner candidate is a possible durable home for a conclusion. A trajectory Object
is a possible retrieval route for an Investigation. Capping the first set and then using it to
validate the second can reject a fully issued, scientifically coherent route as invented.

Future guardrail: validate each output field against the authority set matching its role. Learned
ownership stays structurally derived; Investigation focus may use any issued owner or trajectory
Object. Keep both sets bounded independently and retain a hard rejection for genuinely absent IDs.

## LRN-20260901-310 — Discovery cannot suppress work it is not allowed to see

Exact persistence deduplication prevents identical normalized questions, but it cannot stop a model
from opening semantically equivalent rewordings when the discovery prompt omits the open backlog.
Repeated status-disagreement Investigations at 1,000-signal scale were therefore a request-context
failure before they were a similarity-algorithm failure.

Future guardrail: give the existing bounded discovery call the visible open-question inventory,
freeze it for replay and ask for materially distinct condition/outcome/falsifier tests. Add fuzzy or
embedding infrastructure only if this simpler context-aware suppression still fails live.

## LRN-20260901-311 — A pilot prompt envelope is not a scalable context-selection contract

Mandatory review of current State reached 87,480 rendered characters after only 140 live signals.
Truncating State would risk stale beliefs, while splitting trigger Evidence would change true
width-20 semantics and introduce partial-write, Search and replay contracts.

Future guardrail: a bounded pilot may freeze a larger fail-closed envelope when the model context
supports it, but must keep that override local and visible. Before larger scale or production,
define a principled partition or context-selection contract that preserves all triggers, connected
Objects, mandatory review, atomic persistence and exact physical-call receipts.

## LRN-20260901-312 — Logical batches can amplify both context and physical calls

A logical width-20 assimilation batch remained atomic, yet its prompt grew with every active State
entry carried by recurring Objects. A Scientific Learning checkpoint similarly looked like one
frontier round while issuing one physical hypothesis call per seed. Logical batching therefore does
not itself bound either rendered context or provider cost; both must be measured at the physical
turn boundary.

Future guardrail: reduce amplification at trusted projections without weakening authority. Keep
hard-required and relevant State detailed, retain the remainder as an issued compact catalog and
preserve it by default. Project repair onto only its rejected scope, then revalidate the recombined
turn against full frozen authority. Batch independent seed hypotheses into one provider turn while
retaining per-seed durable attempts, outcomes and replay. Do not split the outer semantic batch,
silently hide mutable State, or raise a prompt ceiling in place of a measured bound.

## LRN-20260901-313 — One invalid terminal result must not erase valid batched siblings

A batched provider response can be structurally complete while one seed fails a trusted semantic
admission rule that depends on request-side identity. Treating that expected under-support as a raw
exception aborts independently valid siblings and makes call-free replay repeat the same failure.

Future guardrail: keep schema validation and trusted semantic admission distinct, but give every
expected admission rejection an explicit per-seed nonwriting outcome. Preserve its exact attempts,
Searches and reason, then continue applying sibling results in frozen order. Reserve checkpoint-wide
failure for corrupted accounting, changed authority or indeterminate external work—not for a
scientifically cautious result that lacks enough trusted support.

## LRN-20260901-314 — Validate a fused belief against its full support closure

An EXTEND revision cites only the new delta in its current operation, but its complete current
meaning and durable establishing support retain the predecessor. Checking epistemic strength only
against the delta can reject a valid multi-source synthesis. A generic repair can then make the
response structurally admissible by changing EXTEND to REPLACE and silently deleting exactly the
prior meaning that supplied independence.

Future guardrail: validate claim strength against the support closure that establishes the complete
proposed belief—current basis for ADD/REPLACE and deduplicated predecessor-plus-current basis for
EXTEND. Give a narrow diagnostic only narrow repair authority: freeze belief identity, operation
topology, support mode and Evidence basis, and reject any repair that discards predecessor meaning.
Do not ask the model to reconstruct a trusted support invariant from prompt text alone.

## LRN-20260901-315 — Grounding to an Object does not prove that Evidence addresses a State question

Two generic Project-status records were correctly grounded to their Projects but revised existing
`release_readiness_status` lineages without saying that readiness, approval or deployment changed.
Object authorization and epistemic caution therefore cannot protect the semantic identity of a
free-text State question by themselves.

Future guardrail: keep mutation authority and question-address validity separate. A narrow lexical
anchor can fail closed on observed corruption without pretending to be final semantic identity, and
repair should preserve the old answer while optionally adding the independently changing question.
Record its false-reject boundary explicitly: synonyms and paraphrases may share no token. Add typed
predicate/relation/participant identity only when measured failures justify that larger contract.

The later 1,000-signal lane showed that this boundary applies equally to creation. An ADD can be
grounded to the right Object and Evidence yet invent a non-generic question that its basis does not
address; downstream Scientific Learning may then correctly quarantine the polluted trajectories as
Investigations without repairing current State. Apply the same question-address check at ADD and
REVISE admission, and keep Scientific caution as containment rather than a substitute for State
integrity.

## LRN-20260901-316 — Do not invent positional meaning for a semantically unordered repair list

The dimension repair returned the required new KEEP before an existing frozen KEEP. Both entries
and their meanings were exact, but trusted runtime required the new KEEP to be last and rejected the
repair as semantic drift. That positional rule existed only in validation code, not in the prompt or
State contract.

Future guardrail: validate the semantic delta directly. Remove the one required item and require the
remaining sequence to equal the frozen sequence exactly; keep every other field and operation
strict. Do not turn incidental model list order into a hidden contract.

## LRN-20260901-317 — Attribution does not grant permission to originate a durable question

Routine reports in the stopped scale lane were correctly attributed yet still polluted new State
dimensions. Lexical overlap could suppress the demonstrated labels, but could neither authorize
legitimate synonyms nor reject every exact-word operational report. The reusable boundary is an
exact signal-type capability checked on every establishing basis item, separate from epistemic
strength and Object grounding. A permitted communication type still requires the model to
distinguish an actual decision or commitment from opinion.

Constrained repair must survive aggregation. Review exposed an existing fallback where mixed
errors or truncated diagnostic strings could select generic replacement and erase frozen intent.
Decide the repair envelope using complete issues before presentation limits; fail mixed origin
scopes closed and retain one stable diagnostic for homogeneous scopes. Diagnostic formatting must
not silently widen model authority.

Historical read-only analysis must not invent newly required fields. Preserve old receipts and
report schema incompatibility, using the pinned historical runtime when old scoring is needed.

## LRN-20260902-318 — A timed-out CLI invocation is not proof of slow model reasoning

A 10,443-character one-seed/four-trajectory Learning request spent 480 seconds inside the external
CLI, while a 54,269-character State request completed in 33.844 seconds. The synchronous checkpoint
blocked the next batch. This locates the bottleneck but does not distinguish inference, service
queueing, stream interruptions or retries. The adapter discarded stderr when converting the
timeout, and the ephemeral child left no matching persistent diagnostic log.

Preserve bounded sanitized diagnostic output across timeout and record request progress before
drawing a causal conclusion or increasing deadlines. Application-level call counts also do not
prove backend request counts when the provider CLI has its own retry mechanisms. The preserved
failed receipt remains evidence of a provider-boundary timeout, not of prompt bloat or semantic
reasoning failure.

The subsequent diagnostic repair preserves only allowlisted event metadata and fixed stderr
markers, not arbitrary provider text. These are observations at the CLI boundary, not proof of
backend retries, first-token timing or model reasoning duration. Separate progress records from
terminal call receipts so heartbeats never inflate model-call counts. Local subprocess tests
prove delivery before exit, retained shutdown markers, deadline preservation, process cleanup,
fragmented UTF-8 handling and bounded diagnostic persistence without requiring a live model.

An exact-request live replay subsequently returned a valid Search decision in 32.992 seconds
under the same model, reasoning setting, schema and deadline. That demonstrates the old timeout
is not consistently reproduced by the frozen input, not that its cause has been established.
Missing comparison/outcome evidence can legitimately lead to Search; a valid Search request is
neither a completed hypothesis verdict nor proof of the Search-to-Learning execution path.

The next fresh integrated pilot again timed out at its first hypothesis, now with retained CLI
events. A startup error-type item was present in both this failure and the successful isolated
replay, so its mere presence is not a causal explanation. Heartbeats prove the local observer is
alive, not that model inference is progressing. Likewise, a return code collected after explicit
timeout termination does not supersede the deadline failure or prove a valid response. Preserve
these distinctions before proposing another pilot or declaring the latency problem repaired.

A subsequent frozen three-call replay and isolated control both succeeded. Capturing nested error
text showed the apparent startup error was an unstable-feature warning, not a failed request.
Bounded redacted stderr also exposed incompatible CLI/cache-writer versions, but affected calls
completed. Do not elevate either warning into a timeout root cause. Replaying fixed inputs through
provider adapters tests call ordering; it does not reproduce database orchestration, fresh IDs,
schema coldness or original backend timing. Exact digests and explicit proof boundaries matter
more than calling a harness "integrated." Fifty-eight focused provider tests support the logging
change, not a claim that the timeout itself is fixed.

The next real width-20 checkpoint reproduced the first-hypothesis timeout. During the wait, the
CLI's HTTPS byte counters grew, but JSON progress and the final-response file did not advance;
read-only checks found no other session in the run database. Encrypted traffic is not proof of
model progress, and a one-second wait-stack sample is not a complete trace. These observations
locate the stall downstream of the caller without establishing its internal cause. Also separate
freshly generated request/schema behavior from replay of already-submitted bytes before attributing
the real-versus-isolated difference solely to integration or to a schema cache.

Two later never-submitted seed-ID variants completed under the dynamic schema in 23.504 and
38.297 seconds. Their static-schema counterparts also completed. A new local schema hash does
not necessarily produce the observed eight-minute stall, and does not prove a cold backend cache.
Preserve the small sample, unchanged non-seed IDs and accidentally same-order pairs as limitations.

Stabilizing a schema also changes generation constraints. The smaller static hypothesis schema
allowed Search outputs to include unused trajectory assessments; existing normalization removed
them without admitting actions. Raw-output instruction compliance, normalized semantic validity,
terminal reference coverage and output-token efficiency are distinct properties. Preserve raw
responses and prove each removed authority constraint locally rather than equating parser success
with all four properties.

The subsequent fresh static-schema real width-20 checkpoint completed through actual Search and
terminal no-candidate in four calls. Eight retrieved Evidence observations included four concrete
counterexamples, and the terminal reason used them to reject the proposed rule. This is stronger
integration evidence than isolated Search proposals, but it does not identify timeout causality
or qualify learned admission/recovery. Also inspect component-specific accounting: the outer
Semantic Search counter was zero while Scientific Learning's durable Search receipt and outcome
both correctly recorded one. A local counter is not automatically a whole-system total.

Caught call failures and unknown acknowledgement outcomes need different bookkeeping. The small
Scientific Learning repair catches invocation/response-validation errors before acknowledgement,
atomically settles the actual dispatched work and rethrows. Interruption and acknowledgement
failures remain indeterminate rather than being falsely reported as known provider failures.
Reuse existing lifecycle statuses: a completed run can have a failed_terminal outcome without
pretending the science produced no_candidate. Error-class codes avoid persisting raw diagnostics
in operational tables. Successful shared-call batching also requires atomic failure recording
for all affected seeds, as verified by a sibling-conflict rollback check.

## LRN-20260902-319 — Source permission does not establish the meaning of an individual claim

A permitted document can contain a description, a proposal or an actual assignment. Preserve the
source meaning before selecting origin; attribution cannot turn a described arrangement into a
documented act. Contrastive examples should include an approved standing register without an
action verb so that the repair does not become a keyword detector or blanket refusal.

Inspect test oracles as well as runtime outputs. The provider-free relational control encoded the
same description-to-assignment strengthening found in live State. Correcting that oracle and its
test is necessary; it does not explain the live model's reasoning or justify broadening authority.
An old fixture may cease satisfying structural counts after that correction; preserve its receipt
and qualify a new bounded semantic case rather than forcing its old count back to green.

The v45 contrastive State assay passed in one call with both negative descriptions and positive
assignments handled correctly, exact Evidence bases and no duplicated relation owners. This is
targeted evidence, not generalization: the examples are close to the repaired prompt, initial State
and bindings are scripted, and no comparative control or repeatability run occurred. Keep the raw
response, mechanical receipt and separate semantic adjudication rather than treating a count check
as semantic proof.

## LRN-20260902-320 — Correct abstention and stale qualifiers need separate State review

The exact-input assimilation-only 200-signal follow-up eliminated the nine description-to-act
upgrades without relaxing origin permissions. Its four active entries are not automatically worse
than the prior fifteen lineages: nine former additions were inappropriate, and activity/approval
were fused into a single status question. Compare claim meaning and independent questions rather
than treating old row-count floors as semantic truth.

At the same time, correct top-level status revision does not prove every unchanged sibling remains
well worded. The owner entry still says “for the active release-readiness review” after approval,
while the later support concerns ownership at entry. Check incidental time/phase qualifications
and the exact entailment of SUPPORT, not only stable dimension identity and legal Evidence handles.
This is a potential temporal precision issue, not proof of an actual owner withdrawal. The run
also left approval durations unrepresented and six release histories excluded by current policy.
Targeted abstention success, temporal precision and State coverage are distinct proof questions.

## LRN-20260902-321 — Retention policy, source eligibility and semantic verification are separate

The temporal-retention 200-signal run kept all eight measured durations once the shared prompt
explicitly allowed useful latest-episode answers and the engineered positive sources were eligible.
The original absence was not evidence truncation. But changing fixture authority and runtime
instructions together does not identify each change's independent causal contribution.

Past-tense ownership-at-entry improves on an ungrounded continuing-owner claim, yet an incidental
"active review" adjective can survive every required KEEP. A review explanation may discuss the
correct core claim while overlooking an extra qualification in the stored answer. Required reason
text improves inspectability, not entailment. Separate execution pass, fact retention, clean scope,
and whether the live run actually exercised SUPPORT. Preserve partial/failed semantic findings
instead of editing State or redefining the gate after the result.

## LRN-20260902-DEMO-01 — Recorded visualizations must reconstruct committed checkpoints

An interactive replay should join workflow membership to committed State effects and project the
effect's active-version set, not replay proposed model operations or show final State at an earlier
cursor. A physical Search continuation is not an additional assimilation batch. Filter source
records, Objects, versions and inspector selections together when rewinding; even a stale count
can imply later information at an earlier checkpoint. Keep the post-run semantic review explicitly
labelled as full-recording context. Hash identity proves the recording, not its completeness.

## LRN-20260902-DEMO-02 — Reuse serialized receipts at the live display boundary

The actual semantic call and State transaction can succeed while a newly added view projection
fails. EvaluationCallRecord is a dataclass with a nested typed UsageAccounting model;
dataclasses.asdict does not turn that nested model into serialized JSON. Use the existing
append_model_call_record output for the viewer instead of inventing another converter, and
exercise the real typed record in the adapter regression. Preserve the failed display receipt.
When saved cursor, completed workflow batches and physical-call accounting agree, reconstruct
the view without rerunning committed model work or resetting the call allowance. Do not confuse
this completed-checkpoint attach with safe recovery of unknown interrupted provider work.

## LRN-20260902-DEMO-03 — A snapshot hides the learning event from the viewer

Showing only current State makes even real revisions look like a static database. Put the
committed delta first, use predecessor-linked before/after wording, and make source evidence
one click away. Use the snapshot as a drill-down, not the first explanation of what a batch did.
A saved grounded answer can become stale when ingestion advances even though that answer was
correct at its original frontier. Keep both its historical meaning and the latest-live question
scope explicit; never imply that old answer text was recomputed for the newer State.

## LRN-20260902-CLAIM-01 — Claim strength and admission consequence are separate judgments

LRN-20260901-317 correctly identified report pollution but its blanket source-origin remedy also
excluded material attributed reports, even when no authoritative fact was asserted. The replacement
keeps source scope and epistemic ceilings while asking whether the exact claim answers a specific
material question. A cold-start question should not be rejected solely because it is new, and an
existing question should not absorb low-consequence prose merely because the topic overlaps.

Do not mistake structural qualification for semantic proof: the existing attributed prefix does
not prove fidelity, and source-instance diversity alone does not prove independent observations.
The small mixed cold/warm gate must retain useful reports AND reject the old noise. Freeze both
positive and negative inputs before live calls; never improve scores by changing source wrappers.

Qualification exposed a separate leakage risk: evaluation source/item identifiers containing
`material` and `historical` cued intended outcomes even though expected-answer fields were absent.
Preserve that first receipt, make identifiers opaque, verify the actual provider projection, and
repeat unchanged content/prompts within the remaining authorized cap. The corrected two-call run
passed without prompt tuning. Blinding applies to metadata as well as prose instructions.

## LRN-20260903-CLAIM-02 — Test the semantic obligation, not a convenient structural proxy

The 500-signal run completed correctly but omitted an operator relationship and overstated a broad
business claim embedded in a native action description. Object presence, an attributed prefix,
one contributed Evidence record, or complete KEEP coverage does not prove all claims are retained
faithfully. An authoritative record of one action does not authenticate arbitrary assertions in
free text. Catalog prose is executable model policy; removing metadata while leaving a contradictory
sentence preserves the old behavior surface.

Volume is weak qualification when formatting separates routine records from every meaningful
record. Use same-format contrasts, multiple predicates, source-scope differences and semantic-time
changes; judge actual supported answers rather than exact State wording or row counts. Keep cases
and private meaning expectations frozen before live calls and separate from model inputs. Scripted
desired writes prove executable plumbing; deliberately incomplete writes can also pass plumbing.
Neither is live semantic proof. Author-known development contrasts still need an independent holdout.

## LRN-20260903-CLAIM-03 — More connected State exposes aggregate-context assumptions

The v49 run retained the previously omitted vendor relationships, but repeating the operator in
project conditions also made those entries eligible for reverse-reference context. A later batch
matched 25 related entries across nine Objects. The loader treated more than sixteen aggregate
entries as ObjectLocalStateConflict; runtime converted that capacity failure into the retryable
object_state_context_changed error. Two retries could not resolve a stable bound and neither called
the model. Reproduce a generic error at its original read boundary before assuming concurrency,
transport failure or timeout. A per-Object mutation bound is not evidence of a correct aggregate
context limit, and removing meaningful relationships is not a valid infrastructure repair.

Runtime trace-export status and ingestion cursor are not assimilation success. Here cursor 301 and
300 Evidence rows coexisted with one failed intervening batch and fourteen completed batches. Use
workflow batch outcomes and immutable model receipts when reporting completion or call failures.

## LRN-20260903-CLAIM-04 — Pathway agreement must be independent and local to one signal

Whole-batch State routing mixed all signal words and Objects, prioritized structural overlap, and
left every losing entry visible in a catalog. A shared entity name could count as both structural
and lexical relevance, while all indirectly related entries bypassed ranking entirely. This is
not independent evidence that an entry addresses the incoming signal's question.

The replacement keeps votes per signal and per pathway family, strips known names before lexical
matching, distinguishes ownership from non-owner references, and shares the existing fusion score.
Omitting State from model exposure requires retaining it in trusted persistence/admission and
checking that a returned entry handle was actually shown; provider enums alone are insufficient.
Omission is not deletion or proof that a dimension does not exist. Exact correction targets need
protection independent of lexical overlap. Small scripted checks prove these contracts, not
semantic precision or paraphrase recall; fewer reviewed entries are not by themselves quality proof.

## LRN-20260903-CLAIM-05 — Rank fusion below capacity is not a precision filter

The live multi-path 500 run selected every candidate on every normal call because all candidates
matched at least one eligible pathway and pools peaked at sixteen entries, below the 24-entry/
12,000-text-character budget. Ranking changes priority but does not itself exclude low-value
same-Object candidates when they all fit. Verify full candidate versus selected membership before
claiming fewer model reads or improved precision; localized repair's smaller view is not selector
evidence. Different model-produced State granularity is another confounder in old/new prompt size.

Dimension-addressing validation also has a narrower guarantee than materiality. The same run
rejected generic status replacements of release-readiness answers, then accepted five generic
status reports as new dimensions during repair. This preserved the specific old answers but
retained doubtful durable content. Attribution and non-overwrite safety do not prove useful
admission. Because all relevant entries were visible, retrieval omission is not the explanation
for those observed additions. Preserve the original calls and evaluate the distinct boundary;
do not add benchmark-specific terms to force a clean result.

## LRN-20260904-LEARNING-01 — Keep semantic judgment rich and transport bookkeeping small

Requiring a model to classify every issued case, select a persistence owner and spell out every
operation made the Scientific Learning response large without improving the scientific judgment.
The simpler boundary asks which Object histories ground, test or contradict a natural-language
claim. Trusted code can derive neutral cases by omission, ownership from topology, lifecycle from
an issued target and provenance from State lineage.

This is not an argument for an unvalidated free-form response. Keep a small decision envelope so
replay and authority remain deterministic, but do not make the model reproduce bookkeeping the
runtime already knows. Representation failure must also remain distinct from uncertainty: the
former is an admission rejection, while only the latter may justify an Investigation.

The first bounded v11 live shadow made this distinction observable: two schema-valid,
falsification-aware learned-belief proposals lacked a natural owner. Trusted code rejected both
without opening Investigations or mislabeling them as no candidates. Score discovery quality and
write representability separately; a useful cross-Object hypothesis can be scientifically coherent
while still having no authorized place in the current State topology.

## LRN-20260904-LEARNING-02 — A bounded authority insertion must reserve its own slot

The retained-response replay first failed before persistence because trusted code prepended the
CompanyYear fallback to an already full eight-owner context, producing nine entries. Selecting an
authoritative value does not relax the receiving contract's capacity. Keep the selected owner
first and cap the remaining contextual owners to the seven residual slots. Exercise new authority
paths with a realistic maximum-width saved response, not only small synthetic fixtures.

## LRN-20260904-LEARNING-03 — Validate external artifact paths through final serialization

Normalizing and validating an external preflight path before live work is insufficient if receipt
construction later assumes the path is beneath the active checkout. An isolated exact-commit run
may legitimately consume a preflight stored in a sibling review worktree. Test both resolution and
final receipt rendering for in-root and external absolute paths before provider authorization. If
serialization fails after the provider phase and calls were not journaled incrementally, preserve
an operator reconstruction, mark calls and semantics unknown, verify cleanup and do not retry
automatically.

## LRN-20260904-LEARNING-04 — Semantic support and representable provenance are separate gates

The same bounded live run produced two falsification-aware learned-belief proposals. One had a
representable observed-State closure and wrote successfully to CompanyYear; the other exceeded the
trusted establishing-Evidence capacity and was rejected before persistence. A good model proposal
is not by itself a writable belief. Report semantic decision, independence, owner resolution and
provenance-capacity admission separately, and do not route a capacity rejection to Investigation.

## LRN-20260904-LEARNING-05 — Find a fallback-owned belief by what it describes

Selecting active learned beliefs only by owner works for Object-local patterns but hides a
CompanyYear-owned belief when later change occurs on the Projects it describes. Persisted
synthesized State already carries trusted grounded Object IDs, so reuse that lineage to establish
relevance. Do not add raw-Evidence retrieval or a second index for this case.

The model-facing contract must move with the trusted rule. If the validator permits an issued
target owner as challenge focus but the generated provider enum contains only frontier Objects, the
model can never produce the valid action. Test retrieval, prompt request, generated schema,
validation, same-lineage persistence and call-free replay together at this boundary.

## LRN-20260904-LEARNING-06 — Do not make a scientific gate require a predetermined belief

Removing the assay's one-seed ceiling exposed the real result: three simultaneous blocked statuses
supported falsifiable questions, but not a learned company pattern. The model used Search, opened
three precise Investigations for missing dependency evidence and later returned no candidate. The
provider, scheduler and replay all worked while the desired belief lifecycle remained absent.

Qualification should accept production discovery plurality and score epistemic outcomes separately
from transport and orchestration. A fixture intended to prove learned-belief revision must contain
enough observed history to support the initial belief naturally; deterministic expected outputs
cannot substitute for that evidence, and trusted code must not force a belief merely to pass.

## LRN-20260904-LEARNING-07 — Test Learning against the world it reads

An Assimilation-backed Learning fixture mixes two questions: whether Evidence becomes the intended
State and whether Learning reasons correctly over that State. The six-record assay reached the real
loop quickly, but its shallow assimilated world could not support the intended belief, so ten good
Learning calls answered a different question than the lifecycle gate.

Use a direct, versioned observed-State corpus as the primary fast semantic benchmark for Learning.
Retain minimal provenance so trusted writes remain real, but keep it out of model context and prove
that no Assimilation job ran. Test source-to-State composition separately with a small smoke path.

## LRN-20260904-LEARNING-08 — A targeted challenge should not depend on re-echoing trusted ownership

The direct World Model live gate wrote a valid fallback belief, then presented three explicit
counterexamples. Discovery named the exact active target first and grounded it in every changed
Project, but omitted the target's CompanyYear owner from `focus_object_ids`. The response was
semantically targeted yet failed the conditional validator before hypothesis testing.

Target identity already determines trusted owner inheritance. Requiring the model to echo that
owner in a second field adds a conditional formatting obligation without adding authority. Before
changing runtime behavior, prove provider-free that trusted normalization can add only the issued
target owner, while novel seeds remain restricted to frontier Objects and all access, currentness,
grounding and lifecycle checks remain unchanged.

## LRN-20260905-LEARNING-09 — Counterexamples do not always justify an immediate revision

Three later early-finalization projects all missed schedule and required rework, directly weakening
an active timing/outcome belief. They did not, however, show whether later late-finalization
projects also deteriorated. Without that contemporaneous comparison, the model correctly searched
once and opened an Investigation rather than inventing a revised relationship.

Score discovery, falsification, Investigation and belief lifecycle separately. A live run can prove
that Learning notices and responsibly handles disconfirming State even when it does not qualify a
same-lineage revision. Do not force every counterexample phase to write.

For targeted lifecycle results, also distinguish semantic content from structural identity. The
target fixes owner, lineage and dimension; the model's statement and reason carry the meaningful
narrowing. Requiring it to paraphrase structural identity exactly creates failure without adding
scientific or write authority.

## LRN-20260905-LEARNING-10 — Do not reject a learned belief for an extra disconfirmation field

The live demo's first hypothesis response was scientifically coherent: it grounded a narrow belief
in five Object histories, examined two falsification cases, limited the claim and stated what future
observation would overturn it. It failed solely because that final condition appeared both in the
proposal text and in `resolution_test`; the latter is currently reserved for Investigations.

This is another redundant model-formatting boundary, not additional epistemic safety. The decision,
grounding, falsification, target, ownership, provenance and trusted admission rules already carry
the actual authority. Preserve the raw response, but do not require the model to express a
disconfirmation condition in exactly one nullable field when the decision unambiguously fixes its
meaning. Any repair should remain narrow and provider-free before another live authorization.

## LRN-20260905-LEARNING-11 — Routing hints should be derived from issued semantic references

A live discovery call returned three useful hypotheses, but the third included a Vendor as
contextual focus while its eight cited State entries were Project-owned. Rejecting the complete
frontier protected no scientific or write boundary: the source references already fixed the State
available for retrieval, and the focus list only narrowed routing.

Preserve model-authored output for audit, but derive executable routing hints from cited issued
State and issued target ownership. Keep invalid source and target references rejecting. This avoids
spending another model call merely to reproduce metadata trusted code can determine exactly, while
leaving semantic judgment and admission with their existing owners.

## LRN-20260905-LEARNING-12 — Keep Investigation identity separate from its final explanation

Scientific Learning first discovers a hypothesis, then tests it and may return a detailed terminal
explanation plus a resolution test. Passing that explanation into the Investigation's bounded
question field conflates identity with analysis and can fail after otherwise successful scientific
work.

Use the issued seed hypothesis as the stable Investigation question. Persist the final reason as
materiality and the resolution test as the next evidence needed; retain the full proposal in the
immutable model receipt. This produces a simpler durable record without truncating model output or
expanding a shared storage contract.

## LRN-20260905-LONGITUDINAL-01 — Correct current State does not guarantee basis-faithful answers

At 1,000 chronological signals, current State retained the right Project status and the exact
Evidence containing the requested operational metric. Answer Retrieval nevertheless selected an
older record with the same Project and status but a different metric, and deterministic replay
reproduced that wrong citation.

Long-horizon coherence must score the whole State-to-Evidence answer path, not only active-State
cardinality and temporal lifecycle. When a question is formed from current State, its exact basis
must remain protected against older semantic lookalikes. Also keep evaluator drift separate: a
regex that omits the required `Attributed report:` prefix is stale evaluation, whereas citing the
wrong basis record is a real product failure.

## LRN-20260905-LONGITUDINAL-02 — Diagnose the selector before blaming Retrieval

The 1,000-signal checkpoint initially looked like a State-to-Evidence retrieval failure. Frozen
reconstruction showed that Retrieval returned both competing records and ranked the exact current
State basis higher. The provider-free answer control then discarded that ranking, reduced the
question and records to unordered token sets and treated the `14` in `2022-01-14` as a match for
`Operational metric 14`. Equal token overlap fell through to a shorter-text tie-break and selected
the older wrong record.

For exact-Evidence provider-free controls, match every quoted clause contiguously, prefer issued
active-State support among exact matches and abstain rather than approximate. Preserve retrieval
rank, model selection and trusted citation validation as separate diagnostic stages. A deterministic
replay of a deterministic selector bug proves recovery stability, not longitudinal forgetting.

## LRN-20260905-STORY-01 — An open inquiry must survive the read boundary

Scientific Learning can correctly retain a learned belief while opening an Investigation for a
missing comparison. That epistemic behavior is undermined if answering reads the active belief but
silently drops its unresolved challenge. Prove the full read boundary with a real learned write,
real Investigation and captured question/provider context. Do not reuse an activation method that
expires records merely to expose uncertainty; keep the read frozen and free of lifecycle writes.

## LRN-20260905-STORY-02 — Count actual work and newly discovered evidence

A native revision is a Reconciliation input, so source-record count is not normal Assimilation
membership. Inspect durable batch members rather than assuming twenty source arrivals mean twenty
normal members. Likewise, a Search call that returns already visible Evidence is not discovery
proof. Require a cited handle outside the initial context in explicitly budgeted historical probes,
while keeping that pressure condition distinct from default-context semantic quality.

## LRN-20260905-STORY-03 — Complete stored facts can still produce incomplete comparisons

The live story stored all six January approval durations correctly. Q2 nevertheless omitted two:
its eight-entry State read favored two complete Projects, and a later Search named both missing
Projects in one need and returned zero. Separate needs retrieved both original durations at the
same frozen snapshot and four-result budget. Diagnose query formulation and context coverage
before attributing this to memory loss or increasing every budget.

The normal twenty-record packet also selected 24 of 26 State entries, omitting two ownership facts
needed by an activated cohort Investigation. That inquiry retained a request for facts the company
already had. Direct-State Learning assays provide more complete cases than the real decomposed
Assimilation output. Qualify assembly of complete comparable cases through the existing read paths,
and their actual use in inquiry settlement, before adding more Learning families or persistence.

## 2026-09-06 — Case completeness and write-to-inquiry recovery

A context limit applied to entry lineages before Objects can omit the same decisive variable from
every case, even while complete cases fit the character budget. Preserve the current dimensions of
a bounded case before adding historical versions. Search must merge into already-known cases;
showing extra facts only in a transcript leaves final admission using a different evidence map.

Persist an admitted Learning transition before its write and inquiry settlement. A crash between
those operations otherwise causes recovery to classify its own successful write as a duplicate.
Test interruption on both sides of settlement, exact receipt replay, original-seed replay and the
older snapshot's Evidence cutoff. Serialize the same exclude-unset transition shape used by the
existing writer; serializing additional default formation fields changes its digest on reload.

## 2026-09-06 — Correct local answers can still break the global learning loop

Assimilation can correctly answer and close a factual comparison before scientific discovery runs.
An open-only inquiry reader then loses the useful question. Preserve the local settlement and give
its original scientific question a bounded, exactly-once follow-through over actual State. An
inquiry's closure reason is context, not Evidence authority or an automatic learned conclusion.

A static unconstrained identifier field allowed a three-character copy error in a live case ID.
Trusted rejection was correct; exact issued-ID choices can reduce that generation failure while
retaining the same validator. Do not recover it by guessing which Object the model meant.

Assert the actual fixture population. The initial new test requested six Projects from an older
helper that returned at most three; its recovery checks passed but did not prove six-case capacity.
The corrected fixture explicitly asserts six and exercises eighteen current lineages.

## 2026-09-06 — Stop the harness, not just its provider child

A failed semantic checkpoint needs an explicit runner-level stop. Terminating the in-flight
provider can become a recorded protocol failure while the harness continues to later questions
and ingestion. This run required runner SIGINT; finally saved dumps but KeyboardInterrupt bypassed
normal receipt creation. Preserve an explicit operator-stop receipt and distinguish injected
failures from model defects. Native-record progress alone does not prove completed assimilation.

## 2026-09-06 — Verify the answer consumer, not only learning context

Improved Learning case context does not repair a separate Question selector. A relevant-fact list
can spend most of its budget on one Object and still omit a necessary comparison value. Test
actual case/dimension coverage, including tight budgets and different periods; do not substitute
mechanical citation checks or scripted answer prose for that test.

Missing selected context is not missing knowledge. Recovery needs both a nonrestrictive Search
scope when the sample is truncated and a chance to explain empty results. Preserve access and
round bounds while allowing a read-only partial answer. Scripted continuation proves the runtime
path, not that a live model will consistently choose it.

## 2026-09-06 — A successful initial answer can regress during citation repair

Inspect both the rejected answer and its repair. This live Q2 had all six durations in both inputs
and a correct first comparison; a broad synthesized support set required an extra deployment-page
citation. A generic repair diagnostic led the model to discard the comparison instead. Raw Evidence
retrieval truncation is distinct from missing State. Do not diagnose every missing-value answer as
selector loss, or assume a citation-valid repair preserves the initial answer's supported meaning.

## 2026-09-06 — Inspection, proof and repair are different contracts

Selecting a relevant case does not establish that every dimension in it supports the conclusion.
Keep complete inspection context, but pass precise establishing versions through every downstream
admission and owner-selection boundary. The first composed test caught an exact-case validator
still requiring inspection-wide proof after the model output had become more precise.

Shared Evidence cannot establish that an answer used every overlapping belief. Declare State use
per segment and check complete support there. Citation-only completion should preserve text and
factual flags in trusted code, with exact repair diagnostics reconstructed from the frozen snapshot.
Test a broad learned aggregate beside independently supported facts, partial raw visibility,
content degradation and lost terminal acknowledgement. A valid citation shape or operational
coverage footer does not prove semantic completeness or entailment.

## 2026-09-06 — Typed contracts do not prove the compact provider can use them

The live Question schema enumerated new immutable State IDs, but the compact payload exposed only
older entry handles, dropping the mapping from version ID to fact. Typed runtime fixtures saw
those IDs and passed; a repair-payload presence assertion also failed to test initial State identity.
When introducing a model-visible reference, test its complete prompt/schema/parser round trip and
its association with the corresponding content, not just enum membership or typed request presence.
A model can avoid an unusable optional basis list by choosing raw Evidence and still produce a
citation-valid incomplete answer. Preserving repair content does not protect a flawed first draft.

## 2026-09-06 — Mutable inquiry notes must inherit their evidence restrictions

A public inquiry can later consume private Evidence. Updating its working notes and basis while
keeping its original public access label leaks derived private facts through uncertainty context,
even when canonical State and raw Evidence remain correctly filtered. Inspect the actual rendered
provider input, including all orientation fields; answer-only sentinel checks can miss this leak.
Prove access restrictions across continuation and every consumer, not only inquiry creation.

Checkpoint releases must happen after inspecting their evidence, in a separate dependent step.
Combining a read/check and an unconditional continue write caused one unintended post-failure batch
in this run. Preserve that operator error alongside the original decision and the corrected stop.

## 2026-09-06 — Coverage is not compatibility

Requiring an explicit KEEP for every affected entry closes omission but cannot prove that a retained
answer is still current after another Object changes. An authentic source may establish historical
truth while its plan is superseded. Audit the combined proposed result before writes, distinguish
history and enduring dependencies from current dated plans, and re-audit repair rather than treating
repair as intrinsically improving quality. Journal reconstruction must carry the original proposal
and rejected findings, not mistake the audit response for the mutation draft. Scripted refusal tests
prove the commit boundary; only live qualification tests the auditor's semantic judgment.

## 2026-09-06 — Re-review needs a consistent preservation criterion

The live coherence audit correctly rejected a dated stale KEEP but explicitly offered historical
scoping as a repair. Re-review then rejected that repair for losing a continuing gateway relation.
A compound State answer can mix an enduring relationship with a superseded target qualifier.
Review should distinguish the meaning to preserve from the meaning to change, and re-review should
apply that same criterion. A safe refusal is not successful world-model convergence. Preserve both
audits and the frozen rubric rather than treating the final model verdict as unquestionable gold.

## 2026-09-06 — Preservation rules need counter-controls

A coherence repair should preserve only independently supported meaning, not every relationship by
default. Pair preservation tests with cancellation, fulfillment, reassignment and corrected false
relations. Structural tests should prove the same requirements reach repair and re-review without
turning the first reviewer into authority; semantic correctness remains a separate live gate.

## 2026-09-06 — Review interpretation does not change stored temporal meaning

The generalized coherence reviewer labeled an unchanged dated, present-tense continuous dependency
historical and returned compatible with change_required=none. That historical interpretation lived
only in review prose; the stale State version remained active. Correct downstream question answers
masked this persistence failure. Compare review claims with the exact retained State representation
and frozen rubric. Structured requirements improve handoff observability but do not guarantee that
the initial semantic verdict is correct; this live run never exercised repair or re-review.

## 2026-09-06 — A cleaner prompt is not a demonstrated semantic repair

The result-first policy is33.5% shorter on exact B6, shares its State semantics across writing paths
and explicitly forbids KEEP-reason historicization. A frozen paired live call still retains the
original dependency. Explicit historical wording is preserved by both arms. Distinguish instruction
clarity, model discrimination and end-to-end State effects. Mechanical scoring also confounds
resolved-vs-closed choices and missing SUPPORT with false world meaning; preserve raw scores and
record separate semantic interpretations. Never call prose simplification a fix before its targeted
failure passes. Verify saved-JSON decoding and rendered baseline equality before paying for calls.

## 2026-09-06 — Explicit applicability changes the model's decision in a controlled input

In three matched B6 calls, an explicit current-target assertion was revised while an explicit
historical approval and the original dated modifier were kept. The latter's reason expressly treats
it as historical. This is evidence of sensitivity to State interpretation, not evidence that
missing original sources make updating impossible. Label and statement changed jointly; explicit
current wording strengthens a proposition, so do not call this a meaning-neutral paraphrase test
or exclusive root-cause proof. Inspect full outputs: a correct target disposition can coexist with
duplication or unwanted expansion of another question's scope.

## 2026-09-06 — Generated-State sequence success needs context accounting

A two-source source-to-State sequence can update a dated dependency that persisted in a larger
story. Prove that second-turn State matches actual first-turn commits, then inspect all other
differences before attributing success to better labels: bootstrap may retrieve original support
in a tiny corpus, write scopes may differ, and intermediate questions may be absent. Distinguish
Evidence retrieval from scope-based supporting-handle presentation. A correct revision can skip
the current coherence selector entirely because revised entries are excluded; it is not reviewer
proof. Preserve semantic uncertainty in the result when reporting a targeted stale-wording pass.

## 2026-09-06 — Evidence ablation must assess preservation, not only stale-text removal

With the same generated State and reschedule, removing original Evidence did not reproduce stale
KEEP, but proposals lost a named relationship participant or closed the whole question. Count a
correct target update separately from preservation of supported meaning and justified retirement.
Handle withdrawal legitimately changes citation enums: compare schemas modulo that exact change,
without weakening runtime validation. A successful small-context ablation cannot establish that
restoring Evidence fixes an accumulated-history failure.

## 2026-09-06 — Do not generalize a source benefit from one ambiguous case

Across eight distinct clear updates, matching prior State with versus without its verbatim original
sources produced8/8 semantically adequate proposals in each arm. The prior Orbit preservation
difference is case-specific evidence, not a general requirement to replay original sources. Source
repetition plus citation authority remains a combined intervention. Count different scenarios
separately from repeated samples, assess full retained meaning, and do not equate small synthetic
coverage with production generality or original-failure repair.

## 2026-09-06 — A partial-row query can silently change support semantics

The Learning writer loads full observed rows and follows EXTEND predecessors, while synthesized
State validation selected no support_mode/predecessor fields and therefore defaulted those same
rows to REPLACE. Legitimate inherited Evidence was rejected as extra. Reproduce builder/validator
support sets on the same stored bases before blaming model citations. Both old and revised prompts
can expose the defect; compact fused State merely reaches it earlier. Scripted full-story rehearsal
did not exercise this combination. A learned-write failure can leave observed State advanced while
the previous learned belief remains active; do not claim atomic source-to-Learning convergence.

2026-09-06 repair qualification: exercise synthesized persistence against observed EXTEND chains,
not only the closure helper in isolation. The new variants fail with the live error on the old
query and pass after complete-row loading, including a REPLACE boundary and Learning crash/replay.
Exact support checks remain strict; accepting inherited Evidence must not permit unrelated or
incomplete Evidence. All other closure consumers inspected already load full entry rows.

## 2026-09-06 — Distinguish repair recovery from later pipeline failures

A failed Learning write with a durable transition can resume on an immutable-dump clone without
re-generating the model proposal. Compare observed State before/after to prove no ingestion replay.
A subsequent stale-State finding can fail closed because earlier identity admission consumed the
shared semantic repair allowance; inspect call order and terminal receipt before blaming the
reviewer's judgment. An answered question can still quote obsolete source status even while current
State is correct. Answered-only mechanical checks must not hide an unanswered required question.

## 2026-09-06 — Selected summary ownership must not become query scope

Both failed Q7 Searches were hard-filtered to the owner of a company-level learned summary. A frozen,
read-only replay changing only that filter recovered four project records, including January5 days
and February0 days. Reuse State owner handles as context; do not silently turn retrieval orientation
into scope authority. Validate repair chains across admission, coherence and journal restart rather
than testing each stage only in isolation. Save the State/Learning checkpoint before question tests.

## 2026-09-06 — Completed execution is not semantic convergence

A passed-checkpoint restore recovered a final-batch transport timeout without repeating the corpus
or changing the provider timeout. Final Learning can still replace a challenged faster-approval
predictor with a stability predictor and carry a comparative claim beyond its replacement State
basis. Inspect the saved belief, provenance and final answer, not only successful writes and replay.

## 2026-09-06 — Maintenance cannot depend on optional discovery

A corrected observed-State lineage already supplies a concrete reason to reconsider its dependent
belief. Derive that challenge before trusting Discovery selection, and load its prior observed
comparison basis alongside the change. The saved B5 correction now updates the learned range without
a later signal. This does not establish answer completeness: the live question found durations but
failed to retrieve cohort ownership despite correct persisted Learning. Keep those proof gates separate.

## 2026-09-07 — Inspect candidate eligibility before tuning answer prompts

Correct saved State can disappear before ranking: the question selector's seed-empty lexical gate
excluded all other Objects once bootstrap found one named Object. Preserve soft seeds across every
selection layer. Separately, partial exact-name recognition can hard-scope a plural comparison to its
one fully spelled-out Object. Increasing result budgets cannot recover candidates excluded by scope.
A checkpoint-only assay must restore the corpus clock as well as data; compose defaults to2020 until
execution advances it. A zero-call full-packet check caught the stale preflight before live calls.

## 2026-09-07 — Exact entity recognition is not complete query interpretation

An exact match can be correct while the resulting exclusion is wrong. The failed comparison's one
recognized full name became the scope of every retrieval program, hiding the abbreviated projects.
Reuse soft-anchor relaxation instead of guessing abbreviations or expanding registry identity. Test
both recall outside the recognized Object and preservation of explicit filters/ACLs. A successful
scope repair can still return an incomplete, repetitive top four; keep ranking coverage separate.

## 2026-09-07 — A lexical rejection plus forced KEEP can manufacture stale State

Three varied live cases distinguish proposal quality from runtime outcome. Reassignment stays
coherent. Cancellation and shifted dependent deadline receive correct initial REVISE proposals;
exact dimension/Evidence token overlap rejects them. The diagnostic asserts semantic irrelevance,
then constrained repair requires KEEP and disallows REVISE/CLOSE. Both commit stale current entries.
Later answers are correct from Evidence, masking incoherent State. Preserve pre-repair proposals and
inspect committed State independently. Test preflight must validate every stage's request contract:
formation-only preflight missed the new harness's QUESTION capability flags; saved-State recovery
avoided re-ingestion and stayed within the original cap.

## 2026-09-07 — Keep semantic policy separate from shared repair authority in comparisons

When comparing old/new semantic prompts on one runtime, an archived repair function must not silently
reintroduce retired runtime authority. Compose the old semantic instructions with current repair
contract, identify the composition explicitly and preserve original archived prompt bytes. Test
unchanged normal policy and changed repair rendering for both modes. Replaying original successful
model reasoning through repaired admission isolates a runtime defect without spending new model calls.


### 2026-09-07 — Repair must preserve the decision, not necessarily the proposed answer

Preventing silent loss of a dependent update must still allow evidence-backed reconsideration.
KEEP needs explicit current evidence assessment; SUPPORT already carries an assessed current source
and can correctly replace a redundant revision. ABSTAIN must bypass commit-completeness coverage
because it declares the whole batch unresolved. Test these through the actual commit path and
interrupted journal reconstruction; a recombination unit test alone missed the coverage blocker.

Importing semantic discovery must preserve old serialized snapshots as well as access/currentness.
Optional empty fields can change historical bytes even when they do not change logical contents.


### 2026-09-07 — Live dependency errors can occur with complete evidence and no repair

The delegated-responsibility probe received the governing policy and ownership transfer, retained
old policy support through EXTEND, and still marked the entailed new responsibility unresolved.
Formation had stored only the current owner/result rather than the general rule, but the complete
rule was present in original Evidence at correction time. Separate representation loss, retrieval
visibility, proposal semantics, admission and answer behavior; do not blame embeddings or repair
when the first accepted proposal already contains the error. Runtime completion is not semantic
coherence: all six cases completed, while this case failed both State and QA.


### 2026-09-07 correction — Verify physical prompt visibility, not internal context

The immediately preceding delegated-responsibility diagnosis overstated model visibility.
Runtime context contained both sources; the physical Assimilation prompt contained only the new
transfer because direct-State support was omitted from model_evidence_handles. All19 saved prompts
were reproduced byte-for-byte, and an offline scope-only control exposed the original policy when
the same owner was affected_existing. QA separately had both records and repeated the wrong State.
Keep access-checked retrieval, model-visible issuance, actual serialization and persisted support
separate when investigating. Preserving provenance IDs is not preserving reasoning context.


### 2026-09-07 — Test Evidence selection at the provider boundary

Write authority and needed reading context are independent. Selected direct State needs its
available governing basis just as indirect State does. Packet-level regressions must exercise
direct, indirect and read-only scopes and unavailable basis. A scripted model must select its
intended operation basis explicitly: using every model-visible record silently changes a test
when retrieval improves and can stop an intentionally invalid proposal from entering repair.


### 2026-09-07 — An episode fact and a knowledge-status qualifier age differently

The full width20 story retains correct January durations and adds correct February outcomes, but
KEEP preserves January sentences saying no later review had been measured. The model explicitly
justifies keeping a distinct historical episode. Check whether every clause shares that temporal
scope: retain the historical measurement while revising or explicitly dating knowledge-status
claims. Large context and correct QA do not themselves resolve this distinction. Also retain old
cold-Search evaluation outcomes separately when a user-authorized larger bootstrap makes those
records visible initially; do not force ritual Search to manufacture discovery proof.


### 2026-09-07 — Test semantic scope in the real operation schema

A simplified paragraph-edit assay can pass while the actual State-operation prompt still closes a
valid historical entry. Distinguish an entry answering a period-specific question from one answering
"latest status": later events supersede the latter, not automatically the former. Preserve explicit
as-of truth with KEEP; change only an assertion or necessary qualifier that actually changed.

A model refusing a wrong owner can expose a candidate-issuance defect. The saved six-project packet
had an incidental vendor but no company owner. Asking for semantic ownership made the omission
visible; issuing the configured company candidate addresses it without forcing a vendor assignment.
Model case separation and owner reasoning are assessments, not trusted proofs of semantic truth.

### 2026-09-07 — unresolved cases must not be forced into evidence roles

A partially observed comparison can include a relevant case whose decisive fact is missing. Requiring
that case to be support or a falsification test rejects honest uncertainty or encourages fabricated
support. Permit neutral context, validate its references, and exclude it from support counts/basis.
An Investigation and a learned assertion have different warrant requirements.

### 2026-09-07 — KEEP explanations are not persisted qualifications

The model can infer a historical cutoff correctly, describe it as explicit, then KEEP a sentence
that never states the cutoff. Inspect the stored words and resulting State, not just operation
rationales or accurate answers. Explicit-history negative controls are necessary but insufficient:
ambiguous-history inputs must also be tested in the full evolving packet.

A checkpoint may be reached by ingestion while its automatic Learning remains incomplete. Resume
must support zero new records; forcing one extra record changes batch membership and invalidates
width20 qualification. Preserve and exclude any such partial branch before retrying the boundary.

## 2026-09-07 — Repair references without regenerating valid meaning

A full-response retry can fix a malformed ID while rewriting or dropping valid content. For the
observed Learning failure, restrict model output to replacements for trusted-detected invalid
reference slots and reconstruct the full response deterministically. Issued membership is necessary
but normal quote/owner/admission checks still decide whether the repaired proposal is acceptable.

Restart after a successful State write can rebuild a different context because the newly created
belief is now active. Repair replay must load its frozen journaled request and verify both original
and repair digests, rather than compare with newly rebuilt context. Crash tests must cover the
post-write/pre-terminal boundary as well as provider acknowledgement.

## 2026-09-07 — Dependency reachability must agree across selection, routing and admission

A three-hop schedule test exposed two stale persisted deadlines although QA computed all dates
correctly. Embeddings found the entries, but runtime scope permitted only the first hop. Expanding
scope alone was insufficient: relevance routing could omit reached entries, and independent write
admission still demanded one-hop trigger overlap. Verify all three boundaries and inspect actual
writes from the original checkpoint. Do not mistake a correct proposal or answer for corrected State.

Traverse grounded relationships as candidate links, not proven causal edges. Visit owners once to
terminate cycles but merge later-discovered entries on already reached owners. At admission,
re-derive paths from frozen issued State; an owner's self-reference must not authorize unrelated
siblings. A disconnected entry from the same source and a deliberately removed intermediate bridge
are useful negative controls. Preserve the failed live abstention rather than weakening validation
or accepting an explanation in place of a State update.

## 2026-09-07 — Final-answer-first output does not guarantee claim preservation

A model can copy the original ambiguous statement into a required final-answer field and still
explain it as historical. The wire change eliminates one operation-selection step but does not
force correct clause-level interpretation. Contrast every repair with an already explicit valid
historical cutoff: stronger instructions can remove that supported fact while fixing nearby
ambiguous clauses. Measure complete retained words, including successful no-change controls.
Do not promote an adapter simply because it deterministically compiles an untrustworthy proposal.


## 2026-09-07 — Part labels can preserve the same semantic ambiguity

A literal compiler prevents a second rewrite but does not ensure semantic decomposition. A model
can place a complete absence assertion in an applicability field, or a full paragraph in attribution.
Evaluate the assembled meaning; successful parsing and labels are insufficient. A matched existing-wire
control is necessary to determine whether added structure helps. In this screen neither qualified.

Exact substring inheritance also makes punctuation changes require new Evidence. This is a protocol
seam, not a false-fact detection. Align model schema, instructions and compiler invariants before
promoting a wire; the prototype's mandatory assertion part was not fully expressed to the model.

## LRN-20260908-TEMPORAL-01 — Grounds for a question are not proof of its answer

Both clean live policies correctly identified that all review outcomes were pending and proposed an
Investigation. A shared validator rejected those outputs because no assessed case supported or refuted
the empirical hypothesis. Exact observed pending facts can ground an inquiry without becoming belief
support. Preserve that distinction through validation, persistence and replay; do not make models mark
unknown outcomes as support merely to satisfy the runtime. Regression controls retain the learned-belief
rejection and verify inquiry persistence without synthesized State writes.

## LRN-20260908-TEMPORAL-02 — Separate formation completeness, retention and repair accountability

A visible source can be omitted before any State exists: both live transfer policies omitted Pine's
teaching example. This cannot be diagnosed as a later KEEP failure or repaired by stronger retrieval.
Score initial durable selection separately from evolution of retained knowledge. Conversely, ordinary
KEEP must not acquire stronger prerequisites merely because it supplies an optional historical
assessment: the observed B8 rejection accepted an empty assessment but rejected truthful old support.
Require current-trigger reconsideration when reversing a proposed change, using the repair's actual
obligation set. Preserve original failure receipts and negative restart/atomicity tests.

The fresh longitudinal runs maintained January/February outcomes where earlier frozen packets failed.
A downstream packet that reinstates old ambiguous State is not proof that newly formed State regressed.
Always trace the actual saved version forward, and do not let correct QA substitute for that audit.


## 2026-09-08 — Knowledge selection and duplicate identity producers

A correct Evidence-grounded answer can hide a missing State meaning: baseline answered the teaching
question despite never storing its teaching practice. Audit saved State before QA and separate initial
formation from subsequent retention. Both prompts saw the explicit January8 boundary and omitted it;
stronger preservation prose alone does not prove completeness.

When a repeated handle conflicts, inspect every producer before weakening validation. Here direct
State loading and embedding discovery both omitted aliases; fixing only the former passed a narrow
counterfactual but failed actual checkpoint composition. Align frozen identity payloads and version
cached results. A runner's completed batch receipt also does not prove every question succeeded;
inspect per-question answered/replay fields. Preserve partial repairs and failed receipts as evidence.

## 2026-09-08 — Rook adapter preflight missed mandatory State source semantics

Typed Evidence ingestion and no-call component composition can pass while every State write lacks
required native_signal_type. Include an admission-boundary control for a new source adapter before
live assimilation. Operational batch completion via abstention can leave zero State; score formation
separately from source-grounded QA and record unexercised Search/embedding/Learning paths explicitly.

## 2026-09-08 — Successful local repair can omit new knowledge

A call-level repair can satisfy grounding by dropping only the difficult ADD entries and preserving
its other entries. This creates no failed batch or missing historical revision, but initial formation
is incomplete. Compare proposed additions with committed State and final Evidence-only answers.
Do not call this retention failure or infer completeness from completed=true.

## 2026-09-08 — Grounding repair must preserve neighboring meanings

Known-identity inputs need independent association checks: longest nonoverlap matching suppressed
Harbor inside its agreement title; body-only matching omitted Relay channel context. Registering a
native author source reference alone also did not bind Mei's first-person statement for State
admission. Reviewed explicit references fix the supplied fixture without resuming discovery.

The initial model already proposed the missing meanings. Whole-call repair dropped both additions
and weakened surviving numerical/role qualifications. Check committed State against the proposal,
not only row counts or final QA. Operation locations, frozen neighbors and explicit ADD withdrawal
accounting prevent this mechanical loss path without forcing unsupported knowledge to survive.
Provider-free replay of the original State proposal proves admission/persistence, not model selection.

## 2026-09-08 — Frozen demo clocks can prevent retryable lease recovery

A provider timeout consumes wall time but not MutableCorpusClock time. Retryable outbox work whose
lease is retained can therefore remain unclaimable forever on same-timestamp resume. Prove lease
expiry recovery under the injected clock; preserve source timestamps and source membership bounds.
This recovery failure is distinct from the unknown internal cause of a provider timeout.

## 2026-09-08 — State provenance version is not current Object version

Adding a source reference advances registry Object version without invalidating already formed State.
A history reader must not confuse that formation-time version with current snapshot identity or
State-head authority. Test loading history after ordinary new-reference ingestion; an empty-State
pilot and individual current-State loads do not exercise this boundary. Preserve underlying conflict
messages so deterministic invariant errors are distinguishable from real concurrent changes.

## 2026-09-08 — Frozen repair neighbors require complete independent ADD diagnostics

Reporting only a missing owner can freeze a different ADD whose person grounding also fails. Gather
independent grounding failures before defining the repairable indexes. Preserve strict admission and
unchanged valid neighbors rather than increasing repair attempts to discover known failures serially.

## 2026-09-08 — Logical Learning rounds differ from physical attempts

A known timeout can consume a physical call without producing a response. Preserve that attempt
and append a bounded retry tied to the exact request digest; do not overwrite failure history or
count only successful logical rounds. Completed responses/searches should replay; indeterminate
inflight crashes must remain distinct from caught, durably settled timeouts.

## 2026-09-08 — Housekeeping must not mask model abstention

Rook July14 returned ABSTAIN, but automatic unchanged KEEP_OPEN Investigation effects created a
receipt which won outcome classification and reported completed_with_investigations. A successful
worker status and source-grounded QA hid missing State formation. Test abstention with active
frontier context, not only empty-context abstention. Abort must preserve its explicit outcome and
avoid treating automatic bookkeeping as semantic progress. Qualification must inspect outcomes.

## 2026-09-08 — Separate quotation presentation from substantive support

An extracted clause often starts with a capital letter even when its source follows a semicolon.
Literal substring validation stopped a supported Rook Learning investigation over exactly that
change. Tolerate initial case and whitespace while retaining word/number/negation/issued-ID checks.
A retained real response passing the corrected validator can be replayed against its exact request;
preserve the failed attempt and avoid resampling completed reasoning solely for presentation.


## 2026-09-09 — Review continuing qualifications and actual Search hydration

Rook Anchor role version2 preserved Priya's proposed assignment through August7; version3 updated effective ownership but lost that bound. Correct ownership does not imply a complete temporal representation: revision review must check unchanged, still-applicable qualifications. In SEARCH01 the Evidence handle was already issued but the exact source wording appeared only after Search; handle visibility alone cannot establish whether Search contributed answer-bearing content. Evidence: `docs/reports/rook-v4-semantic-review-20260909.md` and the versioned semantic-review snapshots.


## 2026-09-09 — Verify fallback composition before redesigning ownership

Rook's live no-owner responses omitted the company because the demo runner passed None, despite normal CompanyYear wiring and core candidate reservation already supporting company fallback. Inspect actual owner candidates and the caller argument before interpreting a model's no-owner rationale as an architectural gap. The corrected runner test verifies the existing registry ID reaches Learning.

## 2026-09-09 — Semantic boundaries and proof placement

- A stable question label does not enforce a stable semantic boundary. A person may have several
  unrelated assignments; concurrent activity is not a condition on a role unless the source says so.
  Inspect persisted successors and unchanged entry versions rather than prompt text alone.
- Better decomposition reduces unnecessary rewriting but does not eliminate within-question
  preservation duties. Confirming an activity can leave its proposed duration and work scope
  unconfirmed; correction and withdrawal must remain expressible.
- Test the actual final provider payload. A field can survive typed Retrieval and trusted admission
  yet be dropped by a compact renderer. Referenced identity records need the same projection closure.
- A bootstrap-only miss does not prove information was absent from the model. State hydration can
  add source Evidence before deliberation. Establish recovery causality from the physical first
  request, returned Search material, and final cited answer.
- Separate runtime reproducibility from semantic quality and a whole-suite environment audit.
  Do not repeatedly expand a narrow live experiment to compensate for missing fixtures or unrelated
  historical qualification failures; preserve those failures and state the proof boundary.

## 2026-09-09 — Retention and modality must be checked together

A revision can retain a previously omitted term while becoming less accurate: proposed work scope
can be upgraded to work underway. A lexical retention check would pass the wrong answer. Evaluate
what is retained, its scope, and its epistemic status together; reject a candidate that merely
restores a keyword. A source-recovery guard belongs on the actual first provider payload after all
State hydration, before spending the call.


## 2026-09-09 — Count durable completion, and freeze committed State

A scheduler over only the batch table misses the existing single-record ingestion path. Test the
actual composition defaults as well as constructed receipts, and exclude batch members when
counting completed individual jobs. Cadence and semantic frontier size are separate controls.

An observed-State sequence watermark must represent committed writes, not merely allocated
sequence numbers. Serialize frontier capture with short observed-publication transactions; never
hold those locks during model calls. Timestamp-only history filtering is insufficient when ingestion
and Learning share a replay clock. Preserve a sequence cutoff through discovery, history, Search,
write admission and restart, then recheck the inspected Objects under publication locks.

## 2026-09-09 — Worker merges must preserve input authority as well as scheduling

Removing an inline Learning call can also remove its explicit company fallback. Freeze that caller
input in the durable worker job so restart cannot change ownership context. Keep migration paths
that were already applied on either branch; numerical filename prefixes alone are not identities.
A one-batch pilot can prove ingestion does not invoke Learning but cannot prove a five-batch worker
performs live synthesis.

## 2026-09-09 — A binding is not a semantic entailment test

S106 was visible and interpretable, but a literal Evidence-to-project binding gate discarded its
proposed representation. Mechanical source/ID integrity and semantic relevance are different
questions. Relaxing admission alone is insufficient when persistence repeats the same owner-binding
gate. Audit both layers and all operations; preserve provenance/access checks while testing model
interpretation separately. Historical repair tests should inject retired diagnostics explicitly,
so passing them cannot be mistaken for continued production enforcement of an obsolete rule.

## 2026-09-09 — Frozen sequence and time must describe the same frontier

An independent demo clock can lag committed ingestion even when sequence watermarks are correct.
A snapshot that admits State by sequence must also include its formation time. Capture both from
the same committed frontier and persist the aligned snapshot; do not weaken source visibility
checks or rewrite failed receipts. Regression tests must exercise lagging clocks, not only clocks
ahead of all fixture data.

## 2026-09-09 — Efficiency gates must include secondary source coverage

A candidate can retain all prior State, correctly answer the scheduled question, and run38% faster
yet omit a new cross-project observation. Compare all new-source meaning as well as the QA answer
and unchanged-entry count. Empty-State pilots cannot evaluate mandatory-review overhead.

## 2026-09-09 — Stored State capacity and repair observability

An aggregate per-Object character cap couples independently maintained State questions: a valid
update can fail because unrelated answers already occupy the shared allowance. Keep stored knowledge
capacity separate from bounded query/history/model selection. Removing a cap only at admission is
insufficient; audit persistence transition validation, rendering, typed snapshots and history readers.

A generic invalid-update code hides deterministic failures from repair. Preserve the validation
reason and affected operation/field in the journaled diagnostic, so replay reconstructs identical
feedback. Pydantic error rendering should omit rejected input while retaining field and constraint.
More repair attempts cannot compensate for hiding the failed rule. Existing ABSTAIN is the explicit
no-partial-write termination path when the model cannot make a valid supported correction.

## 2026-09-09 — Optional review must remain optional at validation

Narrowing required review in the selector is insufficient if finalization rejects every KEEP
outside that required set. Separate mandatory accounting from eligibility: optional KEEP may target
only issued detailed observed entries under the right owner, but omission is permitted. Exercise
both omission and voluntary review through the real runtime. A support-overlap selector must also
receive already-visible corroborating handles; a manually constructed selector test alone misses
an ordinary-turn projection that always empties them.


## 2026-09-09 — Relationship discovery and source hydration are separate decisions

A transitive relationship expansion can identify useful State without justifying loading every
supporting source or making each entry a mandatory review. In the saved failure,38 related entries
required130 distinct sources and tripped a100-record cap even though every source was readable.
Budget optional context independently, preserve source-linked review, and request source detail when
needed. Broad exception labels must preserve the underlying constraint; a deterministic recall
limit should not masquerade as unavailable Evidence. Provider-free context reachability does not
establish that a live model will retrieve every source needed for a qualified revision.


## 2026-09-09 — Shared validation repairs need a consumer audit

State admission already tolerated grammatical it/its and seed authors, while investigation admission
retained old rules. S080 alternated between those rejections through four repairs. Put grammatical
handling in shared grounding and test both original failed outputs and negative identity controls.
Use genuinely unresolved person references in repair tests; grammatical clauses are not valid
fixtures for an Object identity failure.


## 2026-09-09 — Repair malformed replacements against the original proposal

A rejected replacement is not a new semantic baseline. Journal its correction diagnostic while
retaining the original repair scope, change obligations and frozen siblings. Otherwise restart can
silently promote an attempted withdrawal into accepted intent. Repair guidance should describe
operations actually present; a revision-only proposal should not receive ADD withdrawal guidance.


## 2026-09-09 — Research questions can consume Learning without adding understanding

Rook produced thirteen completed investigation decisions, not rejected learned-belief proposals.
Several questions required unperformed comparisons. Start discovery with actual observations and
let their scope determine the claim; topic-related updates alone do not resolve missing evidence.
Treat a worker failure and its seed reservations together: a settled failed job with no pending
write must not suppress fresh investigation discovery forever. Preserve immutable failure history.


## 2026-09-09 — Attention labels can duplicate existing evidence-first guidance

The lens candidate and evidence-first baseline independently found the same cross-project
exceptions and minority delivery dependency. A richer topic list did not establish richer learning,
and an extra question can consume work without adding an answerable connection. Compare against
the actual repaired baseline, freeze inputs before outputs, and judge discoveries separately from
tested or persisted insights. One nonblinded comparison cannot establish a universal prompt effect.


## 2026-09-09 — Employee mentions do not establish employee understanding

A person can appear in many project histories while discovery keeps asking project-level questions.
In the Luis assay, added early history improved a targeted role synthesis but did not make generic
discovery select his trajectory. Separate data availability, question selection and explanatory
value; don't claim that grounded biographical reconstruction or pure assessment acceptance proves
deep learning. Inspect actual post-seed history expansion before attributing every miss to retrieval.


## 2026-09-09 — Evaluation owners can confound discovery quality

A generic cross-project comparison declined because the assay omitted the existing company owner,
while employee-focused comparisons had suitable employee owners. Repeat paired assessments with
equal owner pools before attributing that difference to semantic quality. Preserve original results.
Subject-focused discovery improved employee attention in two cases, but bounded analogies are not
proof of unique employee expertise, causal impact or deep explanatory value. Actual Search execution
is also insufficient: compare newly retrieved entries with the final establishing basis.


## 2026-09-09 — Carryover is context, not a new focused-investigation trigger

The same State may be exposed again as bounded carryover. Derive subject candidates from fresh
visible versions, and distinguish those IDs in the model request; otherwise old employee/customer
mentions can repeatedly nominate a subject. Registered organization kind still does not establish
a customer relationship. Keep importance and novelty judgments semantic rather than replacing
them with mention-count scoring or a mandatory per-category quota.


## 2026-09-09 — An issued owner can still be semantically overlooked

In the real focused-Learning worker test, the Relay/Harbor comparison was judged supported and
useful but rejected for no company owner, even though Rook Systems was explicitly issued. Two
other bounded comparisons used that same owner successfully. Distinguish missing owner context
from model refusal or oversight before changing wiring. A company may own a bounded cross-project
comparison without that comparison establishing a company-wide rule; clarifying this distinction
is a candidate repair, not yet live-qualified. Successful learned publication and explicit QA use
do not by themselves prove improved answers or Search-based discovery: the paired observed-only
answer was also correct, and neither Learning nor QA searched in this test. Preserve those proof
boundaries. See artifacts/evaluation/focused-learning-e2e-v1/report.md.


## 2026-09-09 — Labeling the company role resolves the observed owner ambiguity

Explicit company-fallback orientation plus ownership-versus-scope guidance recovered the frozen
Relay/Harbor comparison without expanding its claim. A Harbor-specific control searched and kept
Harbor ownership. These single live samples support the narrow repair, not universal reliability.
Preserve normal uncertainty behavior: a control requesting Search is not itself a regression or
a reason to force a belief. Its30 newly found State versions were not cited in the final assessment,
so Search activity alone still does not establish a novel evidentiary contribution.

## 2026-09-11 — Compare actual prompt/runtime provenance before qualification

A newer identity branch can carry an older assimilation prompt. Check local main and saved rendered
requests, not branch recency or a prompt label alone. Integrate compatible runtime contracts too.
New prompts can recover cross-project roles while losing safe narrow claims in ambiguous messages;
review coverage separately from execution and replay. Directory author binding must follow first
registration, or a call-free replay can still mutate identity metadata.

## 2026-09-11 — Test the rendered prompt for every active path

The ordinary State core and belief-reconciliation provider prompt are distinct. A source-level
guidance change reached only one until actual-render assertions exposed the gap. Share the small
applicable guidance and verify both rendered requests. Successful retention of ambiguous meaning
and an open Investigation does not prove atomic State questions or future clarification settlement.


## 2026-09-11 — Tool results must refresh both interpretation boundaries

Adding an MCP transport is insufficient when the current provider returns declarative beliefs.
The final parser and downstream belief compiler must both consume the runtime's post-Search issued
context; otherwise legitimate discovered Evidence is rejected as unknown. A permissive structural
handle pattern is safe only with exact trusted membership validation afterward. Prove this with
actual loopback tool execution plus forged-handle controls and unchanged replay.

A source saying its governing record is missing describes that packet, not necessarily company
memory. Material-gap guidance helped all four missing-record live cases search without prescribed
queries. Preserve the bound: retrieval returned both dependency hops together, so this is not proof
of autonomous repeated Search. Record CLI sessions separately from underlying inference requests,
and retain redacted failed-client-tool details rather than only generic MCP failure labels.


## 2026-09-11 — Shared-session boundaries require faithful input and wire contracts

MCP validates decoded Python dictionaries, whereas strict domain tuple fields accept wire arrays through
JSON-mode validation. Adapt at that boundary; do not loosen the identity domain to accommodate the SDK.
A session that discovers identity needs an empty preidentity projection and dynamic final Object/State
references. State entry handles use a different namespace from Evidence/Object handles; preserve that
format and enforce exact membership in the refreshed trusted context.

A candidate catalog marked complete while hiding a known candidate biases a comparison toward creation.
Use truthful coverage metadata and preserve excluded samples separately. Likewise, synthetic Search must
remove its advertised allowance when the budget reaches zero. Fewer CLI sessions do not establish lower
latency or tokens: the retained combined G0 samples used more input tokens and were slower in two cases.


## 2026-09-11 — Separate proposal rejection from accepted identity recovery

A repairable identity tool proposal must not be saved as the irrevocable output before validation.
Commit its accepted output atomically with identity effects; retain standalone model-output recovery
where already required. A real semantic continuation lets an existing conversation use trusted State
admission without a second provider launch or a fabricated frozen request. Tests must include signal
metadata: storage-backed Evidence without its signal type can correctly enter repair rather than State.

## 2026-09-11 — Qualify the Learning assay's issued context before judging model behavior

A fixture can register a company Object without issuing it as a configured fallback owner. The model
may correctly recover a cross-project comparison and still decline it. Assert the actual serialized
owner packet, not just registry contents. Likewise, observed State cited for relationship/novelty
assessment belongs in the pure checker's related-State set; an empty set creates false rejections.
Keep these harness failures as separate receipts and repair the harness before attributing them to
Learning. Identical paired initial packets can use a shared disposable database when both arms are
assessment-only and cannot mutate observed or synthesized State.

## 2026-09-11 — Count errors before the tool handler and keep their actual error location

SDK argument validation can fail before domain callbacks, receipts and repair budgets run. A model
can then probe the schema repeatedly and accidentally consume terminal semantic handling with a
placeholder. Validate the real model-facing contract, not just Python-constructed valid objects.
Codex MCP application errors can have null item.error and diagnostic text in result.content; saving
only item.error hides the cause. Successful server callbacks do not certify a clean conversation.

## 2026-09-11 — A model-facing tool schema must be the tested wire contract

Sharing a domain class does not ensure two model interfaces are equivalent: a compatibility model
exposed old fields and nested references that the standalone wire schema omitted. Publish the same
compact schema and explicitly describe the envelope. Test malformed captured model payloads, empty
assessments, wrong roots, correction exhaustion and valid correction, not only typed Python values.
Retain failed MCP result-content diagnostics through credential redaction; never add successful
content to the progress log merely to fix missing error details.

## 2026-09-12 — Native Learning recovery must retain the issued context

A final assessment after tool Search cannot be replayed against its initial prompt alone: store the
exact expanded context and bind acknowledgement to it before publication. The accepted tool result
owns the durable outcome even if the final provider message fails. Test a crash before publication,
a committed write with lost acknowledgement, and a provider tail failure separately. Requiring a
Search call is insufficient proof of discovery: verify newly discovered State enters the admitted basis.

## 2026-09-12 — Prepare later questions after earlier accepted findings

Sharing one conversation is insufficient if every question packet is frozen before any publication.
Keep selection bounded, then prepare questions on demand so later investigations see earlier accepted
beliefs. Preserve independent receipts so a broken optional question cannot erase accepted siblings.
Count a shared provider session once rather than summing logical per-question acknowledgements.

## 2026-09-12 — A repair must be satisfiable under its allowed edits

Live Rook Learning reference repairs identified an unknown ID or punctuation defect but froze other
invalid ellipsis quotes. No permitted edit could satisfy the complete validator. Enumerate every
invalid field before freezing valid content; an observation ID and its quote must remain consistent.
Continuous conversation also retains discovery-issued references outside a later question packet.
Distinguish not-issued-here from invented, and reconcile context issuance explicitly. A writer's
“authorization changed” error does not establish a mutation: compare bindings against the frozen
source. In this experiment inherited Person metadata failed a support authorization guard while
binding tables were unchanged. See artifacts/unified-learning-live-comparison/report.md.

## 2026-09-12 — Test authority and history continuity across component boundaries

A reporter can be authorized by registered source authorship without any body-mention binding.
Observed-State acceptance and Learning publication must agree on that provenance path. Small fixtures
that name employees only in text but register no Person Objects do not exercise Person authorization.
Likewise, loading a selected State version is insufficient if the next projection discards it: preserve
selected before/after versions and verify serialization and Search continuity. A repair detector must
not equate unrecognized defects with valid frozen content. Tests should combine a correctable ID or
separator with an unsupported quote and prove either complete correction or explicit rejection.
See artifacts/unified-learning-rook-repair/report.md; exact saved transitions and failed receipts remain.

## 2026-09-12 — Measure conversation cost and Search dependence separately

A single physical provider conversation can consume more total input while consuming less uncached
input. Fresh Rook repetitions showed that pattern, whereas the smaller matched Search assay consumed
more uncached input on the native path. Report all three quantities and physical sessions; do not
infer universal latency/cost superiority from session count. Likewise, a Search tool call is not
Search-dependent learning unless newly discovered support reaches a published conclusion. Rook's
wide frontier did not establish that dependency; a separately labeled Atlas-only initial-context
assay did. Terminal admission rejection can improve pass reliability while still losing a useful
finding, so settled completion and semantic coverage must remain separate metrics.

## 2026-09-12 — Separate revision freedom from grounding authority

When a model paraphrases inside exact-quotation fields, freezing the entire rejected response can
make repair impossible. One bounded complete reassessment can recover it without weakening source
validation: return exact issued text, permit consequential claim changes, then reapply all normal
checks. Count that reassessment as the existing correction attempt; otherwise alternating full
resubmission and narrow reference patches can accidentally create an unbounded correction chain.

## 2026-09-12 — Worker qualification must include the outer acknowledgement

Native pass completion and worker-job completion are separate durable boundaries. In the Rook clone
pilot, resetting only the worker completion after a durable pass proved the same frozen job could
recover call-free without duplicate Learning effects. Keep this distinct from restarting an
unacknowledged model conversation. Real retained batch receipts support a backlog-consumption pilot,
but do not by themselves prove fresh source ingestion or a newly arriving fifth-batch trigger.

## 2026-09-12 — Scheduling receipts and semantic checkpoints are different progress

One worker job may coalesce many completed batches while one bounded Learning pass sees only part
of the corresponding State frontier. Successful pass/worker receipts and not_due are insufficient
proof that the frozen work was drained. Compare the inner processed checkpoint with the worker's
frozen watermark and count remaining eligible State. Otherwise learning can stall without new
input, and a later correction may be recovered by Search only coincidentally during an older
challenge. The Rook pilot demonstrated198 frozen versus64 processed and134 remaining versions.

## 2026-09-12 — Resume from acknowledged job progress, not the global frontier

The global Learning cursor can reach a job's cutoff before selected questions or the outer worker
acknowledgement finish. Recover from that job's receipt chain, replaying completed passes, rather than
using the global number as proof of worker completion. This matters especially when repairing a
historical job already marked completed too early. Also distinguish packet bounds from sequence
spans: source-visibility exclusions can make a bounded packet advance across more sequence numbers
than it contains State entries, without violating the64-entry context budget.

## 2026-09-12 — Successful recovery can conceal substantial tool overhead

The live four-pass Rook drain accepted all13 results despite10 initial quotation rejections, plus a
selection-format error, and used31 preparation calls. Keep terminal reliability, first-attempt
correctness and accumulated model/tool cost separate. A passing repair gate does not establish an
efficient design or a lower token cost. Also freeze correction expectations after backlog completion:
this run then challenged exactly one dependent learned head and preserved the three unrelated heads.

## 2026-09-12 — Server delivery is not proof of model visibility

Complete duplicate MCP receipts establish repeated server output, not why the model called again or
whether its client truncated earlier text. Compact repeats must retain bounded missing-text recovery.
Also check nested Search-round receipts: they can repeat histories even after top-level context is
projected to deltas. Test optional tool parameters against strict middleware, not just SDK signatures.

## 2026-09-12 — Re-fetches can be attempts to project an unreadable response

Live code-mode trace showed identical server preparation packets yielding different model-visible
projections: initial truncation, wrong top-level field access, wrapper inspection, embedded JSON parsing,
and smaller filtering. A packet reader reduced preparation count but moved repetition into page reads
and exhausted budget. Measure grounded completion and actual projected outputs, not server bytes or a
single tool count. Separate machine-readable context from prompt prose; a generic reader alone does
not establish usable access. Retain visible tool traces for bounded diagnostics without hidden reasoning.

## 2026-09-12 — Structured access still needs correct client and coverage semantics

A typed index and exact reader removed packet parsing, but live comparison still exposed two failures:
MCP duplicated complete data in text and structuredContent, and the model printed several otherwise
bounded indexes in one exec output. Bound the actual display path, not only each server response:
current native material uses one structured payload and the conversation settles one question before
preparing the next. Preserve exact-record access and reference checks; do not treat every reread as
forgetting or ban legitimate recovery.

Renaming context_truncated to a list of truncated_history_ids preserved data but disconnected it from
shared guidance. Explicitly map coverage semantics at an interface change. A reference-valid assessment
can still miss a later resolution when the model skips Search; compare grounded temporal coverage, not
just acceptance and speed. The initial three structured trials failed that semantic check despite all
submitting successfully. Keep failed receipts and qualify the correction on frozen material before
broader operation. An isolated correction comparison should retain a directly dependent numerical head;
changing generated baseline heads changes what that assay can validly prove.

## 2026-09-13 — Reference encoding is a delivery boundary, not identity or text rewriting

Canonical references can dominate compact-looking State packets. Scope short handles to a model
conversation and decode reference fields before the existing authority checks. Translate schema enums
by field type, not by a global string match: identical canonical strings in different identity types
must retain distinct handles. Never rewrite source quotations or arbitrary prose as a shortcut.
Structured repair paths/frozen response JSON need the same view; unknown proposals must not issue IDs.
The model can mention handles in its explanation, so request readable names in its own prose while
preserving source text. Tests must inspect actual SDK projections, including accepted/rejected replies:
a single structured payload can still be duplicated by a text fallback. Keep full audit receipts on
the trusted side and deliver small settlement acknowledgements to the model. Compare exact payload
sizing and real usage separately; live savings also include sampling, repair and cache variation.


## 2026-09-13 — Combined tools need separate acknowledgement and failure boundaries

When selection durably succeeds before preparation runs, a preparation error cannot honestly be
reported as a rejected selection. Preserve the first operation's acknowledgement, isolate the second
operation's error and retain its existing explicit recovery path. Idempotent reselection should not
resend a large packet or repeat host preparation. Later investigations must still load context after
earlier publication; combining every preparation eagerly would erase this semantic benefit.

Fewer tool calls do not automatically mean fewer model responses or fewer input tokens: the model may
batch calls, and delivering a large packet earlier increases its context lifetime. Inspect the actual
public trace. In this check removal of preparation and its separate schema lookup reduced responses
10→8 and total input13.1%, almost entirely cached input. A generated-source qualification was still
omitted despite unchanged exact material, so neither reference-valid completion nor token savings
establish semantic equivalence. Preserve the output and report that distinction.


## 2026-09-13 — New to the discovery cursor is not new to a belief

Search/history loading can inspect State beyond the current discovery frontier. Later cursor progress
can encounter that exact immutable version again. A required-maintenance trigger based only on matching
logical entry IDs will mislabel it as changed support, consume a model investigation and refresh an
unchanged conclusion. Compare incoming per-entry revision against the newest version already in the
belief's support, retaining true later corrections and optional semantic challenges. Prove both equal/
older-version suppression and newer-version maintenance on real State histories. A successful pass
that only refreshes bases is useful maintenance evidence, not proof of new autonomous understanding;
Search available but unused is not Search qualification.

## 2026-09-13 — Exercise nested inquiry material at the real transport boundary

JSON-shaped material can look valid in provider callback tests yet fail when a typed MCP return value
rehydrates a strict nested domain contract. A resumed inquiry contains a tuple of identities internally
and an array in JSON. Python-mode validation rejected the array after Search had already succeeded.
Use JSON-mode validation at that JSON boundary; preserve strict domain validation and reject malformed
identity values. Cover both preparation and Search with the actual MCP client, not only callback mocks.
A successful settlement and an internally logged Search completion do not prove the model received
that Search response. The retained live failure and post-repair repeat demonstrate the distinction.

## 2026-09-13 — Full qualification must execute skipped capabilities

An autonomous pass can succeed while never choosing a behavior the user explicitly asked to test.
Use separately labeled directed business questions to exercise that capability through real tools
and publication, then distinguish it from autonomous selection. Do not close a full-test request
with named live cases left unexecuted. A failed executed gate is a substantive test result.

The pilot case also separates three boundaries: incomplete initial history, a model that declines
Search, and query-sensitive bounded retrieval. The model omitted a formal re-entry requirement;
two natural diagnostic searches also omitted it, while a matching dimension question recovered it.
Neither current-State existence nor a Search invocation alone establishes semantic coverage. Compare
pre-publication sources when probing retrieval; a newly published synthesis can itself change ranking.

## 2026-09-13 — Separate policy availability, reading and synthesis retention

A stable older policy can lose to recent operational updates within a busy Object. Ranking optional
current heads against the actual question recovers it without enlarging context; title-first Search
can independently hide a relevant policy whose wording is in its body. Prove both on frozen material.
But supplying and reading a qualification still does not ensure its publication: the repaired pilot
read accepted JF-9 exclusion in S99 and omitted it from the conclusion. Track each boundary separately;
quote/admission success proves grounding, not completeness, and incomplete valid output triggers no
repair. Do not label a partial semantic repair fully qualified or weaken an immutable failed rubric.

## 2026-09-13 — Explanation instructions do not guarantee material-condition accounting

In a frozen pair, both native runs read the same accepted JF-9 exception; the baseline retained it and
the candidate's stronger materiality guidance omitted it. The existing contribution explanation still
concentrated on experimental/authorization limits. Successful narrow and transferred controls do not
repair the failed target case. Preserve paired requests and reject promotion without claiming a
statistically established regression from one sample. Neither additional prompting nor a new field
should be presumed sufficient without a meaningful coverage test.

## 2026-09-13 — Identity-only success does not establish downstream input compatibility

The source-only adapter could resolve identities while omitting native_signal_type required by
belief reconciliation. Prove the actual Evidence-to-Retrieval envelope before interpreting an identity
pilot as end-to-end readiness. A drained worker call can return with retryable batches; checkpoint
completion must inspect durable batch status. Preserve failed source bytes and restart after an
immutable-envelope correction. The prefix harness now records hidden pre-provider exceptions and
refuses to mark pending assimilation complete.55 source/identity regressions pass. The recovered
48-record campaign completed; the final timeout additionally showed that a frozen corpus clock must
advance past processing leases before normal retries become claimable. Reconciliation work during a
drain is not proof that a timed-out assimilation batch retried: inspect the durable run mode/status.
The native Learning harness must call the actual run_pass_with_tools API, verified before live work.

Its Learning investigation read an explicit closure exposed as observed material, then failed the
closed-basis rule. Distinguish inspectable history from admissible establishing support, and distinguish
explicit closure rows from ordinary historical revisions when explaining such a rejection. See
artifacts/rook-first20-auto/report.md.


## 2026-09-13 — Identity efficiency requires both selection and an explicit tool contract

A small prompt can still cost more if it induces another model/tool turn. The shortened identity
instructions omitted the requirement that CREATE supply a kind; a recorded live proposal had the
correct project name and a null kind, and succeeded after changing only that field. Preserve required
operation fields while removing repeated policy prose, and retain precise rejection reasons.

Exact full-name lookup is insufficient candidate retrieval: Luis must be able to retrieve Luis Ortega
without asserting identity or inventing an alias. Name-token indexes and bounded hydration recover
that candidate cheaply. A completed collision check is scoped to the queried name and authorized
cutoff; neither a top-k set nor a truncated token result is global nonexistence proof. A full initial
packet must not prevent a complete check for a different name.

The routine Rook coffee packet improved 82.1% in input tokens, but new-project and ambiguity tests did
not establish a general efficiency win. Report workload, semantic outcome, repairs, cached tokens and
end-to-end tool continuations separately from payload character savings.


## 2026-09-13 — Shared identity batch recovery and measurement

- A source already hydrated in bootstrap is not necessarily model-visible. Search delta suppression
  must use actual issued Evidence handles, or a required Search result can disappear from the model's
  view even though Retrieval returned it.
- Sharing inference does not justify opening a semantic model-inflight journal during identity work.
  Use read-only real State selection, retain accepted identity/Search receipts, then admit the final
  output; preserve a separate boundary for uncertain State-attempt generation.
- MCP with postponed annotations cannot resolve a function-local BeforeValidator name. Use module
  scope and test the actual protocol server, not only callback functions.
- Fewer provider processes do not imply fewer tokens. The two-record shared pair had one session
  versus three but105656 versus37620 total input; cached/uncached usage and additional Search/
  investigation behavior must be compared separately.


## 2026-09-13 — Match model action prose to executable wire contracts

Shared identity instructions used CREATE/MATCH while the strict tool accepted create/match; the live
trace repeated that mismatch and also supplied mentions instead of mention. Use exact wire literals
and a compact schema-checked example before relaxing validation. Exercise support attachment before
source anchoring in tests: the generic anchor validator is downstream of that production step.
A corrected instruction removes an inconsistency; only a fresh live comparison can prove savings.


## 2026-09-13 — Avoid handle-only model continuations without bypassing authority

A source-local proposal name can be resolved by trusted code after identity acceptance, allowing
initial State in the same final response. Extend the model-facing owner schema too: an unchanged
opaque-handle pattern prevents the model from using the new protocol. Continue to parse and compile
against the actual postacceptance request. Newly discovered existing Objects are not equivalent to
new creations: their previous State must still inform reconciliation. Count added schema exposure
alongside avoided continuations before claiming a token improvement.


## 2026-09-13 — Verify the optimized path was actually selected

The joint-enabled live arm searched and opened an Investigation requiring an issued Object handle,
then returned identity_batch:null. It retained the source facts but did extra work and never used the
shortcut. Distinguish enabled from exercised and compare chosen work before assigning cost changes
to an optimization. A local-reference shortcut limited to State owners leaves a handle-only
continuation necessary for new Investigation focus references. Preserve this as a coverage boundary,
not proof of what privately motivated the model or proof that joint submission inherently costs more.


## 2026-09-13 — Separate mechanism success from equal-work efficiency proof

The updated joint arm actually submitted identity and State together, but opened no Investigation.
Its lower tokens/time compared with a baseline doing two Searches and an Investigation proves a
working initial-State shortcut, not the isolated cost reduction or live Investigation-focus path.
Track exact selected mechanism and output coverage separately. Source-qualified local names can be
resolved in explicit typed Object fields without relaxing Evidence or issued-catalog authority.


## 2026-09-13 — Preserve runtime protocol through compact repair validation

A SemanticTurnRequest protocol_version is excluded from serialization. Revalidating a compact
model_dump silently restored its legacy default, changing a native inline repair from v56 to v38.
The directory case exposed this after a25-object response exceeded the16-action canary budget.
Preserve the excluded runtime protocol explicitly and test the compact projection through both
protocol paths. Increasing a pilot budget alone would hide the repair defect. Separate a source-
specific novelty rejection after a joint final from an inference timeout: the former needs validated
continuation/recovery, not a larger timeout or manually supplied lookup.


## 2026-09-13 — Align check reuse with reasoning scope without reusing stale absence

A model can correctly reason across a batch while source-local validation forgets a sibling's
registry lookup. Reuse the request, not its old absence result: refresh under the receiver's authority
and current accepted-prefix version. Newly visible candidates must return to the model for identity
review. A stable Object ID alone does not fix pre-creation novelty bookkeeping.

Terminal model output is not trusted acceptance. If validation follows process exit, repair needs
an explicit bounded invocation with rejection/context, or an in-session submission mechanism. Name
which is implemented. Keep accepted effects immutable and test that an empty repair cannot silently
drop rejected work. Tests that intentionally reject every invocation must count the new bounded
repair; identity-only integration fixtures still require explicit trigger no-change accounting.


## 2026-09-13 — Object count does not prove mention resolution

A recovered batch created one full-name customer Object but left its short-name standup mention
unresolved. Inspect mention outcomes/targets, not only canonical Object counts, before claiming
an alias link. Likewise, a run on repaired code does not qualify an unused mechanism: explicit
source lookup plus tool continuation did not exercise sibling-check reuse or terminal repair.
Compare raw synthesis with admitted State to distinguish model omissions from admission loss.


## 2026-09-13 — Make shared context usable and separate mechanical from semantic coverage

Issued sibling batch sources should be usable as exact identity support without rediscovery through
Search. Keep authorized membership and source-ordered storage separate from whole-batch reasoning.
A source cited for one belief is mechanically accounted, not necessarily semantically covered.
Reporter-roster suppression needs a clear distinction from consequential owner/reviewer identity.
Do not claim either instruction as a proven sole cause of stochastic synthesis omissions.

Catch typed timeout exceptions in operational retry harnesses: a deadline exception need not contain
"timeout". Preserve failed receipts before recovery and treat missing timeout usage as unknown, not
zero. A successful final call's token count is not the aggregate cost of a recovered run.


## 2026-09-13 — Distinguish malformed references from missing context

A continuation copied an issued belief ID without its final character in an unaffected decision.
The correct ID was in the initial request. Compare exact tokens before diagnosing retrieval loss.
Repairing terminal identity submission does not cover a subsequent State-parser rejection; those
are different boundaries. Preserve candidate output and avoid claiming it as saved State or silently
repairing IDs with prefix matching.


## 2026-09-13 — Repair dynamic references without regenerating meaning

An initial shared-conversation schema cannot enumerate every reference that later tools will issue.
Exact membership therefore remains a runtime check; malformed references need a bounded correction
boundary after final output. Supply owner-scoped current questions and constrain replacements to
issued IDs, patch only reference fields, then revalidate the original proposal. Include refusal
inside the structured schema; a prose instruction to return an unsupported shape is not sufficient.
Test removal-reference schemas against the actual State namespace, not Object/Evidence handles.


## 2026-09-14 — Stable questions protect existing meaning, not undiscovered meaning

Mandatory decisions over issued State and complete source-disposition accounting do not prove recall
of new durable questions. The July-allocation run cited one document for Cedar's exclusion while
omitting independent assignments; both an incomplete and fuller reduced proposal pass the actual
compiler. Inspect which new questions were considered, not merely whether a source contributed.
An explicit candidate worklist is a testable repair direction, not a guarantee that candidate
discovery itself is complete, and must not become a requirement to store every sentence.

Byte-identical initial prompts with different outputs establish input availability and variability,
not the private cause of a model's selection. Compare schemas, tool trajectories, admitted versus
rejected candidates and active runtime hashes before attributing a quality change to a code patch.
Preserved identity checkpoints do not imply preservation of a rejected proposal's semantic choices;
a fresh synthesis may lose useful content even when every source remains visible.


## 2026-09-14 — Review proposals without duplicating them

An explicit discovery review need not repeat answers in a second State section. Reviewed State
candidates can be ordinary additions themselves; Evidence-only reasons remain temporary proposal
material. Preserve authority and ordinary admission after normalization. Update joint identity and
terminal-repair examples when changing a wire contract; old instructions to emit belief:null in
response.objects would otherwise contradict the new source-review schema. Fresh proposals need
the new wire format; stored canonical outcomes can replay unchanged.

Scripted source examples prove preservation/admission routing, not improved model recall. A model
can still miss candidates or give an inadequate no-new-question reason. Retain frozen semantic
checks alongside structural tests; presence of review rows does not prove semantic completeness.


## 2026-09-14 — Source review recall can improve while semantic precision still fails

The same Rook packet produced13 new entries with source review versus1 previously, but roles still
fused and a protected-research-days clause acquired an unsupported beneficiary. Evaluate discovery,
question decomposition and interpretation separately; explicit source reviews do not prove all
three. Attribute errors at their actual boundary: the beneficiary was in the original candidate,
while a separate repair conservatively retained source-local Evan after inherited missing identity
bindings blocked canonical attribution. Separate shared-call usage from repair usage and inherited
Search receipts when comparing cost or claiming new live Search work.

## 2026-09-14 — Reference binding must distinguish issued handles from local creations

A shared terminal response can contain identity matches and existing-State revisions together.
Do not apply creation-only constraints to all rows just because an identity envelope is present.
Bind local creation references with initial-State checks, then let ordinary reconciliation validate
issued owners and their changes. Cover mixed existing/new output as well as creation-only fixtures;
the latter hid the Rook record18 handoff failure. No semantic admission restrictions were removed.

## 2026-09-14 — Selection relevance and write authority are different concerns

The Rook failure came from treating direct trigger membership as required write authority while
source review allowed a broader semantic owner. Preserve one operation contract through projection,
parser and admission. When related owners become writable, load and expose their existing questions;
partial relationship selection can otherwise hide duplicate or conflicting questions. This is read
coverage, not mandatory KEEP for every entry. Evidence-grounded cross-object permission does not
prove model entailment quality and must not relax identity visibility or citation checks.

## 2026-09-14 — Search promotion must preserve issued State visibility

Search made Cedar a direct owner, causing the entry router to drop an unrelated entry previously
kept because Cedar was affected_existing. A valid unchanged-ID decision then failed final parsing.
Use the same trusted Search-owner membership for target selection and State presentation; gaining
write relevance must not remove already visible related State. Keep snapshot/access checks and
avoid fuzzy ID repair. The evidence was an exact initially issued ID plus its owner in saved Search
replay, not a model-invented identifier.

Search can change the State catalogue as well as return Evidence. Any catalogue used for final
validation must have been delivered to the model. Reuse the identity delta tracker after Search;
otherwise the parser can demand decisions for unseen entries. Test both directions: old IDs retained
and newly required IDs actually delivered. A final retry using inherited Search does not establish
fresh live callback delivery, even when completion succeeds.

## 2026-09-14 — Shared policy removes drift but does not guarantee retained meaning

Keep one State meaning policy across wire formats; separately rendered provider instructions can
otherwise undo the ordinary prompt's materiality and question boundaries. Test exact composition
on actual ordinary, native and shared paths, not just a policy constant in isolation.

Generated-State transition tests distinguish several capabilities. A revised policy can preserve
separate ownership/reviewer roles, a proposed end date and benchmark exclusions, yet drop another
unresolved qualification when a capture arrives. The predecessor and original source were supplied;
retaining schema uncertainty was not equivalent to retaining full-capture uncertainty. A broad
readiness answer still combines multiple input dependencies. Neither a valid citation nor
`retains_existing_meaning=true` proves complete semantic preservation.

Record a work result before testing its replay so that a replay failure does not mask the first
attempt's disposition. Budget shared calls, timeout retries and ordinary semantic repair together:
the stage3 retry generated useful content, but `Their` required a repair that the per-arm harness cap
blocked. A separate normal repair in a clone proved the recorded correction could be admitted; it
did not prove the shared coordinator's attempt-generation recovery. When replaying a recorded
proposal under another run ID, use canonical IDs and issued membership to translate opaque handles;
Object/Evidence and Investigation handles are all run-local. Never patch references by name guesses.


## 2026-09-14 — Preserve the unresolved predicate, not merely the earlier sentence

A narrow completeness question can still be reinterpreted as arrival/availability when a capture
arrives. In the frozen broad/split pair both returned consequence fields made that substitution,
while schema and manifest constraints survived. Question width alone therefore does not explain
this case. Returned consequence text is diagnostic evidence, not private model reasoning or proof
of a universal cause. Explicit later confirmation passed both arms.

Retaining “had not yet been confirmed” in current State preserves history without clearly preserving
current uncertainty. Distinguish this clarity failure from an affirmative unsupported confirmation.
Evaluate ambiguous updates and genuine resolution separately; preserving uncertainty forever would
also be wrong. A further generic scope-preservation instruction failed and was reverted despite
175 passing mechanical tests. Retain that negative result rather than accumulating prompt prose.

A bounded shared source sequence can complete identity, State, inquiry resolution and replay without
Search or semantic repair. State those coverage gaps. A recovered provider timeout is not proof of
recovery from a terminal semantic-attempt failure; count the timed-out invocation even when it has
no completed token-usage receipt. See capture-question-boundaries-20260914/report.md.


## 2026-09-14 — Additional State delivery and decision consumption are distinct proof points

In a fresh Rook batch, five company entries appeared initially and58 further entries appeared in
identity-tool receipts. The final response decided the five initial entries and omitted the58.
An earlier failure instead omitted one entry present initially. These are different observations
within the same strict-accounting failure family; do not automatically attribute both to an unseen
server catalogue. Tool receipts prove server output, not the precise untruncated model view or why
the model omitted decisions. Preserve exact material and reproduce the transition before another
speculative prompt patch or full regeneration retry. Never fabricate missing KEEP decisions to
relabel a failed qualification run successful.

Count appended sources separately from completed assimilation: this run appended25 but committed17.
Preserved source/identity progress and completed-batch replay do not qualify the failed State batch.
Record recurring semantic errors from the fresh run, such as Cedar research-time scope, instead of
assuming prior policy alignment fixed them. Frozen runtime and source hashes make the boundary
reviewable even when the run needs clones, timeout retries and ordinary repair.


## 2026-09-14 — Recheck policy before fixing an accounting failure

The Rook response omitted58 late-visible entries, but a missing decision is not necessarily a lost
fact. The active shared parser still applied an older total-coverage requirement despite adoption
of optional KEEP. Fixing model compliance with that obsolete requirement would have preserved the
wrong behavior. Trace both the accepted policy and every adapter that enforces it. Tests must prove
optional omission preserves State and genuinely required source-linked review still fails closed.
An explicit unaffected decision cannot be dropped before required-review validation; compile the
model's assertion to KEEP, without inventing assertions for omissions.

Initial prompt and late tool delivery must use the same semantic representation. Testing only that
a delta exists or repeated delivery is empty misses format drift. Exercise initial5 to later63
entries through the actual MCP tool boundary and compare their field/handle representations.
Server delivery proves the public tool result, not the model's private interpretation or guaranteed
semantic completeness. Sparse valid output still needs source-to-State quality assessment.


Check the actual provider output schema as well as the final parser. The new five-to63 test initially
proved parser acceptance of a required late entry; schema validation then showed standalone native
Search could not express that decision because its enum contained only initial IDs. Shared identity
already used dynamic IDs. Extend that existing behavior to native Search and keep exact final issued
membership checks. Use production-format handles in native fixtures. Schema, tool delivery and
trusted final validation must agree on what the model can express.


## 2026-09-14 — Reconcile affected questions and measure the actual delivery boundary

A valid new harness status did not update Sara's existing assignment/status question. Source coverage
is not coverage of effects on existing State. Owner-local duplicate checks and new-question-first
instructions can miss a related question under another owner. Reconcile those questions first without
requiring every unrelated entry to receive KEEP. A scripted sequence proves plumbing/preservation,
not that a live model will identify all affected questions.

Trusted full support must drive source-linked review even when an incomplete visible basis is hidden.
The old all-or-none basis renderer also affected required-review selection. Preserve display brevity
while deriving review obligations from canonical authorized support/corroboration IDs.

Run the whole MCP handler and extension when measuring model-delivery material. An SDK-only test
showed text plus structured duplication, but shared batches already replaced the text with a label.
Actual remaining duplication was inside the structured Search result alongside the reconciliation
delta. The retained failing packet shrank from 118257 to 81167 serialized characters, moving Sara's
entry from 85164 to 7007; native author/locator/document scope retained. These are serialization results,
not live model token savings or proof of client truncation. Preserve the earlier investigation and
record this correction rather than rewriting historical evidence.


## 2026-09-14 — Repair counts can hide lost identity work

A completed MCP invocation can carry a rejected domain submission. Count that rejection explicitly
and correlate it with its source/call; tool transport success is not semantic acceptance. The prior
provider only tracked terminal rejections, allowing tool-rejected work to disappear through null
finalization. Move lifecycle authority to the coordinator used by both routes and persist before
responding. Test rejection, omission, restart and replay together.

An accepted anchoring command can still omit a proposed binding. Inspect unanchored outcomes before
fresh commit and surface source-faithful locator choices. Ambiguous positions are not proof that the
person's identity is unknown. Likewise an ID already shown in another source is not an invented ID;
source-local prepared availability and source-specific match proof are separate responsibilities.

Projection changes must narrow capabilities alongside retained material. Removing State owners or
unrelated activated inquiries while keeping their mutation tools makes the projected request invalid.
Captured repair packets exposed this before the live gate. Visible-packet replay proves rendering and
parser compatibility, not historical database admission; keep those proof boundaries distinct.


A nonempty retry can still lose material even when null/empty finalization is blocked. Exercise a
retry that drops valid sibling proposals, not only the empty case. Explicit partial withdrawal uses
the existing reason field. Also inventory every initial-context producer when defining issued
support: the live J005 citation was present in a source card but excluded by a trigger/Search-only
check. Replaying the unchanged saved model output after fixing that check proved the host mismatch.

Checkpoint reconstruction must remove command receipts for removed effects, not only identity runs
and bindings. Foreign-key checks do not validate IDs inside receipt JSON. One bounded live call was
spent discovering that fixture defect; preserve and exclude it from model-quality conclusions.


## 2026-09-14 — Restore mutable inquiry rows in reconstructed checkpoints

Deleting post-prefix inquiries is insufficient when retained inquiries have later decision digests,
last-effect runs and progress counters. Restore full retained rows from the exact prefix and verify
row equality before invoking a model. Foreign-key and Object-command receipt audits do not detect
this temporal mismatch. Preserve the failed clone and recover saved semantic attempts without new
provider calls where possible. The replay guard correctly rejected the inconsistent fixture.

When checking whether Search failed to find an entry, inspect all earlier identity-tool deliveries:
a delta may omit an entry already supplied. In the fresh repair-prevention check both Sara/Loom old
entries were delivered before Search, yet the model added parallel company questions instead.


## 2026-09-14 — Test the decision surface, not only a scripted correct answer

The old source-review candidate could express only new State or Evidence-only. Provider-free tests
that supplied revisions in a separate response.objects section proved admission, but hid that the
mandatory review itself lacked an existing-entry route. Fresh traces demonstrated old entries were
delivered through identity context, yet the model classified recovery as routine or added parallel
company questions. Test an existing target inside the mandatory source review itself, with ordinary
parsing, ownership checks and same-ID persistence. Scripted transition success still does not prove
that a live model will consistently select that target. Replace superseded prompt instructions;
appending correct overrides leaves competing output contracts in the same prompt.


## 2026-09-14 — An expressible revision is not a selected revision

Fresh model calls still chose only new entries after source-review candidates gained exact existing
targets. The old entries were delivered (Sofia via identity, Sara via Search), so transport presence
and scripted same-ID publication do not establish model selection. Also align conditional transport
schema and Python checks: the schema permitted State reason strings, while normalization rejected
them and the rewritten guide omitted the null instruction. The resulting generic missing-fields
error hid that every required State field was actually present. Both failed before semantic repair;
retain the failure rather than claiming a green transition from correct proposed prose.


## 2026-09-14 — Separate declared work, semantic correctness and delivery evidence

Making an existing-entry target expressible did not make fresh models choose it. Require the source
comparison to be stated before proposals, and verify only that declared updates are represented.
This makes the decision inspectable without interpreting every visible entry as mandatory work.
It cannot prove that a no-change explanation is semantically right. Likewise completed client
structured replies prove delivered material, not private model attention or absence of downstream
truncation. Preserve that distinction in diagnosis and test claims.

Harmless explanation strings should not block publication. The exact six failed State candidates
now pass schema and Python checks unchanged, while their choice of new targets remains a separately
failed historical semantic result. Conditional output schemas should encode local shape requirements;
reference authorization and semantic evidence checks still belong to trusted admission.


## 2026-09-14 — Explicit comparison can select the missed live updates

The fresh comparison named six existing changes in the standup, including Evan and Nikhil, and
selected Sara's Done transition and Loom's separate-test clarification in the later batch. Same IDs
and unaffected history persisted. That supplies live evidence beyond scripted target selection;
one sample per case does not prove universal recall or a causal token reduction. Count corrected
identity-tool rejections and investigation citation repair independently of successful State updates.


## 2026-09-15 — A cited source is not an exact per-source change list

The fresh Rook response proposed Priya, Hana and Anchor updates and cited the standup in all three,
but listed only Priya in the standup comparison. The later source correctly listed all three. No
declared update lacked a proposal. Requiring equality between the declared list and all proposals
citing that source conflated comparison bookkeeping with semantic completeness and stopped the
batch before repair. A source can corroborate a combined proposal without being independently
classified as changing every cited answer. Offline adding only the two missing IDs clears this
normalizer boundary, not downstream admission. The earlier advice to verify that declared work is
represented does not justify fatal rejection of additional proposals; keep those cases distinct.

Identity completion also does not establish mention coverage: the allocation's accepted identity
output omitted several named employees. Later State proposals required a directory-basis repair.
Count that cost separately from a timeout or terminal protocol failure. Timed-out CLI calls without
usage receipts make reported token totals incomplete, even when later retries finish. Evidence:
artifacts/rook48-source-comparison-20260915/report.md.


## 2026-09-15 — Test the requirement, not the restrictive implementation

The earlier test named "declared existing answer changes cannot disappear" also required failure
when an update was present but absent from the comparison list. Those are different requirements.
A passing test had institutionalized the avoidable live failure. The replacement removes the
redundant list, preserves actual proposals from the captured failure, permits corroborating sources
to share one proposal, and separately checks unsupported targets/citations and incomplete candidates.
Comparison prose cannot fabricate an update. Presence of prose is not semantic coverage proof.

Retire the obsolete contract from its schema, guide, producer and consumer together. Do not preserve
an unused required field or add a retry just to synchronize data the host can derive. Tests using
scripted new-format envelopes prove transport/admission, not new live-model behavior. Evidence:
artifacts/source-comparison-single-authority-20260915/report.md.


## 2026-09-15 — No repairs can coexist with stale, contradictory State

The single-authority continuation completed all48 records without additional repair or timeout, yet
missed consequential updates. Terminal identity plus final State can finalize against only the
initial company's State: call10 never fetched the newly related employee/project answers. In
contrast, call11 delivered Evan's old blocker and call15 delivered Sara's In Progress answer through
identity deltas, but the model still omitted the former and wrote Done only under the harness.
These are different proof boundaries. Do not attribute every omission to missing retrieval, and do
not infer model attention merely from packet delivery. A correct answer under another Object does
not repair a stale existing answer. Review representation coherence and lifecycle transitions
separately from admissibility, completion, repair counts and raw fact availability. Evidence:
artifacts/rook48-single-authority-resume-20260915/report.md.


## 2026-09-15 — Test whether the model can bypass the read, not just consume it

The previous scripted transition test applied identity before invoking the shared provider; it
proved a correctly selected revision could persist but could not detect a no-change response made
before State exposure. The new test begins with no existing answer in the prompt, submits terminal
identity plus no change, and checks that no semantic output publishes before a corrective review.
The test fails on the preserved old method (one premature completed invocation) and passes on the
repair. Tool-first and true no-change controls prevent equating readiness with mandatory updates.

A nonempty delta followed by empty finish and partial Search updates reconstructs both captured
Evan/Sara answers through the actual MCP transport and a contract-following test consumer. This
rules out loss in those packet fields, not omission in live code-mode projection or model selection.
Retain that proof boundary; do not present a scripted consumer as evidence of model comprehension.
Evidence: artifacts/state-context-readiness-20260915/.


## 2026-09-15 — A successful retry can change the delivery experiment

The frozen Evan case timed out after identity and two Searches. Its successful retry began with
34 owners and61 State answers in the initial prompt, whereas the original attempt began with only
company/Noah State. Same-ID recovery success proves the resulting update and checkpoint recovery,
not success of the original delta-consumption path. Record that changed exposure when interpreting
an optimization or delivery fix. Missing timeout usage also makes aggregate token totals incomplete.

Frozen Anchor/Sara first-call data packets and identity cards exactly matched the failed samples;
the new runs avoided empty finish repetition and selected existing State. Nevertheless, Anchor's
Priya answer and investigations remained unchanged. A project answer recovering the fact does not
establish every affected owner's current progress. Capturing all exported CLI events still did not
expose the intermediate code-mode projection; keep that observability limit explicit. Evidence:
artifacts/state-context-live-20260915/report.md.


## 2026-09-15 — Model projections must retain write authority
The full Rook continuation with concurrent Learning exposed a lost formation_mode field in the reconciliation adapter. Learning-owned entries appeared ordinary to Assimilation, which proposed revision and then close-and-add during repair. Admission correctly rejected both. Carry formation_mode in the model contract and explain the same authority restriction in repair; do not solve this by permitting ordinary writes into learned lineage. A fresh semantic retry must also restore accepted identity from its original prefix, not a post-identity registry snapshot. Evidence: artifacts/rook238-continuation-20260915/formation-repair/.


## 2026-09-15 — Quote containment is not a lexical mention boundary
A quote can uniquely contain a pronoun while substring search also finds that letter inside UI. Check mention boundaries against the original source, including outside the locator quote, so clipping a quote cannot make a word suffix look standalone. Keep quote matching and true repeated occurrences separate; do not solve this by inferring identity or weakening pending-mention retention.


## 2026-09-15 — Budget generated text after host decoration
A schema limit on model text must reserve any mandatory host-added prefix before storage validation. Otherwise a model complying exactly with maxLength can still fail, including in repair. Preserve storage capacity and semantic qualifiers; reduce generated input budget rather than truncate facts after generation.

### 2026-09-15 — Recover delivered Learning separately from stale publication

A known rejected response can be reconstructed and pass repaired reference validation yet still be unsafe to publish after concurrent observed-State changes. Preserve its original delivery and failed transition, use a new snapshot/recovery scope, and prove that the old unresolved target set is covered by completed fresh-context assessments. Do not turn a stale-publication guard into silent success. Rook238 final recovery covered all three unsettled targets in one pass; normal scheduling was not changed.


## 2026-09-15 — Dynamic transport and frozen test checkpoints

An empty initial activated set can also omit its decision capabilities. Test both zero references
and zero initial decision tools, then introduce them through actual MCP and parse the final result
against final authority. Widening only the array length does not fix a schema still gated by the
initial capability list.

Provider-compatible structured output requires an object root; generic JSON Schema validation
accepting root `anyOf` is insufficient provider proof. The State-review terminal now nests the
union under `result`. Exact support inheritance and semantic preservation are separate promises.

A historical database clone must restore command receipts together with the rows those receipts
refer to. Removing later bindings while keeping their idempotency receipts produces replay IDs
that no longer exist. Preserve the failed clone/receipts and repair checkpoint construction, never
weaken runtime replay visibility to accommodate it. Retained source snapshots also need explicit
fixture budgets: large captured batches are not evidence that the production default budget is
wrong. The provider diagnostic classifier must not interpret digits inside timestamps as HTTP
statuses; explicit schema errors take precedence.


## 2026-09-15 — Published exclusions and complete issued context

A correct assessment can lose provenance at publication if its citation selector only includes
positive/counterexample cases. Track all explicitly assessed citations independently of which
cases establish the claim. Recompute archived admission with its frozen policy; silently changing
the selector invalidates historical replay even when the new behavior is semantically better.

Lookup must validate Object handles against the same authorized context actually delivered to
the model, including hydrated State and Search results. Bootstrap-only exposure can reject valid
issued handles. Expected malformed-query rejection must return the actual reason to the model;
generic tool errors impede correction.

Qualification harnesses must select the latest compatible prompt/protocol explicitly and derive
support counts from carried State handles. Preserve failed receipts and recover exact staged tool
results offline when the failure occurred only in harness materialization after model completion.


<!-- Historical local-main notes preserved during the 2026-09-15 merge. -->

## 2026-09-09 — Distinguish known support identity from recovered source content

In the merged-main check, QA already knew the epoch-fence review handle through State support,
but lacked the design alternatives and liveness details. Production Search recovered that content;
the final answer used and cited it. A new Evidence ID is not required to prove useful recovery.
Conversely, absent raw documents do not imply a real gap when State already answers the question.
Compare the full initial model context against returned content and final cited claims. Also
distinguish learned-State availability from explicit use: both learned entries were supplied in
ownership QA, but the answer declared only observed State. Do not infer use from similar wording.


## 2026-09-15 — Test no-change recovery and actual adapter selection

Reusing already-assimilated Evidence activates lineage review. A legacy dispatch exclusion then
selected the old State interface even though the native contract/compiler already supported those
reviews. Prompt-version metadata alone did not establish which interface ran; saved request schema
and tool receipts did. Remove obsolete selectors only after proving required review still enforced.

The corrected live path still proposed no changes to four visible stale answers. Reviewing affected
siblings only after a changed candidate is staged cannot catch this class of omission. Qualification
must include a no-change proposal with a visible stale sibling, and distinguish ordinary no-new-fact
accounting from completed-memory consistency repair. Correct QA from sources does not prove stale
State repaired. Preserve original receipts and measure these gates separately.


## 2026-09-15 — Attribution distinguishes disagreement from stale synthesis

A person-owned entry may summarize other speakers' reports. Do not infer a personal opinion from
its owner or convert current synthesis to dated history just because its backing source is old.
An explicit source correction or same-work progression can supersede a current clause without
asserting that every employee agrees. Differing scope/criteria and unexplained same-source conflicts
remain attributed and unresolved. Lexical review nominations establish none of those judgments.

Review should consider bounded trigger/State pairs even if the first proposal is no-change, but
replay the actual failed empty draft as a separate gate. In captured Rook inputs the source-driven
review nominated three acceptance/assignment omissions; a paraphrased cross-project rollback
dependency ranked below the shortlist. Do not claim complete recovery, expand limits blindly or
tune matching to a gold answer. Distinguish nomination, model judgment and persisted correction.


## 2026-09-15 — Exercise provider setup before a bounded paid qualification

A persisted fixture and visible-context preview do not establish that native reconciliation can
launch. Missing native signal metadata blocked projection before transport; strict JSON round-trip
also failed before provider use. Reconstruct the frozen request through production Bootstrap with
exact-equality validation, and exercise the real adapter to a stub process boundary before charging
the paid-call budget. Preserve failed fixtures rather than rewriting their Evidence. Count actual
transport starts separately from journal semantic-call attempts.

In the bounded perspective test, the first proposal wrongly superseded a same-source count solely
with its newer report. Review exposed old/new basis and the model amended to an unresolved conflict
before publication. Evaluate the persisted version lineage and staged transition, not just final
prose or run completion. This supports the narrow review mechanism, not broad model reliability.


## 2026-09-15 — Separate relationship delivery, review nomination and semantic action

Persisted grounding is ineffective for selection if intermediate State context drops it. Restore only
authorized current links, then test the actual downstream packet, including crowded direct-owner
candidates and exact-ticket controls. Nomination is still not correction: the live Anchor run exposed
the stale clause and completion Evidence together, yet the model acknowledged no change. All State
rows remained unchanged, so compiler loss is not the failure here. Capture public tool-call arguments
in diagnostic harnesses; sanitized progress plus tool results and ephemeral sessions cannot recover
the exact acknowledgment rationale afterward. Do not replace missing evidence with a guessed cause.


## 2026-09-15 — Inspect entry-specific explanations and validate before locking a draft

In an exact frozen replay, the model used the same later-history explanation for seven review items,
including a current answer whose incomplete-status clause contradicted the supplied completion
Evidence. Existing coverage elsewhere does not establish this answer is current. When review narrowed
to that answer, it proposed the correction. This supports a focus hypothesis, not proof that packet
size was the cause. Retain actual tool arguments and distinguish attempted, rejected and accepted
acknowledgments; completion alone obscures that sequence.

An unchanged response Object typo survived candidate-only stage checks. Restaging its correction was
forbidden after draft creation, and the amendment shape could not edit that envelope field. Final
parsing then discarded an otherwise valid correction. Enforce existing issued-owner checks before
locking the envelope; preserve final parser authority. Provider-free captured replay proves this
mechanical fix without another model call. Do not count that as fresh live semantic qualification.


## 2026-09-15 — Verify inherited State support through the actual read contract

A revision's direct basis need not copy its predecessor's citations. For explicit extend revisions,
the authorized State reader follows predecessor lineage and exposes the complete support closure;
corroboration edges serve a different operation. A raw-row union assertion falsely flagged a
successful31+2source correction. Preserve the failed assertion and version the evaluator against
the actual contract; verify old/new support through public reads and unchanged history. Do not
rewrite historical receipts or alter correct storage to satisfy the mistaken assertion.

When source-driven review becomes part of no-change finalization, update scripted app clients as
well as changed-answer tests. Exercise real MCP acknowledgments and retain the assertion that
confirming evidence creates no extra State revision. Provider tests alone do not prove all app
scripted consumers follow the current review contract.

## 2026-09-15 — Separate useful synthesis from historical source recovery

A current-code QA test over an old retained database must first apply current existing migrations
to an isolated clone; code/prompt hashes alone do not establish runtime compatibility. Preserve the
source database and preflight failures. Applying an additive nullable column changes raw-row JSON
fingerprints without changing any previous field value, so distinguish schema effects from mutation.

A mechanically completed answer can correctly decline the main requested fact. In Rook QA, two
Searches missed public S028 and returned a later allocation note; classify exact-source recovery as
failed even though its qualified partial answer and replay succeed. A separate research question
used six newly retrieved cited sources but omitted four real disagreement messages also absent
from its packets. Diagnose selection/delivery separately from a model's failure to preserve a read
fact. Search truncation notices alone do not identify the exact ranking/filter responsible.

A small bootstrap character budget bounds initial raw Evidence, not the complete model input. The
256-character Rook control still received33Object State packets and96entries. Report total tokens
and per-turn context when making efficiency claims. Report: artifacts/rook-demo-qa-20260915/report.md.

## 2026-09-16 — Few State references can exceed accumulated Evidence capacity

In the extensive Rook Learning evaluation, a supported Luis comparison cited seven State versions
whose inherited support union contained71 sources. The64-source publication guard rejected it
after selection and synthesis succeeded. Count full provenance closure when qualifying long-lived
State; neither short prose nor a small State-reference list proves the write is within capacity.
A completed/replayable pass can contain admission_rejected and must not be scored as successful
semantic publication. Preserve lineage while repairing the demonstrated representation boundary.
Evidence: artifacts/learning-extensive-20260916/autonomous-2/basis-capacity.json and attempt.json.

## 2026-09-16 — Separate delivery reuse from question authority

Cross-question material can be deduplicated without widening evidence access: keep a session-local
catalog but issue the full eligible set for each question. Search may add eligibility for a row
already delivered elsewhere, so an empty delta must not mean an empty question. The replay of23
recorded packets reconstructed exact views while reducing tool-response characters35.14%; this
is a transport measurement, not proof of equivalent model behavior or billed-token savings.


## 2026-09-16 — Consolidation must preserve both migration and routing histories

Two valid branch histories need not be prefixes of one merged component order. Preserve original
SQL/checksums and explicitly recognize the known alternate order; don't renumber applied files or
accept arbitrary missing migrations. Test upgrades from each actual prior manifest, plus rejection
of an unrelated gap. Similarly, identity readiness and source grounding readiness must be combined
with AND for both ordinary and exact route claims. Neither guard can release the other.

A clean checkout also exposes hidden test dependencies: saved untracked evaluation receipts and
numbered duplicate source/SQL files can make a previous workspace look more portable than it is.
Separate current integration regressions from preserved legacy qualification/cleanup debt.


## 2026-09-16 — AST edits must respect byte offsets

Python AST column offsets count UTF-8 bytes, while Python string slices count characters.
Response-envelope migration briefly malformed calls containing citation glyphs when these were
mixed. Restored the pre-edit checkpoint, converted each line-local byte offset to a character
position, reran the transformation, then verified full collection and affected behavior checks.
For mechanical edits, preserve a checkpoint and check syntax before interpreting test failures.

## 2026-09-16 — Cleanup counts and portable gates

Count the effective source tree, including new untracked files and relocated modules, against the
baseline Git blobs. A tracked-only diff exaggerates deletions during moves. Report frontend
formatting expansion and migration additions explicitly; archived SQL data and documentation are
not source-code savings.

A current gate should run without the author's ignored artifacts or old Git revisions. Keep frozen
prompt comparisons in the explicit historical suite, retain their assertions, and identify the
required bundle/revision before deep execution. Dynamic PostgreSQL fixture requests need an
explicit marker so the non-database command cannot accidentally acquire a database.

Measure serialized tool responses after their actual transport projection. Canonical receipt JSON
can be larger than delivered material; neither is actual billed-token usage. Preserve unknown
provider usage as unknown and state whether a budget stops an in-flight call or the next call.


## 2026-09-16 — Goal proof and independent failure accounting

A successful Search call is not discovery proof when all returned Evidence was already in the
initial packet. Save the actual first packet and demonstrate an omitted material source before
claiming source discovery. Correct paired baseline answers establish compatibility, not uplift.

Native reviewed-draft terminal output can bypass direct final-output field constraints. Validate
State operation availability and the actual configured allowance before freezing the draft, and
provide exact envelope/field diagnostics. Keep separable Goal rejection independent so invalid
Goal output does not erase valid State.

Independent write-group success needs independent read-side uncertainty. A complete source job and
valid State receipt do not imply its Goal update succeeded. Preserve rejection metadata, authorize
its entire input scope, and surface a qualified warning in selected-Goal reads.

Novelty checks must compare a simultaneously proposed group with preexisting candidates, not require
review of generated sibling IDs unavailable to the model. Exact-question deduplication and later-run
novelty checks still apply. Preserve the failed transaction and prove recovery from its saved proposal.


Native tool reads belong to an attempt even when its final protocol response fails. Recovery must
restore that attempt's saved Search and other read receipts before reconstructing a subsequent
attempt's request digest. Otherwise a successful later response cannot recover after a terminal
receipt interruption. Cover both read-only and writing outcomes with a combined-tool regression.


## 2026-09-16 — Borrowed transactions and parallel Retrieval

Sharing one connection makes a compound write atomic, but repositories that parallelize nested
transactions cannot use that connection concurrently: savepoint exits become out of order. Execute
transactional bootstrap programs on the owning cursor; retain parallel connections for ordinary
read-only Retrieval. Failure injection after binding, publication and route acknowledgement verifies
rollback across the compound command.

## 2026-09-16 — Released answers and asynchronous dependency registration

A final citation list is insufficient authorization provenance: uncited Search results, State
orientation, source descriptors and inquiry working material can influence prose. Preserve the
complete input closure and recheck it on cached release. Exact JSON replay also needs testing:
ContextTrigger's before-validator converted strict JSON tuples into Python lists and broke persisted
release receipts until normalization was corrected.

An exact durable event queue alone does not close a dynamically discovered dependency race. A
change may already be dispatched before a new watch is learned. Record pre-bootstrap database
visibility and catch up newly registered watches, including transactions that allocated IDs early
but committed late. Scope filtering must happen before public staleness changes, not merely before
returning answer text.

Keep original source intent distinct from its transport. The factual clarification channel must be
ineligible as Goal intent support during later assimilation, not only during the immediate HTTP
transaction. Otherwise a correct zero-model submission handler can still permit an unintended
intent change downstream.

## 2026-09-16 — Authorization is not occurrence

The first integrated Goal-gap live run correctly discovered omitted Procurement Evidence and
admitted supporting inquiries, but its answer changed “no launch is approved” into “had not
launched.” Original Evidence about authorization establishes neither occurrence nor nonoccurrence.
Preserve the source's claim type and polarity; separately report an unknown actual outcome. Generic
anti-hallucination guidance did not prevent this error. The failed answer and interrupted next call
remain immutable evidence under artifacts/goal-gap-integrated-20260916-01. A repaired prompt requires
fresh semantic qualification; a rendered-instruction test alone cannot establish answer quality.
Evaluation must inspect an intermediate answer before spending calls on its downstream scenario.

## 2026-09-16 — Reviewed native drafts must be terminally representable

The second integrated attempt produced the valid `result/reviewed_draft` terminal receipt, yet its
settled draft had `investigation_assessment` while opening new inquiries was disabled. The strict
final parser correctly rejected that extra field. Validate capability-dependent draft shape before
returning a settled receipt so the model can correct it in the same conversation. Do not mistake the
outer reviewed-draft wrapper for the error, add aliases, discard fields, or broaden write authority.
Native dynamic inquiry schemas must also recognize the actual issued `ih_` handles; ordinary Object
and Evidence handle prefixes are not interchangeable with Investigation handles.

## 2026-09-16 — Terminal identity repair must restart unpublished State review

A settled private State draft is not published State. If terminal identity admission rejects it,
the exceptional repair must receive the expanded reviewed proposal, not merely the draft digest,
and start a fresh review against current context. Otherwise the old draft can reject a valid
corrected envelope or retain stale acknowledgements. Reset the existing session's private core so
bound tool callbacks remain valid; never reset accepted identity prefixes or weaken comparison
requirements. Preserve failed-run receipts and carry their cost into the same finite campaign.

Native source compatibility must include application-created Evidence as well as connector inputs.
API create/read/replay checks alone missed a declaration that could be retrieved but could not enter
the next native State packet. Test the producer-to-Search-to-reconciliation seam, including human
clarification and historical exact replay, before treating an external-write API as fully integrated.


## 2026-09-16 — Versioned metadata must survive compact views and scheduling

A correct typed State record is insufficient: the compact provider renderer can still omit its
assessment, and pending-work normalization can drop a valid maintenance proposal before admission.
The capability change checks both native/compact read views and a later confidence-only revision
through the real worker. Test the changed behavior through each handoff, preserving mandatory-work
priority and evidence authority. Version bumps also require the matching SQL version constraint
and default runtime configuration; focused checks caught both omissions before any paid run.
Proof: [localized capability report](../reports/localized-capability-state-20260916.md).


### 2026-09-16 — A CLI invocation limit is not a transport-attempt or token ceiling

The capped capability probe made one CLI invocation, but Codex retried a disconnected stream
internally before the deadline. No completed turn meant no reported token usage. Keep invocation
counts, observed stream retries and reported tokens distinct; null usage is unknown, never zero.
A wrapper's no-retry policy does not disable provider-internal retries. Preserve the failed
attempt and establish retry accounting before another campaign. Evidence:
[capability adversarial report](../reports/capability-adversarial-20260916.md).


### 2026-09-16 — Verify transport changes without changing the semantic experiment

Four unchanged capability probes completed with per-process provider WebSockets disabled and
HTTP/stream retries zero after a failed WebSocket attempt. Preserve the old failure, freeze prompts
and expectations, and report this as a successful workaround rather than proof of network causality.
Observed CLI input near 14,000 tokens exceeded an estimate from application prompt bytes; retain
actual reported usage and resume only unrun cases when a budget stops execution. Never call a
post-response token threshold an exact in-flight spend ceiling.
Evidence: [capability follow-up](../reports/capability-adversarial-20260916.md).


### 2026-09-16 — Scripted ownership can conceal an ambiguous source subject

The capability control assumed that textual deployment channel C1 belonged to the source-bound
Slack channel launches. Live assimilation correctly required evidence for that relationship and
opened an inquiry instead of inventing ownership. Therefore no observed State reached Learning.
Fixtures must establish subject identity in original source material, while preserving real binding
and discovery. A passing scripted lifecycle is not attribution proof. Keep early phase gates so a
missing capability stops before unrelated downstream spending.
Evidence: [full-flow attempt](../reports/capability-full-flow-20260916.md).


### 2026-09-16 — A batch limit does not isolate future Evidence

Importing positive and contrary observations together under FrozenClock assigns equal route times;
the planner's event-ID tie-breaker can put corrections in the first batches. Even ordering those
batches would leave all corrections searchable. To prove a before/after response, keep later Evidence
out of the database until the earlier answer/replay checkpoint, then use a separate source import
and plan. Assert phase membership before spending tokens. The old scripted model concealed this
because it supplied the expected revision regardless of the actual first-phase contents.
Evidence: [capability phase audit](../reports/capability-full-flow-20260916.md).


### 2026-09-16 — A correct recommendation type is not a semantic quality gate

The first two Next screens proposed useful discovery but encoded it as Action, even after stronger
plain-text guidance. Defining purpose directly in the tagged schema, and stating that a Question is
a read-only proposal rather than an Investigation write, produced the correct Question branch.
Do not replace semantic reasoning with verb-based classification or silently relabel failed output.

That same answer converted “no launch is recorded” into “no launch occurred.” Citation release and
an expected type did not prove this inference. Preserve the original receipt and add a separate
semantic adjudication. Review source wording and consequential uncertainty before claiming the core
quality gate has passed or expanding around a narrow result. The later prompt correction still needs
its own bounded live proof; do not attribute v3 receipts to v4. This campaign's six-call allowance
was exhausted, so no corrective paid rerun was made. See the
[report](../reports/goal-gap-next-20260916.md) and its immutable evidence links.

### 2026-09-17 — One assessment narrative and durable historical authority

The outcome live screen returned sound structured observation limits but overstated them in a
second free-form narrative. Render the one admitted assessment instead of maintaining two public
versions of its meaning. Keep original raw failures and prove the final projection through actual
release replay; type acceptance alone remains insufficient semantic evidence.

A historical receipt must preserve original mappings while checking present access. An unrelated
entitlement-generation advance should not erase all prior experience; skipping current canonical
input authorization would be equally wrong. The outcome path now tests both unrelated change and
revocation of an uncited input. A publication transaction must not call a second connection that
waits on its own held advisory lock. Reuse the existing fence and perform prerequisite reads first.

### 2026-09-17 — Qualification clocks must match worker lease semantics

A future frozen scenario clock made a live-wall-clock identity worker's lease already expired to
its store. Keep synthetic phases coherently historical when exercising the real worker; do not
weaken production lease fencing to accommodate a fixture. Preserve failed fixture receipts.
Scripted mechanics cannot prove model classification: the live Next mislabeled an inquiry as a
Goal despite valid structure, so semantic review remains a separate merge gate.

### 2026-09-17 — Receipt acknowledgement is not successful State publication

Source outbox acknowledgement includes terminal failures. Qualification must inspect batch status
and the relevant canonical receipt, not infer success from delivery acknowledgement or a reviewed
model draft. Also check source publication timestamps on application-authored human reports:
recorded_at alone does not satisfy State admission's source-time ordering for revisions.

### 2026-09-17 — Exercise post-resolution history and schema generation

A valid native review can still fail canonical admission. A retained live inquiry-only repair
revealed that merely rendering its prompt missed a schema-generation crash caused by unrelated
Goal tools. Test the actual provider schema/parser for reduced repair contexts. Also exercise
historical feedback after an inquiry resolves: strict current-open equality is a freshness check,
not a historical access check. Preserve current Evidence/compartment authorization in both paths.

### 2026-09-19 — Classify user intent before appending trusted orientation

Internal context can contain the same trigger words used by a user-intent classifier. Goal reading
appended history and Search guidance to the question before the runtime decided whether Search must
be the first action, so every Goal question looked historical. The released answers could still be
correct while the model spent a required Search on an irrelevant protocol question. Keep the raw
user request distinct from trusted orientation and classify only that request; then inspect tool
receipts as well as final prose during live qualification.

Evidence: [frontend live-model matrix](../reports/frontend-live-model-matrix-qualification-20260919.md)
and `test_goal_orientation_guidance_does_not_force_irrelevant_evidence_search`.


## 2026-09-30 — Test representation boundaries before paid qualification

Function-level repair tests missed a provider wrapper swallowing precise exceptions
and returning the same sentinel as an explicit request to redo the batch. Test the
actual wrapper and its durable retry/restart path: invalid edits must preserve the
original proposal and targets. Similarly, a call counter cannot enforce stop-on-repair
inside one provider session. A real local MCP client/subprocess test must prove that
no rejection response reaches the client before termination. Cover every active
rejection shape, including `settled:false`.

Context compression needs independent reconstruction tests plus all active prompt
consumers. Native-path tests alone missed ordinary reconciliation's merge guidance.
Payload size and host/tool intervals measure mechanics; they do not establish model
understanding, nor does a different live batch prove a controlled speedup.


## 2026-10-01 — Test reading through projection, recovery and admission

A complete Evidence row may be an incomplete parent document. Testing range arithmetic or
hydration alone misses two boundaries: whether the model sees the new record and whether
final admission recognizes a full read that previously existed only as a preview. Exercise
split documents and later-batch neighbors through those boundaries, then recovery and exact
route publication. Capture the tool request at the server before SDK validation/handler
execution; provider-completed events cannot preserve a request when qualification deliberately
kills the provider before its tool response. Correlate private request and terminal records
and verify all rejection shapes count once.

## 2026-10-01 — Read-only preview and publication need one expiry policy

A catalog can change without concurrent writes when preview filters projected expiration
and a later read checks persisted status alone. Test a physically open but logically expired
row across initial catalog, tool lookup and canonical admission. Reuse the transaction-checked
preparation at final publication rather than paying for a second expiration projection.

A read-only preparation optimization must move every former side effect to final publication,
not merely copy its receipt field. Catalog/admission tests must reach the canonical writer:
read agreement alone missed an expiration that was reported but never persisted.

## 2026-10-01 — Navigation needs ordinary read semantics

Correct section metadata and an explicit continuation tool did not prevent another positive
past-EOF request. Treat harmless exhaustion as data, with no read credit, rather than a batch
failure. Test the real MCP stop policy as well as helper behavior; preserve exact requests so
future failures do not require reconstructing missing diagnostics from provider internals.

## 2026-10-01 — Test recovery with reads scoped to tentative identities

A successful normal publication does not prove restart safety. A Goal receipt can name an Object
created only inside a rolled-back identity preview; restoring that receipt before reconstructing the
same tentative plan falsely reports changed access. The injected post-State-write failure caught
this before the live qualification. Keep receipt verification strict and fix the reconstruction order.

## 2026-10-01 — ID simplification needs producer-and-consumer coverage

Learning short references did not simplify assimilation's separate native interface. A document
navigation tool reused opaque Evidence handles and V43 stopped on an invented one. Cover the full
conversation at the provider boundary, including Search identity support maps, reference-bearing
dictionary keys, pagination and scalar local repair edits. Check exact roundtrip of saved successful
payloads and real MCP/database recovery; a prompt-only substitution is insufficient. The broad
provider run also found two stale tests still expecting an older generic parser error; update those
assertions to the existing field-specific diagnostic without changing the parser.

## 2026-10-01 — Exercise limits through persistence and restart

Changing the native Goal lookup guard alone left literal eight-receipt limits in journal
persistence and request deserialization. A ten-query real MCP/database publication/recovery test
caught the journal rejection before any live call; a consumer scan found the request validator.
When changing a budget, cross it through serialization, durable writes and recovered finalization,
not only the tool handler. Report a batch-width limit separately from shared call allowance.

## 2026-10-01 — A rejection test can pass while the interaction fails

The existing Goal cursor test expected a mismatched repeated filter to reject. That proved scope
safety but accepted the avoidable model round-trip as correct behavior. A cursor already names the
saved scope: move repeated bookkeeping to the host and require the same mistaken request pattern
to succeed at the original scope. Test realistic interleaving, durable replay and access revocation
through MCP/database boundaries before a paid call. Record whether saved traces are replayed with
fixture reference remapping; do not label that original-company semantic replay or live quality proof.

## 2026-10-01 — A hard stop can turn an expected limit into a full retry

A returned `remaining_search_rounds: 0` did not prevent a further model tool
request after truncated Search results. Killing the provider at that known
allowance boundary discarded the in-progress first call. Keep real host defects
and malformed requests fail-closed, but return a safe terminal result for an
exhausted optional read so the model can finish with issued context. Test this
across the process/MCP boundary, not just a direct handler call.

## 2026-10-01 — Qualify recovery wiring, not just the adapter

A passing embedding adapter does not prove worker budgets count retries. A passing
patcher does not prove the worker can preserve the repair input or restart safely.
Exercise the actual wrapper with fake inference and real disposable PostgreSQL,
including constructor failures and process exits. Detect historical PID reuse by
process identity instead of treating every live numeric PID as a running worker.
Keep timed local patch replay distinct from full admission and live latency.

## 2026-10-01 — Matching hashes cannot prove a complete deployment inventory

V62's source/destination hash equality passed while both inventories excluded
required non-code resources. Worker tests inside a checkout do not exercise
frozen-package completeness. Include package data and run the actual resource
consumers from the copied tree in a fresh process before database clone or live
inference; deliberately omitted-resource regressions must fail that check.

## 2026-10-01 — Audit nested limits after removing a tool batch limit

Removing the eight-query Goal tool cap did not remove a separate eight-Object
limit inside each query. A valid larger Object scope still stopped a live
batch. When changing a cardinality rule, trace nested schema, parser and host
limits through the real producer-to-consumer path, and retain only limits that
protect output, authority or concrete resource use.
