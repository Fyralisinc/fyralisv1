# Engineering learnings

This is the curated record of reusable lessons established by implementation and testing. It is not
an activity log. Add or revise an entry only when evidence changes what future work should do.

## LRN-20261104-219 — A named MCP tool does not prove a stable semantic contract

A provider can document a tool's purpose while explicitly withholding stable input/output schemas.
Creating a plausible fixture envelope in that gap would turn Fyralis-owned assumptions into false
provider facts and make later live integration appear safer than it is.

Future guardrail: when official documentation proves names and capabilities but not exact schemas,
pin the live-discovered profile, execute only externally approved bounded calls, custody exact
results and keep them opaque. The exact allowlist is authority; tool annotations are only defense
in depth. Add source semantics only after an authorized live qualification
records the schema and proves identity, access and lifecycle behavior. Provider content must never
establish the OAuth principal or organization.

Evidence: the Ashby Open Beta custody boundary and its explicit `custodied_unmapped`, user-scoped,
inventory-incomplete and lifecycle-incomplete contracts.

## LRN-20261102-168 — Preserve provider bytes before native adapters assign meaning

A native client response and its normalized message are different records. Message semantics must
remain stable when transport-only TDLib fields change, while custody must still retain the exact
reply or selected update that justified the translation. Storing only the adapter result would make
later parser corrections and provider disputes unverifiable.

Future guardrail: every native connector adapter must retain exact bounded provider bytes with a
verified digest before semantic translation. Volatile native bytes belong to custody lineage, not
the stable content/relationship revision. Filtering must occur at the authorized source coordinate:
Telegram discards unselected-dialog updates before either native custody or semantic projection.

Evidence: `TelegramTDLibNativeResponseV1`, the `telegram-selected-native-page-v2` replay path and
the TDLib adapter normalization/lifecycle regressions.

## LRN-20261104-215 — Read-only search is not a complete source inventory

A provider-maintained MCP tool can be safe to call yet still be the wrong authority for lifecycle.
Grafana's folder search does not expose the exact bounded pagination contract already required by
the native connector, while read-only mode still permits some datasource queries.

Future guardrail: qualify MCP capabilities one operation at a time. Use direct selected-resource
reads where identity is already trusted; keep native inventory/lifecycle when search cannot prove
completeness; and distinguish write-disabled from query-disabled operation. Familiar transport must
not silently broaden execution authority or turn absence from search into deletion evidence.

Evidence: the Grafana four-tool MCP authority and provider-free rejection/saturation tests.

## LRN-20261104-220 — Access-gated catalogs are not provider-free schemas

A provider can publicly announce an official MCP server and capability families while exposing the
exact tool catalog only after customer authentication. Capability marketing, deprecated API shapes
and third-party observations are not enough to manufacture an executable source DTO.

Future guardrail: when exact live tools are unavailable, implement only the trusted authority,
selected-profile, bounded call, custody and replay controls that Fyralis owns. Keep results opaque
and explicitly pending schema qualification. Add semantic mapping only from an authorized exact
catalog/result capture, never from guessed names or examples from a different transport.

Evidence: the HiBob opaque qualification/custody boundary and its selected-profile/replay tests.

## LRN-20261104-216 — One product source may require several MCP service authorities

Google publishes People, Drive, Docs and Sheets as separate MCP services. Treating the Drive server
as if it also proved principal identity or native document structure would erase endpoint and schema
authority; treating the four services as separate Fyralis sources would split one Drive installation
and its selected-root fence.

Future guardrail: compose service-specific MCP authorities only inside the owning source package,
bind every one to the same tenant/source/install generation, verify the principal first and retain
the native source authority for inventory and lifecycle. Do not admit search merely because the
provider offers it; exact selected-resource reads require trusted identity and MIME authority.

Evidence: `GoogleDriveMcpInstallationAuthorityV1` and its provider-free four-service tests.
## LRN-20261104-217 — Authenticated-resource MCP may not expose its own principal

An MCP server can authorize access to a mailbox while exposing no read tool that independently
identifies the authenticated account. Sender, recipient and body content are not proof of the
credential subject, and treating them as identity would allow content to choose authority.

Future guardrail: when a source MCP catalog lacks a principal tool, bind an independently verified
OAuth subject to immutable installation authority before acquisition. Never infer the principal
from source content. Keep live activation closed unless onboarding can prove the subject and a live
qualification confirms that binding survives credential rotation and permission change.

Evidence: `GmailMcpInstallationAuthorityV1` and its provider-free mailbox/principal fencing tests.

## LRN-20261104-218 — A matching thread does not authorize every message in it

Gmail thread search can return the whole conversation when only one message matches a query or
label criterion. Hydrating every message in that thread would silently widen a message-level source
selection even though every provider call is read-only.

Future guardrail: never translate a container-level search match into child-resource authority.
Either obtain a trusted per-child match fact or reject the filtered path and use a source mechanism
whose selection semantics are complete. Recheck current authority around every provider call and
custody so later narrowing stops acquisition rather than merely affecting the next cycle.

Evidence: Gmail MCP filtered-thread rejection and mid-run disable/generation/scope-change tests.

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

## LRN-20260902-307 — Canonicalization must precede uniqueness and trusted serialization

Container coercion can preserve canonically equivalent Unicode values until wire normalization,
then collapse them and break serialize/decode/serialize identity. Copied or constructed Pydantic
models can also bypass their initial validation.

Future guardrail: normalize before uniqueness checks, reject post-normalization collisions,
revalidate the exact public model at serialization, and test round-trip identity from immutable
bytes.

## LRN-20260902-308 — Import policy must resolve Python import semantics before enforcement

A scanner over only literal AST module names misses relative imports, root re-exports, split
`from` imports, constant dynamic imports, and forbidden imports in root modules.

Future guardrail: resolve imports to effective modules, apply global donor checks before owner
early exits, and keep negative fixtures for every supported import form.

## LRN-20260903-309 — A digest cannot prove the absence of its own collision

Comparing a command ID with a command-basis digest is not independent collision evidence when both
are produced by the same hash. Equal hashes can still hide different structured inputs, while an
unverified command ID can make one logical basis appear to be a distinct command.

Future guardrail: retain and compare the exact typed command basis before comparing payload digests,
and validate every stored fingerprint's command ID against that basis. Use the candidate digest only
after exact command identity is established; durable storage of those values belongs to the owning
receipt PR.

## LRN-20260903-310 — A maintained immutable base-image pin is not a security qualification

An exact current official image can still fail the release's declared vulnerability policy. Under
one valid, fresh, pinned Grype database, both maintained Python 3.12.14 Debian slim variants carried
fixed or unfixed High/Critical matches; Trixie reduced the count relative to Bookworm but did not
make the gate green.

Future guardrail: pin provenance and scan the actual final SBOM with the exact release policy. A
lower-count base is a risk reduction, not a qualification. Fail closed until a compliant constraint
exists or a named owner approves evidence-backed, labelled, expiring exceptions; never silently
weaken the scanner or call a blocked candidate releasable.

## LRN-20260903-311 — Migration qualification must prove capabilities, not only a server major

The existing migration chain targets PostgreSQL 16 but also executes `CREATE EXTENSION vector`.
A vanilla PostgreSQL 16 image therefore cannot prove the complete chain under a dedicated
non-superuser migrator merely because its major version matches.

Future guardrail: inventory required extensions and privilege transitions from the actual immutable
migration bytes, provision privileged prerequisites separately, query the running server and
extension versions, then replay the complete chain under the intended migration identity. Image
tags and declared major versions are inputs, not proof of database capability.

## LRN-20260903-312 — Probe the named database, not only the accepting server

`pg_isready` can return success while PostgreSQL is accepting connections but an initialization
script has not yet created the requested database. The first clean Azure Linux candidate therefore
crossed the readiness loop and failed its next `psql` command with a missing database even though
the database container itself was healthy.

Future guardrail: readiness for database-scoped proof must execute a harmless query over the
intended transport against the exact database and identity that the next step needs. Server/socket
readiness alone cannot establish database, schema, extension, or privilege readiness.

## LRN-20260903-313 — Prefer a purpose-built minimal runtime over pruning a general base

Switching from Debian slim to Alpine removed most findings but left three High findings on CPython
itself. A vendor-maintained general Azure Linux Python base represented the same 3.12.14 runtime
with its backport metadata; its only final-like findings came from unused packaging tools. Removing
those RPMs offline produced a zero-match SBOM, but retained a shell and package manager. Final
review found a matching Azure Linux distroless Python image with the same runtime, no shell or
package manager, and none of the three packaging tools.

Future guardrail: compare exact final images, respect vendor package/advisory identity, and prefer a
vendor-supported minimal runtime when it meets the exact interpreter and ABI contract. If package
removal is still necessary, remove only demonstrably unused packages through the pinned base's
package database. Scan the shipped SBOM; deleting metadata or files merely to blind a scanner is
not remediation.

## LRN-20260903-314 — Retry scanner transport absence without retrying security evidence

A clean, otherwise complete release candidate can reach its pinned vulnerability scanner while a
public database endpoint is temporarily unreachable. Two attempts for the same source revision
failed before Grype emitted JSON: one timed out on Anchore DNS lookups and the next could not reach
the resolved IPv6 endpoints. Treating
that as a vulnerability result would be inaccurate, while accepting an older report or skipping
the scan would make the release gate fail open.

Future guardrail: permit only a small bounded retry when the scanner emits no report at all. The
first emitted output—whether valid, invalid, stale, vulnerable, or accompanied by a nonzero tool
status—must be parsed and judged once under the unchanged policy. Exhausted no-report attempts still
fail the build and cannot produce a manifest.

## LRN-20260903-315 — Helm lint is not a deployment-isolation proof

Pinned Helm lint and a successful template render did not reject overlong/colliding names,
cross-role selector substitution, cross-release Secret references, hidden CRDs, added Pod mutation
annotations, duplicate environment entries, unsafe scaling controls, or a NetworkPolicy selector
that no longer selected its workload. Several were valid YAML and some were accepted by Helm while
silently changing identity or authority.

Future guardrail: validate the complete rendered resource graph after schema/lint. Bind every
resource, selector, workload identity, external Secret reference, command, probe, label and image to
one release/role catalog; exercise adversarial long release names; reject unapproved resource kinds
and shape extensions; and compare the clean source plus release artifacts again after rendering.
Keep cluster admission, CNI, IAM and database enforcement as separate environment proofs rather than
claiming them from a chart render.

## LRN-20260903-316 — Migration attempts need one identity across execution and network scope

A unique Job name alone does not fence a stale migration Pod, prove which migration bytes ran, or
keep a normal release from accidentally adopting a completed one-shot Job. Likewise, an unsigned
receipt with caller-supplied `passed` fields adds confidence language without adding evidence.

Future guardrail: bind one fresh attempt ID and installed migration-set digest to the Job, Pod,
NetworkPolicy, command assertions, deadline, and all-workloads-off predicate; keep one-shot resources
outside normal release history and make cleanup/retry explicit. Recovery receipts should derive
archive TOC and tool identities from captured bytes, record exact observations, and omit success
assertions they cannot independently derive. Cluster enforcement and production attestation remain
separate gates.

## LRN-20260903-317 — A generation fence must bind the authority-bearing configuration

Checking only an installation-generation integer allowed a caller to reuse the same generation with
a different project allowlist, endpoint, identity, authentication mode, or secret reference. The
old lease/cursor would then appear current even though its acquisition authority had changed.

Future guardrail: persist and compare a canonical digest of every authority-bearing configuration
field with the generation. Permit purely operational enable/disable changes without rotating the
generation, but require a higher generation for any endpoint, identity, scope, authentication,
credential-reference, or acquisition-bound change. Invalidate old leases on rotation and recheck
the digest at both acquisition and checkpoint commit boundaries.

## LRN-20260904-318 — Revalidate receipts returned by infrastructure ports

A successful call is not proof that its receipt describes the requested write. An object adapter
can return the wrong key, digest, or length; a broker adapter can return the wrong stream, key,
digest, partition, or offset. Passing either receipt onward without comparison could advance a
cursor while custody points somewhere else.

Future guardrail: derive request identity locally, compare every authority and content field returned
by each port, bind those receipts into a strict self-validating composite receipt, and revalidate that
composite at the checkpoint boundary. Never use partially constructed contracts merely to obtain
canonical bytes; serialize directly from a complete typed basis.

## LRN-20260904-319 — Bind offset completion to the full confirmed outcome

An offset integer alone cannot prove what was published before it advanced. Multi-output
normalization can fail after its first broker confirmation, and a later retry must reuse that output
while completing the rest. Likewise, accepting a different completed receipt for the same raw broker
position would hide non-determinism or a collision.

Future guardrail: make every output identity stable, validate each returned broker receipt, persist
the complete ordered outcome with the source position, and reject a different outcome at an already
completed position. Publish a recoverable DLQ before committing malformed input, and never place raw
payload bytes or credentials in that DLQ.

## LRN-20260904-320 — Put a cross-layer claim fence in the claiming core's ownership

A first implementation made Evidence claim SQL read the ingestion work table directly. Although no
Python import violated the architecture checker, the database edge reversed the specified
`ingestion -> evidence` dependency and would have made every Evidence claimant depend on an adapter
schema. It also confused immutable custody with mutable semantic progress.

Future guardrail: keep the fail-closed eligibility projection beside the route and claim API that
enforces it. Let the higher ingestion layer create a missing/denied decision while atomically
completing its own handoff, and let later authorized phases promote or revoke that projection. A
duplicate must compare immutable work identity while reading mutable readiness separately; it must
not reset later progress to the initial pending state.

## LRN-20260906-321 — Resume source traversal from durable raw pages, not process memory

A source client can durably finish a history or block page and then stop before discovering or
fetching its child threads/blocks. Resuming only from the provider cursor avoids re-fetching the
page, but it also loses the in-memory child queue and silently skips descendants.

Future guardrail: verify and stream completed raw pages one at a time to reconstruct child work on
every restart; never materialize a corpus-sized page tuple merely to rebuild traversal state. Fence
the capture root to the exact tenant, source, installation generation and authority-bearing
configuration digest. Count HTTP retry attempts—not just logical reads—against the hard request
budget, and advance a cursor only after both raw bytes and its content-free receipt are durable.

## LRN-20260906-322 — Seal acquisition completeness before deterministic normalization

Content-addressed raw objects and durable per-resource checkpoints prove individual writes, but they
do not prove that the selected capture is complete. Letting a normalizer enumerate whatever receipts
happen to exist can silently turn an interrupted acquisition into an apparently valid corpus.

Future guardrail: seal the exact authority, expected completed resources, ordered receipt digests and
raw-object digests before normalization. Make normalized semantic conflict detection independent of
raw-lineage volatility, while the final replay manifest separately pins the exact wire bytes and raw
provenance. Preserve provider document order explicitly; a complete set of blocks in breadth-first
order is not the same document structure as depth-first source order.

## LRN-20260906-323 — Measure canonical import connection cost before a large trial

The correct first importer reused the sole Evidence and Object writers but invoked them sequentially.
Its 200-message PostgreSQL assay took 26.87 seconds: safe and replayable, but too slow to call a
multi-year company import smooth. The cost was exposed only because the gate measured a bounded
corpus rather than extrapolating from unit tests.

Future guardrail: retain authoritative per-record writers and deterministic commands, but use a
small, explicit worker bound when records are independent. Keep task submission bounded in memory,
consume results in deterministic input order, register shared source/container identities before
parallel work, and prove interruption/replay plus exact post-import binding/route coverage. Report
trigger-only token estimates as trigger-only; Retrieval/context overhead needs its own pre-model
receipt before any paid call.

## LRN-20260906-324 — A typed receipt is not a sealed stage handoff

Parsing a strict, content-free receipt proves its shape but not that it is the exact output accepted
from the preceding stage. A locally modified file can remain perfectly valid. For a resumable
operator pipeline, require the operator to carry forward the prior file's SHA-256, verify the raw
bytes before parsing, and commit that digest into the next receipt. Keep the preflight read-only so
a rejected digest cannot claim or mutate work.

## LRN-20260906-325 — A provider-free model fake does not make Think computationally free

A local `no_change` response avoids token spend, but the real workflow still claims fixed batches,
hydrates authorized Evidence, builds Retrieval context, renders prompts, journals semantic runs and
publishes routes. On a multi-thousand-Evidence corpus, that database and prompt-construction work can
take much longer than capture or preflight and can reveal a live cost ceiling far above the expected
one-call-per-batch path.

Future guardrail: run the complete provider-free workflow before paid Think, measure every stage,
and treat the preflight's search/repair call ceiling—not the happy-path batch count—as the maximum
financial exposure. Require an explicit data-egress acknowledgment and exact repetition of that
derived ceiling before either a partial or complete frozen-plan drain; do not impose a hidden
trial-only volume cap after the owner deliberately selects complete product-like execution.

## LRN-20260906-326 — Canonicalize provider UUID spelling at the authority boundary

A live Notion page read returned the same UUID selected from the web URL, but the URL used 32 compact
hexadecimal characters while the API returned the canonical hyphenated spelling. Exact raw-string
comparison rejected the authorized page even though the underlying identifier was equal.

Future guardrail: canonicalize UUID-shaped allowlist values before configuration digests, provider
requests, custody resource IDs and equality checks. Collapse equivalent spellings to one authority
entry, while preserving exact non-UUID identifiers when a provider contract permits them. Rotate
the installation generation and use fresh custody after changing authority normalization; never
reinterpret a partially captured generation in place.

## LRN-20260906-327 — Preflight the complete mandatory Retrieval cost, not Evidence text alone

A fixed batch of large document sections can fit a content-only estimate while exceeding
Retrieval's mandatory bootstrap budget after source locators, source descriptors and bound Objects
are included. The worker then terminalizes the batch before a model call even though the earlier
cost receipt appeared green.

Future guardrail: calculate the same mandatory cost components that Retrieval enforces for every
frozen batch and reject the plan before writing a preflight receipt or claiming a route. Record that
exact content-free cost per batch. Prove deterministic import replay before Think publishes any
route, because a strict importer should not pretend that a post-Think corpus is still wholly
pending. Keep paid execution on an explicitly bounded cohort unless the owner explicitly accepts
complete execution after reviewing the exact full-plan ceiling; a successful local no-change call
says nothing about the affordability of a full drain.

## LRN-20260906-328 — Prove catalog grounding on a span independent of trusted source context

A synthetic catalog Object used the same label as the trusted source-container title. Import
correctly reserved that title span for the exact provider reference and produced zero catalog
bindings, even though the Object itself existed. Object count alone therefore did not prove that
curated entity grounding operated on Evidence body text.

Future guardrail: include at least one unambiguous catalog phrase in an independent content span and
assert the resolver-specific binding count, not merely registered Objects or total bindings. Keep
source-container and actor context spans reserved so catalog matching cannot overwrite or
double-claim trusted source authority. Measure first import and exact replay with representative
binding multiplicity because safe idempotent revalidation still has material database cost.

## LRN-20260906-329 — JSON key sorting does not canonicalize unordered field values

The private trial writer sorted JSON object keys but serialized a `frozenset` allowlist through
Pydantic as a list whose order followed the process's set iteration. Equal source authority could
therefore produce different protected-file bytes across processes and trip the intentional
collision fence.

Future guardrail: canonical serialization must normalize every unordered collection before JSON
encoding; `sort_keys` covers mappings only. Prefer field-owned normalization where list order has
domain meaning elsewhere, and assert exact serialized order for authority allowlists.

## LRN-20260906-330 — Discovery scope and durable custody scope are different

An onboarding UI needs a provider-visible inventory so a human can choose resources. Reusing that
broad inventory as a durable capture input would store metadata for unselected private channels and
DMs even though message history remained allowlisted.

Future guardrail: after selection, reacquire and persist metadata by exact selected resource ID when
the discovery inventory contains sensitive unselected resources. Bind the selected resource kind
into configuration authority, reject kind drift before content reads, and retain broad inventory
only in the short-lived protected onboarding session.

## LRN-20260906-331 — Concurrency needs one shared request-start schedule

Bounded worker counts control in-flight work but do not prevent every worker from starting a
provider request at once. Reactive `429` handling alone can therefore create an avoidable burst and
then make all workers retry together.

Future guardrail: place one monotonic request-start schedule beneath all workers and retry attempts
for a provider connection. Keep provider `Retry-After` authoritative, bind every nondefault pace to
capture authority, and qualify the chosen interval against the live provider rather than treating a
provider-free clock test as a throughput claim.

