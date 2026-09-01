# Fyralis v1 State semantic-compiler implementation plan

- Status: the imperative runtime contract and historical score are corrected, and the declarative
  replacement passes provider-free and PostgreSQL proof. Its exact 28-call bounded live gate failed
  after versioned adjudication at 20/28 full-contract attempts; scale and promotion remain blocked.
- Scope: repair normal Object-State formation by making claim decomposition, ownership, dimension
  routing, fusion, support and lifecycle explicit while reusing the existing State-entry lineage,
  admission, persistence, Retrieval, history and Learning composition.
- Proof boundary: provider-free contract and PostgreSQL proof precede bounded live qualification.
  Scale, deployment and production operation remain separate.

## Core invariant

Evidence preserves source reports. One active State-entry lineage is the fused current answer, or
compact unresolved answer, to one independently changing question owned by one Object.

The model performs one logical compiler pass:

```text
Evidence -> atomic claims -> owner -> dimension -> fusion -> ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE
```

Atomic claims are transient reasoning structure, not a new canonical primitive. The existing
`entry_id` remains dimension identity. No global ontology or StateDimension table is added.

## Sequential implementation

1. Make the world-model runner route-aware and quiescent before every observation and checkpoint.
2. Freeze the independent `semantic_compiler_v1` cases before prompt changes.
3. Remove the one-add and six-active-entry restrictions while retaining normalized-dimension,
   total-operation and character bounds.
4. Add immutable `continuous | episodic` lifecycle mode to new dimensioned lineages.
5. Add append-only optional support edges for materially useful independent corroboration without
   creating an entry version or changing required answer support.
6. Expose only active episodic entries that reference a trigger-bound Object as indirect
   close-only candidates; direct targets retain ordinary write authority.
7. Replace the shared normal/State-only fusion core with explicit decomposition, owner, dimension,
   fusion and lifecycle instructions.
8. Prove migration compatibility, admission, atomicity, access, replay, question regression,
   Learning compatibility and the frozen cases without provider calls.
9. Run one complete repository gate because schema and shared contracts changed.
10. On committed clean bytes, run the bounded repeated live cases and then a fresh 100-event
    world-model qualification only if the smaller gate passes.

## Support semantics

`SUPPORT` attaches one independently useful Evidence item to the exact active belief version.
It is optional corroboration, not establishing basis. It does not change the active entry,
required citation closure, effective time or access visibility. If Evidence changes the statement,
uncertainty, attribution or currentness, use a normal revision instead.

Support insertion shares the existing Object-State transaction and semantic-run replay identity.
The row is immutable and remains attached to the version it corroborated. A closed, superseded,
synthesized or already-supported version rejects new normal support.

## Compatibility and cleanup

Migration 014 is additive. Historical entry bytes and migrations 001-013 remain unchanged. New
adds require lifecycle mode; old rows retain null lifecycle and remain readable, revisable and
closable. New digest fields are omitted at defaults so old receipt digests remain valid.

Remove now: the one-add schema bound, the six-entry constant/checks and their prompt text.

Preserve: Evidence, Objects, Propositions, State entry/version identity, add/revise/close history,
State-backed questions, same-Object history, Learning checkpoints, frozen benchmarks, retained
databases, failed runs and immutable receipts.

Defer: semantic backfill of old lifecycle-null heads, a second LLM call, relationship storage,
embeddings, new indexes without a measured query-plan need, large scale, deployment and production.

## Acceptance gates

Provider-free and bounded live cases require zero wrong owners, duplicate active dimensions,
stale regressions, active ended episodic entries, access leaks, replay differences or unsettled
checkpoint work. Every multi-meaning case must split exactly; independent material corroboration
must SUPPORT; same-source repetition must remain NO_CHANGE.

The 100-event run is promotion evidence only if all workflow/artifact gates and the semantic core
gates pass. Learning population classification remains a separately measured follow-up rather than
being changed in the same experiment.

## First live qualification result — 2026-08-25

The committed clean runtime completed all 100 Evidence events and all seven reconciliation scopes
with 124 successful physical semantic calls, one successful Learning call, one successful
gold-blind projection call, a retained PostgreSQL database, portable export and database dump. It
did not qualify the semantic compiler.

Two of 93 assimilation routes exhausted semantic repair because the model emitted two
`update_object_state` calls for one Object instead of consolidating the Object's independent deltas.
Prompt v31/state-only v7 now states the existing one-call-per-Object protocol directly and gives
that diagnostic an exact merge repair; focused prompt/runtime tests and fresh zero-call world-model
v6 plus Learning preflights pass. These changed bytes have not received another live run.

