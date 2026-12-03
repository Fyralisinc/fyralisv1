# Notion section recovery — 2026-10-27

Requirement: preserve captured Notion body text, normalize it with existing structural sections,
resolve the evidenced document/reference chain, and expose only selected sections/passages.
The original Alpen run stays paused; no company API, model, embeddings or allowance changes.

Evidence: the offline Markdown adapter discarded everything after a heading in the same
blank-line paragraph. 158 skipped and 110 partial pages are affected in the sealed capture.
The architecture page was absent, so downstream retrieval could not discover its content.
Exact Notion URL variants and reference discovery will be qualified after source recovery;
existing budget, authorization, snapshot and replay boundaries remain requirements.

Lifecycle: modify the offline Markdown producer (also used by non-HTML public web), version
its normalization occurrence identity, reuse trial import/native identity admission, document
normalization, Evidence persistence and selective retrieval readers. Add scoped tests, recovery
script/receipts and consolidation witness. No schema, migration, provider, UI or runtime-policy
change. Preserve sealed captures/spools, original Evidence/Goal/State/history, frozen runtimes,
budgets, pauses and dirty work. Old normalization occurrences remain historical evidence:
replacing their heads would hide existing citations. New v2 occurrences keep source timestamps,
raw custody and native page identities, with an explicit normalizer suffix, never a fabricated
source edit. Replaying v2 uses the same occurrence. No second document store or sectioner.

Proof order: parser/body preservation -> native import and bounded sections -> isolated full
copy recovery -> captured searches, URL variants and source-reference chain -> selective reads
and replay plus access/snapshot controls -> compact receipts and retire the owned copy with
exact OID/zero-client checks. Run consolidation-check before affected gates. This is provider-free
mechanical qualification, not fresh model discovery or production reliability.

Authorized follow-up: the user requested doubling the retrieval limits after seeing the incomplete
8k backlink page. Current focused Search becomes16 results/16k characters; default expanded
Search and direct Search budgets become40/40k. The product Ask override becomes24/16k and its
rendered packet+schema ceiling200k, allowing two40k reads plus selected State/metadata. Reservations
continue deriving from request limits. Existing explicitly smaller caps, serialized receipts,
call/token/egress ledgers, search rounds, bootstrap limits, section sizes, document diversity,
frozen runtimes and paused runs stay governed by their existing controls. No allowance is reopened.

Dependent candidate ceilings also rise100→200 in Search fusion/execution, optional vector queries
and receipt metadata, preserving a160-candidate window for40 expanded results. This is covered by
an actual165-record candidate/read/replay test and deterministic optional-vector authority tests.