## LRN-20260906-332 — A Notion allowlisted root is also an observation boundary

Allowlisting a parent page does not produce one observation for each child page. The recursive
normalizer correctly aggregates the complete descendant tree into the one approved root
observation and treats child-page marker blocks as unsupported structure. That is useful hierarchy
behavior but can create an oversized Evidence/Think unit when a load generator nests many large
documents beneath one parent.

Future guardrail: use the parent only as the human sharing boundary. Discover and capture each
intended document page as an independent allowlisted root when downstream document identity and
batching require independent observations. Prove the canary's observation count and prompt cost
before generating a large corpus.

## LRN-20260906-333 — Validate controller result shape before claiming a batch

The trial preflight contract allowed assimilation batch size one, but the workflow intentionally
uses its scalar compatibility result at that size while the scripted controller requires a plural
fixed-count result. The controller detected the mismatch only after the worker had published one
route, so it emitted no receipt for a real side effect.

Future guardrail: a bounded controller must reject unsupported batch-policy/result combinations
before composing or claiming work. Until that contract is repaired, trial source rehearsals must
use a proven fixed-count size greater than one and preserve any size-one failure database rather
than retrying it.

## LRN-20260906-334 — File permissions are not encryption at rest

A mode-0600 token file blocks other ordinary local users but still leaves bearer credentials in
plaintext for backups, filesystem snapshots, operator mistakes and later file copying. Requiring the
operator to copy those values into environment variables also creates an avoidable second handling
step.

Future guardrail: interactive/local handoffs must accept provider secrets only through hidden input,
persist restart credentials only through an authenticated encryption tool or approved managed secret
store, and let the runtime resolve references directly. Keep the encryption key/passphrase outside
the persisted artifact and prove token absence, wrong-key failure, restrictive modes and redacted
diagnostics.

## LRN-20260906-335 — A tested export reader is not an operational fallback until it is composed

The Slack export reader already enforced channel allowlists, symlink rejection and sealed raw
custody, but no operator command connected it to normalized spool production. A company facing a
restrictive Slack history tier would still have been blocked despite the component test.

Future guardrail: every declared fallback in an operator plan needs an executable entry point and an
end-to-end contract test through the same next-stage artifact. Keep export/API authority distinct,
require fresh custody when switching, and report missing private/DM coverage rather than treating a
standard export as complete workspace history.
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

## LRN-20260906-MCP-01 — Dynamic tool results need structural transport and trusted membership

An in-session tool can issue opaque handles after a provider response schema is fixed, so a static
enum cannot be both complete and safe. Validate the token shape at the transport boundary, rebuild
the final turn from post-tool state, and let trusted exposure/admission prove that each handle was
actually issued under the active tenant, principal and snapshot. This preserves fail-closed
authority without restarting the reasoning process.

Deterministic recovery has the same separation: journal ordered canonical identities and result
metadata, then hydrate immutable content under the original authority. Re-running ranking is not
replay, while duplicating raw Evidence in an operational journal needlessly widens its security
boundary.

## LRN-20260906-MCP-02 — Live fixtures must not place durable effects after their retrieval snapshot

A fixed synthetic clock can be deterministic yet invalid for a live harness. When that clock is
later than the real retrieval snapshot, an earlier loop's durable State is invisible to a later
bootstrap even though the write-precondition query can observe it, producing a misleading
concurrency conflict.

Capture one run-start instant and keep all fixture source times and durable-store times at or before
that boundary. Then prove the intended cross-loop lifecycle provider-free: observe the prior entry,
revise its stable identity, and replay without model or retrieval work. Call-count assertions alone
are also insufficient for chained Search; each later call must expose genuinely new handles.

## LRN-20260906-MCP-03 — A chained query must not accidentally intersect both hop Objects

The deterministic compiler treats every resolved Object name in a question as a hard constraint.
After a bridge record reveals a dependency Object, repeating both the origin and dependency names in
the next question can legitimately retrieve only the bridge again. That is zero chained progress,
even when the prose asks for the dependency's governing record.

For an explicit two-hop assay, make each call test one hop: query the origin for its dependency,
then query only the newly revealed Object for its governing fact. Require a positive new-result
count and new handles on the second call; a second invocation alone proves lifetime, not expansion.

## LRN-20260908-INGESTION-01 — Bind reviewed scope to the identity input used for discovery

A token-free resource inventory still needs to prove that later configuration uses the same
credential identity that produced it. Persisting no identity commitment lets an operator
accidentally substitute another account email after reviewing scope; persisting the email itself
unnecessarily repeats account data in discovery output.

Commit a deterministic digest of the exact account email in the protected inventory, verify it
when building the disabled installation, and retain the provider-returned immutable account ID for
capture-time verification. This catches handoff mistakes without treating the email as canonical
actor identity or placing it in logs and diagnostics.

## LRN-20260908-INGESTION-02 — Reauthenticate a resumed capture without rewriting identity custody

A provider identity response can change harmless presentation fields while its immutable account
ID remains stable. Treating the complete raw identity response as a page that must be byte-identical
on every resume can strand an otherwise valid capture. Reauthenticate against the configured stable
ID on each run, but once the identity receipt is durable, do not rewrite it. Bind the configured
authority and acquisition bounds separately, and verify the complete seal before returning replay
success. This preserves raw history and detects authority drift without making volatile display
metadata part of restart identity.

## LRN-20260908-INGESTION-03 — Replay identity must not include mutable provider presentation

Exact source references can identify one Project, issue or actor while keys and display names still
change. Using those mutable labels in an idempotent Object-registration request makes a legitimate
rename collide with the earlier command receipt even though the native identity is unchanged.

Build deterministic registration commands and canonical names from the trusted tenant, source
instance, native namespace and immutable native ID. Preserve current provider labels in Evidence
content for model context, and resolve that content through the exact native reference. Process
snapshot revisions in stable source-item/revision order so deterministic file ordering cannot turn
a valid older revision into an unrouted historical arrival.

## LRN-20260908-INGESTION-04 — Readiness must prove every required identity commitment

A generic “some resolved binding exists” check is insufficient when one source record carries more
than one mandatory identity. Jira issue and comment Evidence needs both its Project boundary and its
issue subject before Think; an actor binding cannot substitute for either, and a valid binding from
another source instance cannot satisfy the receipt being reviewed.

Scope preflight to the trusted import receipt's source instance and require each source-specific
resolver commitment independently. Keep all resolved Objects available to bootstrap after that
gate, but do not confuse richer context with proof that the mandatory primary identities exist.

## LRN-20260908-INGESTION-05 — Keep Evidence order serial; parallelize only independent grounding

Two revisions of one item carry semantic order, and tenant Evidence sequence also determines stable
downstream batch membership. Even concurrency across different items can therefore change semantic
presentation order. Sort a verified corpus by immutable native item and source revision, append it
serially, then use bounded concurrency only for independent exact-Object bindings. This preserves
current-head, replay and Think ordering while still reducing the separable grounding cost.

## LRN-20260908-INGESTION-06 — Long-source qualification must include exact Think preflight

Transport and persistence success do not prove that a large source item can enter a model batch.
The first full Jira scale run stored and replayed every record, then correctly failed because one
long ADF issue produced 26,464 characters of mandatory context against a 20,000-character default.
Keep this check before route claim and model invocation. A provider-free assay may explicitly use
the already-typed 100,000-character maximum to exercise the rest of the flow, but a live operator
must review the exact frozen context and cost ceiling rather than inherit that choice silently.

## LRN-20260908-INGESTION-07 — Do not manufacture provider identities for a realistic load test

A CSV can make a Jira sandbox look multi-user only by importing or mapping user fields, which can
invite accounts, consume licenses, create invalid identities, or make actor behavior depend on the
importer's migration policy. Omit all user and email fields from bulk trial data. Exercise corpus
size, comment pagination, Unicode, long content, Projects and mutable issues synthetically, then
add one ordinary provider-native comment manually to prove the real account/actor shape before the
live capture. This keeps population safe without mistaking anonymous imported comments for Jira
identity qualification.

## LRN-20260908-INGESTION-08 — Accessible source content can outlive its actor attribution

A real Jira Cloud sandbox returned `author: null` for every CSV-imported comment while returning a
normal account Object for a manually written comment. Treating actor attribution as structurally
mandatory discarded accessible comment meaning and turned a valid provider response into an
assertion failure. Preserve unrestricted content under its exact source, Project and issue
identities; attach a Person only when the provider supplies an immutable actor ID. Never invent an
`Anonymous` identity, and test both absent and present attribution in the same capture.

## LRN-20260916-CODE-INDEX-01 — Qualified names are not unique syntax occurrences

Python overload declarations intentionally repeat one qualified function name. A chunk locator
based only on its structural names therefore collapsed distinct source occurrences and generated
duplicate parent/child and self-neighbor edges, even though symbol IDs already carried exact spans.

Every derived syntax occurrence must include an exact source locator as well as its human-readable
structural path. Parentage and sibling grouping must use that occurrence path rather than the
possibly repeated qualified name. Test overloads and repeated nested declarations, require unique
chunk/symbol/edge IDs, and run at least one exact real-repository corpus before treating sanitized
syntax fixtures as adequate.

## LRN-20260916-CODE-INDEX-02 — A semantic surrogate proves lane mechanics, not model quality

A frozen alias/feature-hashing candidate improved code-chunk top-one recall without a new package
or provider, which is useful evidence that vector-candidate fusion can recover text-mismatch cases.
The same run still confused a class chunk with its target method, and its curated aliases supplied
the semantic equivalence under test.

Future guardrail: use deterministic semantic surrogates to prove budgets, ranking, replay and
receipt mechanics only. Do not select a production embedding model, create persistence or claim
general semantic quality until the exact proposed model passes a representative frozen ablation
with access, cost, latency, resource and supply-chain evidence.

## LRN-20260916-CODE-INDEX-03 — Derived search needs access checks on both sides of inference

Checking authority only in the vector SQL prevents result disclosure but still spends inference
for a revoked or wrong-installation caller. Checking only before inference leaves a check/use race
if access changes while the query vector is computed. The code-index proof exposed both concerns.

Future guardrail: for access-controlled derived retrieval, establish current tenant/source/
installation/resource authority before expensive query transformation, then repeat the same
authority constraints when selecting results. An inactive or mismatched caller must cause neither
an embedding call nor a result, and model work must remain bounded independently of repository
size.

Evidence: `test_semantic_search_checks_access_before_embedding_query` and
`test_embedding_build_bounds_model_batch_size` in `tests/code_index/test_postgres_runtime.py`.

## LRN-20260916-CODE-INDEX-04 — A successful indexer process is not a valid graph artifact

The pinned SCIP CLI returned exit status zero while printing megabytes of duplicate-symbol and
missing-relationship lint errors for a representative `scip-python` artifact. Reading occurrences
alone was mechanically possible, but accepting them would make a partially inconsistent external
index authoritative merely because the importer could ignore its invalid portions.

Future guardrail: validate the complete external artifact independently before importing an
allowed subset, capture lint output as a build result rather than trusting process status, and
require an explicit clean assertion at the import boundary. Keep sanitized protocol/mechanics
proof separate from representative toolchain and resource qualification.

## LRN-20260916-CODE-INDEX-05 — Parse dependency structure, then apply authority separately

A workflow line scanner would have interpreted `uses: attacker/not-an-action@v1` inside a shell
block as a repository dependency. Even a correctly parsed package or action name proves only that
the source declares a locator; it does not prove which Repository or System owns that locator.

Future guardrail: parse manifests with their real safe structural format and reject duplicate or
malformed inputs. Preserve exact external locators as declared facts, then require a separate
trusted, version-bound approval before creating organizational or cross-repository edges. Recheck
access on both ends when traversing the result.

## LRN-20260916-GITHUB-01 — Verify the granted token scope, not only the requested scope

A narrowly formed installation-token request is an intention, not proof of what credential came
back. Accepting the token field alone would allow a provider/configuration discrepancy to cross the
trusted acquisition boundary with broader repositories or permissions than the reviewed authority.

Future guardrail: bind every short-lived provider credential to the current installation
generation, send the exact reviewed scope, parse the response strictly, and compare the returned
resource and permission scope before exposing the credential to a client. Recheck authority after
the exchange and keep secrets and provider bodies out of every failure.

## LRN-20260916-GITHUB-02 — Select bounded work before fetching complete conversations

A global provider `since` query can capture recent activity while silently omitting an old but still
open work item or the older context needed to understand it. Conversely, fetching every historical
comment first defeats the approved closed-history bound.

Future guardrail: query the complete open set and bounded closed set first, freeze and bound that
selection, then fetch complete child conversations only for selected parents. Give each query scope
and parent a distinct custody identity, and bind the cutoff to a trusted recorded reference time.

## LRN-20260916-CODE-INDEX-06 — Language expansion must create a new capability identity

Adding `.rs` and `.go` to path selection initially made the existing `python-only` selection digest
false and would have allowed non-Python content to reach a Python analyzer. Parser version pinning
alone was insufficient because selection, chunking, dispatch and cached-analysis meaning all changed
together.

Future guardrail: preserve historical generation semantics and bind the exact supported language
set into selection, grammar-bundle, chunking and analyzer-cache identities. Route from the trusted
inventory language and reject mixed or partial profiles rather than guessing a parser from content.
Audit retrieval syntax at the same time: a native qualified-name separator is part of language
support, and parser-only tests will not expose a suffix query that still assumes Python notation.

## LRN-20260916-CODE-INDEX-07 — Parse success measures syntax coverage, not semantic graph quality

Both representative repositories parsed every selected file and produced tens of thousands of
edges, yet the Level-1 policy intentionally emitted zero cross-file semantic relationships. The Go
graph also emitted no symbol-containment relationship because receiver methods are top-level syntax
declarations. A large clean edge count can therefore look much richer than the questions it can
actually answer.

Future guardrail: report selected-file coverage separately from all-file coverage, classify edge
authorities and relationships, and state answerable question classes explicitly. Require a frozen
definition/reference/caller/implementation/impact evaluation before calling a build-aware candidate
Level 2. Never infer organizational ownership from a public fork.

## 2026-09-16 — Semantic-index validity and useful navigation are separate gates

A semantic index can correctly answer selected definition/call-site questions while still failing
format lint, and a lint-clean index can omit an important relationship class entirely. Measure both
with frozen questions. Do not repair, discard or silently trust invalid relationships merely to
raise coverage, and do not label a reference at call syntax as a complete runtime call graph.

## LRN-20260916-CODE-INDEX-08 — Analyzer configuration is not an execution sandbox

rust-analyzer's SCIP command performs compile-time dependency checking for build-output discovery
even when build-script and procedural-macro analysis are disabled. Configuration narrowed analysis
but did not prevent compilation. The accepted representative run therefore needed a networkless OS
sandbox with read-only source, toolchain and input caches and a disposable writable output.

Future guardrail: inspect an external analyzer's actual command path before running untrusted code.
Treat language/build tools as code execution, isolate them at the operating-system boundary, and
make only sandboxed evidence admissible. A whole-index tool also remains rejected when independent
validity checks fail, even if a small frozen navigation sample succeeds.

## LRN-20260916-CODE-INDEX-09 — Point navigation avoids whole-index trust, not operational cost

Go language-server point queries answered every frozen target even though the corresponding
whole-repository SCIP artifact failed lint and one occurrence was ambiguous. The improvement comes
from asking the language engine a scoped semantic question, not from making the invalid artifact
safe. Fresh-process queries still consumed seconds and over a GiB each.

Future guardrail: give point-query answers a distinct partial authority and bind caches to exact
tool/Repository/commit/method/position identity. Require healthy workspace readiness, persistent
session resource measurements, restart determinism and access rechecks. Never relabel definition
navigation as complete references, precise calls or impact.

## LRN-20260916-CODE-INDEX-10 — Persistent semantic sessions need cold and warm budgets

The same exact Go workspace peaked near 1.7 GiB with an empty language-server cache and about 360
MiB after restart, while warm definition queries completed in milliseconds. Measuring only steady
state would hide the deployment's highest observed admission cost; launching a fresh process per
query would hide the latency benefit of session reuse.

Future guardrail: bind persistent analyzer caches to tool, policy, Repository and commit; measure
cold and restarted sessions separately; cap concurrent workspaces and in-flight requests; and
retain a readiness timeout plus safe restart. Query correctness does not authorize a graph edge or
remove the need to recheck source access before returning a location.

## LRN-20260916-CODE-INDEX-11 — Stateful analyzers require authority checks around every wait

A request can pass its first access check and then wait for capacity, restart a failed analyzer or
run while installation authority changes. Checking only at request entry would allow work or a
result after revocation, while a Repository/commit-only cache key could reuse analyzer state across
tenant or installation generations.

Future guardrail: bind analyzer sessions to the complete generation identity and recheck authority
after admission waits, after restart and immediately before disclosure. Keep a partial point result
ephemeral unless a separately qualified importer proves the corresponding relationship class.

## LRN-20260916-CODE-INDEX-12 — ASCII navigation does not prove an LSP coordinate encoding

All frozen Go questions used ASCII tokens, so their character offsets were identical under UTF-8
and UTF-16. The first real adapter correctly rejected `gopls v0.16.2` because it did not explicitly
negotiate the UTF-8 label that the service had assigned. Under LSP, omission means UTF-16 code units.

Future guardrail: include a non-BMP Unicode position in protocol qualification, treat an omitted
encoding according to the exact protocol version, and bind coordinate semantics into the analyzer
cache policy. Never infer an encoding from successful ASCII-only locations.

## LRN-20260916-CODE-INDEX-13 — A read-only source bind still needs private snapshot custody

Making a caller path read-only inside a sandbox prevents the analyzer from changing it but does not
prevent a host process from changing the underlying path during analysis. GH-J5 instead verifies,
copies and re-verifies the exact source tree into a private disposable session and rechecks that
snapshot before restart.

Future guardrail: separate source acquisition from analyzer custody. Production should mount an
immutable content-addressed artifact or equivalent TOCTOU-safe snapshot, then delete all analyzer
caches with the session. Digest checks around a mutable external toolchain remain local evidence,
not a substitute for immutable production artifact delivery.

## LRN-20260916-CODE-INDEX-14 — Content identity and permission lifecycle must remain separate

A workspace digest and cache key prove which bytes an analyzer session is using; they do not prove
that the current tenant/source installation may still disclose answers from those bytes. Conversely,
revoking access should not mutate the historical identity of an already-captured snapshot.

Future guardrail: bind analyzer caches to an immutable custody-backed snapshot identity, but gate
every use with a separately revocable admission and current source authority. Re-read both after
capacity waits, process restarts and immediately before disclosure. Treat an injected admission as
trusted only when a governed writer has verified the custody chain; a digest-bearing client payload
is not authorization.

## LRN-20260916-CODE-INDEX-15 — Atomic publication and immutability are different guarantees

Copying into a hidden temporary directory, re-hashing the source and copy, flushing them and using
an atomic rename ensures readers see either no artifact or one complete verified artifact. Changing
the published tree to mode 0400/0500 prevents accidental writes, but the owning operating-system
user can still restore write permission.

Future guardrail: describe local permission hardening as read-only publication, not immutable
production custody. Use versioned object storage, fs-verity, a read-only mount or an equivalent
control for production artifacts. Keep revocable admission outside the content-addressed artifact,
and validate both artifact integrity and current authorization whenever a session is admitted.

## LRN-20260916-CODE-INDEX-16 — A concurrency limit must live as long as the reused resource

Session reuse is not bounded if each request constructs a fresh service and therefore a fresh
semaphore around the same process. The process would appear cached while aggregate in-flight work
could grow without the intended limit.

Future guardrail: store one admission controller with each resident analyzer session, lease that
pair by exact snapshot identity, and test concurrent calls through the lifecycle owner rather than
only through the inner service. Treat workspace count and per-workspace query count as separate
limits; neither substitutes for hard process-tree resource enforcement.

## LRN-20260916-CODE-INDEX-17 — Shared Repository scope is not a work-to-code relationship

An issue, pull request, review and code generation can all be authorized for the same Repository
without proving that any particular work item changed, discussed or caused any particular file or
symbol. Joining them solely on Repository ID would create plausible but unsupported context.

Future guardrail: make the Repository join useful for scope and access filtering only. Require an
exact provider relationship—such as a PR file at a head/base commit—or an independently qualified
semantic reference before creating a narrower edge. Preserve the source commit and path and never
reinterpret a current default-branch symbol as the historical review target.

