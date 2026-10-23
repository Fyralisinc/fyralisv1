# Native shared identity preparation and repair prevention — 2026-09-23

## Scope and decision

Implemented a versioned native shared-batch identity wire candidate in the active checkout.
It does not remove per-Evidence `source_reviews`, change canonical identity/State/Goal
admission, run a model, or resume the operator-paused Alpen v114 database. The native
shared-batch receipt uses `shared-identity-batch-v3-selectors`; standalone compact
identity and the opt-in rebased workspace retain their existing wire contracts.

The change addresses the saved v114 batch-seven failure class: a model-facing State
handle was converted into an unissued Object ID; a repeated title required another
quote; a later retry dropped a pending mention. The historical receipt remains the
diagnosis, not an output of this implementation.

## Active path

- Initial identity preparation takes a bounded set of explicit source-written names,
  `@` references and trusted author/prior-binding hints. It no longer generates and
  hydrates the broad one-to-five-word candidate page only to discard it. The
  preparation heuristic is incomplete by design; the model can look up another name
  and name an exact source occurrence that was not prepared.
- The candidate query returns at most 65 rows for a 64-choice page before Object
  hydration. A full page leaves the checked-name claim unset, so later pages remain
  available. The returned cards expose source-qualified `Sx/Cy` selectors, names,
  kinds and aliases, not raw candidate Object IDs.
- Native shared submissions use `mention:{text,occurrence}` and source-qualified
  target selectors. Host code resolves a one-based exact source occurrence to its
  offset and exact trigger support, translates an issued selector to the canonical
  Object ID, then invokes the existing identity validator and atomic service.
  Raw canonical IDs, State handles and a selector issued for another source are
  rejected before binding. Same-text occurrences retain distinct offsets. Native
  model-facing cards and tool responses omit accepted local-to-canonical ID mappings;
  the host retains those mappings for cross-source local references and State parsing.
- Pending repair now keys native proposals by source, normalized text and occurrence.
  A retry that supplies only a different occurrence cannot silently discharge the
  first. Issued selectors and pending proposals persist in the existing recovery row
  and survive interruption. Accepted source-order prefixes remain durable.

## Lifecycle

| Category | Result |
| --- | --- |
| Added | Private native wire models, a bounded explicit-mention packet, selector mapping in existing recovery JSON, focused provider-free checks and this report. |
| Modified | Initial shared-batch preparation, scoped candidate paging, native CLI prompt/schema, MCP apply shape, trusted wire-to-canonical adapter and pending repair feedback. |
| Retired from active native shared batch | Discarded broad initial candidate enumeration and model-authored canonical target IDs/locator quotes. |
| Preserved | Other identity clients and rebased experimental wire; source-specific access/support/cutoff checks; exact Evidence and Object authority; source-order atomic commits; State/Goal source review and admission; migrations; failed receipts and paused Alpen data. |
| Schema/migration/configuration | No persistent schema, migration, background worker, provider or production configuration change. Existing recovery JSON carries the versioned selectors. |
| Deferred gate | Matched live source-grounded semantic and latency comparison on fresh isolated pre-batch-seven clones, followed by a new preflight before any Alpen continuation. |

The first packet does not synthesize speaker/reply windows or automatically bind pronouns.
Those require a demonstrated missed indirect reference and source metadata that can support
the window without crossing access or time boundaries. The bounded capitalized-name heuristic
can miss lower-case aliases; explicit lookup and source-occurrence selection remain available.

## Verification and limits

Provider-free PostgreSQL checks cover selector issuance, raw/wrong-source rejection,
repeated identical mentions, creation from an unprepared lowercase name,
occurrence-keyed pending repair, interrupted rejection,
source-order acceptance and zero-call replay. A native provider fixture inspected the
actual prompt and terminal schema without invoking the model. The affected identity,
shared-batch, joint-State and provider suites passed, as did focused Ruff, mypy and
package checks. These checks prove mechanics, not live identity judgment or throughput.

The global public-contract snapshot check still reports drift in unrelated current
Retrieval/Learning contract shapes; this implementation did not change those public
models or rewrite the already modified snapshot. The global architecture check still
reports existing direct-import violations in `semantic_workspace.py`,
`shared_identity_batch.py` and `providers/fake.py`; the new wire import uses the public
provider package. Neither global gate is claimed as passed.

No matched live canary was run. The v114 and v122 historical timings are not a valid
current-runtime control for this new wire. There is no measured latency, token saving,
semantic parity or Alpen production qualification yet. Preserve the v114 database,
monitor state and immutable call artifacts; any continuation needs a separately
versioned, reviewed run decision.

Later qualification: the [matched isolated batch-four report](identity-preparation-latency-qualification-20260923.md)
measured a small preparation saving but a 21.2% end-to-end slowdown and divergent
semantic effects. This section above records the implementation closeout at the time;
the later result supersedes its then-open latency status.
