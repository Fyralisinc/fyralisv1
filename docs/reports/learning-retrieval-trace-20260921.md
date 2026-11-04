# Learning retrieval trace — 2026-09-21

**The missing applicability evidence exists in the frozen corpus. Retrieval discarded the subject
terms before searching, so Learning never received the decisive record.** This is a demonstrated
retrieval defect in this run, rather than evidence that Learning read the record and failed to connect it.

## Decisive existing evidence

`initial/record-0416.json`, Evidence `ev_db49377fd8055fac711c717587e71d32`, sequence416, is a
300-character Slack record stating that Fluid is backing out and that this disrupts **Koshi plans**.
It recommends Morpho for borrowing and describes exploring pAMM/RFQ for the DEX side. Its locator is
`slack://alpen-export/C08Q9PYC86S/1787610157.187289`.

The initially delivered State relied on a later reply in that same thread, record0419, which discusses
possible PropAMM substitution and unresolved differences without naming Koshi. The missing thread root
explicitly supplies the applicability link the final inquiry still requested. Historical KOSHI-40
additionally names a Fluid smart-debt pool in its collateral requirement; KOSHI-119 is a Fluid-integration
feature under the Koshi SDK. These are historical requirements/attributed reports, not proof that the
replacement failed or that every older requirement remained current.

## Where the actual searches lost it

Replayed all three saved source Searches against the same authorized snapshot using the frozen runtime.
Every complete result bundle exactly matched its saved receipt. The root record was absent from every
Search and from all candidate-program receipts, before final character packing.

The lexical compiler retains eight terms, prioritizing word length with zero reserved prefix terms
(`MAX_LEXICAL_QUERY_TERMS=8`, `LEXICAL_QUERY_PREFIX_TERMS=0`). Round1's targeted question explicitly
mentions Fluid, PropAMM/RFQ/Flashbots and Koshi. The executed lexical query was:

```
"implementation" OR "architecture" OR "distinguish" OR "disconfirms"
OR "explicitly" OR "withdrawal" OR "dependency" OR "authorized"
```

Fluid, Koshi, PropAMM and RFQ are absent. Round2 retains Flashbots but again drops Fluid/Koshi/PropAMM;
round3 does the same. Direct PostgreSQL predicate checks confirm the thread root matches **none** of
these compiled target queries. Expanded diagnostic lexical enumeration (up to1000 candidates, without
changing the real replay result) likewise finds no root candidate. The frozen run has no vector backend.
Thus this record was lost during query construction/matching, not merely pushed past an output ceiling.

## Controlled read-only checks

| Check | Result |
| --- | --- |
| Original source Search rounds1/2/3 | Exact saved replay; 4/5/16 records returned; root absent. |
| Same requests and result limits, 100,000-character allowance | Root still absent in all rounds. |
| Single-word `Fluid`, original first-round 8-result/8,000-character allowance | Seven records returned, including the root and its relevant thread replies; root lexical/fused rank6. |
| `Fluid Koshi`, original allowance | Root absent. The query becomes a broad OR, not a conjunction. |
| `Fluid Koshi`, 100 results/100,000 characters | Root becomes a candidate (lexical rank92, fused96) but is still omitted from delivered context. |

These isolate two problems: subject-term loss in long questions, and weak precision when a short query
ORs a rare dependency with the broadly repeated company/project name. Merely retaining every word or
increasing all limits is not yet a proven repair.

Character limits do cause **additional** losses. KOSHI-40 entered round3's selected result window but
was omitted from its 32,000-character output; widening only characters delivered it. Record0419 was
also a lexical candidate in rounds2/3 but ranked outside their result windows. Those facts do not change
the primary diagnosis for the short, decisive root message: it did not match the generated queries.

## Conclusion and next repair boundary

Learning now asks about the relevant mechanism, but the retrieval transformation fails to preserve that
intent. The next executable fix should preserve discriminative subject/entity terms and test a focused
retrieval path alongside broad recall. It must recover the root under the unchanged original questions
and bounded budgets, without adding a Koshi-specific rule or weakening authorization. Test both long
natural-language requests and short rare-term-plus-common-project queries. No further Learning prompt
rewrite is justified by this trace.

The root establishes a reported Koshi impact and replacement discussion. It does not prove the exact
card-funding behavior is broken, establish current deployment status, or prove the whole intended
funding/demo causal chain. Those remain separate reasoning/evidence questions after correct delivery.

## Verification and scope

574 frozen records inspected; three exact source-Search replays plus isolated retrieval controls, zero
live model calls. Database connections forced `default_transaction_read_only=on`; Retrieval also uses
read-only repeatable transactions. No intake, database mutation, runtime/configuration/prompt change,
migration or paused-run resume. Frozen/current retrieval execution, query, algebra, fusion and PostgreSQL
source hashes match. Audit scripts initially hit strict JSON parsing and a diagnostic missing-rank-field
error; corrected scripts completed and preserve the actual replay equality checks.

Artifacts: `artifacts/learning-retrieval-trace-20260921/`, particularly `subject-loss.json`,
`verification.json`, `round-*.json`, `fluid-only.json` and `uncapped-lexical-ranks.json`.
The trace and controls are reproducible with the frozen candidate's `runtime/src` on PYTHONPATH.

Records changed: this report, current position, journey and a reusable lesson. No architecture decision,
implementation lifecycle or agreed deferral occurred; decisions/TODO/runtime remain unchanged.
