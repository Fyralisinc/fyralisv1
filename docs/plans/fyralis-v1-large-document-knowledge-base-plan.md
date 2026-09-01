# Fyralis v1 large-document knowledge-base implementation plan

**Status:** provider-free foundation implemented; advanced reconciliation, live connectors and
production activation remain unproven

**Prepared:** 2026-08-12

**Implementation note (2026-08-12):** LD1-LD4, the active-section portion of LD7, LD8 and the
provider-neutral composition/checkpoint path are implemented and mapped in
`docs/plans/fyralis-v1-large-document-proof-matrix.md`. Aggregate document routes release
added/changed sections into the existing assimilation outbox. Document-affine change-set
reconciliation, structural neighbor expansion, document-specific workflow coverage, live
Google/Notion adapters and production qualification remain outside the current proof. The
normative sections below are preserved so those gaps remain explicit.

## Objective

Add reliable large-document support for Google Docs, Notion pages and similar company knowledge
bases without turning a document into one oversized Evidence item, losing section-level citations,
leaking revoked content or changing the authority of the existing Evidence and Memory ledgers.

The target behavior is:

1. a connector observes one complete source document revision;
2. a deterministic normalizer converts its native blocks into stable, ordered sections;
3. the Evidence Ledger activates the complete document revision atomically;
4. unchanged sections reuse their existing Evidence identities;
5. added and changed sections enter bounded semantic assimilation;
6. changed and removed sections trigger document-affine reconciliation;
7. Retrieval selects only sections in the active document revision that the principal may currently
   read;
8. answers cite the exact section and source anchor from trusted canonical metadata; and
9. access revocation takes effect immediately, independent of semantic reconciliation.

This plan is detailed enough to divide among implementation agents. It is not an implementation
claim. TODO-20260809-010 and TODO-20260810-021 remain deferred until execution is explicitly
authorized and their status is updated.

## Executive architecture verdict

The change is moderately invasive, not a rewrite.

- **Stable core:** immutable Evidence, trusted admission, atomic Memory edits, retrieval plans,
  semantic-run journaling and read-only grounded answering remain authoritative.
- **New vertical slice:** deterministic document normalization, document revision custody,
  document-scoped routing, active-section retrieval and exact section citation.
- **Cross-cutting correctness change:** document-backed reads must combine immutable arrival access
  with current source entitlement. This touches Evidence reads, Memory reads, Retrieval snapshots and
  answer release.
- **Deliberate non-change:** do not add `Document`, `Page` or `Chunk` as a semantic Memory primitive.
  A section is Evidence; propositions remain the durable learned meaning.

Estimated invasiveness:

- organization-wide/static access only: about **5/10**;
- Google Drive-grade dynamic permissions and revocation: about **7/10**.

Dynamic revocation is required for the complete implementation. Static access is permitted only as
an explicitly declared connector capability and may not be represented as fine-grained security.

## External product and source-API findings

This design follows the useful public patterns without pretending competitors disclose their full
internal chunking or consistency algorithms:

