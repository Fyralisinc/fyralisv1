# Native Evidence navigation — 2026-09-21

Implemented the authorized search → read → expand slice in validated shared native Assimilation.
Initial/trigger Evidence remains complete. Newly issued long Evidence in context deltas is delivered
as explicit partial previews with source metadata, character count, digest and line locations.
This applies to identity-acceptance context deltas as well as Search deltas. The threshold is 2,000
characters; three navigation previews are at most 240 characters each. These are navigation defaults,
not source storage limits. Exact text remains available through batched `read_evidence` range reads.
Overlapping expansion returns only unseen original ranges. Full-record reads remain possible.

Current authorized reconciliation context is refreshed on every read. Revoked/unissued records,
invalid ranges and changed revisions are rejected. Refreshing a changed preview clears its prior
read coverage. Preview-only support is rejected at State staging; this is a mechanical read check,
not a semantic entailment test. Existing record-level citation contracts remain unchanged. Read
ranges and source digests accompany State-draft recovery checkpoints and private tool receipts.
Restored audit receipts are retained but do not grant access or populate current read coverage.
On restart the normal authorized initial context is rebuilt and delivered in full.

## Verification

- 57 focused provider/MCP/recovery cases passed across evidence navigation, native State review,
  shared identity, MCP and draft recovery (56-case suite plus the added recovery variant).
- Ruff passed on changed provider files, tests and qualification script; focused mypy passed on
  three provider modules.
- A real local MCP client with a scripted provider exercised Search preview, rejected unread support,
  exact read, successful restaging, CLI allowlist, checkpoint receipts and restored receipt retention.
- Unit checks cover Unicode offsets, expansion overlap, repeated reads, full initial evidence,
  revocation, revision changes and atomic validation of read requests.
- Saved Alpen experiment: 17,828 source characters became 1,407 preview characters plus 824 read
  characters, an 87.49% reduction in delivered source text. The original operator-composition
  uncertainty was retained. A script selected the known line and expanded 350 characters each side;
  this is not a model relevance decision. Metadata/schema overhead is excluded.

Reproduce the saved-data check with `PYTHONPATH=src:. uv run --no-sync python
scripts/qualify_evidence_navigation.py <private-call-001-review.jsonl>
<new-summary.json>`. Public receipt: `artifacts/evidence-navigation-20260921/summary.json`.
The first invocation without repository PYTHONPATH failed at import; rerunning with the documented
path completed. The first new integration fixture also included an investigation field outside its
capabilities; removing that fixture-only field allowed the intended staging assertions to execute.

## Boundaries and lifecycle

Added one provider-local delivery helper, a native read tool, focused tests and an offline proof script.
Modified the shared Codex context projection, staging/checkpoint wrapper, MCP registration and CLI
allowlist. Native prompt is v104; historical v103 receipts remain readable. No schema, migration,
source ingestion, ranking, index, background worker or configuration changes were needed.

Automatic paragraph selection from the earlier failed experiment is superseded as the intended
production approach; its script, tests and receipts remain historical evidence and are not wired into
runtime. Full canonical Evidence and original reference offsets are deliberately preserved.
Non-shared/unvalidated component providers and Learning retain their existing full delivery; this
slice adds no temporary flag or dual persistence path. No production path previously used the
experimental paragraph selector, so none needed removal.

Search still selects records under existing shortlist, per-document and character budgets before
provider projection. This does not recover omitted records or improve ranking. Exact range receipts
are audit data, not a new span citation contract. The read guard does not establish claim entailment
or guarantee sufficient context. Full-source reads can still be large. Recovery may resend previously
discovered full records in its new conversation. Identity admission retains its existing quote checks.

No paid model calls or database mutations were made for this slice; Alpen bulk assimilation remains
paused. Live quality, model-selected reads, latency and token savings remain unqualified. Next gate
is a newly frozen, bounded live comparison against the saved operator-plan case, checking the model's
passage choice, qualification preservation, extra tool rounds and total latency/input.