## LRN-20260916-CODE-INDEX-18 — Normalize provider relationships independently of raw volatility

GitHub pull-detail and changed-file responses contain useful source-grounded commit/path facts beside
volatile URLs and patch fragments. Hashing the whole response as the relationship identity would
create needless revisions, while discarding the response would remove the evidence needed to audit
normalization. A fork head also names code without authorizing Fyralis to read that Repository.

Future guardrail: retain and digest exact raw bytes under custody, but derive a separate canonical
relationship contract from only stable typed facts. Mark whether the head is the authorized target,
and require independent source authority before indexing a fork. Treat PR-to-file as no stronger than
PR-to-file-at-commit; symbol, call, causal and Think relationships require later proof.

## LRN-20260916-CODE-INDEX-19 — A changed-file path is meaningful only on a named commit side

A pull-request manifest describes a transition between base and head. Added paths do not exist on the
base, removed paths do not exist on the head, and a rename has different valid paths on each side.
Attaching every current filename to both commits would create false historical file relationships.

Future guardrail: bind work-to-file queries to one exact code-generation commit and explicitly choose
base or authorized same-Repository head. Omit files absent on that side and use the previous path for
base-side renames. Keep the result a file locator until the selected code generation independently
proves that path exists and current principal/source access still permits disclosure.

## LRN-20260917-CODE-INDEX-20 — Bounded retrieval must preserve total availability

A per-file chunk cap plus a global result cap can omit every chunk from a later file. Inferring that
file's available count from only returned rows would incorrectly report that it had no indexed code,
conflating truncation with absence.

Future guardrail: derive inventory and total per-file availability independently of the bounded
payload query. Return explicit exclusion and truncation state, and fail if any requested exact-
generation path is absent rather than silently treating an incomplete join as an empty result.

## LRN-20260917-CODE-INDEX-21 — Binary domain separators are not PostgreSQL text lock keys

The first real PostgreSQL execution of the admission repository failed before locking because its
otherwise unambiguous advisory-lock input used a NUL separator. PostgreSQL text values cannot
contain NUL, even though the same byte is useful in in-memory hash-domain separation.

Future guardrail: keep binary domain separation inside byte-oriented application hashing. For
database text lock keys, use a printable deterministic encoding of already validated components
and exercise the exact bind through real PostgreSQL before claiming concurrency qualification.

## LRN-20260917-CODE-INDEX-22 — Schema-wide grants and recovery lists drift silently

Adding code-index tables under the existing Retrieval schema made them inherit a broad read grant
even though their runtime remained disabled, while the recovery schema list independently omitted
the already-active ingestion schema. A new append-only trigger then exposed that the backup TOC
grammar had never been exercised with triggers. Each local component test passed, but the complete
release role/recovery proof failed.

Future guardrail: inventory every migrated object before release, prefer exact table overrides for
unrelated workloads sharing a schema, and grant no principal to an uncomposed subsystem. Run real
role application and fresh backup/restore after any schema-object kind is added; keep the recovery
schema set derived against the fail-closed release inventory and explicitly review new TOC kinds.

## LRN-20260917-CODE-INDEX-23 — Authority generation is not the complete authority identity

Recording an actor and authority generation explains who approved a transition only if the
authority source always increments that generation for every scope change. A defective or partially
migrated authority source could narrow or broaden Repository/action scope without doing so, making
an old command appear current.

Future guardrail: bind security-sensitive commands to canonical bytes of the complete authority
snapshot as well as its generation, and re-read the identical snapshot after serialization but
before persistence. Keep reasons bounded and content-free. Describe the reader as trusted authority
input until an actual authenticated caller boundary and immutable external audit are qualified.

## LRN-20260917-CODE-INDEX-24 — An unused release role is still deployed authority

A local store can prove that separate read-only and append-only credentials are sufficient without
adding those principals to the release contract. Adding a named role before its workload, secret
delivery and rotation lifecycle exist would change production provisioning while leaving no
executable owner for the permission.

Future guardrail: inject disposable restricted connections for provider-free composition tests and
prove denied operations there. Add a release role only in the boundary that deploys its single
disabled workload, with an exact credential owner and removal gate. Never treat a role that has no
running consumer as harmless preparation.

## LRN-20260917-CODE-INDEX-25 — A signed tenant-shaped claim is not an internal tenant mapping

OIDC signature verification establishes which configured issuer made a claim; it does not by
itself prove that an arbitrary string in that claim names a Fyralis tenant. Copying a token's tenant
field directly into `PrincipalContext` would let identity-provider configuration drift become a
cross-tenant authorization decision. Mutable email and display-name claims are equally unsuitable
as stable authority identifiers.

Future guardrail: bind a verified external organization ID through an explicit one-to-one internal
tenant allowlist, and derive the internal principal from the exact verified issuer plus stable
subject. Keep authentication separate from current action/resource authority and test both checks
in one real persistence path before composing a network endpoint.

## LRN-20260917-CODE-INDEX-26 — Unknown signing keys are both rotation and amplification signals

A valid identity provider may rotate to a new key before a local cache expires, so rejecting every
unknown token `kid` until normal expiry creates an avoidable authentication outage. Conversely,
refreshing discovery for every unknown key lets an unauthenticated caller turn arbitrary header
values into outbound traffic. Returning an expired key when refresh fails would then conceal
revocation or rotation during the exact outage where current authority cannot be established.

Future guardrail: use an unknown key only to request one serialized, globally rate-limited refresh;
never treat it as identity. Verify the complete token against the refreshed set, suppress repeated
unknown-key and failure refreshes, and never serve an expired cache. Treat clock rollback as cache
invalidation rather than extending a prior lifetime.

## LRN-20260917-CODE-INDEX-27 — TLS defaults are not an explicit minimum-version contract

The platform default client context enabled certificate and hostname verification but exposed its
minimum version as `MINIMUM_SUPPORTED`; OpenSSL policy may currently reject old protocols without
making that requirement visible in the context contract. Treating this value as proof of TLS 1.2
made the first focused run reject every default-context construction.

Future guardrail: set the minimum version explicitly on contexts the application creates. Reject,
rather than silently mutate, an injected context whose declared minimum is weaker. Keep trust-store
injection test-only unless a separately governed production trust lifecycle requires it.

## LRN-20260917-CODE-INDEX-28 — Strict Python validation is not strict JSON validation

The first HTTP-handler run parsed duplicate-free JSON into Python values and then used Pydantic's
strict Python validation. That correctly rejected enum coercion, but JSON has no enum value type,
so valid wire strings were rejected before the decision service. Relaxing strictness would also
have admitted unwanted Python coercions.

Future guardrail: first parse JSON with a duplicate-member hook, then re-encode that already-checked
value and use strict JSON-mode contract validation. This retains wire-format enum/string semantics,
closed fields and strict numbers without sacrificing duplicate-key rejection.

## LRN-20260917-CODE-INDEX-29 — Unverified issuer is routing input, never federation authority

Multi-issuer JWT verification must inspect `iss` before it knows which key set can authenticate the
token. That unavoidable first read is attacker-controlled. Using it to create discovery URLs,
tenant mappings or provider clients would turn authentication into SSRF or cross-tenant authority.

Future guardrail: parse the routing claim with the same token/JSON bounds, match it exactly against
an immutable configured issuer set, and run complete verification in only that selected issuer's
service. Never try other issuers after signature failure. Keep provider-specific organization claim
semantics explicit; similar-looking email/domain/name claims are not interchangeable tenant IDs.

## LRN-20260917-CODE-INDEX-30 — Security design must start from the actual deployment boundary

Technically sound authentication code can still be the wrong product work. The GH-J13–J16 and
GH-J18–J24 sequence
optimized a shared multi-company control plane before establishing whether Fyralis would operate
one. The clarified BYOC model makes the customer deployment, customer IAM and customer-owned data
plane the primary trust boundary; a Fyralis-wide identity federation stack is not an immediate
requirement and did not advance the live GitHub-to-Think proof.

Future guardrail: before adding authentication, authorization, tenancy, audit or telemetry
infrastructure, write down who deploys the component, where customer data lives, who calls it, and
which concrete current flow it protects. If that flow is not executable or authorized, do not add
the subsystem as preparation. Prefer existing narrow source/currentness checks until a named BYOC
runtime requires more.

## LRN-20260917-CODE-INDEX-31 — A model question is not code authority

A useful code tool must let the model describe missing implementation context without letting it
choose the tenant, Repository, branch, commit, filesystem path, SQL filter or result size. Exact
Repository/commit/generation registrations and current principal access can safely turn the same
natural-language question into cited source excerpts; accepting those controls from the model would
make prompt content an authorization mechanism.

Future guardrail: keep model-controlled code retrieval limited to bounded questions. Infer scope
from trusted Evidence/Object relationships and registered immutable snapshots, narrow before every
query, and recheck authority after hydration. Treat source and comments as untrusted data, record
provenance separately from text, and require canonical Evidence for every State operation.

## LRN-20260917-CODE-INDEX-32 — Excluded contract identity must be restored during reconstruction

`SemanticTurnRequest.protocol_version` and `provider_attempt_number` are intentionally excluded from
the provider-visible serialized payload. Revalidating a compact repair from that payload silently
restored defaults, changing v34 into the legacy protocol between attempts and making an otherwise
capable provider appear unsupported.

Future guardrail: whenever an internal contract is reconstructed from a provider projection,
explicitly restore excluded control-plane identity before validation. Test the value across normal,
protocol-correction and semantic-repair turns; a payload digest boundary is not a complete internal
identity boundary.

## LRN-20260917-CODE-INDEX-33 — Tool availability is not tool-use evidence

Two sanitized code-enabled GitHub batches completed without calling `search_code`, including one
whose Evidence explicitly named an unresolved implementation question. Prompt availability and
ordinary guidance therefore do not prove that the graph influenced a model result.

Future guardrail: require an actual source-text-free tool receipt before attributing any comparison
result to code context. When measuring conditional value, make forced tool use an explicit
evaluation-only intervention and fail closed if it is skipped. Report that result separately from
natural/default tool-selection quality; never turn one forced stochastic pair into a production
uplift claim.

## LRN-20260917-CODE-INDEX-34 — Verify paired identities before canonical sorting

Multi-Repository qualifications must be canonically ordered for deterministic receipts, while the
operator supplies each protected qualification beside its external checkout. Sorting only the
qualification objects and leaving checkout paths in input order can silently break that pairing.

Future guardrail: validate every identity-to-resource pair in input order first, key resources by
the trusted identity, and only then produce canonical ordering. Never coordinate security-sensitive
parallel lists by positional order after sorting one side.

## LRN-20260917-CODE-INDEX-35 — A total context bound does not guarantee fair question coverage

A real Repository probe stayed within its 30,000-character ceiling but spent all context on large
weak matches for the first question, leaving a second matched question with no excerpt. A global
budget alone therefore prevents unbounded output but does not make retrieval useful.

Future guardrail: cap individual excerpts, allocate candidates across questions before filling
remaining capacity, retain per-question coverage receipts and evaluate retrieval with questions
grounded in the actual Evidence/commit scope. Prefer implementation paths when relevance otherwise
ties, but do not hide missing matches or promote tests into governing source truth.

## LRN-20260917-CODE-INDEX-36 — A zero-egress Think rehearsal still consumes its routes

The GitHub provider-free scripted controller uses the real assimilation path. It makes no external
model call and writes no State effect when the scripted model returns no change, but successful
assimilation still publishes the selected route events. A later live command against the same
database correctly finds no pending batch.

Future guardrail: treat a scripted rehearsal as a state-changing execution, not a dry-run preview.
Use separate freshly migrated and identically composed disposable databases for rehearsal and live
arms, bind each run to its own preflight digest, and verify pending routes immediately before any
external-model authorization. Never reset published routes merely to reuse an approval.

## LRN-20260917-CODE-INDEX-37 — Required tool use proves plumbing, not retrieval relevance

The first private required-code-context batch used the tool and stayed within every authority and
character bound, yet three of five excerpts overlapped in one large file and the returned paths did
not directly cover both Evidence claims. The model consequently produced safe Evidence-attributed
State but no stronger code-verified conclusion.

Future guardrail: evaluate exact path relevance, chunk diversity and Evidence-question coverage
before spending model calls. A source-text-free use receipt proves that code entered the turn; it
does not prove that the code was the right context or improved the result.

## LRN-20260917-CODE-INDEX-38 — Ranking cannot recover code outside the selected snapshot

After overlap and term-selection corrections, a PR-derived entity-resolution question reached its
default-branch implementation first, while a PR-derived MCP question still missed. The exact commit
did not contain the new MCP module, and its remaining Codex provider file had zero chunks from the
known parser failure. More lexical tuning would only rank neighboring default-branch files; it
could not verify the open PR's implementation.

Future guardrail: diagnose retrieval misses in order: current access, selected snapshot, file
inventory/parser coverage, then ranking. For pull-request claims, compose exact base/head snapshots
and bind selection to trusted PR Evidence. Never present head-only code as default-branch or merged
truth, and never spend model calls to compensate for absent index coverage.

## LRN-20260917-CODE-INDEX-39 — PR snapshot selection must originate from issued Evidence

A natural-language code question can mention a PR number, branch or commit, but those strings are
model-controlled and cannot authorize a snapshot. With several open PRs, searching every head would
also mix mutually incompatible unmerged worlds.

Future guardrail: require each PR-aware code question to cite handles issued in its frozen Think
turn. Resolve those handles through trusted Evidence-to-Repository/PR relationships to no more than
one exact overlay, recheck current access, and label all head context unmerged. Never accept a
branch, commit, Repository or tenant directly from the model.

## LRN-20260917-CODE-INDEX-40 — A PR overlay is an effective view, not another Repository head

The current graph schema intentionally promotes one Repository generation and retires the previous
one. Sending an unmerged PR generation through that path would make speculative code appear to be
default truth.

Future guardrail: preserve the default head independently. Query an open PR as base minus all
changed paths plus head results limited to those paths; this naturally represents additions,
updates and deletions without duplicating unchanged files. Validate the effective-view behavior
before choosing its storage schema, and never expose a head overlay through the default pointer.

## LRN-20260917-CODE-INDEX-41 — A dormant schema state can be safer than a parallel store

The code-index schema already allowed durable `ready` generations, although normal builds always
promoted to `current`. Giving that state one strict overlay meaning preserved all graph tables and
default-query joins without a migration or duplicate persistence implementation.

Future guardrail: use `ready` only for exact non-default snapshots, encode their role in canonical
generation identity, and keep promotion conditional on `default`. A ready graph is not readable
authority by itself; require separate current PR registration and explicit-snapshot authorization.

## LRN-20260917-CODE-INDEX-42 — Immutable snapshots still need transactional read authority

An overlay graph can remain byte-for-byte valid after its PR closes or its default base advances,
but it no longer describes an authorized current comparison. Checking authority before a separate
chunk query leaves a retirement race.

Future guardrail: require an active registration and still-current exact base, hold a shared lock
on the governing head/registration row for the query transaction, and re-read external authority
before returning. Preserve old graphs for evidence; do not confuse retention with readability.

## LRN-20260917-CODE-INDEX-43 — Hydrate symbols before crossing snapshot boundaries

An exact symbol identifier is generation-scoped. Discovering a symbol in one snapshot and hydrating
it through a generic current-head path can silently return another version of the file.

Future guardrail: apply effective-view path constraints during symbol discovery and hydrate only
overlapping chunks from the same tenant, generation and path in the same authorized transaction.
Merge hydrated chunks afterward; never carry a symbol ID across base/head generations.

## LRN-20260917-CODE-INDEX-44 — Graph traversal must inherit the seed's effective-view side

A generation-scoped edge is insufficient authority for a PR comparison. A valid base edge can
still lead into a path replaced by the head, and a caller-supplied node ID can name content outside
the selected result.

Future guardrail: derive generation and path constraints from a previously validated seed, prove
the seed exists in that exact authorized side, constrain related nodes before returning edges, and
accept hydrated chunks only when their IDs are among those related nodes. Recheck current authority
around each read; never use generic current-head graph expansion for an unmerged overlay.

## LRN-20260917-CODE-INDEX-45 — Model-visible Evidence handles are not canonical Evidence IDs

The PR selector correctly requires trusted Evidence identity, but the semantic prompt deliberately
reveals only opaque run-local handles. A tool schema asking the model for database IDs would be
unusable in honest operation and tempt callers to expose internal authority identifiers.

Future guardrail: accept only handle tokens already issued in the frozen turn, resolve them through
trusted turn state before source selection, and keep canonical IDs out of model-visible results and
content-free receipts. Never let question text or a model-supplied Repository/branch substitute for
that resolution.

## LRN-20260918-CODE-INDEX-46 — Fake readers can hide an unusable natural-language query boundary

The V2 assembler passed provider-free contract tests because its fake reader returned a hit for any
query. The first real PostgreSQL company-trial composition passed the whole question to lexical and
exact-symbol search and returned no excerpt for “Where is main implemented?” even though `main`
existed in the indexed commit.

Future guardrail: prove model-facing retrieval with at least one real stored graph before activating
it. Reduce natural language to a small deterministic query plan, keep every snapshot/path/result
budget intact, and retain a test in which only the extracted identifier matches. Transport and
authority tests do not by themselves prove that a normal question can retrieve code.

## LRN-20260918-CODE-INDEX-47 — A result digest is not a durable provenance record

The first live V2 run proved that the provider could call the new tool, but its content-free journal
retained only request/result digests and aggregate counts. Unlike V1, it did not retain the
Repository, commit, generation, path, line range and content digest for each returned excerpt, so
the exact context shown to the model could not be audited from the journal alone.

Future guardrail: treat model-facing compatibility and durable audit parity as separate gates. Keep
questions and source text out of the journal, but retain canonical source-free provenance for every
excerpt and bind it to the semantic run, provider attempt and tool-call ordinal. Compare replacement
artifacts field by field before deleting a compatibility path.

## LRN-20260918-CODE-INDEX-48 — Exact content identity does not explain snapshot selection

An excerpt's Repository, commit and graph generation prove what bytes were returned, but not why
that snapshot was authoritative for a model need. In a default-plus-PR-overlay design, a later audit
must distinguish default context from a selected unmerged pull request without retaining the
question or internal Evidence identity.

Future guardrail: record source-free selection provenance per need alongside exact excerpt
provenance, validate need-to-excerpt accounting before success, and version the writer when the
durable receipt gains required audit meaning. Do not infer PR selection from a commit SHA alone.

## LRN-20260918-CODE-INDEX-49 — GitHub issue and pull IDs are not a shared identity namespace

GitHub's Issues and Pull Requests endpoints returned different numeric IDs for the same live PR.
Provider-free fixtures had used the same synthetic ID in both shapes, hiding a resolver that could
never bind real authored/lifecycle Evidence to exact pull custody.

Future guardrail: test cross-endpoint joins with deliberately different row IDs. Use the provider's
stable Repository ID plus PR number under trusted tenant/source authority as the shared identity,
and retain endpoint-specific IDs only as provenance. Continue validating canonical signal type,
source-primary commitment, readiness and current lifecycle after the join.

## LRN-20260918-CODE-INDEX-50 — Effective-view semantics and assay provenance must agree

The first exact-PR pair selected the correct overlay and returned both changed head files, but the
effective reader also returned unchanged default-generation files. The comparison verifier required
every excerpt to be from the head generation, so two clean model arms were still ineligible.

Future guardrail: freeze the intended intervention before a paid run. A changed-code assay should
constrain retrieval to changed head paths. A full PR effective-view assay must bind the exact base
and head identities and verify the changed-path partition. Never relax a frozen verifier after
seeing output, and treat large unrelated default excerpts as a retrieval-quality defect even when
their provenance is valid.

## LRN-20260918-CODE-INDEX-51 — Effective-view retrieval should be staged, not indiscriminately merged

An open PR's effective code view legitimately contains changed head files and unchanged base files,
but that does not mean both sides should compete equally for every question. In the first exact-PR
run, valid but broad base matches consumed most of the context after the changed implementation had
already answered the need.

Future guardrail: search the Evidence-selected changed head first and stop when it matches. Fall
back to base-minus-changed only when the changed side has no result. Keep structural traversal on
the seed's snapshot side until precise, qualified cross-generation relationships exist. Prove both
priority and fallback with real snapshot storage before spending another model call.

## LRN-20260918-CODE-INDEX-52 — Fallback policy belongs above retrieval-route composition

