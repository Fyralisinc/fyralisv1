# Focused, expandable Search delivery — 2026-09-22

Native Search now returns a smaller first page while preserving explicit expansion. A new
`search_memory` call defaults to `focused`: at most eight results and 8,000 source characters. When
that page is insufficient, the model can call the same question with `breadth: "expanded"` to use
the configured full budget, currently 20 results and 20,000 source characters. Existing cumulative
delta projection sends only newly issued records on expansion.

This addresses the measured payload problem directly. The failed compaction assay showed Search
deltas of 20,318 and 33,835 model-facing characters and proved active context never crossed the
compaction threshold. The second result contained 12 new Evidence records, so dropping it or applying
a fixed cap would have weakened the missing-approval check. Focused delivery makes the common path
small and leaves the completeness decision with the model.

## Contract and compatibility

`InlineSearchQuestions` carries optional `breadth`. Calls and saved receipts created before this
field existed retain their prior full-budget meaning. New MCP calls default explicitly to focused;
explicit expanded calls serialize compatibly with the historical full-budget form. `SearchRequest`
records focused breadth so restart and replay reconstruct the same request digest and budget.

The host treats focused and expanded forms of one normalized question as distinct calls. It still
rejects a repeated focused call or repeated expanded call. An expanded repeat that finds no new
records returns an empty cumulative delta instead of aborting the assimilation: absence after
expansion is useful evidence that the current frozen memory is insufficient. Search-round limits,
authorization, ranking, canonical Evidence, citations and frozen snapshots are unchanged.

Native prompt version `semantic-object-state-only-v107-native-focused-search` supersedes v106 for
new runs. V106 remains readable for historical replay. The tool description tells the model when to
expand and that expansion returns only newly issued context.

## Proof

151 distinct focused checks passed across the MCP gateway, shared identity batch, inline Search
runtime and replay, source-trial contract, provider diagnostics, native State review, identity core,
State readiness and compact prompt projection. The executable checks establish:

- default MCP calls arrive as focused;
- explicit expanded calls may repeat the same question;
- shared Assimilation passes 8-result/8,000-character focused budgets to canonical Retrieval;
- focused then expanded calls replay without reranking or another provider attempt;
- malformed extra tool fields remain rejected;
- historical calls without breadth retain full-budget behavior;
- current State, identity and prompt paths still pass.

Ruff, formatting and mypy pass for the changed paths. This establishes provider-free mechanics.

## Bounded live canary

One frozen isolated two-record Alpen canary completed with GPT-5.6-sol at medium reasoning, one
physical invocation and no repair or abstention. It published two State versions, one evidence-backed
inferred Goal and one unresolved alignment investigation. Both trigger records contributed. The
result preserved every declared semantic expectation: Jira Issue 39982 was reported Done and
verified on staging-v2; continued functional testing would use separate tickets; ArgoCD automatic
synchronization remained optional; the four-operator plan remained a proposal rather than company
approval; and the inferred Goal retained one internal operator plus later expansion.

Exact replay recovered both records with zero model calls, made no database changes and verified the
frozen runtime hashes. The run reported 273,842 input tokens, 230,016 cached input, 43,826 uncached
input, 3,835 output, 1,643 reasoning output and 153.394 seconds. Against the matched successful
391,739-input/219.276-second comparison, input fell 30.10%, cached input 32.06%, uncached input
17.59% and latency 30.05%.

The model used `lookup_objects`, `apply_identity_decisions`, `lookup_investigations` and
`stage_state_changes`; it did not call `search_memory`. The semantic and replay gates therefore pass,
but the lower cost cannot be attributed to focused delivery and live focused-to-expanded judgment
remains unqualified. This is a clean no-Search control showing that the new runtime does not force
retrieval when the model considers issued context sufficient.

Private immutable evidence is preserved under
`~/fyralis-company-trial-alpen/focused-search-live-20260922-01`; preflight digest
`1b8b4046c769c9c0cae870461215631c290f3f2bf43becc986e431b0755e0e8f`. The original Alpen bulk run
remains paused at 566 State versions and zero Goals, with no active Alpen process, connection or
tenant lease.

## Lifecycle

Added the optional breadth wire field and focused budget semantics. Modified the MCP schema, core
inline contract, trusted Search request metadata, generic inline runtime, shared identity runner and
native prompt version. Superseded full-budget-by-default behavior for new native calls. Retired no
Search path, schema, migration, configuration or background process. Preserved legacy full-budget
receipts, v106 readability, full canonical Evidence, ranking, access checks, Search rounds and exact
replay.

The remaining gate is a frozen case in which issued context is genuinely insufficient and live
Search activates. It must show a focused first search, expand when the smaller page is insufficient,
preserve semantic correctness and replay exactly. The completed no-Search control must not be used
as evidence that focused delivery caused its lower cost. Bulk processing stays paused until live
Search behavior is qualified.
