# Why batch 126 tried to read an already-delivered source

## Correction to the earlier explanation

The model had a complete **Evidence section**, not the complete Notion document.
Calling the request simply redundant was too strong. The available evidence strongly
supports an attempt to continue an incomplete document through a section-local tool.
The exact internal reason for choosing offset 6,500 is not recoverable from the available
observable record, and is not presented as established.

## What was actually delivered

The page is **System behavior when services are down**. Its normalized revision has
three sections (14,927 characters summed across sections, including repeated headings).

| Section | Characters | Frozen batch | Included in initial batch-126 prompt |
| --- | ---: | ---: | --- |
| 1 | 3,621 | 126 | Yes, full section |
| 2 | 7,993 | 127 | No |
| 3 | 3,313 | 127 | No |

The host's saved prompt is present verbatim in the provider session's user message.
Thus this was not loss between the host request and the recorded provider input.

Section 1 presents local environment setup. It ends inside a Markdown code block
without the closing fence. Section 2 starts with that closing fence, then continues the
instructions and the page's Test / When Sequencer is down material. Section 3 contains
further service-failure headings. The document is visibly and materially unfinished
at section 1's end; wanting more context is a reasonable task-level need.

The initial source has a page title and an opaque source_item_key ending in /section/…,
but no explicit section ordinal, section count, document coverage, or next-section handle.
The opaque key is a clue, not a usable continuation contract.

## The observable decision sequence

The model discovered its available tools. Its next tool invocation submitted two
Searches and `read_evidence` concurrently. One Search question explicitly targeted
this page's service-failure behavior and results. The read targeted section 1's handle
with start 6,500 and end 16,000.

Because the read was issued together with the Searches, it was **not** a reaction to
their results. Neither Search result later delivered the other two sections. The
server serialized all three operations under its execution lock and rejected the read
when it reached that queued operation. The 6,500 start cannot address a 3,621-character
section; an oversized end alone is already capped by the reader.

No public explanation in the provider session states why the number 6,500 was chosen.
It is consistent with using an estimated document-wide continuation range, but that
specific mental explanation is an inference. A later rerun or asking another model
would not prove the original cause.

## Where the system creates the mismatch

### 1. A document is split into sections and then split across batches

Document normalization targets 4,000 characters with an 8,000 hard maximum. It groups
input blocks and splits oversized text at line/word boundaries. In this real record,
all three sections are typed as text; the boundaries do not preserve the Markdown
code-fence unit. Section 1 ends in setup, while the actual Test headings occur later.
The frozen assimilation plan puts those later sections in batch 127.

Relevant code: `src/fyralis/connectors/documents.py` `_draft_sections` / `_split_text`;
source adapter: `src/fyralis/ingestion/trial_adapter.py` `adapt_trial_notion_document_v1`.
The stored section manifest and frozen plan directly confirm these actual boundaries.
No assertion is made that every Notion document is split this way.

### 2. The model projection loses useful document structure

Retrieval supports document_key, document_title, document_revision_key, section_key,
section_ordinal, section_kind and heading_path. The native reconciliation boundary
constructs ReconciliationEvidence without these fields; that schema does not contain
them. The final native packet therefore cannot explain the document relationship
through these explicit fields. This omission predates the new resolve-and-read tool.

Relevant code: `src/fyralis/semantic_loop/belief_reconciliation.py` around lines 99 and
709; `src/fyralis/providers/codex_cli.py` `_belief_reconciliation_payload`; compare
`src/fyralis/retrieval/postgres.py` `_load_document_metadata`.

### 3. Prompt advice and callable scope do not line up

The saved native policy tells the model that a passage is not a whole document, to
use source-scoped reading for known context, and to expand incomplete material when
it could change interpretation. That advice fits this unfinished section.

But `read_evidence` accepts an Evidence handle and offsets **inside that record only**.
It neither resolves parent-document offsets nor fetches the next section. There is no
explicit document-next-section read in the exposed tool inventory. General Search is
available and can retrieve other records, but is not an exact continuation guarantee.
The model is asked to expand context without being given a clear, corresponding
continuation operation for this known fragmented source.

### 4. Record completeness was mistaken for document completeness

EvidenceNavigation marks all initial records as fully delivered. That is correct for
the record bytes. It says nothing about how much of their parent documents was supplied.
Both the earlier diagnosis and its proposed already-delivered shortcut overlooked this
distinction. Returning only “already read” would avoid this range rejection while leaving
the legitimate missing-document-context need unresolved.

## Why the first investigation missed the deeper cause

It proved a byte-for-byte match between prompt content and the canonical Evidence row.
That excluded truncation of that row, but did **not** prove the parent page was complete.
I stopped at the row boundary before checking the section manifest, frozen batch
membership, code-fence continuity, and metadata loss at the model projection. That was
the reasoning mistake behind my “redundant read” explanation.

The prior test matrix likewise treated a fully delivered record as the end of the
navigation problem. A necessary regression is: a fully delivered first section ends
mid-document, later authorized sections exist, and the model can discover/read those
sections through explicit bounded navigation without guessing parent offsets or
publishing their separate pending routes.

## Revised corrective direction

- Represent record delivery and parent-document coverage separately.
- Preserve document/section identity and ordinal in the native projection; expose
  a bounded, authorized continuation for known document sections using the frozen
  revision/access rules already owned by Retrieval.
- Define offsets as section-local in the tool and feedback. A request beyond that
  section should state its bounds and offer the appropriate continuation when allowed.
- Keep the earlier request-before-execution receipts, precise field diagnostics and
  unified rejection accounting fixes. Those independently confirmed defects remain.
- Test this exact multi-section case before another live call. Do not claim “complete
  document” or “nothing more to fetch” from the initial record's full-delivery flag.

This is a corrected investigation, not a product implementation. The run stays paused;
no provider calls, canonical database edits or worker launch occurred.

## Saved evidence

`/Users/rachinkalakheti/fyralis-company-trial-alpen/batched-resolve-read-qualification-20261001-36/investigation-document-boundary/findings.json`
records section IDs, ordinals, lengths, hashes, batch membership, delivery membership,
code-fence counts, the exact host/provider prompt match and the projection's missing
fields. Original artifacts and the earlier range investigation remain intact.
