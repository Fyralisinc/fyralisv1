# Local review when late State names another proposed Object

2026-09-29. V13 stopped before a second call on batch 71. Its first proposal
was saved; all 12 routes remain pending. Identity changed State selection and
revealed one existing entry that was outside the initial 8,000-character State
budget. The entry's owner has no proposed decisions, but its contextual Objects
include a proposed State owner and Investigation focus. The review guard is
warranted. The local row selector currently checks only the revealed entry's
owner, offering zero editable rows for this indirect relationship.

## Smallest correction

Select existing proposed State rows on any Object named by newly exposed State
or Goal context, and Goal rows whose owner or participants overlap those
Objects. A related Goal ADD may keep its target while its supporting details
are corrected; converting it to a newly revealed Goal remains a separate case.
Keep all other rows frozen. The reviewer may return no edits if the
proposal stands, or request full repair if an Investigation or missing decision
must change. Full admission still validates the amended proposal.

## Lifecycle and gate

- Modify: local row selector, focused regression tests, current-position and
  closeout records.
- Supersede: owner-only edit selection for context revealed after identity.
- Preserve: the 8,000-character routing budget, late-context review guard,
  v26 policy, frozen source membership, existing schemas and migrations, and
  all V04-V13 databases, bundles and receipts.
- No new runtime path, configuration, public contract, schema, migration or
  compatibility layer. Nothing is retired beyond the old row-selection rule.

Gate: focused provider-free tests and scoped lint, then a V14 isolated clone
using one localized call for batch 71 and one-call stop rule thereafter. Exact
route publication is mechanical proof only; answer quality remains unreviewed.

## Gate result

Focused provider and atomic validator tests, scoped Ruff and `git diff --check`
passed. Local main commit `18486af2` supplied V14's frozen runtime. V14
reviewed the saved batch-71 proposal with one localized call (9.341 seconds),
completed the batch in 63.059 seconds and published exactly 12/12 routes.
It advanced to batch 72. All earlier failed bundles and databases remain
preserved; no answer content was reviewed. See the
[report](../reports/alpen-batch71-indirect-state-review-20260929.md).