Lexical and exact-symbol retrieval each satisfied their local changed-head-first rule, yet their
combined result violated the intended need-level policy: lexical found the head while exact-symbol
fell back to base, and the assembler merged both. Route-local correctness did not imply composed
context correctness.

Future guardrail: test policy at the layer where all model-visible routes converge. For a selected
PR need, arbitrate lexical and exact-symbol outcomes together before creating structural seeds or
excerpts. If any route reaches the changed head, remove base fallback across every route. Include a
real PostgreSQL case where one route finds head code and another finds only a base symbol before
authorizing a paid comparison.

## LRN-20260918-CODE-INDEX-53 — Precise tool context can improve one claim while narrowing batch coverage

The first eligible exact-PR pair gave the candidate only the two changed files. It then produced a
correct implementation-grounded retry claim that Evidence alone could not support. In the same
turn, it omitted other PR and lifecycle facts that the control retained from the identical batch.
Cleaner retrieval solved context noise but did not guarantee balanced State selection.

Future guardrail: assess tool-assisted output on two axes: correctness of the investigated claim
and preservation of other material batch facts. Do not infer overall Think uplift from one precise
code-grounded entry or from eligibility alone. Treat any requirement to preserve all material
non-code facts during an investigation as an explicit model/prompt scheduling decision, not another
retrieval-ranking tweak.

## LRN-20260918-CODE-INDEX-54 — Tool-assisted batch coverage belongs on the composed response boundary

The model can use a precise code tool correctly and still omit unrelated trigger Evidence from the
same frozen turn. Search-result relevance and batch completeness are separate properties, so
improving ranking does not establish complete consideration.

Future guardrail: issue the exact opaque trigger set at the final response boundary and require an
exact acknowledgement after tool use. Validate it after every retrieval route has converged and on
protocol corrections, not inside one search tool. Do not equate acknowledgement with one mutation
per signal: immaterial, redundant or already-represented Evidence may correctly produce no State
write. Keep partial semantic repairs exempt because their valid siblings are frozen elsewhere.

## LRN-20260918-CODE-INDEX-55 — Parser breadth and graph authority are separate responsibilities

A generic code splitter can provide broad maintained language support without becoming the owner of
Repository truth. CocoIndex's language detection and recursive splitting address blob parsing, while
Fyralis still needs exact GitHub snapshots, immutable generation membership, atomic promotion, PR
overlays, access checks and retrieval provenance. Using the dependency's incremental engine as the
publication authority would conflate those responsibilities and weaken exact-commit semantics.

Future guardrail: integrate parser frameworks through a source-independent, exact-versioned
blob-analysis contract. Never accept tenant, Repository, commit or access facts from the parser.
Qualify determinism, Unicode spans, fallback behavior and required language breadth before runtime
composition, then delete the losing generic path after parity and scale gates rather than retaining
two accidental architectures.

## LRN-20260918-CODE-INDEX-56 — Optional parser adapters must not make the base package import optional

An optional code-index dependency is only optional if importing Fyralis's public contracts does not
initialize or require it. Exporting an adapter whose module eagerly imported CocoIndex would make
every `fyralis.code_index` consumer depend on the extra and could enable dependency startup behavior
before the operator selected the feature.

Future guardrail: keep the adapter module itself dependency-free, verify the exact installed version
at the operation boundary, disable external telemetry before a lazy import and fail with a clear
missing-extra error. Pair the package extra with an architecture rule that gives the dependency one
owner file, and test the built wheel metadata as well as the in-tree environment.

## LRN-20260918-CODE-INDEX-57 — Syntax-aware chunking does not imply syntax diagnostics

CocoIndex's recursive splitter uses Tree-sitter where its pinned core has a grammar, but its public
chunk result does not expose parse-error nodes. It will return useful chunks for malformed source.
Treating successful splitting as proof that source syntax is clean would silently weaken the legacy
coverage meaning; treating every file as failed would make useful broad-language retrieval
unpublishable.

Future guardrail: bind the exact grammar-capability matrix, exclude fallback languages from any gate
that requires syntax awareness and record diagnostic availability separately from extraction
completion. Preserve stronger language-specific diagnostics as labeled enrichment where they exist.
Do not invent parser-clean evidence from deterministic chunks alone.

## LRN-20260918-CODE-INDEX-58 — Cache rebinding and first-build identity must share one derivation

A deterministic extractor is not sufficient for deterministic generation replay. The initial
CocoIndex conversion used profile-specific chunk and topology-edge ID domains, while the shared
cache rebinder used the canonical graph domains. Both outputs described the same source and spans,
but their node identities differed, so the existing same-generation conflict check correctly
rejected replay.

Future guardrail: every cached generation-scoped value must be created and rebound with one
canonical identity derivation. Test an identical second build after the first result has entered the
real cache, not only direct analyzer replay or a different-commit reuse case. Keep the same-generation
graph-digest conflict check fail-closed; fix the producer instead of weakening the integrity gate.

## LRN-20260918-CODE-INDEX-59 — Profile selection must survive into operator-visible receipts

A generation ID cryptographically binds extraction policy, but an operator should not need to
reverse-engineer that ID to understand a completeness claim. The legacy composition receipt exposed
only `tree_sitter_complete`, which means all selected analyses published; for CocoIndex it does not
mean that syntax diagnostics were available.

Future guardrail: when switching an extraction profile, carry its name and diagnostic capability
through every operator-visible aggregate receipt and verify that it agrees with the exact generation
identity. Preserve historical decoding with explicit defaults, but never let a compatibility field
silently overstate a weaker dependency capability.

## LRN-20260918-CODE-INDEX-60 — Delete a losing path only after separating shared enrichment

An old generic generation profile can lose application selection while its parser remains an active
enrichment provider. In this migration, Python/Rust/Go Tree-sitter analyzers no longer own generic
chunks, but they still produce exact symbols and relationships inside the selected CocoIndex graph.
The same contracts also support dormant semantic qualification lanes.

Future guardrail: search by behavior and dependency, not by old profile name. Distinguish active
selection, shared enrichment, specialized capability and historical evidence. Retire the selector
immediately, prevent regression with an architecture test, and delete implementation/dependencies
only after every remaining owner is migrated or explicitly retired.

## LRN-20260918-CODE-INDEX-61 — Optional enrichment cannot redefine generic extraction failure

The selected CocoIndex profile successfully produced generic chunks for a CPython-valid private
Repository file, while the separately retained Python Tree-sitter analyzer rejected syntax within
that file and produced no symbols. Propagating the enrichment diagnostics into the generic result
made the operator receipt report one failed file even though its code was searchable. That mixed
two capability boundaries and understated usable coverage.

Future guardrail: let the selected generic extractor own extraction success. Treat language-
specific symbols and relationships as labeled optional enrichment unless a separate contract makes
them mandatory. Version the analysis-cache policy whenever this interpretation changes, and prove
the corrected semantics on both a synthetic disagreement and a real exact snapshot. Continue to
report diagnostic availability separately; zero extraction failures is not a syntax-clean claim.

## LRN-20260918-CODE-INDEX-62 — Freeze every snapshot class a retrieval comparison may use

A paired exact-PR experiment froze only the PR-head Repository, commit and generation, but the live
candidate legitimately requested that PR head plus default-branch context for other Evidence in the
same batch. Runtime retrieval preserved exact provenance for both snapshot classes; the experiment
still failed eligibility because its immutable plan had no trusted default commit/generation
against which the additional excerpts could be verified.

Future guardrail: define the experimental authority from the complete possible tool request, not
only the claim of primary interest. If mixed default/overlay context is allowed, freeze every
Repository/commit/generation tuple before execution and preserve which excerpts satisfied each
need. Never relax an all-head verifier after observing a mixed result. Operational success and a
correct target claim may be reported separately, but neither repairs controlled-comparison
eligibility nor isolates the extractor as the cause of quality change.

## LRN-20260923-CODE-INDEX-63 — Semantic code retrieval must inherit snapshot selection

Vector similarity is not authority. A useful semantic match from another Repository, commit or the
unchanged side of a PR can be technically relevant and still be wrong for the Evidence-selected
question. The existing current-default semantic search therefore could not simply be called beside
the PR-aware lexical reader.

Future guardrail: select and authorize the exact default or PR-overlay view before embedding the
query, repeat that authorization after embedding, apply the same changed-path partition to every
retrieval route and arbitrate head/base fallback across routes before fusion. Keep lexical search:
exact symbols, configuration keys, constants and error messages remain complementary evidence that
semantic similarity cannot reliably replace.

## LRN-20260923-CODE-INDEX-64 — Vector activation is one build-and-query contract

Loading an embedding model only at query time is not hybrid retrieval: every selected immutable
default or PR-overlay generation must have been built with that exact model identity and must prove
complete chunk coverage. Conversely, embedding a generation without injecting the same verified
model into retrieval leaves unusable derived data and an operator-visible configuration mismatch.

Future guardrail: bind model digest and dimensions into generation identity, publish vector coverage
in every aggregate receipt, reject partial multi-Repository products before query composition and
require overlays to use the same explicit artifact as their base. Keep omission of the model root as
the lexical control and fail closed on mismatched or missing vectors rather than silently searching
a different snapshot.

## LRN-20260923-CODE-INDEX-65 — Padding reduction is not a throughput qualification

Sorting same-size embedding batches by input length reduced a character-padding proxy from 1.266
to 1.001 on 5,555 real public chunks, but the complete CPU build still exceeded the same 30-minute
gate. Direct measurement showed that larger batches were slower and used more memory on the
reference host; even the fastest sampled single-item batch projected beyond the whole-run limit.

Future guardrail: use padding analysis only to nominate an experiment. Benchmark the exact pinned
model, runtime, representative inputs and named hardware before changing production batching, then
require the complete atomic build/replay/query gate. Remove a candidate that does not meet that
gate. When no local batch size can satisfy the SLO, surface the model/execution-provider, reference-
hardware or indexing-SLO choice explicitly instead of stacking speculative micro-optimizations.

## LRN-20260924-CODE-INDEX-66 — Background execution is not resource isolation

Moving a long local embedding build into a detached process prevents the invoking terminal from
blocking and lets independent work continue, but the process still consumes the same host CPU, RAM
and database capacity. A positive nice increment gives runnable foreground CPU work priority; it
does not cap memory, reserve cores or guarantee application latency.

Future guardrail: describe a detached local worker only as lifecycle control. Keep an explicit
deadline and safe process identity for cancellation, preserve atomic generation publication, and
measure contention. Claim isolation only after the deployed runtime enforces CPU/memory limits,
singleton ownership, restart reconciliation and operational metrics.

## LRN-20260924-CODE-INDEX-67 — Atomic publication need not discard validated derived computation

The original embedding build kept every new vector in memory until the graph transaction. This
made publication safely atomic, but also meant a timeout near the end discarded almost an hour of
validated deterministic work. Atomic visibility and all-or-nothing cache retention are separate
properties.

Future guardrail: checkpoint only content-addressed, tenant/model-scoped derived values after exact
validation. Keep every query-visible generation row, graph link, readiness receipt and head update
inside the final complete transaction. Progress may advance only after its checkpoint commits, and
retry metrics must distinguish values reused before the attempt from values computed during it.
Treat partial-cache retention/purge as an explicit operational lifecycle, not canonical Memory.

## LRN-20260925-CODE-INDEX-68 — Optional enrichment must not block a useful base capability

The exact code graph was already searchable lexically before embedding, but the original hybrid
operator path withheld every graph result until the slowest optional capability completed. On the
reference CPU host that turned useful code availability into an almost hour-long wait even though
semantic vectors were the only unfinished product.

Future guardrail: give independently useful capabilities separate immutable readiness products.
Publish the complete authorized base generation first, build optional enrichment under its own
identity, and promote only a complete upgrade. Preserve the previous product after upgrade failure
and make consumers select an exact receipt rather than inferring readiness from elapsed time. Do not
represent partially built enrichment as a searchable generation. When one receipt covers several
resources, stage every replacement first and switch all current pointers atomically; per-resource
promotion can otherwise invalidate the base receipt before the replacement receipt exists.

## LRN-20260925-CODE-INDEX-69 — Position encoding belongs to the pinned semantic indexer matrix

The historical Python SCIP fixture reports UTF-8 metadata but its non-BMP canary columns behave as
UTF-16 code units. Current retained Rust/Go CLI output instead reports numeric UTF-8 encodings and
uses snake-case JSON. Trusting one nominal metadata field or one fixture spelling would either
misplace references or reject current valid serialization before semantic validation.

Future guardrail: pin the observed range convention with the exact indexer artifact, retain it in
the matrix digest and persist it on every imported reference. Accept only explicitly supported SCIP
JSON spellings, reject ambiguous dual spellings, and validate every range against exact source text.
Do not infer that all tools sharing the SCIP interchange format share identical build behavior,
coverage or column semantics.

## LRN-20260925-CODE-INDEX-70 — A safe indexer process is not a qualified semantic source

A digest-pinned indexer can execute successfully inside a networkless, resource-bounded sandbox and
still produce an internally inconsistent or semantically incomplete repository index. Conversely,
putting lint and import inside the same opaque command makes it easy to confuse process completion
with graph authority.

Future guardrail: preserve three explicit gates: isolated execution creates a candidate, an
independent pinned tool validates its interchange artifact, and frozen semantic questions qualify
the exact language/toolchain matrix before graph publication. Keep candidate errors content-free,
reject duplicate-key diagnostic JSON before canonicalization and leave the previous base graph
usable after every optional-enrichment failure.

## LRN-20260925-CODE-INDEX-71 — Determinism must target semantics without erasing custody

The exact `scip-go` fixture emitted protobuf indexes whose repeated `SymbolInformation` order varied
between isolated runs. Independent lint and every semantic occurrence were identical. Requiring the
raw protobuf digest to match would reject equivalent graphs; sorting arbitrary JSON recursively
could instead hide meaningful ordered content.

Future guardrail: retain every raw artifact digest as custody evidence, then define canonical replay
only for interchange collections documented as order-free. Sort without filtering or deduplicating,
reject duplicate keys first and rerun frozen semantic questions. Keep both digests visible so
canonicalization cannot be mistaken for byte-identical producer output.

## LRN-20260925-CODE-INDEX-72 — A frozen validator must itself survive order-independent replay

The official Go indexer emitted exact cross-file implementation relationships and their target
definitions, but the pinned SCIP linter registered and checked relationships one document at a
time despite its own stated global-two-pass intent. Go map iteration could therefore determine
whether a valid target appeared to exist. Upgrading both indexer source and linter source did not
remove the defect.

Future guardrail: qualify the validator implementation as well as the producer. A validator over an
order-free interchange format must return the same result under document permutation and must
register all global identities before validating cross-document links. Preserve a failing official
result as evidence; do not retry until random order passes, suppress one diagnostic ad hoc or call
semantic spot checks a replacement for independent structural validation.

## LRN-20260925-CODE-INDEX-73 — Repairing a validator does not qualify its producer

The minimal two-pass SCIP linter correction made the sanitized cross-document implementation
fixture clean, but the unchanged representative Go artifact still had tens of thousands of missing
symbol diagnostics and one ambiguous frozen navigation answer. Those are independent producer and
corpus failures, not evidence that the validator patch should grow.

Future guardrail: freeze a validator correction to the reproduced validator defect, then rerun both
sanitized and representative producer artifacts. Treat every remaining diagnostic as a new producer
qualification problem. Do not expand a validator patch, suppress diagnostics or grant partial graph
authority merely because the original blocking defect is gone.

## LRN-20260926-CODE-INDEX-74 — Optional precision must not become a product-completion dependency

Fyralis needs broad, exact-snapshot code context for company reasoning; it does not presently need
IDE-complete reference or impact analysis. Treating language-specific SCIP and live language-server
experiments as the natural next layer consumed substantial qualification effort even though the
generic lexical/hybrid product remained the actual user-facing requirement and the representative
semantic artifacts were invalid.

Future guardrail: define the user-visible completion question before deepening an enrichment layer.
Keep a broadly useful base product available, require measured retrieval failures to justify a
language-specific precision service, and prevent optional experiments from entering active
composition. When an experiment is rejected, record either its explicit cleanup gate or the exact
evidence required to resume it; do not leave it described as the default next step.

## LRN-20260926-CODE-INDEX-75 — Route deduplication must validate identity payloads

Lexical and semantic search may legitimately return the same code node. Combining their route
labels is correct only when both results describe the identical Repository, commit, generation,
path, span and content. Key-only first-wins merging can hide a corrupt or stale reader result while
making the retained excerpt appear independently corroborated.

Future guardrail: define one canonical candidate identity, compare the complete typed value before
merging provenance and fail closed on disagreement. Deduplication is not an integrity check unless
the supposedly duplicate values are proven equal.

## LRN-20260926-GITHUB-76 — An incremental cursor must precede every event it claims to cover

Using the completion time of a long poll as the next lower bound can skip an item updated after the
provider query but before receipt publication. A capture-start cursor deliberately overlaps that
interval; canonical idempotency absorbs the duplicate work safely.

Future guardrail: persist and authority-bind the capture start, reread bounded mutable inventories
whose absence affects authorization, and publish the new receipt only after complete capture. Use
absence to fail closed optional access such as a PR overlay, not to invent a canonical deletion or
its cause.

## LRN-20260926-GITHUB-77 — A readiness doctor should not become a second authority

A preflight is useful when expensive local indexing would otherwise discover basic receipt,
checkout, migration or artifact drift. Persisting a separate manifest and teaching compose to trust
it would merely duplicate the inputs and checks that can change after preflight.

Future guardrail: make the doctor read-only, reuse the writer's exact validators and report only
point-in-time prerequisites. The mutating command must validate its inputs again and remain the sole
authority for publication.

## LRN-20260926-GITHUB-78 — Canonical replay identity and custody lineage change independently

An unchanged provider record can be sealed into a new raw object on every poll. Its Evidence
command, route and grounding work remain identical, but the delivery's raw object and wire bytes do
not. Comparing a grounding recovery pointer as though it were canonical Evidence identity caused a
valid live refresh to quarantine immediately.

Future guardrail: keep the first recovery pointer stable on deterministic work, preserve every raw
lineage on its individual delivery receipt, and compare all semantic/authority fields exactly.
Replay tests must change both the delivery position and raw-custody lineage; same-offset or same-raw
replays alone do not prove refresh behavior.

## LRN-20260926-GITHUB-79 — Code freshness is not evidence of company activity

A default branch may advance while an incremental GitHub work poll correctly returns no issue,
pull-request, review or comment records. Treating positive work count as a graph prerequisite left
the exact retrieval snapshot stale; manufacturing a work item would instead corrupt canonical
Evidence and create unjustified Think work.

Future guardrail: let an exact authorized source snapshot refresh its derived code product with a
zero-work receipt. Keep all work counts coherent at zero, preserve Repository/access authority and
reject reasoning activation without independently stored Evidence. Test the real no-work provider
case, deterministic composition replay and explicit Think failure together.

## LRN-20260927-INGESTION-80 — Select an I/O client only after matching the owning port lifecycle

The donor's asynchronous S3 client looked reusable in isolation, but V1's accepted raw-custody port
and acquisition transaction are synchronous. Keeping it would require either a hidden event-loop
bridge or a second custody architecture before either had measured value. The real MinIO run also
showed why mock success is insufficient: provider-specific conditional-write responses and storage
capacity errors must be translated without leaking request details.

Future guardrail: qualify the client against the current port, process lifecycle and real protocol
emulator before calling a dependency selected. Prefer one matching execution model over adapters
that start private loops. Test conditional duplicate bytes and metadata, bounded reads, restart and
real failure codes; preserve an infrastructure refusal as a safe typed failure rather than treating
local enqueue or attempted I/O as custody.

## LRN-20260927-INGESTION-81 — A Kafka rebalance strategy and its assignment API are one contract

Mock callbacks accepted eager `assign()` while the real cooperative-sticky consumer rejected it.
The same-looking callback therefore had different correctness rules: cooperative rebalancing must
incrementally add and remove partitions, and revoked pending deliveries must never remain
committable.

Future guardrail: qualify the configured rebalance strategy against a real broker, not callback
shape alone. Bind assignment, revocation fencing, pending-delivery ownership and synchronous commit
tests to that exact strategy, and rerun them across broker restart before treating manual offsets as
durable behavior.

## LRN-20260927-INGESTION-82 — Validate the relationship between trusted objects, not only each object

