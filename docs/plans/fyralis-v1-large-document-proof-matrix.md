# Large-document proof matrix

**Current state:** provider-neutral foundation and bounded budget repair implemented on 2026-08-12;
the original and repaired three-case live answering canaries passed on the same date

This matrix separates what the current repository proves from the broader normative plan. A passing
row is local provider-free evidence only unless the proof boundary says otherwise.

| Requirement | Current implementation | Primary proof | Boundary |
|---|---|---|---|
| LD-R001 deterministic structural normalization | heading-aware sections, stable identity, deterministic alignment and 8,000-character hard cap | `tests/connectors/test_document_normalization.py` | provider-free component |
| LD-R002 large input is complete and bounded | 500,000-word normalization without truncation; 10,000-section guard | `test_half_million_word_document_is_bounded_without_truncation` | in-process scale shape, not provider fetch |
| LD-R003 atomic complete revision activation | Evidence-owned manifests, heads, transitions, receipts and aggregate route committed together | `tests/evidence/test_document_store.py` fault matrix | local PostgreSQL |
| LD-R004 unchanged Evidence reuse | unchanged/moved sections reuse canonical Evidence; only added/changed sections insert | `test_revision_reuses_unchanged_and_routes_only_added_changed_removed` | local PostgreSQL |
| LD-R005 exact replay and conflict rejection | command and delivery replay return the original logical receipt; changed payloads fail | Evidence document replay/conflict tests | local PostgreSQL |
| LD-R006 independent current entitlement | principal/group ACL transitions change visibility without rewriting Evidence | document access tests plus `tests/memory/test_document_visibility.py` | local PostgreSQL |
| LD-R007 active-manifest retrieval | lexical, exact and hydrated Evidence lanes apply frozen manifest and entitlement versions | `tests/retrieval/test_document_retrieval.py` | local PostgreSQL, no live vector provider |
| LD-R008 release-time revocation fence | a changed entitlement version makes a frozen Retrieval snapshot stale before answer release | `test_entitlement_change_invalidates_a_frozen_retrieval_snapshot` | local PostgreSQL |
| LD-R009 exact section citations | trusted title, revision, heading, ordinal, kind and locator are released from canonical metadata | `test_question_service_releases_exact_document_section_citations` | scripted provider-free answer |
| LD-R010 durable connector checkpoint | paged synthetic observations write through Evidence and advance cursor only after receipts | `tests/connectors/test_document_runtime.py` | synthetic connector |
| LD-R011 crash after commit before checkpoint | retry replays the deterministic command without duplicate Evidence, then advances the cursor | `test_connector_checkpoint_advances_only_after_receipt_and_replay_is_idempotent` | injected local fault |
| LD-R012 aggregate route release | one document event releases only added/changed Evidence into existing assimilation outbox; unchanged and removed sections do not create singleton assimilation | document outbox acknowledgement test | local PostgreSQL |
| LD-R013 runtime composition | Evidence, connector checkpoint store boundary, document route coordinator, Retrieval and Answering use existing component authority | `tests/app/test_compose.py`, architecture and public-contract gates | construction only |
| LD-R014 bounded live long-document answering | three synthetic 406,859-440,845-character document scenarios passed deep-section retrieval, two-section synthesis and current-revision/ACL isolation with one `gpt-5.6-sol` call each, exact section citations and zero canonical writes | `artifacts/providers/live-long-documents-3x-gpt-5.6-sol-20260812.json` | three-case open-synthetic canary, not model or connector qualification |
| LD-R015 bounded document candidate diversity | title navigation returns one representative only when no section content matches; lexical SQL admits at most three sections per document and context assembly admits at most 12,000 optional characters while exact closure bypasses the optional cap | title fan-out, cross-section, fairness, character-cap, exact-bypass and 120-section tests in `tests/retrieval/test_document_retrieval.py` | local PostgreSQL; representative section is not a heading index |
| LD-R016 bounded live budget regression | three 542,940-588,265-character scenarios passed deep-section answering, two-section synthesis and current-revision/ACL isolation in one `gpt-5.6-sol` call each; visible Evidence fell to 4,595/9,193/4,584 characters with no omission, truncation or writes | `artifacts/providers/live-long-documents-budget-fix-3x-gpt-5.6-sol-20260812.json` | three-case open-synthetic canary, not broad model or connector qualification |

## Not yet proven

- Google Drive/Docs and Notion API consistency, permissions, outage, rate-limit and cursor behavior;
- broad live-model semantic quality over large document revisions beyond the bounded LD-R014 and
  LD-R016 canaries;
- production sync lag, revocation latency, throughput and operations;
- document-affine semantic lineage for removed sections and multi-section change-set reconciliation;
- parent/neighbor structural expansion and document-specific pending/failed coverage;
- deterministic heading-index navigation beyond the current representative-section fallback;
- a 100,000-active-section PostgreSQL performance receipt.

These are not implied by the 350-test repository pass, the provider-free document tests or the
three-case live canaries.
