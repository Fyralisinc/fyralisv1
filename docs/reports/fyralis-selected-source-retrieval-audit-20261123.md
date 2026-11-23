# Selected-source retrieval boundary audit — 2026-11-23

Scope: ingestion-owned preparation for CEO-only Fyralis data; Slack, Notion, Jira and stored Drive
transcripts, with GitHub code completion still running separately. Think/model-issued searches
remain disabled. This is a code/retained-proof audit, not a new live-model or provider campaign.

## Current result — native closure later on November23

The identified Jira locator mismatch is corrected in the shared PostgreSQL reader. Actual native
Jira raw capture→normalizer→canonical→managed grounding→current retrieval now resolves issue key,
issued colon locator, direct shorthand, search-with-source-pages and comments. Stored locators
are unchanged. Original reader/native failure retained; positive correction passes. Ambiguous
keys fail with actionable exact-locator correction; comments are restricted to the resolved source
instance. URL-style legacy paging, hidden/future/other-tenant comment controls and parent fences
retain their scoped passing proof.

Native adapter-to-reader gaps identified below are now closed for Slack root/reply, Notion page
and database row, and Google Drive structured Doc. Source-specific adapter output traverses the
existing canonical/document owners; section order/replay, withdrawal and explicit restoration
pass. Slack's actual thread parent expands, and source pause rejects reads. No new graph/index,
model, source authority bypass or employee ACL is added. This is native provider-free local proof,
not live Google/public webhook, full source content coverage or model/Think quality proof.

GitHub embeddings remain OPEN: latest values are in the linked receipt; ten model publications
still pending while the same2CPU/2GiB worker advances. No full vector completion claim.
[Sanitized executed proof](artifacts/selected-source-retrieval-closure-20261123.json).
The initial inventory below remains historical; its identified adapter gaps are superseded by this
closure section, while external/semantic candidate-backend qualifications remain open.

## Audited producer → consumer inventory

| Boundary | Producer / active wiring | Consumer / retained proof | Gap / next smallest gate |
| --- | --- | --- | --- |
| Slack replies and parent context | `connectors/slack/governed.py` registers bounded thread resources and calls conversations.replies; `governed_normalizer.py` carries thread timestamp into Evidence; `source_activation_slack.py` binds managed capture | `retrieval/postgres.py::_load_source_parents` and `_context_evidence` consume slack_thread_timestamp; `tests/retrieval/test_learning_handoffs.py` has authorized/hidden/after-snapshot parent cases | Structure exists, not a new thread graph requirement. Native normalizer-to-ledger-to-reader fixture needed to connect current producers to these hand-seeded reader proofs. Actual public edit/delete/thread delivery remains an external ingress gate; private/DM/file coverage is not inferred. |
| Jira issue lookup and complete comment family | `connectors/jira/normalizer.py` emits jira:issue:ID and jira:issue:ID:comment:ID with jira_issue_key/jira_issue_id attributes; managed Jira capability preserves native envelopes | `_exact_source_reads` accepts URL-style source locators or issue keys, resolves keys from locator suffix and appends /comment/ for families; complete-source/issuance/learning-handoff tests seed jira://offline/KEY/comment/ID | Concrete producer/consumer locator mismatch: native colon locator fails accepted-reference syntax; bare issue key is an attribute rather than the locator suffix; comments do not use /comment/. Requires one actual native-normalizer→canonical→exact issue-key/comment read failing fixture before minimal reader correction. Preserve historical locators, ambiguity/current-authority/snapshot/page gates; do not rewrite all stored Evidence or silently add a second producer format. No repair or native reproduction executed by this audit. |
| Notion current document sections and exact reads | `connectors/notion_documents.py`, `app/notion_documents.py`, aggregate/document projection and routes preserve page/source identity, page URL fallback, supported property/body sections and current document revision | Common `retrieval/postgres.py::read_source_page` reads current authorized document sections; November16 retained real table/text/formula/freshness/routes proof and shared document paging/revoke tests | Existing ingestion proof does not itself execute current retrieval page reconstruction from the actual provider-normalized Notion envelope. Reuse document owner and add only that adapter-to-reader gap check; audit hierarchy/relation attributes required by current reader before any graph extension. Rich unsupported/file/media limits stay explicit. |
| Drive stored transcripts | Existing Google native Docs/mixed text/PDF normalizers and `app/google_drive_documents.py` project through the same current-document owner/routes | Shared source-page section reader and November16 provider-free Google composition/currentness proof | Real Drive account/auth unavailable in last confirmed configuration; current managed DWD path is not personal-Gmail live proof. A text transcript is document content, not a structured speaker/time model or ASR. Qualify actual supported extraction→all ordered sections→exact source read→edit/delete withdrawal; add speaker/time parsing only if agreed format/current retrieval contract needs structured fields. Do not fabricate missing metadata. |
| Optional semantic candidates | `retrieval/postgres.py` pins an optional candidate backend and reports unavailable/unsupported-filter omissions | Existing canonical query/expose/hydrate/source-page logic remains independently governed | No evidence here authorizes building one vector pipeline per source. Audit active backend packaging and embedding requirements in final composition; source Evidence presence alone is not proof of semantic recall. Model quality/Think/search_code stays later. |