The first durable-acquisition draft correctly tenant-scoped every SQL lookup but allowed an API
caller to pair installation A with a separately valid resource or lease from installation B. Both
records were individually authentic; their composition was not. An adversarial test exposed the
cross-authority read before commit.

Future guardrail: when a transaction accepts multiple trusted handles, compare their complete
tenant/source/installation/generation authority before any lookup or mutation. Row-level predicates
protect database access only for the key they receive; they do not prove that two caller-supplied
objects belong together. Preserve an explicit cross-tenant pairing regression at every composition
boundary.

## LRN-20260927-INGESTION-83 — A redrive must not become a second input-offset authority

Once a recoverable DLQ is broker-confirmed, the original raw offset is safe to commit. Recommitting
that offset during operator redrive couples recovery to stale partition ownership and can conflict
with newer contiguous work. Returning only an in-memory redrive result is insufficient audit.

Future guardrail: fence redrive by the exact parked delivery digest and attempt generation, reuse
deterministic output identities, never mutate the original raw offset, and confirm a separate
metadata-only audit on the source control lane. If either the retried outcome or audit fails, retry
the same generation idempotently; do not create a PostgreSQL offset ledger beside Kafka without a
measured need.

## LRN-20260930-INGESTION-84 — Poison custody must not invent missing authority

A malformed normalized record or a source-neutral control can have a valid Kafka recovery
coordinate without a trustworthy tenant identity. Forcing either into the tenant-scoped canonical
receipt would require trusting unparsed bytes or manufacturing authority, while leaving it
uncommitted forever creates a partition poison pill.

Future guardrail: persist only the exact broker coordinate, payload digest, typed terminal outcome
and content-free reason for authority-unbound records. Create no Evidence and carry no asserted
tenant into that receipt. Advance the broker only after this metadata receipt commits; treat an
authority-store outage differently by leaving the delivery uncommitted and retryable.

## LRN-20260930-INGESTION-85 — A grounding receipt must pin the catalog it actually observed

Loading exact names and source references in separate short transactions can still produce a
mixed-generation result when an operator corrects the Object catalog during the pass. Exact
matching alone does not make that composite observation deterministic.

Future guardrail: snapshot the catalog with its Object Registry version, process only deterministic
references/spans, and recheck the version before completing the attempt. Treat change as retryable;
do not publish a successful receipt that combines identities from different catalog generations.
Keep primary metadata claims, actor provenance and literal spans as distinct durable outcomes.

## LRN-20260930-INGESTION-86 — Revocation must enter the shared visibility primitive atomically

Adding a denial check only to `EvidenceLedger.get()` is insufficient because pinned Retrieval and
prompt-building queries call the lower-level historical visibility function directly. Governed
Evidence must receive its deny-by-default overlay in the same database transaction as route
creation, and both current and version-pinned ordinary visibility must consult that overlay. Trusted
pre-authorization work needs a separately named arrival-only reader; a broad bypass or delayed
overlay creates a crash window in which unapproved Evidence can become visible.

## LRN-20260930-INGESTION-87 — RLS context is useful only when its threat boundary is explicit

A fail-closed PostgreSQL policy catches missing tenant predicates and denies sessions with no tenant
context, but a process role that can set a custom session parameter can also select another tenant
if its credential is fully compromised. Calling that complete hostile-credential isolation would be
false assurance.

Future guardrail: test every tenant-bearing table for both `USING` and `WITH CHECK`, bind context
before runtime SQL on an idle connection, and keep process roles non-owner/non-bypass. Separately
qualify production identity, pool reset and credential-containment controls; do not collapse the
local query-bug gate into that external security claim.

## LRN-20260930-INGESTION-88 — A resumable derived generation needs both a frozen target and monotonic promotion

Checkpointing rows is not sufficient if retry recomputes the current cutoff: the same generation
then changes meaning as new Evidence arrives. Complete-only activation is also insufficient when
two valid jobs finish out of order, because an older complete build can still replace a newer one.

Future guardrail: persist model identity and cutoffs before the first expensive call, resume only
missing rows, and serialize promotion while comparing the completed cutoff with the active cutoff.
Treat a dominated late completion as a terminal superseded result. Keep canonical lexical/exact
Retrieval available whenever the optional generation is absent, failed, cancelled or behind.

## LRN-20260930-INGESTION-89 — Exact code content does not make publication order safe

Two valid workers can analyze different immutable commits correctly and still publish them in the
wrong order. A per-Repository lock serializes the writes but does not tell which completion is
newer; without a persisted expectation, the slow older build can replace the newer head.

Future guardrail: freeze the current head when a default-generation job is admitted, retain the old
authorized graph during work, and compare the frozen head under the same publication lock. Treat a
mismatch as terminal supersession rather than retrying or guessing commit chronology. Re-read
installation and Repository authority throughout expensive work, and keep custody resolution,
derived graph publication and provider lifecycle as separate contracts.

## LRN-20260930-INGESTION-90 — Apply current authority before acknowledging transition delivery

A lifecycle envelope can be valid normalized provider truth without creating canonical Evidence.
Treating it like a control no-op would advance Kafka while leaving old Evidence visible; forcing it
through an Evidence adapter would fabricate content. The safe seam is an idempotent source-specific
projection into the shared authorization heads followed by a durable metadata-only receipt.

Future guardrail: reload exact installation authority, require trusted scope for every operation
that expands visibility, allow untrusted ambiguity only to narrow access, and commit source offset
only after projection and receipt. Provider 403/404 responses remain ambiguous until a dedicated
reconciliation rule confirms deletion or removal.

## LRN-20261001-INGESTION-91 — Raw response bytes are insufficient without requested-resource identity

Provider responses do not always repeat the hierarchy needed to normalize them safely. Jira comment
pages, for example, cannot independently prove their parent issue and Project. An immutable response
digest therefore proves bytes but not the meaning of the request that produced them.

Future guardrail: bind a bounded typed resource identity into raw object and broker identity before
custody. Keep normalization DB-free and validate response contents against that resource. When one
captured page discovers child resources, persist those children after custody and before advancing
the parent cursor; on crash, resume discovery from verified custody rather than refetching mutable
provider data.

## LRN-20261001-INGESTION-92 — Inventory absence and restrictive authority are different evidence

A complete-looking provider poll is not automatically an authoritative deletion feed, and a
permission failure can make an existing item indistinguishable from a deleted one. Treating either
as a tombstone can erase current visibility for the wrong reason and makes recovery unsafe.

Future guardrail: compare only generation-bound complete inventories, use that comparison for
newer moves and ambiguity reporting, fence complete-inventory omissions as unknown, and require a separately authenticated restrictive fact for
delete, Project removal or access narrowing. Route the resulting canonical manifest through normal
custody so replay and acknowledgement do not depend on an in-memory side channel. Restriction may
win immediately; absence alone must never broaden its meaning into deletion. Keep lifecycle
authority order separate from content revision order so a move can supersede the active snapshot
without creating an equal-version conflict.

## LRN-20261001-INGESTION-93 — Child discovery must not defeat source fairness

A durable parent page can discover more work, such as one pull-review resource per PR. Registering
every child as immediately oldest work lets a busy Repository continually outrank another
Repository that was already due, even though leases themselves are correctly fenced.

Future guardrail: custody the parent first, persist discovered children before advancing its
cursor, but assign new children just after the current scheduling instant. Likewise, yield between
pages. Existing due resources then retain priority without losing crash-safe discovery or requiring
a source-specific scheduler.

## LRN-20261001-INGESTION-94 — A commit label is not code custody

A local directory and a caller-supplied commit SHA can be internally consistent while containing
bytes from another revision. Archiving that directory immutably only preserves the mismatch; it
does not establish provider provenance.

Future guardrail: require a separately produced content-free source receipt that binds Repository,
commit and canonical tree digest to upstream custody. Verify the observed tree before and after
archiving, bind the immutable object to the exact generation, and verify both remote bytes and any
materialized cache before indexing. Keep provider capture, immutable custody and derived graph
publication as distinct reviewable contracts.

## LRN-20261001-INGESTION-95 — Absence is authoritative only at a complete inventory boundary

An empty page or a partial scan can look like a closed pull request, especially across pagination,
restart or access change. Treating that absence as truth would retire the exact code overlay while
the provider inventory is still incomplete.

Future guardrail: locate the latest terminal acquisition attempt, prove every preceding page is
contiguous and durably custodied, verify each raw message/object against its attempt, and require
one complete inventory for every currently allowed Repository before applying absence. Restrictive
current authority may still hide content immediately; inventory completeness controls retirement,
not access enforcement.

## LRN-20261001-INGESTION-96 — A pagination cursor is not a Slack live high-water mark

Slack pagination cursors advance within one enumeration. Resetting that cursor after a terminal page
does not describe what changed since the previous cycle; using it as if it did either misses updates
or repeats the entire retained history.

Future guardrail: make initial history an explicitly bounded, one-time backfill. Add live operation
only with a separately persisted provider time/event watermark, deliberate overlap and deterministic
deduplication/reconciliation. Never infer message deletion from its absence in a poll, and verify the
credential's workspace before trusting channel IDs.

## LRN-20261001-INGESTION-97 — Incremental windows and provider events solve different gaps

An overlapping history window can recover missed messages and edits, but it cannot prove that an
absent message was deleted. A callback can state deletion explicitly, but delivery may be retried or
missed and its event identifier is unsafe until the signature and workspace/channel authority pass.

Future guardrail: use immutable, identity-bound polling windows for recovery and signed explicit
events for destructive lifecycle facts. Give both paths the same stable source-item identity and
raw-custody boundary, then reconcile overlap downstream. Never turn a completed window, empty page
or access failure into an inferred deletion.

## LRN-20261001-INGESTION-98 — Arrival access is an assertion until authority rechecks it

A normalized Slack message can carry the right channel ID while asserting fewer compartments than
the trusted channel requires. Persisting that assertion directly would widen access before the
current-authorization stage had any chance to fail closed.

Future guardrail: the source adapter must replace asserted access with the exact reloaded channel
label and reject any disagreement. Preserve the typed channel claim through pending grounding, and
keep route readiness null until current installation, channel and item authority are all evaluated.

## LRN-20261001-INGESTION-99 — Arrival access and current access need different authority facts

A Slack message can be valid and durably stored under the channel access asserted at arrival while
becoming unreadable later because membership requirements narrow, the channel leaves scope, the
workspace disconnects or the installation generation changes. Rewriting or deleting the immutable
Evidence would lose custody history; trusting only its arrival assertion would leak stale access.

Future guardrail: preserve arrival access on Evidence, project newer provider restrictions into
monotonic current-authority heads, and require every read and route preflight to satisfy both. Only
an explicit signed lifecycle event deletes an item; complete authority reconciliation may remove a
channel or installation, but ordinary poll absence remains non-authoritative.

## LRN-20261001-INGESTION-100 — Overlap must converge before transport provenance diverges

The same Slack edit can arrive through a signed event and a recovery poll with different raw object
keys, offsets and parser paths. If those delivery facts enter canonical candidate identity, the two
paths conflict or trigger duplicate reasoning. If each path advertises a different accepted
normalizer, one cannot even pass the source capability gate.

Future guardrail: preserve ingress provenance in the normalized envelope, but give one source
composition a shared normalizer identity and derive canonical Evidence only from stable source
facts. Prove one canonical effect across paths. When a newer explicit lifecycle fact already exists,
complete an older snapshot as a no-op rather than retrying it or weakening the restrictive head.

## LRN-20261001-INGESTION-101 — Attachment metadata is not attachment custody

A file ID and private URL inside a durably stored Slack message prove only that Slack described an
attachment at capture time. They do not preserve its bytes, and following that provider-controlled
URL without an exact origin rule creates a credential-bearing request forgery boundary.

Future guardrail: make each discovered attachment a durable child resource before parent progress,
recheck current authority and provider metadata, require bounded authenticated download from an
explicitly trusted origin, and custody bytes independently. Promote only formats with deterministic
safe extraction; preserve unsupported bytes plus a control outcome rather than inventing text or
blocking the entire message stream.

## LRN-20261001-INGESTION-102 — Fast normalization does not imply fast durable readiness

The same host normalized and deterministically replayed 11,301 rich Slack messages in about seven
seconds with modest memory, yet only 512 messages traversed sequential Evidence, authority,
grounding and readiness transactions in about three minutes. Payload parsing and Unicode handling
were not the limiting resource; per-item transaction round trips and repeated shared authority-head
writes were.

Future guardrail: every source load gate must report normalization and durable-to-ready throughput
separately. Batch only after preserving command idempotency, monotonic authority, tenant isolation
and receipt-before-ack semantics. In particular, stop rewriting installation/channel heads for each
item and prove concurrent partition processing cannot turn out-of-order message times into stale
authority failures.

## LRN-20261001-INGESTION-103 — Source revision time is not a shared authority clock

A Slack message revision orders facts about one message. It does not order installation activity,
channel membership or channel access. Using message time for shared heads makes valid out-of-order
messages look stale and repeats high-contention writes for every item.

Future guardrail: assign each monotonic head to the fact stream that owns it. Reconcile shared
workspace/channel heads from one complete trusted authority view, then project each item's access
and lifecycle together under its own revision. A worker restart must replay authority reconciliation
before items rather than deriving authority from item timestamps.

## LRN-20261001-INGESTION-104 — Parent completion is not descendant completion

A terminal Slack channel-history page can discover threads and files whose own resources have not
yet been captured. Calling that channel window complete would hide child backlog and make a partial
run indistinguishable from a complete one.

Future guardrail: build completeness bottom-up. Verify every root cursor chain, derive the exact
thread and file children from integrity-checked pages, then require every child to be terminal and
consistent before issuing one order-independent inventory digest. Never translate an incomplete or
missing child into deletion or access revocation. Treat provider thread totals as discovery hints,
not exact counts for a bounded window.

## LRN-20261001-INGESTION-105 — Conversation identity is not restricted access

A Slack conversation ID and readable history do not establish whether it is public, private, a
direct message or a group direct message, nor whether the credential belongs to the approved human.
Treating every ID as a public channel would route restricted content under the wrong access shape.

Future guardrail: keep capability kinds explicit, bind restricted acquisition to one human identity,
revalidate provider kind/membership before history, and require nonempty current compartments. Carry
the trusted kind through normalization and adaptation so source attributes cannot relabel it. Use
the shared authorization writer for narrowing and revocation rather than a restricted-source bypass.

## LRN-20261001-INGESTION-106 — A selected Notion page is a root, not a captured document

Reading page metadata does not preserve its blocks, and completing one block page does not preserve
paginated or nested descendants. Conversely, independently preserving all currently discovered raw
pages does not prove they describe one coherent source revision.

Future guardrail: custody each descendant under a bounded page-root identity, discover children
before advancing the parent cursor, and make restart replay derive the same resources. Then require
a separate complete revision-consistent inventory before normalization. Never translate a missing
or inaccessible page into deletion or revocation without authoritative provider truth.

## LRN-20261001-INGESTION-107 — Equal revisions need an ordered capture window

Two equal Notion metadata responses do not fence a block tree unless durable ordering proves that
all descendant pages were captured after the first response and before the second. Function-call
argument order is not custody evidence, and source timestamps cannot substitute for broker order.

Future guardrail: bind each raw page to a verified source message plus partition/offset, require one
partition and unique positions strictly inside the metadata fence, and reject same-revision metadata
content conflicts. Keep the resulting inventory noncanonical until deterministic sectioning binds
every promoted byte to that accepted inventory.

## LRN-20261001-INGESTION-108 — A provider document should not create a second semantic pipeline

A revision-consistent Notion tree still needs source-specific rendering, but its semantic unit is
not different from other canonical documents. Building a separate page-Evidence and batching path
would duplicate stable section alignment, citations, entitlement visibility and downstream Think
behavior while making revocation inconsistent across document providers.

Future guardrail: keep provider acquisition and completeness provider-specific, then cross the
public connector boundary into the existing document contract. Preserve native IDs and raw
inventory lineage, take access from trusted authority rather than content, and bind the resulting
section Evidence to one exact source-referenced Document Object. Do not release downstream work
until that grounding step has a durable authorized composition.

## LRN-20261001-INGESTION-109 — Character-packed document sections amplify small revisions

Packing blocks until a target character count is deterministic for one snapshot but not stable
across revisions. A few extra characters can move the boundary, which changes the next section's
content and repeats through the remainder of a long flat document. On the governed 5,000-block
Notion corpus, one paragraph edit initially rewrote 59 sections.

Future guardrail: when a provider supplies stable native block IDs, use an explicitly versioned,
opt-in boundary policy derived from those IDs with a bounded fallback and unchanged hard character
ceiling. Preserve the default policy digest for existing documents. Measure both section churn and
durable binding cost; deterministic replay alone does not prove revision stability.

## LRN-20261001-INGESTION-110 — A signed attachment URL is transport, not document content

Notion can rotate a provider-hosted file URL and expiry without changing the page revision or file
bytes. Because the URL is present inside exact raw block custody, carrying that raw-page digest into
canonical Evidence would manufacture a same-revision content conflict from transport volatility.

Future guardrail: discover and key attachments by stable provider object identity, refresh metadata
immediately before bounded download, and retain exact raw lineage on a custody receipt. Build
canonical content only from stable document fields and verified attachment bytes. Never follow an
external or newly introduced origin under a source credential until its exact live redirect,
authorization and SSRF policy has been qualified.

## LRN-20261001-INGESTION-111 — Restrictive lifecycle must not depend on retained read access

A provider can explicitly report that a document is archived or trashed while the principal that
previously read its content is no longer entitled to do so. Requiring that principal to authorize a
tombstone would preserve stale visibility precisely when access became restrictive; treating a read
failure as the tombstone would make ambiguity destructive.

Future guardrail: give an explicit, integrity-bound restrictive provider fact a narrow lifecycle
writer that can only deactivate an existing exact predecessor. Keep it unable to create active
content or broaden access. Require a complete authorized snapshot for restoration, and continue to
treat absence and access-or-existence failures as unknown.

## LRN-20261001-INGESTION-112 — Configuration removal is revocation, not source deletion

Removing a page from an installation allowlist says that Fyralis must stop exposing it; it does not
say that the page was archived or deleted at the provider. Reusing a document tombstone for both
would corrupt lifecycle history and make later restoration depend on a false destructive fact.

Future guardrail: project trusted scope removal into the mutable authorization/entitlement head and
leave immutable content plus source lifecycle intact. Re-enable only from a fresh complete authorized
snapshot. Treat broader policy as non-authoritative for old immutable access and park incomparable
changes rather than guessing set semantics.

## LRN-20261001-INGESTION-113 — Provider version splits belong beside stable old contracts

Notion's database/data-source split is not an additive response field: it changes identifiers,
query paths and multi-source behavior. Extending the existing selected-page V1 authority would also
change canonical configuration bytes even for installations that never select a database.

Future guardrail: preserve a proven public contract and add a separately versioned authority when a
provider introduces a non-backward-compatible resource model. Pin the exact qualified API version,
validate parent identity on every discovered child and defer semantic projection until raw custody
has independently proved complete pagination and traversal. Do not accept “or newer” API versions
without qualifying their response contract.

## LRN-20261001-INGESTION-114 — Database enumeration does not snapshot row content

A terminal Notion data-source query proves which row objects were returned across that captured
cursor chain. It does not prove that separately fetched row blocks stayed unchanged while the query
was paginated or descendants were traversed.

Future guardrail: separate collection completeness from item revision consistency. Bind all query
pages first, then require every item's complete descendant chains and a later byte-equivalent
metadata read at the same revision. Keep the delivery order and partition in the durable contract.
Never translate a row missing from a later query into deletion without an explicit provider fact.

## LRN-20261001-INGESTION-115 — Custody coordinates must not become semantic row content

An unchanged Notion row captured again receives new delivery offsets and therefore new exact query
and row inventory digests. Carrying those digests into `DocumentOccurrence` attributes would change
canonical Evidence despite identical provider content and revision.

Future guardrail: preserve capture and collection inventories on receipts, but derive canonical
content identity from stable rendered source semantics. Add a recapture regression whenever a new
provider adapter crosses raw custody into Evidence. Reject property families containing unresolved
transport or pagination semantics instead of embedding volatile URLs or partial arrays.

## LRN-20261001-INGESTION-116 — Shared collection proof should be amortized, not weakened

A complete paginated collection can authorize many independently captured items. Re-decoding and
revalidating that identical collection for every item turns an otherwise bounded item pipeline into
quadratic work; skipping collection verification would instead break the authority chain.

