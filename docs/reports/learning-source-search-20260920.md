# Learning source access and one-question retry — 2026-09-20

**The access repair passes focused tests, but the live retry did not use it.** The model made one
call, requested zero searches, and reused the existing unresolved architecture/upgrade inquiry.
It produced no learned answer. This is evidence of early stopping in this attempt, not proof that
access alone fixes deep discovery or that a particular additional source contains the answer.

## Change

Scientific Learning v27 / prompt v35 searches original Evidence alongside observed State when a new
question requests Search. It reuses production Retrieval with the same principal and frozen snapshot,
including unassimilated records, without reprocessing or inventing State. Search result content and
coverage participate in the journal digest. Single, batch and native material delivery preserve the
source result. Access is rechecked before subsequent model calls, repairs and final admission.
Inquiry provenance/access includes inspected sources; an opening cannot silently drop a required
access compartment when constrained to its existing eight-source seed allowance.

Original sources are explicitly distinct from State. They inform investigation reasoning and follow-up
search; formal learned-belief assessment still requires issued observed-State references. This patch
fixes source inspection, not raw-Evidence-only learned-belief publication. Source handles cannot be
used as fabricated State IDs. No second State writer, new intake, background job or batch-size change.
The existing `search_state_history` tool name is retained; its description now includes source access.
Historical requests default to no source Search; v26 retains its three-round allowance. Migration066
admits v27 while preserving old contracts. No production or paused Alpen migration was performed.

## Verification

Focused Learning expansion/inquiry/scientific-boundary, batch-provider, MCP and background-worker
suites passed, as did changed-file Ruff, relevant mypy, contract snapshot and whitespace checks.
The new PostgreSQL test proves an unassimilated source is retrieved while restricted, other-tenant
and post-snapshot records are excluded. It checks source delivery and batch/JSON round trips,
recomputed Search digest stability, zero-call completed replay, rejected source-as-State references,
inquiry source provenance, and rejection after source access changes. Learned-State admission was
not weakened.

## Live result and scope

Reused database `fyralis_real_learning_1e707b4a1079` and its existing 56-record corpus. No source
collection, re-ingestion or old-model comparison. The existing architecture/upgrade question was
pinned by the evaluator because the user explicitly requested its retry; this is not autonomous
question-discovery proof. Current code was frozen before execution; gpt-5.6-sol / medium was retained.

The first harness attempt requested resumption in a fresh scope and failed before any provider call.
Inspection showed resumable inquiry selection is scoped and additionally gated on new State. The
corrected harness used a fresh seed containing the identical question and let normal novelty review
reuse the old inquiry. The failed attempt and amendment remain intact; no scheduler repair was added.

One physical call; 23,596 reported input tokens and 2,481 output tokens. The model concluded that the
records describe proposals and upgrade expectations, not an implemented activation-boundary change,
and immediately chose investigation. It requested zero Search rounds even though source Search was
enabled. Admission reused `inv_ae54c9fb2f3ad1732d64a287dd342952`; it did not create a new inquiry or
write learned State. Observed State stayed byte-for-byte unchanged, and completed replay used zero
additional calls. The five-call cap was not exhausted; the protocol stopped on the first result.

The live result therefore does not qualify the new retrieval path or demonstrate a hidden answer.
It shows why a read-access improvement alone is insufficient here: this attempt did not look. A
forced second run would be a different experiment; none was run or silently counted as success.

Private artifacts:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-source-search-20260920-01`.
The root preserves the zero-call setup failure, runtime freeze and amendment. `attempt-02` preserves
all requests, response, usage, outcome, unchanged-State proof and zero-call replay receipt. A final
manifest seals the artifacts. The original 56-call experiment remains immutable.

## Lifecycle closeout

Added migration066, focused source-search test, plan/report and private proof artifacts. Modified
Learning contracts/Search/prompts, composition, material/batch projections, MCP description and public
contract snapshot. Removed the active assertion that Learning never searches raw Evidence. No files,
old migrations, receipts or failed attempts were deleted. Permanent historical request compatibility
remains; no temporary feature flag or duplicate runtime. Current, journey, decisions and learnings
record this result. TODO unchanged: no new implementation deferral was agreed. Concurrent work and
the separately paused Alpen database/monitor were preserved.
