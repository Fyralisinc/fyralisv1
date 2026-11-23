# Identity merge continuity — 2026-10-25

This is the W5/W6 slice of the isolated [identity repair](../plans/alpen-identity-core-20261025.md)
on `codex/alpen-identity-core-20261025`, baseline `7fb7008e`. The historical Alpen database
was inspected through explicitly read-only repeatable-read transactions. This slice applied
no company corrections, migrated no company database and contacted no model or company API.
The separately owned full-database rehearsal is not claimed by this report.

## Requirement and affected paths

A supported identity merge must preserve discoverable current knowledge and exact history,
without copying histories, unioning private access or transferring operational authority.
The earlier October 13 record explicitly deferred consolidation because current State readers
excluded merged sources. The same exclusion also hid Goals whose owner or grounded participant
was merged and discarded contextual identity links.

The current lens now discovers each authorized identity family's original records. State and
Goal versions retain their original owner, entry, version, support and receipt IDs. Each original
identity and every representative on its merge path must independently remain visible; correction
Evidence must also remain authorized. The shared `objects/identity_family.py` helper has optional
registry and Evidence cutoffs and is also consumed by the current Objects candidate reader.

- State: direct load, exact answer lookup, relationally referenced active load, lexical search,
  semantic discovery/cache, history, entry visibility and publication. Current targets disclose an
  optional representative ID while retaining the original storage owner. A merged origin permits
  existing v2 entry revision/closure, not new lineages or legacy replacement. New entries use the
  representative. Fresh source bindings to the representative can support an original lineage's
  next revision through native `TrustedAdmission` and the existing State writer.
- Goals: catalog/page scope, owner coverage, current/historical visibility and publication. Current
  family lookup finds original pursuits; revisions retain immutable owner and predecessor IDs.
  New Goal admission requires a visible current representative. Grounding compares authorized
  identity families without rewriting historical bindings or support.
- Inquiries: question selection and backlog lookup expand their query scope to authorized family
  members. Focus/input IDs, current inquiry identity and historical receipts remain exact.
- Native context: State and belief reconciliation carry an optional representative handle. Defaults
  are omitted to preserve existing frozen serialization. An origin with no visible State can still
  disclose its identity relation without inventing a belief. This matters for Goal-only origins.
- Unsupported operational ownership, grants, recipients and cross-kind Goal ownership are governed
  by the separate registry/writer admission gates. This slice does not canonicalize operational
  grants or assume authority transfers with identity.

State and Goal publication share the existing registry lock after replay lookup and before
authorization/publication, fencing concurrent identity changes while keeping model work outside
the lock. The semantic-discovery cache producer advances to
`state-discovery-v4-identity-family`; existing cached omissions cannot masquerade as the new lens.
Composition's matching runtime fingerprint is integrated by the root owner.

## Executed proof

The affected-path run passed 79 checks: the State store, Goal store, inquiry store, semantic
discovery, new continuity/rehearsal fixtures and the affected belief-reconciliation adapter.
The final continuity/rehearsal run passed 13 checks. After the discovery cache-version change,
the discovery file plus chained-merge cache case passed nine checks. These are provider-free
mechanical results, not estimates of live semantic error incidence.

The focused cases exercise two origin State heads, original Goal ownership, an inquiry discoverable
through the representative, fresh representative-bound Evidence revising an original State/Goal,
native State admission and publication, exact replay, fresh store recovery, historical State and
Goal reads, private origin denial/restoration, chained merges, lexical/exact/vector discovery,
old-name/old-alias discovery and metadata/default serialization. An attempted new source-owned
State/Goal receives actionable rejection; explicit correction to the representative publishes.
The prior tests expecting contextual links to disappear were changed deliberately to expect their
authorized exact historical IDs to survive.

Seven owned source modules pass targeted mypy. Including the runtime module reports one unchanged
unused `type: ignore` at its product-question State search call. Owned Ruff checks and scoped
whitespace/diff checks pass. No unrelated typing repair, frontend or browser work was performed.

## Historical plan and bounded real-source rehearsal

`artifacts/alpen-identity-core-20261025/historical-plan.json` has 19 unapplied rows:
three exact-key duplicate pairs, 13 explicit Jira account/display-name mapping candidates, and
three native-header corrections. Identity rows specify supported enrichment or native verification
before correction, exact source/target IDs and versions, native keys, source quotes/hashes,
consumer/version inventories, contrary-review limits, missing gates and replay expectations.
The captured registry version is a preparation pin, not permission to reuse it after enrichment;
every mutation must refresh its preconditions.

The header rows pin exact current binding IDs/sequences and independently verified source keys:
the mosaic Slack channel `C0A3ZS9J57B`, and two Jira project `STR` headers. The intended native
container and semantic body Objects remain distinct. Mosaic has a separate body mention to review;
the Jira comments do not gain an invented Alpen body mention. Binding correction must reauthorize
affected current Goal grounding and complete State ancestry, not merely preserve raw row counts.
Header rows are explicitly manual-recheck-gated and have no blind apply mode.

The reproducible query artifact opens only read-only database transactions. Five narrow tests
freeze nine exact Alpen source bodies and native keys for STR-3818, STR-4219, the duplicate Jira
account, Abishek and Sapin. They explicitly author prior duplicate identities and small State/Goal
lineages in disposable synthetic databases, then exercise source-backed `CorrectIdentityRequest`,
current reads, original history and exact replay without copied entry/support rows. They do not
replay the historical database, reconstruct its full access history, prove live discovery or
authorize the 13 named candidates. Kochi/Koshi/oshi remains unresolved.

## Lifecycle and remaining gaps

Added: one shared Objects read helper, two focused test files, the optional context metadata,
read-only plan/query, frozen narrow input and compact proof receipt. Modified: the existing readers,
writers and native context adapter listed above. Superseded: current merge-exclusion/drop behavior
and the active v3 discovery cache producer. Removed now: the temporary semantic-loop helper path;
there is no compatibility shim or second family implementation.

Preserved: immutable migrations, prior cache rows, Objects, bindings, State/Goal/inquiry histories,
source bodies, receipts, budgets, ledgers and pauses. This slice adds no SQL schema, migration,
worker, scheduler, feature flag, configuration mode or database-copy lifecycle. Existing test
fixtures verify database OID and active clients before retirement and verify absence afterward.
The full-copy rehearsal's identity and retirement belong to its separate owner.

Live-model correction quality, broad semantic reliability, actual application of the plan and
production operation remain separate gates. No explicit new deferral was agreed in this slice.
The root owner maintains the combined current-position/journey, decision, learning and TODO
records; this report supplies the concrete origin-preservation decision and evidence for them.