Future guardrail: verify shared collection custody once into an immutable process-local value, then
reuse only that verified value while retaining all item-specific revision, content, access and
delivery checks. Keep durable contracts and canonical content independent of the optimization, and
retain a fully verifying single-item path for callers that do not own the shared context.

## LRN-20261001-INGESTION-117 — Revalidating a large immutable parse can recreate quadratic work

Verifying raw custody once is insufficient for scale if every child operation serializes, parses,
digest-checks and linearly searches the resulting large immutable contract again. On 11,301 rows,
that secondary validation loop alone pushed the corrected query path past 120 seconds.

Future guardrail: within one process, let an immutable verified aggregate own its exact parsed
contract and require identity when handing it to child operations. Reject reconstructed copies and
rebuild from raw custody after restart. Keep all current-authority and child-specific checks; the
optimization applies only to repeated validation already proven by the same immutable owner.

## LRN-20261001-INGESTION-118 — A computed provider field is not necessarily a complete value

One API object may mix self-contained computed scalars with relationship-backed arrays that require
another paginated endpoint and can be incomplete when related access is missing. Treating every
computed-looking field as an ordinary JSON value silently turns transport truncation into company
state.

Future guardrail: classify each provider property by its completeness contract. Admit a closed
variant only after strict shape validation; require separate terminal custody and access proof for
paginated or relationship-backed variants. Preserve explicit unsupported/incomplete outcomes rather
than flattening them into empty or partial canonical Evidence.

## LRN-20261001-INGESTION-119 — Current provider lineage must survive beyond the latest inventory

A complete provider query proves what it returned, not that every previously stored child still
belongs to the returned set or ceased to exist. Restricting only the newest inventory can therefore
leave older canonical Evidence visible, while treating absence as deletion can destroy valid state.

Future guardrail: persist stable provider-parent lineage atomically with each immutable canonical
revision, retain old lineage for audit and resolve enforcement targets through the current head.
Keep lineage lookup separate from the later authority transition so persistence alone cannot infer
deletion, revoke access or release work.

## LRN-20261001-INGESTION-120 — Recheck lineage under the mutation lock

Selecting current documents and later mutating their entitlement in separate transactions leaves a
race: a row can move to another parent after selection and be revoked from its old scope. A trusted
selection is therefore only a candidate set, not final mutation authority.

Future guardrail: when a lifecycle or access mutation depends on current source lineage, lock the
canonical head and recheck the exact immutable revision attribute in the same transaction as the
mutation. Treat a mismatch as an explicit no-op. Keep installation-level admission fencing as a
separate composition responsibility so new stale-authority writes cannot escape the candidate scan.

## LRN-20261001-INGESTION-121 — Provider schema custody does not prove dependency completeness

A provider can return a valid schema object while omitting relationship configuration that the
current integration is not permitted to see. Exact custody and strict response shape therefore prove
what was returned, not that every semantic dependency was returned or accessible.

Future guardrail: retain provider schema as an independently versioned raw fact before interpreting
complex properties. Require explicit dependency enumeration plus current access and terminal item
pagination before admitting relationship-backed or computed values into canonical Evidence. Never
use a successful schema read by itself to enable readiness.

## LRN-20261006-INGESTION-122 — Provider pagination URLs are data, not request authority

A provider response can include both the opaque cursor needed for continuation and a complete next
URL. Following that URL would move origin/path authority from reviewed configuration into mutable
response content, and re-encoding an already encoded provider ID can silently select the wrong item.

Future guardrail: retain returned URLs only inside exact raw custody. Continue through the configured
client and reviewed endpoint using the opaque cursor, preserving provider-documented encoded IDs
exactly once. Reject malformed IDs before HTTP and prove child ordering separately when terminal
pagination must fall inside a revision fence.

## LRN-20261006-INGESTION-123 — Scheduling preference is not a revision fence

Lexical resource order can make a single worker usually read descendants before closing metadata,
but concurrent leases can invert completion order. A complete page chain can therefore still belong
outside the row revision window even though every individual request succeeded.

Future guardrail: establish completeness from immutable delivery evidence, not expected scheduler
order. Require every declared descendant's terminal same-partition chain strictly inside verified
opening and byte-equivalent closing facts, and reject the whole inventory on a race. Do not bind an
unversioned collection schema to a row revision merely because both share an installation generation.

## LRN-20261006-INGESTION-124 — Prove complete values before replacing a truncated projection

A provider's collection/query representation can carry a convenient but truncated property array,
while a separate paginated endpoint supplies the complete value. Replacing the projection as soon as
the extra pages exist would silently create two semantic paths and could admit dependency-bearing
families without their access proof.

Future guardrail: first build a pure materializer that replays the exact completeness receipt and
admits only self-contained value families. Change canonical Evidence in a separate boundary with
explicit old/new compatibility assertions and a complete consumer scan.

## LRN-20261006-INGESTION-125 — A complete semantic source must replace its incomplete fallback

Making complete property custody optional at the canonical adapter would preserve a caller-selected
path to truncated state and create two valid digests for the same source revision. It would also
lose the custody fact that justifies the newly admitted bytes.

Future guardrail: once compatibility is proven, make the complete input mandatory, delete the old
fallback and propagate its immutable receipt through projection. Keep runtime composition separate
until it can satisfy the stronger adapter contract end to end.

## LRN-20261006-INGESTION-126 — A selected Drive root is not an effective ACL

Google Drive discovery authority answers which tree Fyralis may inspect. It does not prove who can
read each descendant: files can carry direct, inherited, group, domain or public permissions, and
the observed change feed is scoped to the authenticated principal or Shared Drive.

Future guardrail: bind the exact provider principal and root before acquisition, call configured
root access a ceiling, and preserve per-file permission capability as a later explicit fact. Never
promote root selection or principal visibility into fine-grained Evidence authorization. Do not
require edit privilege merely to obtain a Docs revision token; prove a read-only consistency fence.

## LRN-20261006-INGESTION-127 — Consistency compares provider facts, not JSON formatting

A metadata-before/content/metadata-after fence must detect a changed provider fact without treating
JSON key order or whitespace as a revision. Conversely, retaining only parsed equality would lose
the exact bytes needed for later custody and replay verification.

Future guardrail: compare one explicit stable metadata field set logically, while preserving and
digesting each exact response independently. Recheck trusted authority after the fence. Call this a
provider-free read fence until live behavior proves that the selected metadata changes for every
relevant Docs content change; do not silently substitute an edit-only revision token.

## LRN-20261006-INGESTION-128 — A selected tree must issue descendant identities

Accepting an arbitrary file ID merely because the installation has some selected root would erase
the root boundary. Conversely, recursive provider listing without total page, file and depth bounds
turns one selected folder into unbounded work.

Future guardrail: derive descendants only from exact provider parent edges, scope Shared Drive
queries explicitly, reject duplicates and escapes, and emit one authority-bound inventory. Content
readers may consume an issued identity only after the inventory itself has a complete revision and
custody proof; absence in a partial crawl never means deletion.

## LRN-20261006-INGESTION-129 — A valid contract is not an issued capability

A caller can construct a schema-valid inventory with the right installation digest. Schema and
authority validation therefore cannot prove that the provider crawl actually issued its file IDs.

Future guardrail: until durable raw custody can reproduce an inventory, keep its authorization
process-local and bind reads to a digest issued by the same bounded client. Persisted or cross-process
consumers must reverify exact raw pages and completeness; never promote a public contract into a
bearer capability merely because it is frozen and well formed.

## LRN-20261006-INGESTION-130 — Complete crawling needs a provider change window

A fully paginated hierarchy is not one provider snapshot when mutations can occur between pages.
Comparing only the opening and closing root metadata misses descendant additions, moves and
removals. Conversely, interpreting individual change records correctly requires ancestry and
lifecycle facts that a first crawler may not yet own.

Future guardrail: acquire a provider start token before the crawl and require a bounded terminal
zero-change drain afterward before issuing completeness. Prefer conservative retry when the feed's
scope is broader than the selected subtree. Persist the exact raw crawl and token chain before using
the closing token across a restart, and never infer deletion from a missing item or partial feed.

## LRN-20261006-INGESTION-131 — Durable bytes do not select the current source fact

An immutable raw object and its matching digest prove that bytes were retained unchanged. They do
not prove that those bytes came from the current installation, form a complete request chain or are
the control plane's selected inventory. A caller can construct schema-valid receipts just as it can
construct schema-valid inventories.

Future guardrail: separate byte integrity from current authority. Rebuild source semantics from the
exact raw chain, bind every object identity to tenant/source/install generation and require a
trusted current-receipt lookup before replay can authorize downstream work. Keep opaque cursor
values inside raw custody and expose only hashes in operational receipts.

## LRN-20261006-INGESTION-132 — Page delivery is not bundle completeness

Object persistence and broker confirmation establish durable delivery for one exact provider page.
A multi-page hierarchy can still stop after any confirmed page, so neither topic order nor the
presence of a terminal-looking response independently selects a complete source snapshot.

Future guardrail: reuse the shared per-page custody contract, but make complete-bundle selection a
separate atomic control-plane transition over the exact ordered receipt set. Normalizers must begin
from that selected bundle, not from whichever raw messages happen to be visible.

## LRN-20261006-INGESTION-133 — Immutable custody history needs a separate current pointer

Putting mutable currentness on a complete custody row would either destroy history or allow two
selectors to race around an absent row. Receipt shape and a matching digest also cannot substitute
for replaying the exact stored source chain.

Future guardrail: semantically replay raw custody before state mutation, retain complete bundles
immutably, and choose one through a separately locked expected-predecessor pointer while holding the
current installation lock. Include the exact receipt digest in the database relationship from the
pointer to immutable history; do not rely on an application-only equality check. Scope predecessor
comparison to the current installation generation so a fenced older generation cannot block the
new generation's first selection.

## LRN-20261006-INGESTION-134 — Durable scheduling follows source-specific completion

An acquisition lease proves exclusive work ownership, but it does not define when a multi-page
source snapshot is complete. Conversely, a complete source receipt does not pace its next poll.
Inventing a synthetic provider page merely to reuse a single-page cursor would blur those meanings.

Future guardrail: let the source-specific ledger establish durable completeness, then defer the
still-leased resource. If the process stops between those transitions, prefer an immediate
idempotent retry over scheduling unselected work. Recheck both provider authority and lease fencing
after network and custody work.

## LRN-20261011-INGESTION-135 — Content custody must retain discovery lineage

A metadata/content/metadata fence can be internally consistent while still lacking proof that the
file belonged to an approved source hierarchy. Conversely, a selected inventory does not preserve
the document bytes needed for deterministic downstream replay.

Future guardrail: bind content custody to the exact selected root receipt and replayed inventory,
then verify that lineage before reading content objects. Preserve each exact fence response rather
than collapsing it into parsed content before custody.

## LRN-20261011-INGESTION-136 — Structural completeness does not imply access completeness

A deterministically parsed document can still lack any trustworthy statement about which users and
groups may read it. Reusing a selected-root access ceiling as the file entitlement would turn source
selection into fabricated authorization. Conversely, binding semantic content identity to raw JSON
formatting would create false revisions without improving custody integrity.

Future guardrail: retain structural normalization as an entitlement-free intermediate until the
provider's effective file-access capability is proved. Keep semantic structure, exact source bytes
and aggregate custody identity as distinct digests, and fail closed on unsupported semantic content
rather than silently producing an incomplete canonical document.

## LRN-20261025-INGESTION-137 — A provider permission list is still not an entitlement

A complete permission listing can race with the content it is intended to protect, so one list does
not establish a contemporaneous source fact. Even a stable list contains provider principals,
groups, domains, inheritance and deletion metadata—not Fyralis's company authorization policy.
Raw ordering and formatting can also vary without changing access.

Future guardrail: bracket the exact content read with bounded complete permission pagination and
compare strict normalized facts, while retaining exact pages for later durable replay. Never turn a
selected root, provider group/domain entry or deleted permission into an entitlement implicitly.
Require an explicit company-policy conversion with verified directory/group authority before route
release.

## LRN-20261025-INGESTION-138 — Custody must preserve the permission fence, not just its pages

Individually durable permission pages do not prove which document read they surrounded, whether a
page chain terminated, or whether the opening and closing permission sets were equal. Storing only
the normalized set also discards the provider bytes needed to audit parsing and cursor completeness.

Future guardrail: bind both exact page chains to the exact document-custody receipt and replay root,
document, cursor, byte and semantic-set lineage before reissuing the fence. Make duplicate delivery
idempotent, but keep current-receipt selection and authorization-policy conversion explicit later
transitions rather than properties inferred from object-store presence.

## LRN-20261025-INGESTION-139 — Unresolved access must reduce availability, never widen visibility

A complete provider ACL can contain stable user/group permission IDs alongside email, domain and
public-looking display data. Only the opaque ID plus its verified provider type is suitable for a
trusted identity binding; guessing from email or interpreting a domain/`anyone` grant as all tenant
users would turn uncertainty into excess access.

Future guardrail: bind exact source IDs through a versioned authority-scoped policy, include the
policy digest in the effective ACL version, and omit unresolved or deleted grants. If nothing maps,
emit unavailable access. Add broader domain or public semantics only after an explicit company
directory/policy authority proves what those scopes mean for that tenant.

## LRN-20261025-INGESTION-140 — A valid entitlement contract is not proof of derivation

An entitlement can pass schema validation while containing caller-selected principal IDs. Merely
matching an ACL-version string does not prove those IDs came from the custodied permission set and
trusted identity policy.

Future guardrail: at the first canonical projection boundary, derive access from exact custody and
trusted policy inside the adapter or require an independently issued capability. Do not accept a
caller-built authorization result as proof simply because its shape and digest fields are valid.

## LRN-20261025-INGESTION-141 — Durable Evidence is not permission to release a route

A transactional document writer can safely retain canonical sections and an ingest receipt while
its older outbox publication step lacks the grounding and current-authorization fences required by
the source-neutral ingestion path. Treating durable storage as route readiness would bypass those
separate decisions.

Future guardrail: stop an older document path at its source-specific pending outbox until an
explicit bridge creates durable grounding work and enters the sole current-authorization READY
writer. Assert the absence of generic routes and readiness rows at the persistence boundary; never
use legacy outbox acknowledgement as implicit approval.

## LRN-20261025-INGESTION-142 — Multi-section custody must fan out before shared readiness

A document revision can atomically store many changed sections under one source-specific route,
while grounding and current authorization are Evidence-specific. Publishing the aggregate through
an older outbox loses that per-Evidence gate and can accidentally create unguarded work.

Future guardrail: translate each eligible section member into a deterministic guarded route and
grounding item, retain the aggregate route as the restart boundary, and reject unsupported
lifecycle members until their semantics are explicit. Keep readiness empty after grounding; only
the shared authorization coordinator may promote it.

## LRN-20261025-INGESTION-143 — Source scope and document entitlement are independent gates

A selected root compartment proves that a principal may enter that source boundary; it does not
prove the principal appears in a child document's current fine-grained ACL. Evaluating only generic
installation/file/item heads can therefore overstate route readiness even when final Evidence reads
would later deny the prompt.

Future guardrail: require current document-entitlement visibility inside the sole READY decision,
not only at Retrieval or prompt construction. Preserve both checks so access narrowing prevents the
route from being claimed and independently denies already-stored Evidence.

## LRN-20261026-INGESTION-144 — Root restriction must be one authority transaction

A selected-root removal can invalidate many file-scoped routes at once. Applying those scope heads
in separate transactions creates a visibility window and can leave a partially accessible root when
one later member has a stale or conflicting authority version.

Future guardrail: expand the restriction only from the exact prior inventory, validate every target
before mutation and commit all scope heads plus their route/Evidence invalidations in one database
transaction. Keep refresh work outside that transaction: uncertain provider reads must never delay
the immediate fail-closed restriction, and they must not be mistaken for restoration authority.

## LRN-20261026-INGESTION-145 — A retry receipt must describe the result, not transient CAS input

Compare-and-swap needs the predecessor observed before an external read, but that predecessor is no
longer current after a successful commit. Including it in a completion receipt makes an otherwise
identical retry produce different proof even when all selected bytes and policy are unchanged.

Future guardrail: use the predecessor only as an internal concurrency fence and make the public
receipt identify the requested action plus resulting immutable lineage. Prove that retry returns the
same receipt and adds no custody writes. If avoiding the repeated provider read becomes necessary,
add a durable execution journal rather than weakening the current-selection compare-and-swap.

## LRN-20261026-INGESTION-146 — A current read must remain current through its externalized effect

A trusted current-head lookup followed by a separate canonical write is still racy: another worker
can advance the head between those operations, leaving the new Evidence labelled as reconciled from
lineage that was no longer current when it was admitted.

Future guardrail: for a bounded synchronous composition, lock every control-plane head that defines
currentness until the canonical write and guarded work admission finish. If that lock duration is no
longer operationally acceptable, replace it with a durable execution record plus a final authority
fence; do not weaken the check to an unlocked read or treat canonical persistence as access
restoration.

## LRN-20261027-INGESTION-147 — Complete-document absence proves retraction, not provider deletion

A complete successor document revision can prove that one prior section is no longer active while
still saying nothing about why the provider file changed. Rejecting the whole revision leaves stale
ready work, but calling the section deleted incorrectly promotes a document-local fact into a
provider lifecycle claim.

Future guardrail: preserve the immutable old Evidence, project the exact section source item as
`retracted`, and park its governed route through current authorization. Apply every retraction from
one revision atomically before admitting new work. Reserve provider deletion, move and access-loss
claims for explicit source authority facts.

## LRN-20261027-INGESTION-148 — Durable scheduling proof is not action-effect proof

Persisting an authority-bound action, lease and completion digest solves restart ordering but does
not prove that the external read or canonical mutation represented by that digest was valid. Treating
an opaque worker result as provider truth would merely move an untrusted claim into a durable table.

Future guardrail: keep the scheduler source-neutral about effects, revalidate current authority at
claim and first completion, and require each later executor to derive its result digest from a typed,
independently validated receipt. Grant table access only with the deployed worker boundary that owns
that receipt. Preserve expired attempts rather than overwriting them during reclaim.

## LRN-20261027-INGESTION-149 — Complete crawl absence proves visibility loss, not move cause

A complete, stable selected-root crawl establishes what the configured provider principal can see.
If a previously tracked file is absent, Fyralis must restrict it, but the same observation can result
from a physical move, permission narrowing, trash or deletion. Naming one cause would overstate the
source fact and can drive incorrect downstream lifecycle.

Future guardrail: model the immediate fact as selected-root visibility, apply the fail-closed access
consequence for previously tracked state, and retain provider cause as unknown until an explicit
authoritative event proves it. Reuse the complete bounded crawl rather than adding a parallel parent-
walk whose custody and consistency semantics differ.

## LRN-20261027-INGESTION-150 — A completion hash without its receipt is not restart state

A digest can prove equality only when the corresponding value is available. Persisting an opaque
action-result hash leaves a restarted coordinator unable to recover the decision, validate its type
or drive the next transition, and lets unrelated result kinds share the same completion API.

Future guardrail: durably retain the exact bounded typed receipt beside its canonical digest and
validate it against the leased action before commit. Keep observation receipts separate from effect
receipts: a visibility-loss observation cannot substitute for proof that the required restriction
was applied.

## LRN-20261027-INGESTION-151 — A typed decision does not prove its source bytes were custodied

A pure resolver can emit a perfectly valid visibility result from caller-constructed inventories.
Persisting that result makes it recoverable, but it still does not establish that a restarted system
can reproduce the underlying provider observation or detect substituted source bytes.

Future guardrail: compose semantic resolution with exact aggregate custody receipts, replay every
referenced raw object before deriving the decision, and retain both receipt identities with the
typed result. Recheck current authority at commit because replay itself cannot prevent control-plane
state from changing concurrently.

## LRN-20261027-INGESTION-152 — Restrictive effect proof must precede lifecycle completion

A complete successor crawl can prove that a tracked item is no longer visible, but persisting that
observation as a completed refresh before revoking access leaves a window where stale routes remain
claimable. Conversely, calling the observation a deletion invents provider semantics.

Future guardrail: preserve the neutral visibility fact, apply the idempotent monotonic restriction
first, and complete the original action only with a combined observation-plus-effect receipt. If the
effect succeeds and completion is interrupted, retry the same effect; never compensate by restoring
access or weakening the journal fence.

## LRN-20261027-INGESTION-153 — A multi-action plan needs one terminal successor inventory

