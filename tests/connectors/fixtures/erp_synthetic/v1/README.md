# Fabricated ERP qualification corpus v1

These are exact fabricated test-provider response bytes, not a universal ERP schema or a real
provider connector. No employee, customer, company or financial record is real. There is no runtime
implementation in this directory.

`page.schema.json` defines four closed resource-tagged page/record shapes. Every listed field is
required, extra fields are forbidden, integer fields remain integers, and each resource admits only
its named event kinds. A decoder must additionally reject duplicate JSON keys, invalid UTF-8,
non-finite numbers, company/resource/cursor mismatches, and responses exceeding the assignment's
record or byte bounds. JSON Schema alone cannot detect duplicate keys after JSON parsing.

All JSON files use UTF-8, sorted keys, compact separators, no ASCII escaping, no non-finite numbers,
and exactly one trailing LF. The LF is part of the exact raw bytes and their SHA-256 and length.
Timestamps, capture identity seeds, generation and opaque cursors are fixed. Cursors are opaque to
the ingestion core; fixture-specific cursor matching is the synthetic adapter's responsibility.

## Semantic profile

`semantic.manifest.json` is the independent expected input/output inventory. Its 28 pages cover two
isolated synthetic companies and parties, products, invoices and inventory movements. Each accepted
page has exactly one semantic outcome, including an empty page's control and a malformed page's DLQ.
There are 26 source records including the two deliberately malformed records. Per company:

- Eight initial snapshots: two records for each resource, one record per page.
- One invoice update, retaining item identity, advancing revision 1 to 2, and changing the total
  from 100 to 150 fabricated minor units.
- One invoice cancellation mapped to the existing `retracted` item lifecycle transition.
- One product deletion mapped to the existing `deleted` item lifecycle transition.
- One party access revocation mapped to the existing access transition.
- One empty inventory page mapped to control, never deletion.
- One malformed invoice whose string total violates the required integer, mapped to DLQ.

Expected totals are 18 snapshots (16 distinct items, 18 revisions), two access transitions, four item
lifecycle transitions, two controls and two DLQs. Transition versions are 3, after snapshot versions
1 or 2. Transition delivery does not erase historical snapshots. A resource's final page explicitly
sets `cycle_complete`; no extra completion page is implicit.

The two malformed pages are deliberate schema failures. Every other page must satisfy the strict
schema. Semantic expectations name source identity, revision, resource fields and supported outcome;
they are not generated from a future normalizer and do not prescribe a permanent ERP projection.
Fabricated minor currency units avoid floating-point financial interpretation.

## Capacity profile

`capacity.manifest.json` freezes the separately approved `erp-core-capacity-v1`: 512 records in 64
pages, pages at most 65,536 bytes, global concurrency 4, per-installation concurrency 2, outage 30s,
spool at most 1,048,576 bytes and 16 entries, drain within 60s, and live scheduling within 2s.

The checked-in expansion is deterministic: companies A/B × four resources × two lanes
(`live`, `backfill`) × four pages per resource/lane × eight snapshot records/page. Each
company/resource/lane has exactly 32 records and four pages. For sequence `s` (0 through 3), live
record indices are `8*s+1` through `8*s+8`; backfill indices add 32, preserving 512 distinct semantic
items across the complete corpus. IDs are resource name plus the zero-padded four-digit index.
The initial semantic record shapes are retained with the indexed display fields visible in the
bytes. Capture identity seeds, paths and opaque cursors include the lane; a response from one lane
cannot match the other lane's expected cursor. Assignment and manifest bind the lane; the response
has no additional lane field. Only sequence 3 completes each resource/lane cycle.

Each capacity page produces eight snapshot outcomes; there are no capacity controls or malformed
records. This is distinct from the one-outcome-per-page semantic corpus. Capacity timing, spool
growth, mixed-lane scheduling and recovery remain unexecuted requirements; a checked-in workload is
not a passing capacity receipt.

## Manifest and digest derivation

Each manifest records exact file bytes, byte length, SHA-256, company/resource/lane/page, cursor input
and successor, fixed capture time/generation, and independently declared expected semantic outcomes.
`capture_id` is the first 32 lowercase hexadecimal characters of SHA-256 of the UTF-8
`capture_identity_seed`, with no trailing LF. Paths and entries sort by company, resource, lane,
sequence. `raw_total_bytes` sums exact page lengths. Count fields describe the declared workload,
not observed runtime results.

The root digest is SHA-256 of the complete manifest file's canonical bytes, including its LF. It is
not embedded in that same manifest, avoiding a self-referential hash:

| Manifest | SHA-256 |
| --- | --- |
| `semantic.manifest.json` | `17c93588d9b7cacf14a278eedc1e3fcdbbf3686a184bae69d1bb4a60cba5790e` |
| `capacity.manifest.json` | `b47bf04d5fa377f2c3408803b9f0e2a7a944299fbd4f4d29a1256e52400769f1` |

Semantic raw bytes total 12,738; largest page 508 bytes. Capacity raw bytes total 122,412; largest
page 2,106 bytes. These values bound this retained corpus, not arbitrary future provider responses.

ERP-C12 requires exact raw and canonical counts and digests across isolated cloud and edge runs.
Qualification must pin identical broker coordinates, capture identities, timestamps and producer
versions in those runs; a semantic-only comparison cannot replace that gate. `RawLineageV1` includes
topic, partition and offset, so credential-free byte replay must separately preserve and verify those
coordinates and compare complete normalized output bytes without stripping lineage. Normalized and
canonical digests will be frozen once their implementation contract exists, before executing the
qualification comparison. No normalized/canonical runtime pass is claimed here.
