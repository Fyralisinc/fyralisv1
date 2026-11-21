# Founder additions in the read-only Goal prototype

2026-11-08. [Preview](http://127.0.0.1:5194/?goal=docs&review=missing-items).
This implements the authorized design experiment, not native company-goal editing.

The founder can add something the saved assessment missed, review its meaning, correct it and save
it in this browser. Requirements, supporting goals and actions share the existing reading workspace.
Saved company records, requests, sources, native graph and existing app draft stores are unchanged.
Desktop/phone rendered verification remains **blocked** by disabled local browser use.

## Requirement -> affected paths -> proof -> limits

| Requirement | Affected boundary | Executed proof | Limit |
| --- | --- | --- | --- |
| Add missing context without learning a taxonomy first | One Add entry -> wording -> inline review -> explicit local save | Positive React create/reopen; text stays exact | Default is a requirement; alternatives are human-reviewed, with no fake model interpretation |
| Requirements outlive an assessment | Canonical tenant/person/Goal scope, local stable IDs | Reload and replacement assessment retain the addition | Browser-local persistence, not native server persistence |
| Supporting work stays with the item it advances | Explicit local parent IDs or exact native Goal/version/assessment/condition references | Local goal draft -> child requirement -> action; existing saved goal -> actual reader -> back | Local goal drafts have no native assessment, owner or execution |
| Required and helpful mean different things | Reviewed relationship on supporting goals | Both native-goal linking and required local-draft flows | Proposed local relationships never change the native graph |
| Preserve work while correcting mistakes | Review/edit/history, archive/restore, storage recovery | Save failure -> retained wording -> successful retry; edit/restore exact IDs/text/parents | Earlier wording is retained; no complete historical undo of every field is claimed |
| Preserve independent writing and requests | Existing mounted native reader/Ask/follow-up maps; own new storage namespace | Exact multiline writing across source/How we know/Goal/addition detours; native records unchanged | Existing Ask/follow-up writing still has its original page-memory lifetime |
| Reconcile competing preview tabs safely | Expected local revision, dirty-draft rebase, explicit create/edit identity | Two simulated readers, completed-draft deletion, independent pending wording, successful retry without overwrite | Component/storage simulation; not a live two-browser qualification |
| Keep company work read-only | Unchanged HTTP method rejection/source allowlist | Actual v4 snapshot and two original source reads200; write attempts405; foreign source403 | No native command, model call or production-operation qualification |

The original nine prototype journeys still pass with their substantive assertions retained. Twelve
additional cases pass in the same run; one focused linked-parent correction case passes separately
on the same implementation:22 affected cases total. TypeScript and the isolated build pass. The
served snapshot matches the tested payload apart from capture time; served assets match the final
build. The seven named production-file fingerprints remain unchanged. Source/layout scans are
clean, and both independent source reviewers' concrete concerns are resolved.

Evidence directory: [missing-items](artifacts/goal-landscape-prototype-20261108/missing-items/).
Use `tests-final.log`, `linked-parent-correction.log`, `typecheck-final.log`, `build-final.log`,
`http-proof.json`, `final-source-proof.json` and the two independent assessments. Initial failures
and before-source fingerprints are retained. The HTTP gate is rerunnable with `node` against
`missing-items/verify-http.mjs`; launch/build commands remain in the original prototype report.

## Changes and preservation

- Added `additions.ts`, `AdditionEditor.tsx` and focused `additions.test.jsx`. Modified only prototype
  reader/CSS/tests, its typed snapshot and launcher, plus required records/evidence.
- The single list retains every native assessment item in native order and adds local rows. Children
  appear with their requirement or local goal draft. Existing saved goals open through their actual
  reader with an explicit return. Unavailable targets retain their saved-link identity and recovery.
- Removed the separate main Scope disclosure/CSS; its exact original text is inside How we know.
  The2–3 context points remain an introduction, not a bound on the requirement list.
- Added a dedicated browser-local namespace scoped to canonical tenant and person, with records
  keyed to canonical Goal IDs. Data is parsed on read and final write; failed writes never report a
  save or clear the input. Recoverable structural legacy records remain readable; final writes
  enforce parent/loop invariants. Incomplete old attachment versions decode as unknown, stay
  unbound and need explicit relinking; no text/position-based mapping.
- The source-bound ephemeral snapshot is v4 and declares canonical tenant identity. All four pinned
  native answer metadata tenant IDs must exist and agree. Viewer person comes from the authorized
  saved personal read. An initial attempt to use current session identity failed closed because the
  read-only session response has `identity:null`; it is not treated as native write authority.
  Neither company display names nor curated Goal keys are storage identities.
- No production entry, backend contract, company route, dependency, configuration, DB schema,
  migration, host, authority, allowance, human pause or native request/draft key changed. Original
  saved Focus responses and all13 conditions/8 interventions/0 actual waiting items remain intact.

The prototype owns this new namespace and local drafts. Native integration is a separate future
authorization/gate: reuse existing Goal revision/link authority where appropriate, preserve or
explicitly export/migrate these local records, then retire the temporary entry/launcher/store code.
Never clear local records as cleanup. Old native/snapshot proof remains historical evidence; no
active v3 compatibility reader or duplicate company-goal architecture is introduced.

## Failures and corrections

1. Reviewer A caught unresolved saved-goal links being displayed as new local drafts. The stored ID
   now determines link identity; missing access/data offers correction and preserves the link.
2. Linked goals could inherit local draft children. New placement excludes linked parents; conversion
   requires moving/removing active children. Historical children remain readable as local additions.
   The regression proves feedback, explicit correction and successful save with children retained.
3. Reviewer B reproduced a stale full-draft-map merge reviving another tab's committed draft.
   Rebase now carries only locally unsaved edits; completed draft deletion wins. Create and edit IDs
   are distinct. A concurrently committed create's newer local wording becomes a separate reviewed
   draft. Commit removes only its own matching draft ID, preserving unrelated pending drafts.
4. Restore bypassed the normal action-leaf restriction. The shared final-write contract now enforces
   it for commit and restore. A rejected restoration keeps both records; correcting the parent then
   restores the exact original child. Archived ancestors must be restored first.

These successful correction paths prove local mechanics, not autonomous semantic interpretation.

## Browser acceptance completed — 2026-11-08

Requirement: after selecting a requirement on phone, its explanation must be readable immediately,
with keyboard focus and private writing retained. The first actual render reproduced a failure:
`nearest` scrolling left the heading near the bottom, with the explanation under the Ask dock.
Affected paths are native requirement selection, How we know, local addition detail and editor/review.
Phone navigation now aligns the selected reading heading with the top reading edge; desktop keeps
its existing nearest-position behavior. A small heading scroll margin provides clearance. No content,
request/draft key, persistence contract, native status or authority changed.

The focused regression failed before the patch and passes after it, including private follow-up
retention. Both prototype test files pass together (23 cases), TypeScript and the source-bound build
pass. Actual browser interactions walked all13 native requirements across all four saved Goals at
1280×800 and390×844; every state had zero horizontal overflow. Saved evidence -> search -> reasoning
return retained the source opener/disclosure. Ask focus/Escape, private follow-up detours, local
wording -> review -> requirement, helpful draft goal -> action, edit/earlier wording, reload survival
and parent removal -> restoration of nested work were exercised. The browser console reported no
warnings/errors. Test additions alone were archived recoverably under Removed additions.

Proof: [browser acceptance artifacts](artifacts/goal-landscape-prototype-20261108/browser-acceptance/),
including before/after regression, viewport geometry, desktop/phone screenshots, final source/asset
fingerprints and HTTP proof. Restarting with the current runtime first failed the schema guard;
using the previously qualified frozen runtime restored the saved-read host without migration.
A local GET-only proxy forwards solely to that read-only host; no write-capable host was restarted.
Actual Gap and distinct Next evidence reads are200; POST/PATCH/DELETE remain405 and foreign evidence403.
Seven named production-file fingerprints still match the preserved baseline.

These are rendered browser viewport and provider-free workflow checks. Real-device touch/software
keyboard behavior, automated axe/performance budgets, founder comprehension, native integration,
live-model behavior and production operation remain unqualified. Existing-Goal link/unavailable-link,
quota failure, stale-tab correction and assessment refresh have the earlier focused component proof;
they were not separately recreated in this browser pass.

Updated current position, dated/current journey and prototype plan. No material new product decision,
reusable lesson or agreed deferral required decisions/learnings/TODO edits.
