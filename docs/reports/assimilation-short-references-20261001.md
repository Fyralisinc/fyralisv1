# Assimilation short references — 2026-10-01

## Change and lifecycle

Runtime `ca70848b4caae782241482cb34f03f625deec26d` gives native atomic assimilation one stable
append-only conversation map (R1, R2, …). It covers initial context/source cards, schema enums,
Search support maps, document and Evidence reads, Object/Goal/Investigation tools, cursor paging,
final output and targeted/localized repairs. Source-local S#/C#/N# selectors remain unchanged.
Only structured reference fields are translated. Source prose, questions, answers and reasons
are preserved. Unknown references report the exact path and value, without guessed substitution.
Decoding precedes existing canonical authorization/admission; canonical proposals and receipts
remain suitable for crash recovery with no persisted short-reference map.

Added: assimilation_handles.py and unit/MCP/database coverage. Modified: native atomic provider,
shared MCP boundary, repair rendering, affected fixtures. Retired: long-ID delivery on the active
native atomic assimilation path. Preserved: internal IDs, canonical schemas/migrations/receipts,
failed bundles, standalone/staged provider contracts and the separate Learning mapping.
No model, configuration, authority or semantic-policy change; no compatibility flag or deferred
cleanup. Consumer scan covered prompts, schema enums, Search, all native tools, scalar replacement
paths, final decoding, localized repair, diagnostics and recovery. Source/storage identifiers
that are metadata rather than operational references are not rewritten.

## Cheap gates

712 distinct tests pass across providers, shared application/database publication, Goal preparation,
document reads and recovery. The broad run found two stale assertions for an older generic parser
error; a focused follow-up verifies their existing field-specific diagnostic, plus the new identity
support dictionary regression. Both initial and follow-up logs/XML are preserved. Ruff, mypy
(configured236files plus explicit new module), architecture and contract snapshot checks pass.

The native database test exercises real MCP resolve_and_read, batched Goal lookup, State/Goal
publication and injected post-State-write rollback/restart. One model stub invocation is sufficient
through recovery, proving aliases do not leak into the durable proposal. Fourteen saved V42
payloads roundtrip exactly, with zero checked long-reference leaks; serialized JSON shrinks from
272305 to233476characters. This is a representation check, not a semantic-quality or latency score.

## Live V44: reference path passed; batch stopped at Goal query budget

Fresh unchanged clone of V35; frozen batch126,17routes; unchanged gpt-6-sol/high; one physical-call
cap and stop on any rejection. V43 and all earlier artifacts remain preserved.

-12tool requests succeeded: one Evidence read, two Searches, one document navigation, one identity
 resolution and seven Goal lookup calls (eight queries, because the first call batched two).
-The next call requested a ninth Goal query and was rejected with goal_lookup_budget_exhausted.
-The request used an issued short Goal reference. No unknown-reference rejection occurred.
-Mechanical scan of actual initial context/cards and successful tool results found no long internal
 reference tokens in checked fields and counted2410short-reference occurrences.
-One physical model invocation, zero repairs, one rejection. No final proposal/publication reached;
 zero of17routes published. All125prior complete batches/publications remain intact.
-Runner178.072s; provider151.612s including tools; tool-window union60.357s;
 provider outside those windows91.255s; host outside provider26.460s.
-Successful Goal lookups averaged1.388s (1.239–1.693s), using prepared context on every call.
 The earlier successful V42 Goal calls took6.761–8.563s; model choices differ, so this is a
 descriptive comparison. No final-refresh or whole-batch speedup claim: publication was not reached.
-No usage or cost was returned for the aborted provider call. No model-answer quality review.

The Goal-budget rejection still uses the unrelated instruction to check handles/cursors, and
successful replies do not provide a clear remaining-query count. This is a separate observed
budget/feedback issue; it is not evidence that short-reference translation failed. No budget was
raised or second live attempt started as part of this reference change. Broad run/heartbeat stay
paused and no batch127started. Source V35 counts and its17pending routes remain unchanged; frozen
runtime hashes match the manifest.

## Records and receipts

Current/journey, decision and learning records updated; TODO unchanged because no explicit cleanup
or deferral agreement was added. All receipts are under:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/assimilation-short-references-qualification-20261001-44`.
See gate-acceptance.json, tests.xml, followup-tests.xml, saved-trace-boundary-check.json,
boundary-verification.json, timing-breakdown.json, final-verification.json and preservation.json.
