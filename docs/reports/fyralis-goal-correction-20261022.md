# Goal correction and structured reference feedback — 2026-10-22

The two findings from the fix-design review are repaired and the qualified local Alpen host now
serves the repaired code. This is a focused repair, not a new whole-system reliability claim.

## Requirement and implementation

An existing authorized Goal retains its immutable owner when a participant correction explicitly
keeps all prior supporting originals, for both active and closed Goals. The shared native binder
now applies its existing complete-basis rule independently of status. It inherits only the owner,
not the participant links being replaced. ADD grounding, issued/current support, expected version,
standing, visibility, ownership and closed-pursuit constraints remain unchanged. The canonical
store already supported the intended active transition; no store change or extra operation is needed.

Reference correction now carries field, reference kind, submitted value and the decoder's exact
eligible handles in one small internal `IssuedReferenceError`. Gap, Next and answer citations use
the same resolver. The existing MCP submission handler renders named choices from these facts and
returns a structured `reference_issue` beside its explanation and current schema. It no longer
parses English prefixes, tests exact generic error wording or guesses submitted handles with a
regular expression. Source-vs-Evidence guidance remains. Next's Evidence choices retain its narrower
model-issued set, including when the broader host catalog contains other originals.

Person decoding reuses the existing issued-Person predicate used by schema and native admission;
the duplicate submit-only Person loop is removed. Empty eligible Person sets explicitly permit
`interventions=[]`. No reference is silently substituted. Malformed optional Gap branches retain
their independent non-strict rejection and original-payload digest behavior. Old records are not
rewritten. The existing three-format-error and native semantic correction allowances are unchanged.

## Affected paths and lifecycle inventory

- Modified: shared Goal admission; existing Gap/Next wire decoders; answer-citation decoding and
  native Goal MCP correction feedback in `codex_cli.py`.
- Added: `providers/wire_references.py`, containing only the shared exception and issued-token
  resolver. Five existing test files cover the affected contracts and workflows.
- Removed: message-prefix/equality inference, raw-payload token guessing and duplicate submit-only
  Person validation. There is no temporary compatibility writer, flag or parallel repair engine.
- Preserved: canonical Goal store, native publication/recovery, historical requests/versions,
  signed non-strict malformed-branch digests, all company data, old ledgers and human pauses.
- Public commands/request schemas, migrations/tables, configuration, frontend and model/access
  policies: unchanged. No company data backfill, paid generation, scheduler or paused continuation.
- Operational: replace only the local host's code with the qualified frozen runtime. Keep the same
  original database and existing Ask ledger/settings. The embedding receipt writer requires a fresh
  namespace on startup: its predecessor has zero calls/bytes, remains exact, and the replacement has
  the identical unused allowance and zero calls. No spent allowance is reset or increased.
- Deferred cleanup: none introduced by these repairs. Existing Ask accuracy/latency exclusions stand.

## Executed proof

Frozen runtime: `/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-goal-correction-20261022-01/runtime-final`.
Source manifest digest: `27ffaeab5f391e15a4ef0d8fc63c895a70e028135871d716ac0ae8c9c8d9ce46`.
The manifest includes 1,392 files; exactly four runtime files and five test files differ from build23,
with one new internal runtime module. Unrelated dirty-checkout changes are not attributed to this fix.

One final scoped run passes **106 cases with zero failures, errors or skips** in 53.262 seconds.
All 245 imported Fyralis modules resolve to the frozen runtime. Actual process/external-HTTP guards
record zero attempted paid dispatches. All 14 empty PostgreSQL fixtures from that run retire with
exact OID, no-active-client and final-absence checks, without FORCE. Earlier failed checks and
their compact receipts remain separately labelled; they are not promoted as passing proof.

Requirement -> boundary -> positive proof and controls:

