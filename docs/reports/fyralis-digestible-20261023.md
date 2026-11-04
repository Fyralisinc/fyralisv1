# Digestible Fyralis experience — 2026-10-23

Implements the [page audit](fyralis-page-ux-audit-20261023.md) on the current Alpen build.
The goal is a useful first screen with relevant detail revealed in place, continuous writing,
and access to the evidence behind the account. This is a bounded UX delivery, not a claim that
all company understanding or production operation is qualified.

## Requirement → affected paths → proof

| Requirement | Changed boundary | Executed proof |
| --- | --- | --- |
| Goal evidence must actually affect that Goal | `ProductGoalService.context`, `_state_changes`, existing current-assessment impact proof, `GoalContext` | 1,100-owner-entry fixture admits only proven impacts; complete entry/object continuation, reauthorized continuation, scope/version rejection and native assessed-basis variants pass. Real ERPC returns one relevant entry, not the former 1,097-entry owner dump; unassessed Goal returns no invented impacts. |
| Reading pages must bound entries, not just objects | Existing context cursor now also carries `after_entry`; same snapshot/access checks | Native company pages return3 then3 entries without repeating change IDs; larger controlled entry/object walks lose no records. Goal UI initially reveals3; full entries and further pages remain accessible. |
| Ask should remain a conversation | `App`, existing `CitedAnswer`, `ConversationReceipt`, `conversationContext`, private drafts | Two native saved questions keep both cited turns, input and keyboard continuity in the same answer page. Controlled cases cover newer writing, quiet arrival, errors, source/Goal exploration, contextual feedback and confirmed actions. Source inventory stays truthful while follow-up is pending. |
| Reduce repeated presentation and controls | Home, catalog, Goal brief, Next, outcome, Decision, creation, Account | Affected frontend tests plus desktop/390×844 browser inspection. Catalog uses compact cards and on-demand filters/display; personal Home offers explicitly unranked company records when no personal request exists; work is one disclosure; optional next-step/assessment details stay behind intent. |
| Updates should be a reading destination | `GoalUpdates`, `App`, existing URL/UI state | Full page with normal navigation, stable loaded order, truthful recorded dates, focused filters, source-return and evidence-based impact links. Goal-only filter excludes company capability context. |
| Sources should be readable without losing originals | `SourceReading`, original evidence reader | Real STR-4366 opens from a citation; safe headings/lists/code; exact original remains available. Native source content SHA256 is `c1adfc6557441cba6a80f9fc88cdeddb3183504fcc6f93b12bdc1bcb5d7b99ce`. |
| Local previews must not interrupt each other's sessions | Local-mode browser session issuance/read/logout | Real follow-up exposed401 with a present unknown cookie. A shared-cookie test reproduced collision across5176/5182. Port-specific local cookies pass both successful mutations, logout isolation and all existing protected authentication/CSRF gates. Real two-turn conversation then succeeds. |

## Implementation and lifecycle

Reused the current impact-authority proof, native context API, source reader, composer, citations,
confirmed commands, reading context and app-lifetime private drafts. No model stage, dependency,
schema, migration, worker, flag, allowance or company-harness activation was added.

Removed ownership-as-Goal-relevance, object-only output limits and broad object-trajectory output
from this reading endpoint. The optional trajectory transport field remains empty for compatibility;
full Focus/history and canonical State remain intact. Existing object cursors are still decoded;
the same API emits entry-aware cursors. No dual persistence or alternate authority path was added.

Removed default Ask shortcut clutter, modal follow-up, duplicate card dates/checks and repeated
Next/outcome prose. Consolidated work disclosures; moved sign-out into Account. All underlying
native actions, confirmations, sources and records remain. Draft recovery names the Goal and
resumes current-version conversations directly; exact text/copy/discard remain available.

Local direct-access mode replaces the generic session-cookie name with a port-specific name.
Issuance, reads and deletion use the same name, with no fallback or dual read. Existing ephemeral
sessions bootstrap once. Protected non-local cookie naming, origin, CSRF, bearer and access checks
are unchanged. Temporary request/session tracing is absent from the final serving command; its
status-only receipts remain in the proof bundle.

## Qualification, release and preservation

The proof bundle is
`~/.local/share/fyralis/previews/fyralis-digestible-20261023-01/`.
It includes the frozen runtime, exact file manifest, predecessor, handoff, failed intermediate
receipts, final frontend/native gates, real native timing/source receipt, screenshots and canonical
preservation fingerprints. The active5176 pointer identifies that exact runtime and manifest.
Final release: `04e20e6a9ed3e41947523e44314752d69ba689f15fac457c786ebba14173f610`.
Global Ask from Company Updates uses company scope even when a Goal remains open underneath;
that successful question/result path has its own regression check.

125 affected frontend cases pass; TypeScript and production build pass. Native context/impact
checks:16 pass; local and protected session checks:17 pass. A highly concurrent frontend run hit
one5-second test timeout; its receipt is preserved. The same complete affected cohort is qualified
with two workers. This does not establish a universal lower failure rate.

Current repository work also contains unrelated company-harness and answer-summary contracts.
The runtime was copied from the serving release and received only this task's changes. Concurrent
source edits were preserved; unqualified harness contracts and summary transport were excluded
from the delivered runtime. The small conversation-context helper was reused and tested. Source
and runtime distinctions are intentional and recorded, not a claim that the entire dirty checkout
was deployed. A shadow native host could not share the exclusive inference-ledger lease; it was
abandoned without new calls. Qualification used a cooperative, reversible same-ledger handoff.

The original Alpen database/OID, evidence, Goal entries/versions and State-entry versions are
hash-exact. All files in both original inference/embedding ledger folders are hash-exact;
inference stays20 physical calls/0 reserved and embedding stays6 calls/5,195 bytes. The inherited
pending request remains pending and was never read through its resumption endpoint. Saved Ask
reads may append ordinary read journals; no company fact or business decision was fabricated.
No fresh model/embedding call, allowance reset, paused campaign or independent database copy.

Local observations after the session fix: brief0.57s, relevant Goal context2.93s, saved cited
answer0.55s and original source0.002s. Company-context reads were15.63s and14.60s during concurrent
local use. Bounded payload/rendering fixes do not remove that backing-read/queue latency.
See the final native receipt for exact per-request timings and release provenance.

## Remaining qualification limits

- This verifies saved native answers and UI behavior; fresh Luna/xhigh generation quality and
  latency were not retested or changed.
- Source citation contracts lack precise spans. Sources open honestly without invented passage
  highlighting. Formatted source text is a reading aid; exact original bytes remain accessible.
- Phone-width rendering has no horizontal overflow in the inspected390px catalog. Physical
  mobile keyboard, assistive technology and real founder usability remain unqualified.
- Direct conversation resume is qualified for the current Goal version. Earlier-version drafts
  retain exact review/copy recovery; automatic transfer into a revised Goal remains unqualified.
- Company-feed backend reads remain slow. No semantic ranking or invented importance was added;
  search covers loaded records and dates are recorded dates.
- The active company harness and sustained production/company operation are separate unfinished
  work. This release does not qualify them.