- [Glean's Indexing API](https://developers.glean.com/api-info/indexing/getting-started/overview)
  separates document content/metadata from fine-grained permission management, and its
  [permission API](https://developers.glean.com/api/indexing-api/permissions-overview) independently
  indexes users, groups and memberships. That supports treating current entitlement as a first-class
  changing index rather than baking it permanently into document text.
- [Glean's public platform description](https://developers.glean.com/) emphasizes permission-aware
  ranked search and cited answers across connected sources. It does not publicly establish a
  section-identity or revision-atomicity contract, so this plan does not copy an undocumented
  implementation.
- [Sentra's public architecture](https://www.sentra.app/) describes semantic resolution at ingestion,
  provenance-backed answers and temporally changing facts. Fyralis keeps the analogous separation
  explicit: source sections remain Evidence, while learned claims and correction history remain in
  Memory.
- [Google Drive's change feed](https://developers.google.com/workspace/drive/api/guides/manage-changes)
  provides paged change tokens and a new start token after the feed is drained; its
  [change resource](https://developers.google.com/workspace/drive/api/reference/rest/v3/changes)
  also represents removal or loss of access. That is why connector checkpoints advance only after a
  complete page has durable receipts and why removal is a security event, not merely a content edit.
- [Google's revision guidance](https://developers.google.com/workspace/drive/api/guides/manage-revisions)
  warns that API revision history may be less complete than the UI history. The connector therefore
  treats revisions/change tokens as observation and replay inputs, not as proof that every
  intermediate edit was captured.
- [Notion exposes content as nested blocks](https://developers.notion.com/reference/block) retrieved
  through paginated child traversal. Its
  [authorization model](https://developers.notion.com/guides/get-started/authorization) grants a
  connection access to selected pages and their children; it does not expose an enterprise search
  engine's complete per-viewer effective ACL. That justifies stable native block IDs for section
  formation and the explicit `coarse_organization`/unavailable permission capability.

These findings inform connector and access boundaries only. Fyralis correctness still comes from
its own contracts, migrations, tests and receipts.

## Current-system constraints that this plan preserves

1. `EvidenceLedger` remains the sole PostgreSQL writer for canonical Evidence.
2. Evidence identity remains `(tenant_id, source_instance_id, source_item_key, revision_key)`.
3. Evidence and Memory records remain immutable; corrections append transitions.
4. Retrieval freezes a snapshot, applies tenant/access/hard constraints before ranking and rehydrates
   canonical records before release.
5. Vector search remains a derived candidate lane, never authority.
6. Semantic providers receive issued handles and cannot choose canonical IDs.
7. Trusted admission binds citations and the Memory Ledger alone applies semantic edits.
8. Question answering remains read-only and releases only canonical Evidence handles.
9. Provider calls and remote fetches never occur inside a database transaction.
10. Component, provider-free integration, live-model quality, live-connector qualification and
    production operation remain separate proof states.

## Anticipated core touch map

| Existing area | Expected change | Invasiveness |
|---|---|---|
| `foundation/access.py` | No document types; retain `PrincipalContext` and conjunctive classification labels | none or contract-only |
| `evidence/types.py`, `evidence/api.py`, `evidence/postgres.py` | Add document writer/read/visibility contracts and Evidence-owned implementation seams | high but localized |
| `migrations/evidence/` | Add revision manifests, heads, entitlement transitions, staging, receipts and routes | high, additive |
| `connectors/` | Add document protocol, normalizer, runner, checkpoints and adapters beside signal connectors | new vertical slice |
| `memory/api.py`, `memory/postgres.py` | Apply Evidence visibility to basis-dependent reads; no writer/schema semantic change expected | medium read-path change |
| `retrieval/types.py`, `retrieval/execution.py`, `retrieval/postgres.py` | Pin document versions, constrain active sections, add topology expansion and metadata | high read-path change |
| `retrieval/optional_vectors.py` | Reuse/project section Evidence; keep vectors candidate-only | low to medium |
| `workflows/types.py`, `workflows/reconcile.py` | Add document job/change-set coordination around existing bounded semantic authority | medium to high |
| `semantic_loop/` | Consume issued section handles through existing plural contracts; no new canonical authority or planned core change | none expected |
| `answering/types.py`, `answering/service.py` | Bind exact section citations, coverage and final entitlement recheck | medium |
| `app/compose.py` and shared exports/manifests | Wire new readers/writers/coordinators behind disabled selectors | low, serialized integration |

The most dangerous work is not parsing or embedding. It is keeping active-revision and current-ACL
constraints identical across raw Evidence retrieval, semantic Memory reads and final answer release.
That rule receives its own API and proof package instead of being copied as ad hoc filters.

## Scope

### In scope

- provider-neutral documents composed of ordered native blocks;
- deterministic section formation for headings, paragraphs, lists, tables, code and callouts;
- complete-revision and deletion events;
- stable section identity and prior-revision alignment;
- atomic revision activation and idempotent replay;
- document-level current entitlement and immediate revocation;
- lexical, structural and optional vector retrieval over active sections;
- bounded assimilation and revision reconciliation;
- section-level citations and document-aware coverage;
- a synthetic connector plus Google Docs and Notion adapters;
- connector checkpoints, gaps, retries, dead letters and lag observability;
- provider-free large-corpus and failure-injection proof.

### Explicitly out of scope for this slice

- collaborative editing or writing back to a source document;
- OCR, image understanding, audio/video transcription or arbitrary PDF layout recovery;
- model-generated section boundaries;
- semantic deduplication across unrelated documents during ingestion;
- a document graph or page object added to canonical Memory;
- arbitrary cross-document transactions;
- claiming parity with every Google Workspace or Notion permission edge case;
- production activation before live source and permission qualifications pass.

PDF and image-derived documents may later implement the same provider-neutral block contract. They
must not weaken the completeness, provenance or access guarantees defined here.

## Required invariants

### Custody and identity

- A document revision is either entirely active or entirely invisible to ordinary readers.
- Readers see the previous complete revision or the next complete revision, never a mixture.
- Remote bytes/blocks are fetched before the canonical transaction.
- A staged parse failure creates no canonical Evidence, head or route event.
- Duplicate delivery of the same revision and payload digest returns the original receipt.
- Reuse of a source revision key with different bytes, normalized digest, access facts or topology
  fails closed as a source integrity error.
- Unchanged sections reuse their existing Evidence IDs and embedding artifacts.
- A reordered section with a stable native ID, unchanged body and unchanged semantic heading path
  reuses Evidence; only revision membership/ordinal changes. Reparenting under a different heading
  changes normalized semantic content and creates a successor Evidence version.
- An edited section creates a new Evidence revision in that section's source-item lineage.
- A deleted section is absent from the active manifest. Historical Evidence remains immutable.
- Ambiguous alignment never guesses. It creates a new section identity and records the ambiguity.

### Access

- The immutable `AccessLabel` records access observed when Evidence arrived.
- Current releasability is the intersection of immutable arrival access and the current document
  entitlement at the selected entitlement version.
- Access is checked before ranking and again immediately before answer release.
- A permission tightening does not wait for semantic reconciliation.
- A Proposition is readable only when every Evidence item in its required basis is currently
  releasable. Corroboration is filtered independently under existing basis rules.
- A deleted or disconnected document is hidden from current-mode reads. Explicit history mode still
  requires current authorization.
- A connector that cannot observe user-level permissions declares that limitation and uses the
  narrowest honest coarse label. It never fabricates ACL fidelity.

### Semantic work

- Section creation is not itself a Memory write.
- Unchanged sections cause no provider call and no semantic edit.
- A metadata-only title/locator/ordinal revision activates its new manifest and retrieval metadata but
  causes no semantic call when section semantic content and heading paths are unchanged.
- Added sections use the assimilation lane.
- Changed and removed sections use a document revision reconciliation lane.
- One large document never becomes one unbounded Retrieval context, provider request or Memory
  transaction.
- Document work has durable membership and a document-level pending/settled state.
- Coverage reports semantic work that is pending, failed, incomplete or intentionally skipped.

### Citation and answer release

- The model cites an issued Evidence handle only.
- Trusted code derives document title, revision, heading path and source anchor from canonical
  metadata.
- Current-mode answers cite sections in the frozen active revision.
- Historical answers explicitly label the cited revision.
- No answer may be released after an entitlement-version change without a fresh access check and
  retry.

## End-to-end example

Assume a 1,500-page Google Doc named `FY2027 Operating Plan` is first observed at revision `r41`.

1. The Google connector reads metadata, permissions and structured content using a consistent
   provider revision token. It emits one complete `DocumentOccurrence` and does not advance its
   checkpoint yet.
2. The deterministic normalizer produces 2,430 ordered sections. It preserves Google block IDs,
   heading paths, table row ranges and character anchors. Every section is at most 8,000 normalized
   characters.
3. The document writer stages the normalized manifest, verifies its digest and finalizes `r41` in
   one canonical transaction. That transaction inserts section Evidence, the immutable manifest,
   the active head, the entitlement transition, the document route and the ingest receipt.
4. The connector advances its checkpoint only after receiving the durable receipt.
5. The workflow coordinator creates ordered assimilation batches of at most 8 sections and 12,000
   trigger characters. Durable membership exists before Retrieval or provider work.
6. Retrieval builds one frozen context per batch, semantic admission binds issued handles and Memory
   commits bounded atomic edit sets. Coverage says the document is active but semantically pending
   until all batches settle.
7. A user asks, "What hiring assumption does the operating plan make for Support?" Retrieval searches
   active sections only, ranks a section under `Functions > Customer Support > Hiring`, and may add
   its parent/neighbor sections within budget. The answer cites the exact Google Docs anchor.
8. Google revision `r42` changes two sections, moves one unchanged section and deletes one obsolete
   appendix. The normalizer reuses 2,427 Evidence IDs, creates two successor Evidence items and
   records one removal. The new manifest becomes active atomically.
9. A document-revision job assimilates genuinely new content and reconciles the union of
   Propositions affected by the two replacements and one removal. Unchanged sections cause no model
   calls.
10. While reconciliation is pending, current Retrieval uses `r42` raw Evidence and the answer
    coverage reports that some learned claims may still reflect `r41`.
11. The user later loses access. A new entitlement transition immediately removes this document's
    Evidence and basis-dependent Propositions from reads. An answer prepared under the prior version
    fails its release check and is retried without the document.

## Provider-neutral contracts

Put the contracts in the existing Evidence/connectors boundary. Do not create a new top-level core
component.

### `DocumentOccurrence`

Required fields:

- `tenant_id`
- `source_instance_id`
- `document_key`: stable provider item ID, never title or URL
- `revision_key`: stable provider revision/version token
- `predecessor_revision_key` when supplied by the provider
- `revision_order` when a monotonic value exists
- `title`
- `source_locator`
- `mime_type`
- `created_at`, `modified_at`, `observed_at`
- `author`
- immutable arrival `AccessLabel`
- current `DocumentEntitlementSnapshot`
- `is_deleted`
- `is_complete`
- `raw_content_digest`
- ordered `blocks`
- provider-specific facts under a namespaced attributes map

`is_complete=False` may update connector diagnostics but may not activate a canonical revision.

### `DocumentBlock`

Required fields:

- `native_block_id` when the provider supplies one;
- `kind`: heading, paragraph, list item, table, code, quote, callout or separator;
- normalized text and structured cells where relevant;
- `heading_level` where relevant;
- ordered parent/native-path facts;
- provider source range or anchor;
- content digest.

Provider adapters retain enough native metadata to rebuild a deep link without copying arbitrary
remote payloads into Memory.

### `DocumentSectionCandidate`

Required fields:

- stable `section_key`;
- `ordinal`;
- optional `parent_section_key`;
- `heading_path`;
- `section_kind`;
- exact normalized content;
- `content_digest`;
- ordered native block IDs;
- source range/anchor;
- normalizer policy ID and digest;
- optional alignment facts and confidence class.

Alignment classes are `native_exact`, `digest_exact`, `deterministic_structural`, `new` and
`ambiguous_new`. Confidence is diagnostic only; canonical behavior follows the class.

### `DocumentEntitlementSnapshot`

Required fields:

- document identity;
- `source_acl_version` or provider ETag when available;
- optional `domain_or_tenant_visible` grant;
- normalized allowed principal IDs;
- normalized allowed group/compartment IDs;
- immutable required classification compartments retained in the section `AccessLabel`;
- `is_active`;
- `capability`: `fine_grained`, `coarse_organization` or `unavailable`;
- observation time and source digest.

The allow list is disjunctive: an exact principal match, any allowed group represented in the
principal's compartments, or an explicit tenant-wide grant is sufficient. It must not be collapsed
into `AccessLabel.required_compartments`, whose existing semantics are conjunctive and represent
classification/clearance, not an ACL allow list.

An unavailable capability is fail-closed unless an operator has explicitly configured a trusted
organization-wide source.

## Deterministic normalization policy v1

The first implementation is fixed, versioned and provider-free.

- target section size: 4,000 normalized characters;
- hard section maximum: 8,000 normalized characters;
- no overlapping text windows;
- never split a heading from the first non-heading block below it;
- preserve paragraph, list-item and code-block boundaries when under the hard maximum;
- split an over-limit paragraph deterministically at sentence boundaries, then whitespace, then a
  hard Unicode-code-point boundary;
- split an over-limit code block by line without changing bytes other than normalized line endings;
- split large tables into stable row groups and repeat the header in rendered section content;
- record the true row range so repeated headers are not mistaken for new source content;
- merge heading-only sections forward;
- retain nested heading paths and parent section identity;
- render the semantic heading path into normalized section content, so moving identical body text
  under a meaningfully different heading is a content revision rather than a metadata-only move;
- Unicode normalize to NFC and normalize line endings to `\n`;
- do not model-summarize, paraphrase or infer missing headings;
- canonicalize all digest inputs with the repository's stable payload encoder.

The policy ID includes every behavior that can change section bytes or identity. A policy change is
a new parser generation and requires an explicit migration/reindex plan; it must not silently reuse
an old policy ID.

### Section identity

Use this precedence:

1. a provider native block/range identity that is documented stable across edits;
2. exact prior content digest plus unambiguous structural neighborhood;
3. deterministic prior-revision alignment using heading path, parent and adjacent stable IDs;
4. a new deterministic section key scoped to the document revision.

Duplicate headings or repeated identical paragraphs are not sufficient identity. If two candidates
remain equally valid, classify the section as `ambiguous_new` and preserve the ambiguity in the
receipt. Never silently attach it to an arbitrary old lineage.

The Evidence mapping is:

- `source_item_key = document_key + "/section/" + section_key`;
- `revision_key = introducing document revision key + "/" + section content digest prefix`, where
  the introducing revision is the first manifest that created this section content version;
- `kind = DOCUMENT`;
- `content = exact normalized section content`;
- `source_locator = the immutable locator observed when this section content version was introduced`;
- attributes contain only stable document/section identity, content-version provenance and normalizer
  facts.

Current document revision, title, ordinal, parent, heading path, range and current citation locator
belong to `document_revision_sections`, not the immutable Evidence payload. This is what lets an
unchanged section be reordered or receive a new document title/anchor while the new manifest reuses
its Evidence ID. A heading-path change is already present in normalized section content and therefore
creates a successor. If content changes and later reverts, create a new Evidence successor even when
its content digest matches an older non-current version. This preserves occurrence time and a linear
source-item revision transition. Reuse is allowed only when the immediately previous active manifest
already references that same section content version.

Do not rely on attributes alone for active-revision filtering. Canonical manifest tables own that
membership.

## Evidence-owned storage

Keep canonical document custody under `migrations/evidence/`; do not introduce a new canonical
`documents` component. Operational connector/workflow state may use its own migration namespaces.

Reserve migration ownership before parallel work:

- `evidence/004_document_revisions.sql`: revisions, manifests, heads, head transitions, staging,
  receipts and document route outbox;
- `evidence/005_document_entitlements.sql`: entitlement transitions, immutable ACL entries and current
  entitlement heads;
- `evidence/006_document_indexes.sql`: active-manifest, title/heading/content and visibility indexes;
- `connector_runtime/001_document_sync.sql`: noncanonical connector cursors, attempts, gaps and dead
  letters;
- `workflow_documents/001_jobs.sql`: document jobs, ordered child work, leases and attempts;
- `workflow_documents/002_reconciliation.sql`: frozen impact pages, target accounting and terminal
  coverage.

`connector_runtime` and `workflow_documents` are operational database namespaces, not new semantic
core components. The manifest order is Evidence first, then existing Object/Memory/Retrieval and
semantic-run components, then connector/document workflow stores according to their foreign-key
dependencies. The integrator alone edits `migrations/manifest.json` and migration replay tests.

### `evidence.document_revisions`

One immutable row per source document revision:

- tenant/source/document/revision identity;
- predecessor and revision order;
- title, MIME type and source locator;
- source timestamps and author;
- raw and normalized digests;
- normalizer policy ID/digest;
- section/block counts and normalized character count;
- completeness/deletion facts;
- arrival access digest and entitlement digest;
- created/recorded times.

Unique constraints bind identity to all canonical digests. A replay with a mismatched digest raises a
typed integrity conflict.

### `evidence.document_revision_sections`

Ordered membership for one revision:

- document revision foreign key;
- section key and ordinal;
- parent section key and heading path;
- Evidence ID;
- content digest;
- section kind;
- native block/range locator facts;
- alignment class;
- `change_kind`: unchanged, moved, added, changed or removed-marker.

The active manifest uses only non-removed section rows. A separate removed-marker row may reference
the prior Evidence ID for reconciliation but is never a retrievable section.

### `evidence.document_heads`

One current row per source document:

- active revision key;
- head generation;
- active/deleted state;
- latest entitlement generation;
- updated time.

The row is a serialized pointer, not the history authority.

### `evidence.document_head_transitions`

Append-only history with system-time boundaries so Retrieval can resolve the active document
revision at a frozen snapshot.

### `evidence.document_entitlement_transitions`

Append-only current-access history:

- entitlement generation/version;
- capability class;
- active flag;
- tenant-wide grant flag and normalized ACL digest;
- provider ACL version/digest;
- observed and recorded times.

Store normalized principal/group allow entries in immutable child rows keyed by entitlement
transition. Keep classification compartments in the Evidence `AccessLabel`; do not overload ACL rows
with that different policy meaning.

Maintain a small current-head table for efficient filtering, but retain transitions as the source of
snapshot truth.

### `evidence.document_ingest_receipts`

Idempotency and proof:

- command ID and request digest;
- document/revision identity;
- prior and new head generations;
- section totals by change class;
- manifest, access and outbox digests;
- activated timestamp and result.

### `evidence.document_route_outbox`

One event per activated document revision, not one event per unchanged section:

- document/revision identity and generation;
- ordered added Evidence IDs;
- ordered `(old_evidence_id, new_evidence_id)` replacements;
- ordered removed old Evidence IDs;
- manifest digest;
- entitlement generation;
- created/claim/ack facts.

If arrays become too large for the event row, put membership in a child table and keep the outbox
row as the atomic route pointer. Do not emit thousands of independent generic events and then try to
reconstruct document atomicity.

The document writer is the only Evidence Ledger path allowed to insert new section Evidence without
also inserting the existing singleton Evidence route. In the same transaction it must insert the
aggregate document route that owns those Evidence IDs. Generic and document routing are mutually
exclusive for a newly created section Evidence ID; a constraint or tested receipt invariant must
prevent both from being issued.

### Optional staging tables

For very large manifests, use unlogged or ordinary durable staging tables keyed by command ID. They
are not canonical and ordinary readers never query them. The final transaction performs bounded
`INSERT ... SELECT` operations, verifies counts/digests, advances the head, inserts route/outbox and
receipt rows, then commits. A sweeper may remove abandoned staging commands only after their lease
expires and only when no receipt exists.

## Write API and transaction algorithm

Add a document-specific writer interface implemented by the Evidence PostgreSQL component. Keep the
existing single-Evidence `append` API unchanged.

Required public operations:

- `stage_document_revision(command) -> DocumentStageReceipt`
- `finalize_document_revision(command_id) -> DocumentIngestReceipt`
- `append_document_revision(command) -> DocumentIngestReceipt` for bounded fixtures, implemented by
  stage plus finalize;
- `append_document_entitlement(change) -> DocumentEntitlementReceipt`
- `get_document_manifest(identity, snapshot) -> DocumentManifest`
- `get_current_document_visibility(evidence_ids, principal, snapshot) -> VisibilityMap`

Finalization algorithm:

1. lock the document head row or create its serialization key;
2. load and verify the complete staged command and canonical digest;
3. return an existing receipt for an exact duplicate;
4. reject revision-key digest conflicts and invalid predecessor/order transitions;
5. resolve prior manifest and verify every declared alignment;
6. insert only new/changed section Evidence and their source-item transitions;
7. insert the immutable revision and complete ordered manifest;
8. append entitlement and head transitions;
9. advance the current head generation;
10. insert one document route plus its membership, and no singleton routes for those new sections;
11. insert the ingest receipt;
12. commit;
13. allow the connector checkpoint to advance only after the receipt is returned.

Every canonical step above must be fault-injected in tests. A crash before commit exposes none of
the new revision. A crash after commit replays the receipt and creates no duplicate Evidence, route
or semantic work.

Concurrent different revisions of one document serialize by head generation. An exact retry wins
idempotently; a stale predecessor either records an existing supported anomaly under current
Evidence rules or fails for connector resynchronization. Do not last-write-wins a document head.

## Current-entitlement read overlay

This is the principal cross-cutting change.

### Visibility rule

For a document-backed Evidence item `E` and principal `P` at snapshot `S`:

```text
visible(E, P, S) =
    arrival_access(E).allows(P)
    AND active_document_revision(E.document, S).contains(E)
    AND document_entitlement(E.document, S).is_active
    AND (
        document_entitlement(E.document, S).tenant_visible
        OR P.principal_id is in allowed_principals
        OR any P.compartment is in allowed_groups
    )
```

Historical mode replaces active-manifest membership with the explicitly selected revision but does
not bypass current entitlement.

Non-document Evidence follows the existing access path unchanged.

### Implementation boundary

Expose one Evidence-owned `EvidenceVisibilityReader` rather than duplicating SQL across components.
It must support set-based checks for Evidence IDs and basis sets. Inject it into Retrieval, Memory
read paths and Answering composition. Avoid adding provider/document concepts to
`foundation/access.py`; foundation keeps the generic principal/label contract.

### Snapshot and release rules

- extend `RetrievalSnapshot` with `document_catalog_version` and `document_access_version`;
- resolve active manifests and entitlements at those frozen versions;
- return both versions in coverage/provenance;
- immediately before answer release, read the current document-access version;
- if any cited/basis document changed version, discard the prepared release and retry from a fresh
  snapshot;
- never downgrade the check to warning-only behavior.

An access-only transition creates no semantic reconciliation job. It changes read visibility and
invalidates eligible caches immediately.

## Retrieval changes

### Candidate selection

- add active-document-manifest and entitlement joins to every raw Evidence candidate lane;
- default current queries exclude historical document sections;
- explicit historical queries require a document revision constraint and history authorization;
- index title, heading path and section content for lexical retrieval;
- create per-section embeddings only through the existing optional vector projection;
- reuse the embedding artifact when an unchanged section reuses Evidence;
- apply tenant, current entitlement, hard filters and cutoff before ranking;
- never hydrate every section of a matched document.

### Structural expansion

After a section wins candidate selection, Retrieval may add its parent, previous and next active
sections. Expansion:

- is bounded by the existing character/item budget;
- is provenance-labelled and cannot outrank its seed;
- remains within the same active document revision;
- applies access to every expanded item;
- stops at document boundaries;
- is deterministic for the frozen manifest.

Add retrieval reasons such as `DOCUMENT_TITLE`, `DOCUMENT_SECTION` and `DOCUMENT_NEIGHBOR` without
changing exact-ID authority.

### Hydrated context

Extend `ContextEvidence` with optional trusted fields:

- document key and title;
- document revision;
- section key, ordinal and kind;
- heading path;
- canonical section locator;
- active-manifest generation.

Optional fields preserve non-document callers and the contract snapshot must be updated explicitly.

### Budget behavior

The normalizer's hard 8,000-character section maximum fits below the current default 20,000-character
Retrieval budget. Document assimilation batches have both limits:

- at most 8 trigger sections;
- at most 12,000 total trigger characters.

The coordinator may form a smaller batch when the character limit is reached. A single over-limit
section is a normalization defect and is quarantined; Retrieval must not fail an entire document
because a parser violated its contract.

### Coverage additions

Coverage must distinguish:

- incomplete/failed source parse;
- connector checkpoint gap or stale crawl;
- metadata-only oversize document;
- active raw revision with pending assimilation;
- active revision with pending/failed reconciliation;
- omitted sections due to retrieval budget;
- unavailable/coarse ACL capability;
- entitlement version changed during answer preparation;
- optional vector projection absent or stale.

Coverage is a bounded truth about the frozen snapshot, never a claim that no company information
exists elsewhere.

## Document semantic workflow

### Why the existing fixed-count policy is insufficient

The existing batching seam sees capacity and drain, not document affinity, revision topology or
replacement/removal membership. Keep it for generic assimilation. A document revision receives one
dedicated durable coordinator that creates bounded child work from the atomic route.

### Document job

Add a document job with:

- document revision/generation and manifest digest;
- ordered added sections;
- replacements and removals;
- bounded assimilation batch membership;
- frozen impact-selection pages;
- retry generations and semantic run IDs;
- terminal counts and coverage state.

The job is settled only when every required child unit is terminal. `failed` and `quarantined` are
terminal but remain visible in coverage; only `succeeded` means semantically caught up.

### Added sections

- create batches in document order;
- enforce 8-section and 12,000-character limits;
- persist membership before Retrieval/model work;
- use the existing plural-trigger Semantic Loop and atomic `MemoryEditBatch` contract;
- account for every trigger as contributed, no-change or abstained;
- share one frozen Retrieval context per bounded batch.

### Changed and removed sections

Add `DOCUMENT_REVISION` to the reconciliation trigger contract with a trusted change set:

- document/revision/generation;
- replacements `(old Evidence, new Evidence)`;
- removed old Evidence;
- manifest and entitlement versions.

The coordinator:

1. unions impacted Proposition roots across all old Evidence IDs;
2. deduplicates roots before semantic work;
3. freezes deterministic, bounded target pages;
4. retrieves the new active revision's relevant sections for each page;
5. applies target-exact trusted reconciliation using existing Memory authority;
6. generation-fences every page and retries on conflicting Memory state;
7. records target accounting and page outcome;
8. exposes document-level pending/failed coverage until all pages settle.

Do not make a 1,500-page document one Memory transaction. Atomicity belongs to each admitted bounded
edit set; the document job supplies durable completeness and observable convergence.

If a changed section is also new semantic input, its new Evidence participates in the replacement
lane and is not separately assimilated unless the impact selector finds no prior dependent claim.
The coordinator records that decision once so retries cannot double-route it.

### Deletion

Document deletion immediately removes the document from current reads through the active head and
entitlement transition. A reconciliation job then reviews dependent propositions. If reconciliation
is unavailable, access remains safe and coverage reports semantic cleanup pending.

## Answering and citations

Extend the released citation shape with trusted optional document fields:

- Evidence ID;
- document title;
- document revision;
- heading path;
- section ordinal/kind;
- canonical source locator.

The model still returns only an issued Evidence handle. `QuestionAnsweringService` binds it, reads
the canonical manifest row, applies the current-entitlement release check and renders the citation.

Answering remains zero-write. Tests must prove no Evidence, Memory, Object, semantic-run, workflow or
document row changes during a question.

## Connector runtime

Keep the existing signal `SourceConnector` unchanged. Add a `DocumentConnector` protocol and runner
for complete revisions.

Required protocol behavior:

- paged change enumeration from a durable cursor;
- complete content fetch bound to a provider revision token;
- entitlement fetch with declared capability;
- deletion/tombstone observation;
- retry classification and rate-limit propagation;
- cursor advancement only after durable ingest receipt;
- gap detection and full-resync request;
- no credentials in Evidence attributes, logs or receipts.

The runner owns checkpoint, attempt and dead-letter storage outside canonical Evidence. It may fetch
remotely and normalize before the Evidence transaction. It may not write Evidence tables directly.

### Synthetic connector first

Provider-free fixtures must implement:

- paginated full crawl;
- incremental revision;
- out-of-order delivery;
- duplicate delivery;
- content-fetch failure;
- access-only change;
- deletion;
- cursor gap and full resync;
- restart after canonical commit but before checkpoint advance.

No real connector begins canonical activation before this conformance suite passes.

### Google Docs/Drive adapter

The first real connector is Google Docs/Drive and must qualify:

- stable Drive file ID as document key;
- Docs/Drive revision or content token captured before fetch and rechecked after fetch;
- Docs structural elements mapped to native blocks;
- comments/suggestions excluded in v1 unless explicitly represented and permissioned;
- Drive permission state and group/organization limitations declared;
- trash/deletion and move/rename behavior;
- changes cursor checkpoint/recovery;
- exported/native-byte digest provenance;
- rate limit, outage and full-resync behavior.

If the provider cannot deliver a consistent revision across metadata/content/ACL reads, retry the
observation. Never activate a manifest assembled from visibly different revisions.

### Notion adapter

Qualify separately:

- stable page and block IDs;
- complete recursive block traversal;
- last-edited/version observation and refetch stability;
- page deletion/archive behavior;
- database-page and synced-block policy;
- workspace/teamspace permission capability.

If the API cannot expose the effective per-user ACL, mark access as
`coarse_organization` or unavailable. Production use then requires an explicit source-level trust
decision; the adapter cannot claim fine-grained revocation proof.

## Size limits and oversize behavior

Provider-free acceptance must include at least:

- a 1,500-page or 500,000-word logical document;
- 10,000 sections in one manifest;
- 100,000 active sections across a tenant fixture;
- a revision that changes 2 sections, moves 1 and removes 1.

Initial operational guards:

- 100 MiB maximum fetched native payload per document revision;
- 10,000 maximum normalized sections;
- 8,000 normalized characters per section;
- 1,000 native blocks per staging page;
- 8 triggers/12,000 characters per semantic batch.

Crossing a guard creates a typed `metadata_only` or `quarantined` result with explicit coverage and
operator diagnostics. It never silently truncates a canonical document or activates a partial
manifest. Limits may change only through accepted configuration and matching proof.

## Work-package dependency graph

```text
LD0 -> LD1 normalizer
LD0 -> LD2 Evidence document custody
LD0 -> LD3 connector-runtime scaffolding
LD1 + LD2 -> LD3 connector-runtime exit
LD2 -> LD4 entitlement overlay
LD1 + LD2 -> LD5 document route and assimilation
LD4 + LD5 -> LD6 revision reconciliation
LD2 + LD4 + LD5/LD6 coverage -> LD7 Retrieval
LD4 + LD6 + LD7 -> LD8 Answering
LD1 through LD8 -> LD9 provider-free scale/evaluation
LD3 + LD9 -> LD10 Google qualification
LD3 + LD9 -> LD11 Notion qualification
LD0 through LD9 -> LD12 provider-free composition/closeout
LD10 or LD11 -> LD12 live-connector activation claim only
```

LD10 and LD11 are live-source qualification packages. They do not block provider-free completion,
but at least one fine-grained live connector must pass before production knowledge-base claims.

## Agent execution rules

1. The integrator owns shared surfaces: package `__init__.py` exports, `app/compose.py`,
   `migrations/manifest.json`, architecture dependency declarations, public-contract snapshots,
   `Makefile` and learning records.
2. Work-package agents do not edit shared surfaces. They return an export/composition manifest to the
   integrator.
3. Each agent begins from a named clean commit/worktree, records `cwd`, branch and base SHA, and does
   not absorb unrelated dirty changes.
4. Database agents own disjoint migration numbers assigned before work begins.
5. No agent may claim a downstream proof state from a focused test.
6. Every package lands with focused tests, a failure/replay test where state is written, and a short
   proof receipt or exact command output.
7. Cross-package integration happens only after both owners report their public symbols, migrations
   and proof commands.
8. The integrator runs the aggregate repository gates after every wave and is the only owner of
   closeout record updates.

## Detailed work packages

### LD0 — contract and proof lock

**Owner:** integrator/architect only

**Depends on:** none

**Primary files:** this plan, a new requirement-test matrix, architecture dependency declaration,
contract snapshots

Deliverables:

- accept or amend every invariant in this plan;
- confirm the reserved migration numbers and shared-file ownership;
- define public dataclasses/protocol signatures;
- freeze normalizer v1 limits and digest inputs;
- define current vs historical access behavior;
- define document job state machine and coverage vocabulary;
- create requirement IDs `LD-R001...` mapped to tests and receipts;
- update TODO-20260809-010/021 only when execution/live qualification is actually resumed.

Exit gate:

- no unresolved behavior that would change schema, identity, access, authority or route semantics;
- architecture and contract snapshot changes are reviewed before implementation branches diverge.

### LD1 — deterministic document normalizer

**Owner:** normalizer agent

**Depends on:** LD0

**Owns:** new modules under `src/fyralis/connectors/documents/` and
`tests/connectors/documents/`; no database files

Deliverables:

- provider-neutral occurrence/block/section contracts;
- normalizer policy v1 and stable payload digests;
- prior-revision alignment/diff engine;
- Google-like and Notion-like native fixture adapters;
- typed incomplete, oversize and ambiguity results;
- golden fixtures for headings, duplicate headings, nested lists, large tables, code, long paragraphs,
  moves, splits, merges, deletions and malformed blocks.

Focused gates:

- parsing identical input twice is byte/digest identical;
- block-order changes are visible while mapping-order changes are not;
- unchanged/moved/changed/removed classifications match goldens;
- every emitted section is nonempty and under the hard maximum;
- no model/provider/database dependency.

### LD2 — Evidence document custody and atomic activation

**Owner:** Evidence storage agent

**Depends on:** LD0; consumes LD1 contracts after freeze

**Owns:** `src/fyralis/evidence/document_*.py`, document-specific sections of
`src/fyralis/evidence/postgres.py`, `evidence/004_document_revisions.sql`, Evidence tests

Deliverables:

- document revision, manifest, head, transition, receipt, staging and outbox storage;
- stage/finalize/idempotent replay APIs;
- canonical section-to-Evidence mapping;
- exact duplicate and digest-conflict handling;
- concurrent head serialization;
- set-based manifest and transition readers;
- statement-boundary fault-injection suite.

Focused gates:

- previous-or-new complete visibility under every injected failure;
- no partial manifest, head-only advance or orphan route;
- exact replay returns the same receipt;
- changed replay fails without mutation;
- two concurrent revisions cannot last-write-wins;
- a two-section change in a 10,000-section manifest creates only required new Evidence;
- migration apply/reapply proof.

### LD3 — connector runtime, checkpoints and synthetic connector

**Owner:** connector-runtime agent

**Depends on:** LD0 to scaffold; LD1/LD2 public protocols to exit

**Owns:** connector runner/checkpoint modules, `connector_runtime/001_document_sync.sql` and
connector-runtime tests; no Evidence SQL

Deliverables:

- `DocumentConnector` protocol;
- paged polling/full-resync runner;
- durable cursor, attempt, gap and dead-letter store;
- checkpoint-after-receipt rule;
- synthetic connector and conformance suite;
- metrics/diagnostic events without source content or credentials.

Focused gates:

- restart at every fetch/normalize/stage/finalize/checkpoint boundary;
- post-commit/pre-checkpoint replay is idempotent;
- gap prevents incremental continuation and requests full resync;
- access-only changes reach the entitlement API;
- incomplete fetch never activates.

### LD4 — current-entitlement overlay

**Owner:** access agent

**Depends on:** LD2

**Owns:** Evidence visibility API/SQL, `evidence/005_document_entitlements.sql`, narrowly required
Evidence/Memory read changes and access tests

Deliverables:

- entitlement transition append/read path;
- `EvidenceVisibilityReader` with set-based current/snapshot checks;
- active-manifest filtering for document Evidence;
- basis-closure filtering for document-derived Propositions;
- document catalog/access versions for downstream snapshots;
- cache invalidation/version contract.

Focused gates:

- exact lexical/vector/ID matches cannot bypass revoked access;
- old Evidence and basis-dependent Propositions disappear immediately after tightening;
- broadening reveals no content outside the new authorized principal;
- non-document behavior is unchanged;
- deleted documents are hidden in current mode;
- historical mode still requires current entitlement;
- no per-item N+1 access query for a result set.

### LD5 — document route and assimilation coordinator

**Owner:** workflow-ingestion agent

**Depends on:** LD1, LD2 and existing plural assimilation contract

**Owns:** new document workflow store/coordinator modules, `workflow_documents/001_jobs.sql`, focused
tests

Deliverables:

- atomic document outbox claim and durable document job;
- ordered bounded section batches;
- batch membership before Retrieval/provider work;
- job leases, attempts, recovery and terminal accounting;
- skip/reuse behavior for unchanged sections;
- pending/failed coverage reader.

Focused gates:

- 300 added sections form expected deterministic batches;
- character and count caps both apply;
- unchanged sections cause zero semantic calls;
- crash/replay never duplicates Memory work or outbox acknowledgement;
- a job is not settled while a required child is pending;
- tenants/documents can progress independently within declared lease rules.

### LD6 — document revision reconciliation

**Owner:** reconciliation agent

**Depends on:** LD4, LD5

**Owns:** document-specific additions to workflow reconciliation contracts/store/runtime,
`workflow_documents/002_reconciliation.sql` and tests

Deliverables:

- `DOCUMENT_REVISION` trusted trigger/change-set contract;
- union/deduplicated impact selector;
- bounded frozen target pages;
- active-revision context construction;
- generation fencing and target accounting;
- deletion behavior and document-level convergence coverage.

Focused gates:

- two replacements affecting one Proposition schedule it once;
- removed-only revisions review dependent roots;
- changed sections do not double-run assimilation and reconciliation;
- a mid-job Memory conflict retries the bounded page, not the whole document;
- current raw Evidence is retrievable while semantic coverage truthfully remains pending;
- failure never restores revoked/deleted visibility.

### LD7 — active-section retrieval and topology

**Owner:** Retrieval agent

**Depends on:** LD2, LD4; consumes LD5/LD6 coverage readers

**Owns:** retrieval document queries/plans/types/tests and `evidence/006_document_indexes.sql`

Deliverables:

- active manifest/entitlement constraints in all Evidence candidate lanes;
- title/heading/content lexical indexes;
- optional per-section vector reuse path;
- bounded parent/neighbor expansion;
- document metadata in hydrated `ContextEvidence`;
- snapshot catalog/access versions and coverage integration;
- explicit historical-revision query path.

Focused gates:

- old revision sections cannot appear in current search;
- exact IDs cannot bypass active/access constraints;
- neighbor expansion stays in revision/document and within budget;
- 100,000-section fixture remains SQL-bounded and does not hydrate all candidates;
- lexical and vector lanes return canonical rehydrated sections;
- vector absence changes coverage/candidates, not truth authority;
- current non-document retrieval regressions remain green.

### LD8 — answering and exact section citations

**Owner:** Answering agent

**Depends on:** LD4, LD7 and LD6 coverage contract

**Owns:** answering citation types/service/rendering/tests

Deliverables:

- trusted document citation fields;
- manifest-bound handle release;
- entitlement-version recheck and bounded retry;
- historical revision labels;
- document semantic/connector coverage rendering.

Focused gates:

- model-supplied titles/URLs/IDs cannot escape trusted binding;
- citation anchor matches the canonical section manifest;
- revocation between retrieval and release produces no leak;
- current answer cannot cite an inactive revision;
- no-visible-match wording stays snapshot-scoped;
- question answering performs zero writes.

### LD9 — scale, fault and end-to-end provider-free qualification

**Owner:** evaluation/proof agent

**Depends on:** LD1-LD8

**Owns:** large deterministic fixtures, evaluation scenarios, proof scripts and receipts

Deliverables:

- 1,500-page/500,000-word and 100,000-section fixtures generated deterministically;
- first-ingest, two-section-edit, move, removal, deletion and ACL-change scenarios;
- restart/fault matrix across connector, Evidence, workflow, Retrieval and release;
- SQL query-shape/cardinality evidence;
- exact requirement-to-test/receipt matrix;
- provider-free aggregate proof command.

Exit gate:

- all requirements have focused evidence;
- changed-section proportionality is proven;
- no silent partial/oversize behavior;
- no production or live-model claim is made from provider-free results.

### LD10 — Google Docs/Drive connector qualification

**Owner:** Google connector agent

**Depends on:** LD3 and LD9 provider-free gates; requires explicit credentials/live authorization

**Owns:** adapter package, recorded sanitized fixtures, connector-specific tests and capped receipts

Deliverables:

- full and incremental fetch;
- revision-consistency guard;
- structural block mapping;
- permission capability declaration and tests;
- deletion/rename/move behavior;
- cursor restart, outage and lag diagnostics;
- one capped live source receipt with remote-byte provenance.

Exit gate:

- provider conformance and predeclared freshness/replay/access thresholds pass;
- connector is still disabled by default;
- result proves only the named source/account/sample.

### LD11 — Notion connector qualification

**Owner:** Notion connector agent

**Depends on:** LD3 and LD9 provider-free gates; requires explicit credentials/live authorization

**Owns:** adapter package, sanitized fixtures, connector-specific tests and capped receipts

Deliverables and gates mirror LD10, with explicit synced-block/database-page and ACL-capability
handling. A coarse-access result cannot satisfy a fine-grained permission proof gate.

### LD12 — composition, activation and closeout

**Owner:** integrator only

**Depends on:** LD0-LD9; LD10 or LD11 only for live activation claims

**Owns:** all shared surfaces and learning records

Deliverables:

- migrations manifest and architecture dependency checks;
- public exports and runtime composition;
- disabled-by-default document configuration;
- aggregate `make` targets and proof receipt;
- staged selectors/kill switches;
- journey current position and dated closeout;
- accepted decisions and TODO status changes;
- reusable learning updates only where actually earned.

Exit gate:

- clean aggregate tests, lint, typecheck, migration replay, architecture and contract snapshots;
- every accepted-plan scenario mapped to focused proof;
- runtime default and activated selectors are explicit;
- documentation states the exact highest proof level reached.

## Parallel execution waves

### Wave 0 — serialized contract lock

LD0 only. No implementation agent begins before identities, tables, policy digest, access behavior,
route shape and migration ownership are frozen.

### Wave 1 — independent foundations

Run LD1, LD2 scaffolding and LD3 checkpoint/runtime scaffolding in parallel on disjoint files. LD2
consumes frozen contract definitions, not an agent's private copy.

Integration gate: normalizer output can be staged/finalized through the synthetic runner with no
semantic work enabled.

### Wave 2 — custody consumers

Run LD4 and LD5 after LD2's public API/schema lands. Complete LD3 synthetic conformance.

Integration gate: a complete document revision activates atomically, revoked access is filtered and
durable bounded assimilation jobs form without provider execution.

### Wave 3 — semantic and read path

Run LD6 and LD7 in parallel once their shared snapshot/coverage contracts are frozen. Begin LD8 after
LD7's hydrated citation contract lands.

Integration gate: first revision, two-section change, removal, deletion and revocation pass end to
end with fake providers.

### Wave 4 — qualification

Run LD9. LD10 and LD11 may build against conformance fixtures in parallel, but live calls require
separate authorization and cannot block provider-free debugging.

### Wave 5 — serialized composition/closeout

LD12 integrates exports, selectors, manifests, aggregate gates, receipts and records. No feature
branch independently edits closeout history.

## Test and proof matrix

At minimum, map these requirement classes to named tests:

| Requirement class | Required proof |
|---|---|
| Parser determinism | byte/digest golden replay across process runs |
| Stable identity | unchanged, move, edit, duplicate, split/merge ambiguity fixtures |
| Atomic activation | fault after every canonical statement and concurrent-head test |
| Idempotency | pre/post-commit and pre-checkpoint crash replay |
| Access | tighten/broaden/delete, exact-ID, lexical, vector, basis and release-race tests |
| Retrieval | active/history, title/heading/content, topology, budget and 100k-section query shape |
| Assimilation | count/character batching, membership, accounting, retry and no unchanged calls |
| Reconciliation | impact union/dedupe, replacement/removal, conflict retry and coverage |
| Answering | trusted section citation, stale-access retry, history label and zero writes |
| Connector | pagination, consistency, checkpoint, gap, deletion, outage and capability declaration |
| Oversize | metadata-only/quarantine with no partial activation |
| Aggregate | provider-free end-to-end scenario plus migration/contract/architecture gates |

Required focused commands are added by the owning package, then composed as:

- `make documents-check`: deterministic focused/unit/component suite;
- `make documents-integration-check`: PostgreSQL/provider-free cross-component suite;
- `make documents-proof`: large fixture, failure matrix and receipt production;
- existing aggregate repository `make check` or equivalent remains mandatory.

Do not add command names to the Makefile until their targets exist and pass locally.

## Operational selectors and rollout

Document support is disabled by default after provider-free completion.

Required configuration/selectors:

- document runtime enabled;
- connector allowlist and per-source enabled state;
- normalizer policy ID/digest;
- maximum payload/blocks/sections/section characters;
- batch count/character limits;
- entitlement capability required for activation;
- semantic routing enabled separately from custody;
- answering/retrieval exposure enabled separately from ingestion;
- connector, source and semantic-routing kill switches.

Rollout order:

1. synthetic provider-free custody only;
2. shadow parse real documents with no canonical activation;
3. live connector metadata/checkpoint crawl;
4. canonical Evidence activation with semantic routing disabled;
5. retrieval evaluation for an allowlisted tenant/source;
6. bounded semantic routing;
7. answer citation exposure;
8. broader rollout only after access, lag, replay and semantic-quality thresholds pass.

Rollback selects the prior runtime/parser/retrieval configuration and disables new routes. It does
not delete immutable Evidence or rewrite Memory. Access tightening and source deletion remain
enforced even when semantic routing is disabled.

## Observability

Expose tenant/source/document-scoped metrics without document content:

- last checkpoint and source lag;
- full/incremental crawl state and detected gaps;
- fetch/parse/oversize/quarantine counts;
- staged vs active revisions and abandoned staging leases;
- sections by unchanged/moved/added/changed/removed class;
- manifest activation latency;
- entitlement capability/version and access-change lag;
- pending/running/failed document jobs, batches and target pages;
- provider calls avoided through Evidence reuse;
- retrieval candidate/expansion/truncation counts;
- answers carrying pending semantic or coarse-access coverage;
- release retries due to entitlement-version change.

Logs and receipts use IDs/digests, never source content, ACL member lists or credentials.

## Stop conditions

Stop integration and resolve the design rather than adding guards if any of these occurs:

- a complete revision cannot be activated without partial reader visibility;
- effective revocation requires mutating historical Evidence or Memory;
- a connector cannot prove whether fetched metadata/content belong to one source revision;
- active-section filtering requires hydrating/scanning an entire tenant corpus;
- reconciliation requires one unbounded provider call or Memory transaction;
- a model-selected title, locator or canonical ID can reach released citations;
- a real connector's ACL capability is being represented more strongly than the provider proves;
- provider-free failures are being bypassed with a live-model or live-source run.

## Completion definition and proof boundaries

### Core implementation complete

LD0-LD9 and LD12 pass provider-free, all accepted requirements map to focused tests/receipts, runtime
defaults remain explicit and learning records describe the exact current position.

### Live connector qualified

LD10 or LD11 passes its predeclared consistency, access, freshness, replay and outage thresholds for
the named source. This is not broad connector parity.

### Live semantic quality qualified

A separately authorized and capped live-model evaluation shows useful assimilation,
reconciliation, retrieval and answers for a predeclared large-document corpus. Provider-free
correctness must pass first.

### Production proven

Only production activation with measured access-change latency, sync lag, retrieval quality,
semantic convergence, failure recovery and citation correctness supports a production claim.

## Learning-record closeout

When implementation actually closes:

- update the current-position section and append a dated entry in `docs/learnings/journey.md`;
- add accepted architectural/behavioral choices to `docs/learnings/decisions.md`;
- resume/complete or preserve TODO-20260809-010 and TODO-20260810-021 according to actual scope;
- update `docs/learnings/learnings.md` only for reusable earned lessons;
- record failed approaches, root causes and corrective guardrails;
- cite exact tests, migrations, selectors and proof receipts;
- state which parts are component-proven, provider-free integrated, live-source qualified,
  live-model qualified, activated and production-observed.

Planning alone does not justify changing those status records.
