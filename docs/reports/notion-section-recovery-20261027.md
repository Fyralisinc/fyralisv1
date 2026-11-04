# Notion section recovery and Search limits — 2026-10-27

Current checkout: `codex/alpen-harness-live-loop-20261024`, requests-harness-integration.
Provider-free actual Alpen recovery and captured-query qualification; no fresh model judgment.

## Requirement and observed failures

Preserve full captured source text in host storage, section it with existing code, and deliver
selected sections/passages. The missing Slack → architecture → STR-4080 → Goal connection was
not solely a model discovery problem:

- Offline Notion Markdown parsing kept only a paragraph's first line when it was a heading.
  The sealed1184-page capture reproduced902 retained,124 empty and158 falsely heading-only.
  Another110 retained pages lost body lines:268 affected pages,1,633,060 discarded body characters.
  The39,621-character VK(Predicate) Upgrade Architecture page became a26-character heading and
  never reached Evidence. Original raw custody remained intact.
- Reimporting corrected content under an old immutable append command would conflict; replacing
  document heads would also hide prior current citations. Recovery must preserve both.
- Trial document release assumed the entire tenant outbox belonged to its current import.
- Exact URL matching did not equate Notion slug/bare/hyphenated page URL variants. Ordinary lexical
  search deliberately strips opaque identifiers; it did not provide explicit backlink navigation.
- Title navigation was suppressed whenever any document body matched. A specifically named
  architecture could lose to generic body matches and broad existing Object anchors.
- The old8k page could not contain the two complete Jira referrers: their bodies alone total8777
  characters. After normal metadata, they cost10,369. The user explicitly authorized doubling limits.

## Changes and affected boundaries

The offline producer now separates headings and bodies line by line, preserving fenced code and
all following body lines. Existing500k capture truncation and90k block limits stay explicit;
`normalize_document` remains the only sectioner, with its existing8000-character hard maximum.
The shared non-HTML public-web Markdown fallback receives the same preservation fix. Native
Notion API acquisition is unchanged.

Offline normalization is labelled`notion-offline-normalizer-v2`. Source revision IDs, timestamps,
raw hashes and native page identities stay real. The trial adapter creates a versioned local
normalization occurrence; append command identity includes that normalizer. Old Evidence and
citations remain readable. This extends the existing immutable occurrence model, without a second
store, synthetic source edit, replacement of old rows, migration or persistent compatibility flag.
Historical occurrences deliberately remain as citation history.

Document outbox claims accept an optional exact event set through the existing writer/coordinator.
The trial importer releases only its own events. Ordinary unscoped workers retain their existing
behavior. Tests retain an unrelated pending event byte-for-byte, including its lease/status fields.

Exact source reads recognize native Notion page URL variants while preserving tenant, current
access, frozen catalog and result limits. Explicit` sources citing <URL>` and`issues citing <URL>`
queries reuse the existing exact candidate program; issue/message/document filters use existing
source descriptors/kinds. This reads stored links; it creates no hyperlink index or second graph.
Other exact locators and individual-section reads retain their old scope.

The existing lexical document path prioritizes a title phrase actually present in the question,
normalizing punctuation for this comparison. Other recall paths remain open; title matching grants
no access and does not make a whole document mandatory. Existing section/diversity caps remain.

The authorized Search policy change is:

| Boundary | Previous | Current-code default |
| --- | --- | --- |
| Focused Search |8 results /8000 characters |16 /16000 |
| Expanded Search |20 /20000 |40 /40000 |
| Direct Search budget |20 /20000 |40 /40000 |
| Internal candidate/metadata cap |100 |200 |
| Product Ask Search override |12 /8000 |24 /16000 |
| Product rendered input plus schema |100000 characters |200000 |

Explicit smaller caps still clamp both breadths. Historical no-breadth requests retain their
expanded interpretation and serialized explicit limits. Initial bootstrap, document section and
diversity caps, Search rounds, contact/token/egress ledgers, source authority and human pauses are
not increased. Provider packet reservation already derives from each request's Search limit;
new packet tests cover16k and40k reservations with complete qualified State answers and schema.
Canonical and optional-vector candidate guards plus receipt metadata now admit200 candidates,
allowing the default40-result expanded page its full160-candidate (4x) window. A165-record
provider-free case proves actual selection, complete metadata and cold replay;201 stays rejected.
Public contract snapshots update only90 changed default leaves and9 candidate-cap leaves;37 unrelated existing schema
mismatches remain unmodified. This is not a globally clean contract/architecture claim.

