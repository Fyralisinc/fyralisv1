# Notion content coverage audit — 2026-11-15

Status: code audit, not new live qualification. The Task List test qualifies its actual captured
shapes only. Ordinary company content can still exceed the current adapter surface; these are
internal coverage gaps, not provider/account/domain blockers.

| Surface | Implemented behavior | Current qualification limit |
| --- | --- | --- |
| Text blocks | Headings1–3, paragraph, toggle, child-page title, lists/to-do, table rows, code, quote, callout and divider render; table/column/synced containers recurse without their own text. | The actual selected table must complete raw→canonical proof. A single text sample does not certify all blocks in other rows. |
| Common unsupported blocks | Image, PDF, audio/video, bookmark/embed, equation, table-of-contents and child-database blocks reach the explicit unsupported-block error. | No typed per-resource exclusion/coverage feedback yet. These shapes may block containing-document projection and currently escape the aggregate's narrow transient-window guard. |
| Scalar/table properties | Title, rich text, people, checkbox, dates/timestamps/authors, email/phone/URL, select/multi-select/status, number, unique ID and verification are in the row adapter's supported set. | Source declarations, complete property pagination and normalizer semantics must still validate. Listing a supported name is implementation evidence, not independent live proof. |
| Unsupported columns | Relation/rollup are enumerated and fetched but rejected by the property preparation boundary. Formula/files/button/place are outside the row adapter's supported set. | Even an empty common unsupported column may block a row. No silent skip or reinterpretation is justified. |
| Row attachments | The table-row producer does not register attachment download children, and row adaptation supplies no attachment inventory. | Hosted file blocks cannot currently project as ordinary managed rows. This is separate from text-body qualification. |
| Standalone attachments | Exact production S3 origins are now permitted by current code; the older loopback-only DEC-381 wording describes its historical gate. Binary disposition does not invent text. | Actual CDN delivery/expiry/redirect behavior is not live-qualified here. External/file-upload sources remain deliberately unsupported. |
| IDs/cursors | Returned encoded property IDs remain unchanged in endpoint paths; opaque cursors and bounded chain checks exist. | This audit found no routing defect requiring a speculative repair. |
| Canary | The table preview deliberately seals a bounded, partial inline-property sample. | A successful preview can precede full-adapter rejection of the table's schema. The preview's partial label must not become a whole-table compatibility claim. |

Next gate after the real table capture core: define explicit supported-type and unsupported-coverage
feedback, ensure unsupported resources do not poison permitted peers, and prove the original request
can be explicitly corrected through the actual native boundary. Preserve exact raw evidence,
authorization and byte/URL/request bounds. Keep malformed identities, forged custody and authority
failures rejected. A generic ValueError catch or silently discarded property/block is not closure.
Do not add document parsers, model calls, a second canonical writer or persistence machinery before
that core behavior has a named executable gate.

Primary code: [block/row adapter](../../src/fyralis/connectors/notion_documents.py),
[property preparation](../../src/fyralis/connectors/notion/data_source_inventory.py),
[governed producer](../../src/fyralis/connectors/notion/governed.py), and
[bounded canary](../../src/fyralis/app/source_onboarding_notion_canary.py).
Provider contracts: [block types](https://developers.notion.com/reference/block),
[property items](https://developers.notion.com/reference/property-item-object), and
[file sources](https://developers.notion.com/reference/file-object).