## What this audit changes

Added this gap inventory; no runtime/retrieval/schema/provider behavior changed. Existing source
normalizers, canonical owners, historical locators, tests and receipts are preserved. No speculative
index, relation schema, model call or compatibility writer is added. Jira's mismatch is an internal
engineering gate, not a provider/account blocker. The other rows distinguish existing structure
from missing end-to-end native adapter proof and genuinely unavailable live account/public delivery.

Next execution after GitHub recovery is stable: actual Jira-native fixture first; then reuse one
common document read/withdrawal gate for Notion/Drive adapters and Slack's existing parent gate.
Only changed contracts and concrete dependent paths justify additional tests. No shared retrieval
suite was rerun for this documentation/code-reading audit.

## Requirement → affected paths → executed proof → remaining gaps

- Issued Jira references must resolve: changed only private exact-reader parsing, issue-key lookup
  against the real JSON array-of-pairs attributes, and native/URL comment-prefix selection.
  Native fixture runs actual V3 raw normalizer/coordinator and managed grounding, not fabricated
  reader-only rows. Original native RED is retained; corrected key/locator/shorthand/issued pages
  pass. An initial positive fixture omitted grounding and correctly failed visibility; fixed the
  fixture, not authorization. An intermediate wrong JSON attribute representation and SQL typo
  were corrected before passing actual PostgreSQL proof; no such query was deployed to live roles.
- Current/frozen isolation must remain: ambiguous-key→exact-locator correction and source-instance
  comment isolation pass; existing thirteen scoped issue/thread authorization/snapshot guards pass.
  Existing complete paging/issuance gates pass. Query authorization predicates are unchanged.
- Source adapters must yield usable documents/context: native Slack reply→parent/current pause,
  Notion page and row properties/body→ordered sections, Drive Doc→ordered sections, replay and
  entitlement withdrawal→fresh rejection→explicit restoration all pass. Actual Google access,
  recordings/ASR, private/DM/file expansion and unoffered types are not claimed.

Executed receipts: adapter-core13, reader-guards13, updated Jira issuance2 and extra Notion row1;
counts include the updated Jira cases rerun after adding the dependent issuance assertions.
Ruff/mypy and scoped whitespace pass. No unrelated suite, browser/Think/model call or paid service.
Core tests use disposable migrated databases, never editing active connection/lifecycle state.

## Replacement/cleanup and active wiring

Added private native-reference parser constant and source-instance-scoped family lookup; added
native adapter fixtures reusing existing capture/normalization/projection/grounding helpers.
Modified only retrieval/postgres.py executable runtime. Retired URL-only reader assumption and
suffix-only native Jira-key lookup; preserved both stored locator families, historical migrations,
writer contracts, schemas/public snapshot, source authority and all failed receipts. Both locator
families remain supported read contracts, not a temporary dual writer awaiting deletion.

Global consumers checked: SearchRequest/source_reads, shorthand, search, search_with_source_pages,
read_source_page, canonical issuance/hydration, application compose and public schema snapshot.
Their existing wrappers all call the same corrected reader; no obsolete second parser/writer or
schema change is needed. Existing ingestion role images do not execute this disabled Think/serving
reader path, so no code-worker/image rollout or resource change was needed. The final coherent
release must include this source change before employee/CEO product qualification.

Optional semantic candidate backend is injectable in app/compose.py and absent by default in
PostgresRetrieval. Exact source/section proofs do not establish semantic recall. Qualify the desired
backend/Think execution in its separate phase; do not manufacture per-source vector pipelines as
part of this locator fix. Full GitHub native vector publication remains its ongoing ingestion gate.