Selecting a successor root per completed file action creates two failures: the first selection
invalidates remaining plan leases, and concurrent actions can bind downstream state to different
complete crawls. Both are possible even when every individual custody receipt is valid.

Future guardrail: persist action effects against the unchanged prior head, bind every membership
observation to one successor identity, and advance the shared root only after the plan is terminal.
Use compare-and-swap against the exact prior and make already-selected exact replay deterministic;
do not add another durable journal when the current pointer already supplies recovery state.

## LRN-20261027-INGESTION-154 — New membership is not current content or authorization

A complete inventory can prove that a file is now visible and identify its metadata, but it cannot
prove the document body, stable permission set or company identity mapping. Granting access or
projecting from inventory alone would collapse three distinct authority boundaries.

Future guardrail: first make the shared successor current, then perform the complete content and
permission fence with raw custody and policy-bound selection. Keep the resulting selection deny-by-
default; canonical projection, grounding and scope restoration must remain later explicit effects.

## LRN-20261027-INGESTION-155 — New and refreshed documents should converge before readiness

Once both paths have an exact current content/permission selection, their canonical and grounding
semantics are identical. Separate writers or readiness lanes would create needless behavioral drift
and another place to bypass access gates.

Future guardrail: reuse the locked current-selection adapter, canonical projector and guarded
grounding bridge, while retaining distinct source receipts for audit. Converge before grounding and
authorization, not by weakening the acquisition lineage that precedes them.

## LRN-20261027-INGESTION-156 — Unknown permission direction requires restriction before read

A provider change notice says a tracked file changed; it does not establish whether effective
access narrowed, widened or stayed equal. Waiting for the content/permission read and current-state
selection before restricting leaves old Evidence readable if the provider fails, the process
crashes or a compare-and-swap loses a race.

Future guardrail: validate trusted local lineage first, then revoke before external I/O and carry
that effect in the typed result. Recheck the actual restrictive head transactionally before durable
lifecycle completion. Restore only from a later independent current-grounding and entitlement
proof; never compensate for refresh failure by reopening old access.

## LRN-20261027-INGESTION-157 — Current bytes are not sufficient restoration authority

A successful compare-and-swap proves which content, permissions and mapping policy are current. It
does not prove that canonical members have grounded their required Object or that their routes pass
the current principal and access evaluator. Restoring at selection time would bypass the same gates
used by every other source.

Future guardrail: bind restoration to the exact current selection and matching canonical receipt,
require complete grounding for the whole guarded set, and release only through the sole shared
authorization evaluator. Return success only for an all-READY set; stale or partial inputs remain
fail closed.

## LRN-20261027-INGESTION-158 — Converge source paths only after their authority differs

A refreshed file and a newly visible file require different upstream proofs: one is a restricted
tracked lifecycle action, while the other is a membership and promoted-successor acquisition. Once
both hold the same exact current document selection and matching canonical/grounding receipts, their
positive authorization semantics are identical.

Future guardrail: retain distinct acquisition wrappers and audit identities, then share the smallest
post-convergence authorization core. Do not duplicate current-state locks or readiness writers, and
do not weaken upstream lineage merely to make paths look uniform earlier.

## LRN-20261027-INGESTION-159 — Root promotion invalidates old-root document selections by design

A document selection is current only while its exact root custody receipt is current. Selecting
changed content under the prior root and then promoting the successor does not preserve that
selection; the state join correctly rejects it, even if the file remains visible in both roots.

Future guardrail: terminalize pre-promotion work with custody-backed membership, restrictive effect
and an exact predecessor head—not successor content. Promote one shared successor, then acquire and
select content against that current root. Prove the predecessor again during compare-and-swap so a
concurrent document advance fails rather than being overwritten.

## LRN-20261027-INGESTION-160 — Post-promotion retry needs two predecessor identities

The first successor-bound selection must compare against the pre-promotion document head retained
by the continuation result. An exact retry instead sees the newly selected successor document as
current. Treating both attempts as if the old predecessor were still current breaks idempotence.

Future guardrail: use the durable old digest for the first compare-and-swap, but recognize an
already-current byte/policy/time-identical successor selection and replay against its own digest.
Any different current selection remains a collision.

## LRN-20261027-INGESTION-161 — Correct replacement requires deleting the old executable route

Adding a corrected versioned receipt does not replace an architecture while downstream consumers
and lifecycle completion still accept the old receipt. Both paths remain available to future
composition, even if current tests prefer the new one.

Future guardrail: after proving a replacement, search every producer and consumer, migrate all
current effects, and delete the superseded executable surface in the same cleanup gate. Preserve
old receipt models only when retained evidence must remain readable; historical readability must
not imply current executability.

## LRN-20261027-INGESTION-162 — Successor inventory is a plan prerequisite, not a root-event effect

File membership cannot be resolved from a change record alone; it needs one complete successor
inventory whether or not the provider also reported that the selected root changed. Tying successor
acquisition only to an explicit root-refresh action therefore makes ordinary file plans depend on
caller-injected process memory or repeated crawls.

Future guardrail: custody and durably stage one successor per admitted plan while the exact prior is
still current. Let every membership/root action consume that identity, promote it only after all
actions complete, and reject a different successor rather than replacing plan history.

## LRN-20261027-INGESTION-163 — Resume durable acquisition before repeating provider I/O

Once a provider snapshot has been custodied and bound to a plan, retrying acquisition first can
observe a newer valid snapshot and turn successful crash recovery into a lineage collision. The
durable result—not the provider—is the first retry authority.

Future guardrail: look up the exact plan result before provider I/O, validate its tenant,
installation, generation, root and prior lineage, and return it on exact retry. Reject ambiguity;
never maintain a caller-injected parallel result path.

## LRN-20261027-INGESTION-164 — A complete journal can still have pending terminal convergence

Completing the final leased action and selecting the successor root are intentionally separate
transactions. Treating `no claim` as fully converged loses the crash window between them.

Future guardrail: before returning idle for a complete successor-dependent plan, idempotently replay
its terminal transition from durable inputs. Keep plans that only restrict access independent of
provider capture and successor promotion.

## LRN-20261027-INGESTION-165 — Persist the unfinished effect, not reconstructible authority

A promotion receipt is deterministic from the complete journal, immutable successor stage and
current-root selection. Persisting it again would add a second copy of authority while still failing
to record whether post-promotion document acquisition finished.

Future guardrail: derive and persist the smallest unfinished effect from authoritative completed
inputs. Bind it to their digests, make its lease/result restartable and keep the authoritative
transition replayable from its original store. Do not duplicate a receipt merely because a later
worker needs to consume it.

## LRN-20261027-INGESTION-166 — Retry identity includes every selection-affecting input

Stable source bytes are insufficient for exact retry when document selection also depends on an
observation time and permission policy. Re-supplying either from a later worker invocation can turn
successful recovery into a collision or change access meaning.

Future guardrail: before composing a restartable effect worker, enumerate every input that affects
its durable output identity. Freeze those inputs with the obligation, validate their authority and
digest before leasing, and reject missing legacy state instead of inventing a replacement.

## LRN-20261029-INGESTION-167 — One provider token can have different coverage by surface

An API and its webhook system can expose different subsets under the same account. Fireflies API
reads are bounded by what the verified principal may access, while ordinary Webhooks V2 are tied to
meetings that principal owns. Naming the whole installation after only one surface either hides
read breadth or invents completeness.

Future guardrail: model installation coverage as the strongest claim common to its qualified
surfaces, and record narrower per-surface behavior explicitly. Verify principal identity before
reads, require separate proof for elevated/team-wide modes and never infer deletion from a surface
that cannot prove complete inventory.

## LRN-20261029-INGESTION-168 — A source catalog should not imply unimplemented stages

Adding a source to a Cartesian topic catalog silently provisions normalized, control and DLQ
surfaces even when only raw custody exists. A separate static deployment manifest can also drift
from that runtime catalog, leaving an accepted producer without a deployable topic.

Future guardrail: make active source/stage pairs explicit, reject unimplemented pairs, and compare
the runtime catalog with disposable infrastructure whenever a source first crosses Kafka. Prove at
least one exact provider-shaped record through the real local object-store and broker adapters.

## LRN-20261029-INGESTION-169 — Redundant source clocks are consistency checks, not choices

A sanitized Fireflies fixture carried three supposed representations of the same meeting start but
one epoch value differed from the ISO timestamp. Choosing any one silently would make revision and
ordering behavior depend on an arbitrary field while hiding bad source custody.

Future guardrail: when a provider supplies redundant identity, time or revision facts, normalize
their representation and require agreement before canonicalization. Correct an inconsistent test
fixture rather than weakening the production check; quarantine inconsistent live input instead of
guessing which field is authoritative.

## LRN-20261029-INGESTION-170 — Internal grounding authority is not source access authority

A canonical section must be visible to the principal that binds it to an exact source Object, but
that implementation requirement does not prove that any company user may read the source. Reusing
an ordinary tenant principal at this stage would silently turn incomplete access knowledge into a
positive authorization decision.

Future guardrail: when durable projection must precede complete access qualification, use one
deterministic internal-only entitlement for the smallest trusted operation, keep all user routes
pending and require the later access boundary to replace it from complete current source facts.
Never interpret an internal projection/grounding entitlement as provider-derived visibility.

## LRN-20261029-INGESTION-171 — Human-facing privacy labels are not provider wire contracts

A provider guide can explain who a privacy option intends to include without documenting the raw
API enum or the shape of explicit-share records. Guessing those values would make a sanitized test
look complete while live inputs either fail unexpectedly or, worse, grant broader access.

Future guardrail: convert access only through an authority-bound mapping of exact observed values,
bind the decision to the connector installation and generation, and make unknown or incomplete
facts unavailable. When an external/public scope cannot be represented exactly, under-grant it and
leave its live wire qualification explicit rather than expanding it to tenant-wide access.

## LRN-20261029-INGESTION-172 — Delivery time is not source revision time

Fireflies changes a webhook's delivery timestamp on retry, but keeps `reprocessed_at` stable for
retries of one changed meeting and increases it for later changes. Ordering by the convenient
top-level timestamp would therefore turn transport attempts into false source revisions.

Future guardrail: verify and retain exact event bytes, deduplicate by authority-bound source event
identity, and use only a provider-documented change marker for ordering. Treat notifications as
wake-ups; hydrate exact source state and compare its semantic revision before changing canonical
content. When no trustworthy change marker exists, do not invent ordering from arrival time.

## LRN-20261029-INGESTION-173 — Attribution must survive the smallest retrieval unit

A document can carry correct provider-authority attributes while its independently retrieved
sections expose only generic document metadata. If the warning exists only at document level or in
the first section, retrieval can return a later inferred action item as though it were human text.

Future guardrail: inspect the exact unit presented to retrieval and models. Repeat a concise
authority label inside every independently selectable derived-content unit, while retaining
structured lineage for trusted code. Never assume parent metadata accompanies a child chunk unless
the executable retrieval contract proves it.

## LRN-20261029-INGESTION-174 — Executable load must reconcile configured and contract ceilings

The first representative Fireflies run failed before measuring throughput: normalization allowed an
8,000-character section while the typed section contract inherited a 4,096-character string limit.
Every small fixture passed because none crossed the contradictory boundary. The failure was a
contract inconsistency, not provider scale or machine capacity.

Future guardrail: derive nested payload limits from one documented ceiling or assert their ordering
directly. Include at least one representative item that crosses ordinary fixture sizes before
claiming a source can handle long content. When load exposes a mismatch, fix the smallest incorrect
contract and retain the load as a regression rather than lowering the workload to make it pass.

## LRN-20261029-INGESTION-175 — Delegated organization authority does not make one bearer token organization-wide

Domain-wide delegation permits a trusted service account to request access on behalf of approved
mailbox subjects; it does not make one access token valid for every mailbox. A configuration can
therefore select many mailboxes while each concrete provider request still executes under one
subject-specific credential.

Future guardrail: bind runtime credentials to the exact provider subject they represent, reject a
different resource subject before I/O and verify the provider-returned principal/profile. Keep the
broader installation selection separate from the narrower credential binding. Apply the same rule
to other delegated APIs rather than interpreting an administrator or service identity as universal
content authority.

## LRN-20261029-INGESTION-176 — Exact source relationships need stable identities and distinct evidence spans

The first Gmail projection tried to bind the same subject span to both a message Object and a thread
Object. The registry correctly treated the second resolution as an attempted correction. A second
self-review found that subject-derived Object names would change under an ordinary edit while the
source identity and deterministic registration command stayed fixed.

Future guardrail: when one Evidence unit has several exact source relationships, provide a distinct
trusted textual coordinate for each relationship rather than overwriting one mention resolution.
Derive Object registration commands and canonical source names from immutable provider identity,
not mutable content such as titles or subjects. Keep human labels in Evidence and aliases unless a
separate rename protocol is explicitly qualified.

## LRN-20261029-INGESTION-177 — Duplicate suppression must follow authorization and use a portable digest

An occurrence revision digest correctly included Gmail generation, mailbox and provider IDs, which
made it unsuitable for recognizing the same delivered content in two mailboxes. Removing those
coordinates from canonical identity would instead erase custody and access. The safe boundary is a
second, noncanonical equivalence key.

Future guardrail: preserve exact source occurrences and derive a separate guarded portable digest
only for presentation/retrieval. Filter candidates through current authorization before grouping,
require more than one weak provider assertion to match and never let fusion broaden visibility or
rewrite canonical lineage. Treat an earlier access observation as stale even when it is more
permissive; timestamps are part of revocation correctness, not test decoration.

## LRN-20261029-INGESTION-178 — A discovery filter is not automatically an incremental-change filter

Gmail can list messages under an arbitrary query and repeated label ceiling, but its history feed
does not reproduce that complete predicate. Reusing the unfiltered change stream would silently
capture outside the configured ceiling; comparing a later filtered list and calling every absence a
deletion would erase the distinction between deletion, policy exclusion and provider ambiguity.

Future guardrail: before claiming incremental convergence, prove that the provider's change feed
has the same selection semantics as initial discovery. Otherwise keep that mode disabled or design
an explicit complete-inventory/excluded-state reconciliation. Never let a convenient cursor widen
source authority or turn absence into destructive lifecycle evidence.

## LRN-20261029-INGESTION-179 — Child interpretation must replay custody, not enlarge semantic parents

When a parent capture already seals child bytes, adding those bytes to a later semantic parent
contract duplicates custody and makes large parents expensive to validate. Keep the parent
semantic contract descriptor-only. A child interpreter should replay the sealed unit, verify the
complete parent contract and then select one exact child. Unsupported or unsafe children need
typed parked outcomes; an empty document is not successful interpretation.

## LRN-20261029-INGESTION-180 — Acceleration signals must not become recovery cursors

A provider wake-up can name a mailbox and newer marker while still being duplicated, delayed or
dropped. Persisting that marker as the completed cursor would claim work that has not been listed,
custodied or classified. The safe use is narrower: verify the delivery outside the content parser,
coalesce notifications and make the existing durable resource eligible sooner. Its prior cursor
continues to drive `history.list` and advances only after custody and classification.

Future guardrail: separate “work may exist” from “work is complete.” Notification acknowledgement,
cursor advancement and content custody need independent proof boundaries. Missing acceleration
must degrade to polling, not data loss.

## LRN-20261029-INGESTION-181 — Restrictive snapshots require full authority coordinates

A lifecycle snapshot identified only by subject, container and item can look internally coherent
while belonging to another tenant, installation generation or authority digest. Using it in an
entitlement decision would turn a safe restrictive overlay into a cross-authority substitution
surface.

Future guardrail: bind every derived access/lifecycle snapshot to tenant, source instance,
installation, immutable generation and authority digest as well as the source item. Revalidate the
current installation on reads, not only writes, and reject structurally valid snapshots whose full
authority differs from the stored occurrence.

## LRN-20261029-INGESTION-182 — Governed restart custody must bind stable work and replay typed facts

A component capture keyed by request position can safely preserve exact bytes, but it cannot serve
as the command identity for a governed resource whose cursor changes across many pages. Conversely,
raw provider bytes alone force restart code either to refetch or to duplicate the provider parser.

Future guardrail: keep the immutable raw provider bundle, but let the governed worker seal it beside
the already validated typed page under the stable acquisition-resource command. On restart, verify
authority, resource and both digests, restore the exact typed contract, reapply idempotent lifecycle
facts and only then advance the cursor. Preserve older component custody APIs only when they have no
active competing runtime path, and state that lifecycle explicitly.

## LRN-20261029-INGESTION-183 — Low-click onboarding cannot substitute for provider coverage

A bot can look operationally simple while requiring installation in every chat and lacking prior
history. Conversely, a user-account session can enumerate every dialog that one account sees but
cannot become an organization-wide administrator grant. Treating either surface as “one-click
Telegram” would hide a material completeness boundary.

Future guardrail: start source onboarding design from the exact historical and live authority the
provider exposes. Remove avoidable repetition with automatic inventory and bulk policy, but state
unavoidable user consent and coverage limits directly. Never compensate for a narrow provider grant
by widening Fyralis access, guessing company completeness or adding a second credential topology
without a measured failure.

## LRN-20261029-INGESTION-184 — Interactive authorization output can itself be a credential

A QR-login link is operationally a prompt, but its embedded token can authorize an account session.
Treating it like ordinary diagnostic state would expose a credential through representations,
logs or fixtures. Verification codes, passwords, API secrets and session material are even clearer
examples and do not belong in durable connector contracts.

Future guardrail: model only the minimum authorization state needed to drive the UI. Wrap ephemeral
login links as secrets, never model entered codes or passwords, persist only secret references and
the verified provider account identity, and keep process errors free of provider response bodies.

## LRN-20261029-INGESTION-185 — Account-wide streams must be scoped before raw custody

A user-account client may receive updates for every dialog visible to that account even when the
installation selected only a subset. Storing the complete account stream and filtering during
normalization would already custody excluded DM or group content and make source selection a false
boundary.

Future guardrail: require the provider adapter to emit exact per-resource pages or batches whose
declared dialog identities are all inside current installation authority, then verify that binding
again before raw custody. Preserve the selected exact payload without interpreting it at custody;
cross-check its internal semantics during deterministic normalization. Never use downstream access
filtering to justify over-collection upstream.

## LRN-20261102-INGESTION-186 — Resource cursor versions are not a global semantic clock

Independent acquisition resources need local cursor versions for fencing and restart, but those
numbers describe progress within separate work streams. Sorting or comparing them across an update
stream and many history streams would fabricate source chronology and could make an older leased
page appear semantically newer.

Future guardrail: keep acquisition cursor advancement, raw custody and semantic lifecycle ordering
as distinct contracts. Replay the exact prepared custody intent after a crash instead of
recomputing time-dependent fields, and assign lifecycle order only from trusted provider facts or a
separately specified ordered delivery boundary.

## LRN-20261103-INGESTION-187 — Provider-free fixtures must pin current documented routes

The first Grafana mock used a beta route version that resembled adjacent App Platform APIs but was
not the current stable folder/dashboard route. A mock can be internally perfect and still prove the
wrong integration when its endpoint contract is inferred rather than checked at implementation
time.

Future guardrail: before sealing provider fixtures, reconcile every route version, pagination shape
and response identity with current primary provider documentation. Keep older deployments in a
separate named profile instead of silently falling back or mixing route assumptions. Treat a live
qualification as a distinct gate even when current provider-free contracts pass.

## LRN-20261103-INGESTION-188 — A result ceiling is not a complete time window

Grafana annotations use time bounds plus a maximum result count rather than an opaque continuation
cursor. Receiving exactly the requested limit is ambiguous: it can be complete or a truncated
prefix. Persisting that response as complete would silently lose events in dense windows.

Future guardrail: model saturation explicitly for every capped, cursorless API. Custody the exact
response, split the requested range deterministically and stop fail-closed if the provider still
fills the minimum slice. Allow overlap and downstream stable-identity deduplication rather than
inventing completeness from item count.

## LRN-20261103-INGESTION-189 — Transport revision and semantic revision are different facts

Grafana App Platform metadata can advance when a resource is rewritten even if the selected
semantic configuration is unchanged. Alert retry payloads can likewise contain different sampled
values while making the same attributed claim. Hashing the full provider object would turn both
forms of transport churn into false company-state revisions.

Future guardrail: define a source-specific semantic projection before hashing. Preserve exact raw
bytes and trusted delivery/poll order separately, exclude named volatile fields, and prove with a
fixture that volatility does not change the semantic digest while a material source edit does.

