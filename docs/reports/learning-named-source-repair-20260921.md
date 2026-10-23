# Learning named-source repair — 2026-09-21

Implemented the bounded repair from the saved-outcome audit. The actual failed natural-language
request now returns all ten authorized STR-4060/STR-4409 issue/comment records, no unrelated tickets,
and no coverage omissions. Its19,953-character context required expansion from16,000 to32,000.
This is retrieval proof on the known case, not live proof of deeper reasoning or founder surprise.

## Changes

- Existing exact-source resolution recognizes natural explicit Jira requests, including the saved
  “For Jira Issue … / KEY, retrieve … comments” and “Retrieve only Jira issue KEY … comments.”
  Requested issue families contain the latest visible version of each exact record locator.
  A key must resolve to one authorized root; ambiguous keys require a full locator. Every comment
  receives the same tenant, frozen cutoff, compartment and document visibility checks.
- The compiler handoff now carries tuples of Evidence handles. Resolved direct reads run exact
  Evidence programs, without unrelated lexical/vector padding. Required exact records survive
  optional candidate limits. Ordinary topical searches retain their existing pathways.
- Learning retries an oversized required source read with a doubled character allowance up to the
  existing100,000-character Retrieval ceiling. The successful budget is recorded in the returned
  Search request. Exhaustion remains explicit; no truncation is represented as complete.
- Shared Learning guidance checks actual named-target delivery, later closure/scope updates,
  qualifications in full issued State, and the original strongest alternative. It distinguishes
  shared predictions from discriminating evidence and preserves uncertainty when a claim becomes
  merely descriptive. These instructions reach both native sessions and explicit standalone calls.

Compiler version advances v4→v5, Learning prompt43→44. No semantic output schema, migration,
persistence layout, model selection, batch size or production configuration changes. Public schema
snapshot reflects the new Retrieval compiler default. Old frozen Retrieval versions fail explicitly
instead of silently changing meaning; historical receipts remain unchanged. The read-only known-case
replay deliberately rebinds only the compiler version and records its budget expansion.

## Validation

Focused PostgreSQL retrieval, document access, compiler, native-tool-session, standalone-prompt and
Learning source-budget/replay tests cover the changed paths. Exact test results are recorded in the
closeout below. Lint, focused type checking and public-contract snapshot checks pass.

Read-only real-data receipts in `artifacts/learning-named-source-repair-20260921/` preserve the initial
16,000-character failure, the intermediate expanded read, and final exact-only read. Final coverage:
10 mandatory records,0 omitted, no truncation, all source cutoffs and original anchors retained.
No live model calls. A test-fixture attempt initially lacked its required journal parent; corrected
by establishing the durable attempt before replaying Search. That failure did not indicate a runtime
retrieval defect.

## Cleanup and boundaries

Replaced the singular exact-source handoff; producer/consumer scan finds only the tuple-based
resolver, shared Search composition and compiler. Removed topical padding for resolved direct reads.
Preserved prior failed qualification receipts, observed State, learned outputs, source data and
explicit standalone APIs. No parallel architecture, compatibility flag, schema or deferred cleanup.
Current/journey/decisions/learnings record this change; TODO needs no change because no work was
explicitly deferred or existing deferral completed. Native live reasoning quality remains a proof
boundary, not a claimed success. The known answer must not be used as a fresh discovery benchmark.

## Closeout checks

94 focused tests passed, with no skips: named-source handoffs, query compiler, PostgreSQL Retrieval,
document Retrieval, standalone exploration prompts, native Learning pass and source Search.
Focused Ruff and mypy checks, public-contract check and whitespace checks passed.