The semantic failure is larger than those two routes. Runtime State grew to 33 active entries at
E100 versus 14 in the frozen gold, with 48 ADD, 30 REVISE, 15 CLOSE and zero SUPPORT edges. Exact
lifecycle improved from the prior run's 37/100 to 46/100 and access now passes, but dimension
precision fell from 628,571 to 535,714 ppm. Wrong owners, report-shaped dimensions, missed closure
and unused corroboration remain. Exact value, question, relationship and Learning metrics also mix
real semantic defects with the already-recorded public-normalization limitation of benchmark v1.

Do not run scale or another full world-model qualification from this result. The next live gate is
the repeated frozen `semantic_compiler_v1` case set on newly committed clean bytes. It must pass the
acceptance invariants above before another 100-event run.

## Repeated frozen-case live result — 2026-08-28

The evaluation-only `semantic-compiler-live-v1` runner first passed all 14 contract-perfect cases
with zero provider calls on committed clean `61e5b14`. It then executed every frozen case twice in
exactly 28 no-retry `gpt-5.6-sol` medium calls. All 28 calls succeeded at the transport and strict
protocol boundaries, but only ten attempts passed semantic scoring: the same five cases passed in
both repetitions and the same nine failed in both.

The repeated failures are substantive even where dimension wording also varied. Five bounded
dependencies, assessments or commitments were classified `continuous` instead of `episodic`;
both independent-corroboration cases used REVISE instead of SUPPORT; the rule-and-activation case
revised an unchanged rule while also making the required close; and cross-owner closure added an
unrequested direct release-status entry while also making the required close. Owner selection,
measurement ownership, same-source NO_CHANGE, continuous revision, ordinary episodic closure and
stale non-regression worked.

The immutable raw receipt remains failed and the frozen benchmark is unchanged. The conditional
100-event canary did not run. Do not weaken lifecycle or SUPPORT expectations to promote this
result; repair the smallest active semantic boundary provider-free, issue a fresh explicit live-call
cap and repeat this same bounded gate before scale.

## Contract adjudication and declarative replacement — 2026-08-29

The repeated frozen-case receipt remains immutable, but its aggregate score is invalid for model
semantic quality. The exact strict provider schema omitted lifecycle from ADD, limited ADD to one
item and omitted SUPPORT; its parser therefore defaulted every new lineage to continuous and could
not parse support. Fourteen of eighteen reported failures were unreachable expectations. SC11
scored a raw identical revision without executing trusted admission, and SC14 lacked a settled rule
for whether successful release should also establish current release status.

Current protocol v15 and State-only prompt v26/protocol v22 expose lifecycle, SUPPORT and the full
sixteen-operation bound through schema and parser. Provider-free preflight now serializes every
ideal response into the exact opaque-handle wire shape, validates that instance against the actual
strict schema and parses it back before scoring.

`semantic_reconciliation_v1` replaces storage verbs with desired current beliefs and explicit
removal. It versions assessed-Object ownership, measurement-within-condition and close-plus-enduring-
status policy. The existing `ReconciliationSemanticModel` compiles unchanged independent meaning to
SUPPORT, changed meaning to REVISE, new meaning to ADD and explicit ending to CLOSE. Visible
same-lineage unchanged Evidence is reduced mechanically to NO_CHANGE. The adapter is selectable at
the sole composition root without a second call or dual-write and passes real PostgreSQL admission,
restart and call-free replay provider-free.

Preserve the imperative path as compatibility code until every active caller is migrated and a
bounded live gate passes. Preserve every migration, old protocol, frozen benchmark and raw receipt.
No database schema, memory primitive, production selector or deployment changed.

## Declarative bounded live result — 2026-08-29

Clean committed runtime digest `344418ed881bfaad3daf95ac94e5b0e23276424216d10d5597c8071cbbbcb311`
passed all fourteen exact schema/parser, semantic and compiler controls without a provider call. The
sealed live lane then executed two attempts per case in exactly 28 `gpt-5.6-sol` medium calls with
no retries. All calls passed transport and strict parsing. The immutable raw gate failed at 8/28
semantic and 14/28 compiler attempts.

Zero-call adjudication binds the raw receipt and call-log digests and leaves the gate failed. It
corrects false negatives caused by exact new-topic spelling, visible predecessor basis and literal
removal-reason substrings: company meaning passed 24/28, compiler policy passed 20/28 and the full
gate passed 20/28. SR01 omitted one required revision, SR02 and SR06 still delegated ambiguous
continuous/episodic storage policy to the model, and SR14 returned NO_CHANGE instead of the frozen
close-plus-release-status result. The 100-event gate did not run.