## LRN-20261103-INGESTION-190 — Pending custody needs a non-user access identity

Canonical custody may intentionally happen before current audience resolution, but an empty
compartment is already a visibility statement rather than “unknown access.” Relying only on a later
worker to remain unwired makes a local ordering assumption carry security meaning.

Future guardrail: when a source must durably store Evidence before it can establish current user
audiences, bind arrival access to an authority-derived compartment that no end user receives and
keep route readiness unset. Require the later authorization boundary to prove current access
explicitly before admitting its internal route principal to the custody fence; never reinterpret
the fence itself as a customer audience.

## LRN-20261103-INGESTION-191 — Immutable custody access and current reader access are distinct

An immutable Evidence candidate cannot be rewritten when a configured customer audience changes.
Conversely, its non-user custody fence cannot remain the final read policy. GF5 showed that both
facts can be preserved without a second Evidence architecture: the arrival assertion records the
custody fence separately, current scopes derive the customer audience, and an explicit current
authorization head is required before the normal database visibility result may supersede the
candidate's placeholder fence.

Future guardrail: any connector that stores Evidence before audience resolution must keep the
custody marker trusted and source-specific, exclude it from the final required audience, and require
both current visibility and an explicit authorized head for reads. Never treat a marker alone as a
read bypass, and prove that narrowing, disablement and authority-generation drift hide retained
Evidence without mutating its canonical bytes.

## LRN-20261103-INGESTION-192 — Complete inventory absence is still not an exact deletion fact

A complete bounded Grafana response proves what that authorized query returned, but not why a prior
resource is missing. Selection, permissions and provider behavior can all produce absence. Treating
that gap as deletion would retire context or hide Evidence without a source-grounded event.

Future guardrail: persist observed current revisions and separately report missing identities, but
advance a deleted lifecycle head only from a typed exact provider deletion fact. Keep same-version
conflicts fail-closed and installation generations isolated.

## LRN-20261103-INGESTION-193 — A semantic digest cannot supply missing graph structure

A digest proves equality or change of a captured provider detail, but it does not reveal which
panel, query or data source changed. Building graph edges from the existence of that digest would
turn an integrity marker into invented source semantics.

Future guardrail: emit context edges only from typed provider-grounded identifiers that remain
available after normalization. When richer relationships are needed, extend raw replay into a
secret-reviewed typed contract and prove it with fixtures before adding the edge. Never reverse-
engineer structure from a hash, title, label or naming convention.

## LRN-20261103-INGESTION-194 — Evidence citation is not authority to choose provider coordinates

A visible Evidence item may legitimately motivate extra context, but accepting a dashboard, panel
or query alongside that citation would let the caller escape the Evidence's exact source scope.
Checking the Evidence only after provider selection would be too late.

Future guardrail: resolve issued handles to canonical Evidence inside trusted runtime code, read the
Evidence through current visibility first, verify its immutable source authority, and derive every
provider coordinate from canonical attributes. Keep limits and query templates trusted rather than
request-selectable, and filter any related topology before traversal.

## LRN-20261103-INGESTION-195 — Installation authority does not prove saved-query currency

A saved dashboard query can remain installation-bound after the dashboard content, lifecycle head
or audience changes. Checking only tenant, source and installation generation would permit stale
query execution or retain access that was narrowed after extraction.

Future guardrail: bind each executable saved query to the exact current resource content digest and
collection revision, then reload both the lifecycle head and current audience immediately before
execution. Treat exact request/response custody as preceding semantic parsing, and expose no partial
result when schema or resource ceilings fail.

## LRN-20261103-INGESTION-196 — A two-object snapshot is not durable after its first write

Request and response objects are individually immutable, but a request object alone does not prove
that its provider response was captured. Writing the database receipt before both objects succeed
would make recovery expose a snapshot that cannot be replayed exactly.

Future guardrail: derive deterministic keys for both sides, validate each exact object receipt, and
commit the authoritative pair only afterward under the current installation authority. Treat a
single object left by failure as an unreferenced retryable orphan, not as a snapshot or corruption;
an exact retry must reuse it safely.

## LRN-20261103-INGESTION-197 — Separate workers still need one admission inventory

Keeping raw normalization and canonical Evidence custody in separate processes is an intentional
failure and privilege boundary. It does not imply that their source registries may be assembled
independently: configuration drift could otherwise create normalized output with no valid consumer.

Future guardrail: admit a full-path source through one closed application capability row, validate
the source identity at construction, and derive both process registries from that inventory. Keep
raw-only work explicitly partial rather than silently presenting it as an end-to-end source path.

## LRN-20261103-INGESTION-198 — Process loops must not duplicate worker recovery semantics

The raw and Evidence workers already define the exact point at which a delivery is durable and may
be acknowledged. Adding retries or exception suppression in the outer role loop would obscure
failed custody and could create a second recovery policy above Kafka and PostgreSQL.

Future guardrail: keep the role loop limited to readiness, polling, idle waiting and shutdown.
Propagate worker failures to process supervision, and let the existing delivery position and
durable receipt determine replay after restart.

## LRN-20261103-INGESTION-199 — Resource ownership must precede concrete runtime composition

A correct one-item worker is not yet a safe long-running process when the outer role has no cleanup
boundary. Adding clients first would leave Kafka group membership, producer buffers or object-store
connections alive after termination and make restart behavior depend on process destruction.

Future guardrail: before constructing an external client, identify the process that owns it and
prove cleanup on both clean termination and escaping failure. Keep cleanup outside worker custody
semantics: it must not commit offsets, synthesize receipts, suppress failures or retry work.

## LRN-20261103-INGESTION-200 — Disabled configuration must precede secrets and clients

A default-off role is not actually inert if composition resolves credentials or joins a Kafka group
before applying that gate. Checking the flag later would still create observable dependency access
and could leak resources when configuration fails.

Future guardrail: validate role identity, release, resource ceiling and execution gate before any
secret callback or external client constructor. Keep secrets out of durable configuration objects,
and prove disabled composition cannot even invoke their loaders.

## LRN-20261103-INGESTION-201 — A helper image is a supply-chain dependency

The object-store server remained pullable while a separate client-helper repository disappeared,
which broke the whole disposable gate before application tests ran. The helper looked operationally
minor but carried its own registry availability and immutable identity.

Future guardrail: minimize independent runtime images. When an already-required immutable image
contains the exact bounded tool, prefer reusing it in a separate one-shot service and prove its
command/version plus complete teardown. Never repair an unavailable pin with a floating tag.

## LRN-20261103-INGESTION-202 — Replay clocks belong in custody, not workers

An immutable raw payload is not enough for deterministic normalization when the normalized contract
also records when processing observed it. Reading the wall clock during replay changes canonical
bytes even though the provider response, offset and authority are identical.

Future guardrail: capture one trusted timezone-aware acquisition instant before durable handoff,
canonicalize it on the versioned raw wire, and make the normalizer consume that value. Keep it out
of the logical capture key so a different time for the same capture ID fails as a conflict rather
than silently forking history.

## LRN-20261103-INGESTION-203 — An authority digest is a fence, not reconstructable authority

An opaque digest can prove that a caller presents the same authority revision, but it cannot recover
the allowlisted resources or accepted access labels a strict adapter needs after restart. Rebuilding
those facts from provider payloads or normalized assertions would turn untrusted data into
authority.

Future guardrail: persist the minimal credential-free typed authority under the same generation and
digest as the generic installation fence. On every use, reload it through current tenant/source/
installation/generation state and verify both the canonical digest and embedded identity. Preserve
old generations for audit, but never let a stale generation authorize current work.

## LRN-20261103-INGESTION-204 — A retry must reload capture intent, not only captured bytes

V3 made acquisition time part of the immutable command, but a retry clock also changed the prepared
command's next-eligibility intent. Reusing only an already-custodied response was insufficient: a
failure immediately after preparation still rebuilt a conflicting command.

Future guardrail: persist every value that defines a prepared capture before external custody and
reload that exact command plus cursor intent on retry. Provider refetch may be necessary before raw
custody exists, but it must complete the already-prepared identity rather than invent a new one.

## LRN-20261103-INGESTION-205 — Lazy client construction is not dependency readiness

Kafka, S3 and PostgreSQL client constructors can succeed without opening a usable broker, bucket or
database path. Treating construction as readiness lets a process advertise ready before its first
real operation, while probing on every item would turn availability checks into throughput work.

Future guardrail: prove exact owned dependencies with bounded startup probes, retry while startup is
closed and latch only after the complete set succeeds. Let later I/O failures escape to process
supervision so a replacement process reruns the gate; do not add a per-delivery health round trip or
an outer retry policy.

## LRN-20261103-INGESTION-206 — Persist the richest trusted replay authority only once

The authority needed to reproduce normalization can legitimately be richer than the authority
needed to append canonical Evidence. For Slack, channel display metadata and the approved history
boundary affect deterministic acquisition/normalization but do not belong in the generic Evidence
authority. Persisting only the smaller view loses replay inputs; persisting both creates drift.

Future guardrail: identify the credential-free trusted authority that can reproduce the earliest
durable semantic stage, persist that immutable generation once and derive narrower downstream views
deterministically. Never reconstruct trusted scope from provider payloads or maintain duplicate
mutable authority records for different pipeline stages.

## LRN-20261103-INGESTION-207 — Tag alternative authority families in the digest

A source may expose independent resource families under one provider credential. If those families
already have distinct proven authority contracts, merging them solely for persistence adds coupling,
while storing untagged JSON makes replay ambiguous.

Future guardrail: model each family as a logical acquisition installation, include its closed kind
in the canonical authority digest and permit only the credential reference—not scope or generation—
to be shared. Introduce a composite contract only when one atomic operation demonstrably requires it.

## LRN-20261103-INGESTION-208 — A shared envelope must not silently replace aggregate semantics

A provider-neutral envelope can carry one document section, but the existing document authority
commits a complete manifest and releases one aggregate route. Reusing a singleton Evidence
coordinator would be wire-compatible while changing transaction, routing and canonical metadata.

Future guardrail: first prove that a new adapter reproduces existing candidate bytes exactly, then
keep it unregistered until the complete aggregate boundary is preserved. Treat source assertions
used only to select trusted authority as wire metadata, not as new canonical Evidence attributes.

## LRN-20261103-INGESTION-209 — Idempotency identity and aggregate ordering are different keys

A unique capture key is appropriate for object identity, duplicate detection and audit, but hashing
every capture independently across Kafka partitions destroys the relative order required to build a
multi-page aggregate. Forcing the entire source topic onto one partition restores order by removing
useful parallelism.

Future guardrail: keep the immutable capture identity as the broker record key and introduce a
separate trusted partition-affinity key only when a proven aggregate requires it. Derive affinity
from tenant-isolated installation authority plus the smallest complete aggregate identity, validate
it strictly and retain the broker-confirmed partition and offset as delivery evidence.

## LRN-20261103-INGESTION-210 — Reconstruct source pagination from ordered custody, not generic wire

A provider-neutral raw message should not grow source-specific cursor fields merely because one
aggregate needs them. For Notion, the next cursor and terminal fact already exist in exact provider
bytes; the request cursor is the predecessor's issued next cursor when deliveries are affinity-
ordered. Copying those facts into generic custody would duplicate provider truth and expand every
source contract.

Future guardrail: retain exact provider bytes and sufficient trusted ordering, reconstruct the
source-native page chain in a pure verifier, and delegate semantic completeness to the existing
aggregate authority. Persist only the minimal in-progress window needed for crash recovery; do not
create a second normalizer or a parallel canonical writer.

## LRN-20261103-INGESTION-211 — Aggregate replay must not search backward for success

When durable source history contains both older complete aggregates and a newer incomplete fence,
choosing the newest interval that happens to validate can silently publish stale state. A successful
historical snapshot is evidence, not proof that it is still the current projection candidate.

Future guardrail: define the source-native latest fence first, then validate exactly that interval.
If it is incomplete or conflicting, fail closed and wait for new custody; never scan backward until
an aggregate passes merely to keep the pipeline moving.

## LRN-20261103-INGESTION-212 — Exact revision replay needs the original predecessor

The current document head is the correct predecessor for a genuinely newer total-order revision,
but not for replay of that same current revision. Replacing its immutable original predecessor with
itself changes request bytes and turns a safe retry into a conflict.

Future guardrail: read both the current revision and its stored predecessor from the canonical head
authority. Reuse the stored predecessor for same-revision replay, use the current revision only for
a different successor and keep the locked commit as the final race check.

## LRN-20261103-INGESTION-213 — A paginated opening operation is one fence, not many

When an aggregate begins with a paginated provider query and its child resources arrive afterward,
individual query pages cannot serve as snapshot fences. The next cycle's first request is the first
durable event that closes the prior query-and-children interval.

Future guardrail: identify cycle starts from the persisted request cursor, select exactly one
start-to-next-start interval and let the source-native verifier prove the prior query reached its
terminal page and every declared child completed. Never include the new cycle or scan backward for
an older interval that happens to validate.

## LRN-20261103-INGESTION-214 — Idempotency commands must cover mutable request fields

A stable source reference is enough to resolve Object identity, but it is not a complete command
identity when the mutation request also contains a mutable canonical name. Reusing that command ID
after a title change correctly triggers a payload conflict rather than silently replaying different
bytes.

Future guardrail: derive an idempotency command from every field consumed by the mutation. Let the
stable source-reference constraint match the existing Object across legitimate rename requests;
do not weaken receipt conflict checks or pretend a partial command identity covers the full payload.

## LRN-20261104-INGESTION-215 — OAuth metadata identity may be path-scoped

An MCP server URL is not always governed by origin-level OAuth metadata. Atlassian publishes its
protected-resource document at a URL derived from `/v2/mcp` and advertises an authorization-server
issuer with its own path. Reducing either identity to an origin makes valid DCR/PKCE onboarding
impossible, while accepting any discovered path would permit authority drift.

Future guardrail: derive the path-aware well-known candidate from the exact credential-free MCP
resource, verify the returned resource against either that exact resource or an explicitly
supported origin-scoped fallback, and fetch authorization metadata from the exact advertised
issuer before any origin fallback. Keep endpoint query modes separately allowlisted and never let a
query string silently alter OAuth resource identity.

## LRN-20261104-INGESTION-216 — A negotiated Streamable HTTP MCP session must own its tool calls

The first live Jira OAuth callback exchanged its authorization code successfully, then Atlassian
rejected the identity tool request with HTTP 400. The client had initialized and catalogued through
an SDK-managed Streamable HTTP session, closed that session, and sent `tools/call` as an independent
raw JSON-RPC POST. Stateless test doubles and providers can hide this invalid lifecycle.

Future guardrail: execute tool calls before leaving the negotiated session; use a deliberately
session-aware transport if raw response handling is later required for large events. Provider-free
MCP tests should model stateful session rejection, and each first live provider qualification should
prove initialize, catalogue and one harmless read tool in one session before broader ingestion
claims.

## LRN-20261104-INGESTION-217 — Qualify authority and presentation fields separately

Atlassian's live OAuth identity and accessible-site results retained immutable `account_id`,
`cloudId` and URL authority while omitting optional human-readable labels. Treating those labels as
authority fields caused a valid connection to fail even though the identifiers required for tenant
fencing were present.

Future guardrail: freeze live schemas before requiring provider fields; require immutable IDs and
scope locators for authority, but allow explicit presentation fallbacks for optional labels. Also
test browser form serialization and every live numeric schema bound: a disabled checked input is not
submitted, and sibling tools can advertise different page maxima even when their pagination shapes
look similar.

## LRN-20261104-INGESTION-218 — Provider absence is an executable source result

An integration inventory can contain official provider MCP, a separately trusted local shim and no
supported interface at all. Giving those cases the same endpoint or parser shape makes unsupported
acquisition look implemented and erases who owns identity, consent, lifecycle and revocation.

Future guardrail: classify trust before writing transport code. Pin official provider endpoints and
selected read tools where they exist; keep local shims loopback-only and disabled until separately
qualified; encode an unavailable source with empty capabilities and no normalization authority.
Create custody topics only for positive boundaries, and never invent an endpoint to make a source
matrix look complete.

## LRN-20261104-INGESTION-219 — Exhausted MCP discovery is not provider inventory completeness

One OAuth grant can expose materially different discovery ceilings. Miro can enumerate a selected
team through spaces and, when its negotiated schema permits, queryless board search. Figma can
enumerate every page only after a file root is already known; it cannot enumerate the user's or
workspace's files. Treating either result as generic “workspace complete” would turn a transport
capability into a false lifecycle and deletion claim.

Future guardrail: make coverage receipts name the discovery surfaces actually exhausted, the roots
that were configured rather than discovered, every explicit exclusion and every inaccessible
resource. Separate traversal exhaustion, capture completeness and provider-certified inventory.
Require the current receipt again at semantic-candidate admission so a previously custodied item
cannot bypass later access narrowing. Keep call, item, depth, per-result and aggregate-byte bounds
orthogonal; crossing a bound fails the run rather than silently sampling.

## LRN-20261104-INGESTION-220 — A removed generic provider tool requires contract replacement

An exact allowlist does not make a source durable when the provider removes the allowlisted tool.
AWS removed `aws___call_aws`; retaining its parser or adding a V2 fallback would have left either a
dead source or two accidental architectures. Its replacement, `run_script`, is more powerful and
therefore cannot safely accept caller-authored code even under nominal read-only IAM.

Future guardrail: re-qualify the live tool catalogue before broadening a source. When a disabled
prototype targets a removed tool, replace its authority, fixtures and consumers completely and
preserve only historical Git/docs evidence. Convert a general execution surface into a finite
source contract with byte-identical generated programs, explicit API-call audit reconciliation,
least-privilege provider controls, terminal coverage and hard item/call/byte bounds.

## LRN-20261104-INGESTION-221 — Unify onboarding experience, not incompatible provider protocols

A consistent Connect/verify/select/activate experience does not require every provider to use MCP.
For Telegram, wrapping the existing user-account TDLib authority in a fake MCP layer would lose
history/session semantics without reducing operator work.

Future guardrail: keep the provider protocol that proves the required source semantics, then expose
it through the same application lifecycle states as other connectors. Share product behavior only
where it is actually common; do not make transport uniformity a product requirement.

## LRN-20261104-INGESTION-222 — Snapshot and event horizons must be composed without inventing completeness

Discord REST can exhaust the current messages and objects visible to a bot, while Gateway can
resume only within the provider's retained session/event horizon. Either surface can be locally
exhaustive and still omit older deletions, permission history or inaccessible resources. A partial
Gateway message update also does not carry the full message required for a canonical revision.

Future guardrail: custody exact snapshot bodies and event frames independently, name each horizon
in coverage, and promote only complete typed records. Treat partial updates as lifecycle triggers
until separately hydrated; never infer deletion from REST absence or lifetime completeness from a
resumable Gateway cursor. Fence every event family to the exact granted intent before parsing.

Evidence: native Discord snapshot coverage, permission/rate outcomes, partial-update lifecycle,
Gateway intent/session tests and the retained provider-free limitations.

## LRN-20261104-INGESTION-223 — A linked device is a privacy-bearing live observer, not a history API

Signal linked devices receive account traffic after linking and may observe sync events, but
official support material does not make an unofficial bridge a complete export or bot interface.
Offline queues, disappearing messages, unlinking and bridge daemon memory can all bound what is
recoverable. Even a read-oriented linked device may participate in protocol delivery receipts.

Future guardrail: require explicit account-owner consent, exact local binary/schema identity,
local-only transport, raw custody before parsing and exact received/replayed event accounting.
Disable attachment downloads and automatic read receipts, state unavoidable protocol side effects,
and keep pre-link history, deletion, contact/group inventory and durable restart claims false until
separately proven. Never describe `signal-cli` as official Signal support.

Evidence: native Signal authority/privacy contracts, strict receive fixtures and incomplete coverage
receipt, plus the official linked-device/offline/ephemerality material cited in the native plan.

## LRN-20261104-INGESTION-224 — Ownership proof belongs at the existing runtime admission seam

Capability ownership and durable scheduling solve different problems. A capability manifest can
prevent an unqualified transport from becoming active, but giving that manifest its own scheduler
duplicates leases, cursors and restart authority already owned elsewhere.

Future guardrail: add ownership proof at the composition boundary of the one durable runtime. Bind
active ownership to exact live source/profile evidence before constructing provider clients, and
keep provider-free results shadow-only. When reconciling parallel branches, forward-port the
missing invariant rather than the duplicate mechanism that first exercised it.