## Executed proof

`artifacts/notion-section-recovery-20261027/` holds the census, private-custody references, import,
source/read/replay receipts, preservation checks, scoped test logs and final closeout.

1. Sealed capture → corrected normalization → existing sectioner: all268 affected pages survive,
   no recovery truncation/skip, original raw digests match, every non-heading body line survives
   normalization. The canonical native import creates2580 bounded sections. Exact import replay
   has an equal receipt and byte-identical receipt files.
2. Real history in an isolated full copy: all prior Evidence, Goal versions and State versions
   remain byte-identical. All110 existing native page identities are reused;158 missing pages
   gain identities. Every prior document/ordinary route and1240 batch/session row is unchanged;
   only268 document routes and2580 source routes are added. No assimilation worker runs.
3. The two saved topical query rounds now deliver the architecture within their original8/8k
   request budgets. A title-only query also finds it. Exact bare/slug variants select the same
   document. The architecture is15 structural sections; one selected read costs6610 context
   characters, projects a preview, and returns5802 exact source characters after an explicit
   paragraph read. Native neighbor reads hydrate only two adjacent sections. Cold replay matches.
4. Backlinks expose the real Jira sources. STR-4080's original Evidence is still supporting the
   active OL Goal `goal:02178625ab5c5b5da4676f743b094e80`, version7. The old8k request explicitly
   reports incompleteness. With the authorized new focused16/16k budget, both STR-4080 andSTR-4421
   fit at10,369 context characters; focused and expanded cold replays match. Complete actual
   retrieval takes about0.96s focused and0.84s expanded in the isolated run; a final read-only check
   against the original unchanged Jira evidence took1.01s and0.74s with the final candidate caps, not a general latency SLA.
5. Scoped tests cover parser/capture/body preservation, native import/replay and unrelated routes,
   document revision/outbox behavior, named-title discovery, URL variants/backlinks, unauthorized
   and stale snapshots, generic and individual-section scope, exact passage/neighbor continuation,
   MCP/native Search budgets, Ask HTTP configuration, whole-packet reservation and durable replay.
   The first gate exposed an exact-read regression in the new URL handling; it was corrected and
   the complete affected exact-read suite passed. Earlier failed test receipts remain preserved.
6. Consolidation now has27 explicit requirements. The prior25 requirement mappings/fingerprints
   are unchanged; new source-discovery and budget-envelope witnesses bind successful acquisition
   and replay, with executable gate targets. Scoped typing passes across all16 changed source
   files. New intake/retrieval files pass Ruff; wider pre-existing runtime/product/test Ruff
   diagnostics remain outside this change. Whitespace checks pass.

## Preservation, lifecycle and limits

No original company database, source archive/spool, frozen runtime, existing allowance, pause,
Goal or State was backfilled. Server-read-only before/after original and paused-data fingerprints,
original run files, accounting files and all recorded frozen/control hashes match. No company API,
embedding or model call was made. Current-code defaults apply to new work; frozen runs are unchanged.

No new schemas, migrations, providers, UI, background jobs or replacement sectioner were added.
The lossy parser is replaced now. Old normalization Evidence and historical failed-run/proof receipts
are deliberately preserved; there is no temporary dual-write path to remove. Independent full-copy
retirement is recorded in`database-closeout.json` after compact recovered custody, exact OID and
zero-client checks; originals and human-paused copies are retained.

This proves recovery, bounded source discovery/read mechanics and current policy propagation.
It does not prove that a fresh model will autonomously choose every useful follow-up, revise Goals
correctly, or complete batch1240. The original run remains stopped. New canonical learning from
these recovered pages has not been published into the original company.

Owned OID573327989 was retired with zero clients and confirmed absent; compact recovered custody
is1,540,370 compressed bytes. Free space after retirement was32,078,442,496 bytes. The original
Alpen database and both explicitly human-paused qualification databases remain present.

Records: current position and dated journey updated; decisions record immutable normalization
occurrences and the authorized Search-envelope change; learnings record source preservation before
retrieval and complete-packet budgeting. No new TODO was needed: this task did not authorize or agree
a deferral of an additional implementation milestone or a live-model/paused-run resumption.