| Requirement | Executed affected boundaries | Result and limits |
| --- | --- | --- |
| Lifecycle-independent owner retention | Issued proposal -> native binder -> canonical transition | Active, achieved and superseded; bound/unbound source owner; configured/unconfigured company. Complete support succeeds, replaced links disappear and ownership stays exact. Incomplete support, hidden/unissued references, unavailable Goal and changed ownership retain their controls. |
| Correct active Goal through the actual native path | SharedIdentityBatchRunner -> full-proposal rejection/feedback -> explicit complete-basis correction -> atomic State/Goal publication -> authorized current/person/history reads | Public/private cases and interruption/restart succeed; the same Goal intent, owner and standing survive, originals remain and the incorrect participant disappears. Exact replay uses no provider. Full correction stays within the existing three-attempt boundary. |
| Preserve closed correction | Existing participation-omission -> targeted correction -> incomplete-basis rejection -> explicit correction -> publication/history/private reads/restart | All four affected owner-only complete-replacement variants pass, retaining closure and full original support. This complements the native lifecycle matrix, not every possible semantic case. |
| Actionable reference correction independent of prose | Real local MCP server/client -> strict Gap/citation/Next decoding -> named structured feedback -> explicit corrected answer -> native Gap/Next stores and replay | Stale Gap Evidence, wrong-kind citation Source, Next Object and Evidence mistakes, Person constraints and schema errors recover without advancing the rejected native turn. A separate case replaces the exception's entire English wording and still publishes both stages. |
| Preserve existing answer support | Ordinary answer and supporting/corroborating State original decode; non-strict malformed Gap | Existing opaque State support remains usable; original rejection digests match. Decoder field/kind/eligible sets are asserted across every changed Gap reference field and Next handle field. |

The first expanded unit fixture incorrectly represented closed history as ADD and was corrected to
use a valid CLOSE. The first active integration fixture reread originals already delivered by native
Goal lookup, then incorrectly assumed a generic admission rejection would use the closed case's
targeted row editor. Preserve those failures. The final fixture reuses delivered originals and
supplies the ordinary explicit full-proposal correction requested by the actual feedback; no runtime
Search/correction limit is raised and no acceptance assertion is weakened.

## Local handoff and preservation

The qualified host listens on port 5176, using the original database
`fyralis_goal_brief_live_20261013_02`, OID 517453042. Authenticated Goal-list and Goal-context reads
and both previously cited original-source reads return 200, with zero paid calls. These read checks
confirm the code handoff and saved-source access; they are not fresh live-model inference proof.

Full before/after row-count and row-content hash comparisons match for **all 123 original tables**,
including old Goal/State history, inherited pending Ask, migration receipts and paused work. Both
original host ledgers remain exact. All168 protected prior ledger roots/1,861 files match exactly;
the new embedding namespace records zero usage under the identical unspent allowance. The final
catalog check confirms all 37 empty fixtures from passing and failed scoped runs are absent, with
41,323,950,080free bytes recorded at closeout. See `original-after.json` and `final-preservation.json`.

## Evidence and remaining limits

Proof root: `/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-goal-correction-20261022-01`.
See `final-source-manifest.json`, `final-01.xml`, `final-01-provenance.json`,
`final-01-provider-guard.json`, `final-01-database-retirement.json`, `host-handoff.json`,
`host-read-proof.json` and the original/ledger preservation receipts. Before-source copies and every
failed run remain available there. Scoped whitespace checks pass; existing repository-wide style
issues are not repaired as part of this change.

This establishes component and provider-free native workflow behavior and deployment/readback of
the exact qualified code. It does not establish fresh live-model semantic quality, lower natural
error incidence, sustained production reliability, or the separately excluded Ask accuracy/latency
work. No authentic Alpen business decision or outcome was invented or written for this repair.

Documentation updated: this report and its plan, current position, journey, decisions and reusable
lessons. TODO is unchanged because these findings had no separate TODO entry and no new work was
deferred. The dated design-review report remains historical evidence with a follow-up link.
