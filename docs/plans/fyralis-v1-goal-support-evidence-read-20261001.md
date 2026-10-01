# Read Evidence referenced by visible Goals

## Observed failure and intended behavior

V56 batch 150 stopped before repair after a single model call. Goal lookup exposed
an Evidence handle in a Goal's `basis_evidence`, and the model requested that
source alongside two Search-issued Evidence items. The narrow Evidence reader
accepted only Evidence cards. It rejected the whole read, leaving the batch's
routes pending. A Goal is orientation, but its support handle is a reference to
original Evidence. The model must be able to read that original Evidence after
fresh authorization.

## Replacement and lifecycle

Modify the native provider's Evidence navigation to recognize support handles
from visible `goals` and `goal_lookup_definitions`. Modify the shared session's
narrow read callback to recognize support handles in the delivered Goal context
and lookup history. The existing hydration call still checks snapshot and live
access for each requested Evidence item. Keep arbitrary and formerly visible
handles rejected; do not prepare State or Goal context on a source read.

This supersedes the rule that only Evidence cards authorize a `read_evidence`
request. No schema, migration, configuration, feature flag, model setting, or
compatibility path changes. Preserve canonical Goal/Evidence records, failed
run bundles, databases, receipts, and frozen batch membership. The other
provider paths and document-section tool keep their existing contracts.

## Proof gate

Use provider-free tests for navigation, native Goal lookup-to-read wiring, and
PostgreSQL shared-session hydration with revocation. Run the assimilation gate,
typing, lint, architecture, and contract checks. Clone the completed-through-149
database without canonical edits, verify all remaining frozen routes, then
retry batch 150 with the one-call stop rule. This tests mechanical completion;
it is not a review of semantic answer quality. No saved proposal exists for
batch 150 because the rejection occurred inside its model call.

## Closeout

The 511-test assimilation gate, typing, architecture, contracts, lint and
format pass. V57 completed batch 150 in one physical call, zero repairs and
exact 14/14 publication. The frozen code changed only the native reader and
shared session's issuance checks. No schema, migration, configuration or
compatibility path was added or retired beyond the replaced Evidence-card-only
read rule. The V56 failure and all earlier artifacts remain preserved. Current,
journey, decisions and learnings were updated; no TODO changed because there
is no agreed deferral.
