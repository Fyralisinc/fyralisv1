# Unified release and individual access — implemented locally

Follow-up: the remaining migration fixture is repaired; both focused migration checks pass.
[Correction, preserved assertions and cleanup](migration-fixture-20261106.md). Original delivery
receipts below remain historical and unchanged.

2026-11-06. Implements the [approved plan](../plans/unified-release-individual-access-20261106.md)
within the human's explicit limits: models disabled, existing data/pauses preserved, two-user
end-to-end proof, no deployment. This qualifies a local read-only release and individual access.

The delivered artifact is
`/Users/rachinkalakheti/.local/share/fyralis/release-candidates/unified-access-20261106-06`.
It contains the selected source, launcher, unchanged migration bundle, locks, resources, built
frontend, `release.json` and a frozen Python 3.12 install. The complete source/file hashes,
environment, evidence and limits are bound in [proof.json](artifacts/unified-release-20261106/proof.json).
No service is left running from this artifact and no real participant credentials are issued.

## Requirement → affected paths → proof → limits

| Requirement | Implemented boundary | Executed proof and remaining limits |
| --- | --- | --- |
| R1 One release | `scripts/company_release.py`, `prepare_company_release.py`, company launcher, Vite release ID and client decoder | Mixed static/runtime bytes, wrong build ID, missing resource, changed launcher and foreign import root reject. Corrected artifact starts. Fresh frozen installs serve actual HTML/assets, typed session and native reads. Final06 HTTP/browser proof passes. This is exact-byte provenance and a repeatable procedure; cross-platform bit-for-bit reproducibility is unmeasured. |
| R2 Individual principals | `company_host_config.py`, extracted `compose_company_profile`, existing native operator router | Two independent cookie jars reach their own principal/Person, personal/Home/cards/Goal reads and source grants. Bad/duplicate/foreign roster entries fail, correction succeeds. Canonical Persons and explicit in-tenant owners are checked before serving. Real roster/grants remain unconfigured. |
| R3 Fresh authority | Native Goal/evidence/Ask readers behind each complete profile | Alice can read her private Goal/original/saved answer; Bob cannot. Synthetic source entitlement withdrawal denies the next original read, exact restoration returns the same bytes. Completed answer/event authorization withdrawal/restoration is covered natively. Saved Next reads succeed under explicit bounded read scope. Historical Work/artifact access is not qualified in this team release; Work execution is unavailable. |
| R4 Honest availability | Final `BrowserSessionView` validation after host restrictions; native Ask execution guard | Final session metadata is typed and all team action bits are false. Direct Ask POST cannot bypass disabled UI metadata; pending/running reads cannot resume execution. Explicit Next/outcome scopes permit saved reads inside approved Goal owners; native POST remains blocked. A-only native action rejects B; an explicit synthetic role restoration plus relogin completes B's report. Production write grants are refused. |
| R5 Correction and attribution | Reused native clarification/reporting flow through the same profile builder/router | Wrong issued question gets409/actionable feedback; explicit correction creates201, replay returns200 and one correctly attributed native evidence receipt. B's reporting denial is followed by explicit role correction and successful idempotent completion. Deterministic authored setup performs no external/model contact. The delivered team host remains read-only. |
| R6 Account isolation | Shared request client, bound Ask/product streams, all query/mutation caches, App/draft identity, route recovery | Cookie/context mismatch rejects before native dispatch. Delayed GET/POST replies are discarded when principal changes with the same Person. Late Ask/product events abort/drop; a new user's event is delivered. The actual two-tab browser locks A after B logs in. Work cache disappears, explicit different-person review gates adoption, and no old command is replayed. |
| R7 Recoverable interaction | Login gate, suspended current-person draft provider, session guard and logout | Actual wrong credential → correction → reads; process restart → locked page → same-person relogin preserves exact in-memory writing. Account-switch cancel preserves it; explicit discard opens B with empty writing and neutral navigation. Native logout invalidates cookies; existing CSRF/Origin correction gates remain. Full page reload cannot recover unsaved text; no durable draft store was added. |
| R8 Restart and roster change | Existing in-memory sessions and reviewed roster/restart lifecycle | Actual process restart rejects old cookies; relogin recovers only permitted saved records. Native reconstructed roster removes A while B relogs successfully. Final saved request remains completed; pending request stays pending with unchanged timestamps. Roster/credential changes require controlled restart; no hot revocation claim. |
| R9 Schema safety | Existing migration engine/checksum guard | Original saved-preview schema inspected read-only:143/156, valid component prefixes, no unknown/changed rows. Its exact143 path set matches the existing populated baseline fixture. The native pending-sequence gate proves failure rollback, corrected upgrade and replay preserving saved requests/authority. Original DB is neither copied nor migrated. |
| R10 Bounded resources | One host pool shared by complete per-profile runtimes; existing bulk/card gates | Team source creates one2–8 connection pool, no per-user warming or workers. Actual two-profile process used3 pool connections at capture. Existing shutdown proof rejects new borrows while an existing transaction completes. No latency/scale or greater-than-two-user capacity claim. |
| R11 No external contact | Verified-release CLI rejects model/embedding/Work/company activation and allowance flags before manifest/DB/provider construction | Eight explicit activation cases fail before spending/adapter construction, including an otherwise plausible allowance flag. No allowance is created and each profile uses `NoModel`. Under the authorized disabled scope this hard barrier replaces the proposed enabled sentinel branch. A future model-enabled team mode/source-bound dispatch gate is deliberately unimplemented and requires new authorization. |

## Changes and lifecycle

| Category | Added/modified | Removed or superseded | Preserved / later boundary |
| --- | --- | --- | --- |
| Runtime/build | Three small release/roster modules; one shared company profile builder; team CLI; release verification | Single identity as the only company-host input; arbitrary source/static pairing in verified mode | Supported manifest-free single-operator development mode, existing authorizers and provider/allowance semantics |
| Session/contracts | Versioned typed final session, full policy identity hash, opaque request context and response binding, client Zod decoder | Production session casts, actor-only transition decisions, unchecked outer session fields | Existing cookie/Origin/CSRF boundaries. Optional context for supported native/local callers; supplied wrong context always fails, verified team requires it |
| Browser | Bound fetch streams, session epochs, deferred account adoption, complete cache cleanup, identity-owned memory drafts | Product invalidation `EventSource`; accidental background adoption before discard review; generation permission incorrectly gating saved-answer recovery | Existing draft/request/source formats and bookmark recovery, same-person continuity, finite native event polling/dedup |
| Schema/config | Private roster example and existing service/env/runbook examples | Single-person example presented as a team launch | No domain migration, dependency, account/password DB, admin UI, signup or SSO system; historical migrations unchanged |
| Tests/records | Focused native/frontend assertions, two rerunnable synthetic qualification helpers, evidence bundle and current/journey/decision/TODO/learning records | No independent substantive regression assertions deleted | Baseline dirty diff/source hashes, failed proof, original hosts/data, unrelated work and pauses |
| Resources | One final local release retained | Owned test hosts, two fresh synthetic DBs, temporary credentials/cookies and candidates01–05 retired | Compact receipts/manifests retained; original previews5176/5193/5192/5190 retain their original PIDs |

All active session constructors were searched, including capability and Next lifecycle launchers.
They inherit the validated versioned producer; the existing four-operator capability native HTTP
flow passes after the shared session change. Actorless local/DEV fixtures retain an explicit
supported shape; only authored DEV fixture input is upgraded before strict decoding. No production
wire fallback, dual session store, feature flag or temporary migration compatibility path was added.
No public exported domain schema or migration snapshot was intentionally changed by this slice.

The workspace remains on `codex/company-harness-20261023`, HEAD `48b73198`, with extensive
preexisting dirty work. Nothing was reset, merged, committed or pushed. Independent concurrent
workflow edits are included verbatim in the frozen source; their semantic quality is outside this
task. [Exact candidate/source mapping](artifacts/unified-release-20261106/delivered-source-mapping.json)
supersedes shorthand earlier receipts saying the whole backend was identical. Frontend reuse is
mapped to exact files; final06 differs from05 only by the added session tests and built release ID.

## Executed evidence

The bundle preserves failing-before team CLI, context, release, client, saved-read and read-scope
receipts. Three useful failures changed implementation: metadata alone did not stop native Ask;
generation permission hid completed saved reads; and treating Next/outcome owner fields solely as
write grants removed existing saved reads. Deferred session acceptance also closed a browser-found
background-refetch race. Tests now cover these actual boundaries and successful corrections.

- [Native core](artifacts/unified-release-20261106/native-final-core-04.log):26 scoped passes,
  including the valid populated migration/rollback/replay gate and disabled Ask behavior.
- [Shared session consumers](artifacts/unified-release-20261106/shared-session-final.log):20
  scoped passes, including the existing four-operator native capability flow and local sessions.
- [Final operator gates](artifacts/unified-release-20261106/native-operators-delivered.log):14
  passes; explicit saved Next scope and native writes-disabled boundary included.
- [Frontend dependency gates](artifacts/unified-release-20261106/frontend-final-05.log),
  [identity/bookmark recovery](artifacts/unified-release-20261106/frontend-final-06.log),
  [saved read](artifacts/unified-release-20261106/frontend-final-07.log) and
  [review controls](artifacts/unified-release-20261106/frontend-final-08.log) pass. These overlap;
  counts are not summed as independent proof.
- [Late command/stream isolation](artifacts/unified-release-20261106/client-isolation-final.log):6
  passes including same-Person/principal change and successful new-account event delivery.
  [Final frontend typecheck](artifacts/unified-release-20261106/typecheck-isolation-final.log),
  [scoped native typing](artifacts/unified-release-20261106/typecheck-native-delivered-05.log),
  scoped lint/format and diff/whitespace checks pass. No repository-wide typecheck claim.
- [Wheel composition](artifacts/unified-release-20261106/package-final.log) includes migrations
  and required resources and excludes evaluation. Packaging rules/resources/locks are unchanged;
  this reused gate is not semantic proof of concurrent workflow edits.
- [Final build](artifacts/unified-release-20261106/release-build-delivered-06.log), frozen install,
  [actual HTTP](artifacts/unified-release-20261106/http-proof-delivered-06.json), earlier
  [actual restart](artifacts/unified-release-20261106/http-restart-final.json) and
  [final rendered user](artifacts/unified-release-20261106/browser-delivered-06.json) pass.
  An actual cold foreign-import launch refuses before its deliberately unusable database.

Native regression entry points are `tests/product/test_company_operator_host.py`,
`test_company_release.py`, `test_browser_session.py`, the disabled/completed cases in
`test_ask_http.py`, and
`tests/tools/test_migration.py::test_selected_baseline_upgrade_rollback_and_replay_preserve_saved_native_requests`.
Frontend entry points are `web/src/api/{client,session}.test.ts`,
`web/src/app/IndividualAccess.test.tsx` and the directly affected recovery/FirstRead gates.
Use the existing environment and `PYTHONPATH=src:.` for native tests; use `npm test -- <targets>`
from `web`. Do not turn these into a full repository test run.

For fresh built-host qualification, run `tests.support.company_team_qualification prepare <new-dir>`
under `PYTHONPATH=src:.`, then launch the delivered release with that state's database/tenant,
private `operators.json`, matching static root and manifest. Run
`tests.support.company_team_http <dir> --release-id <id> --proof <path>`; restart the owned process
and rerun to prove old-cookie expiry. Stop it, retain compact receipts and run the helper's
`retire <dir>` only for its exact owned DB/OID. Never substitute an existing company database.

At delivery, the old-schema test in `test_company_preview.py` failed because its fixture removed
middle migration rows rather than constructing a valid component prefix. The subsequent authorized
[fixture repair](migration-fixture-20261106.md) builds a genuine139-migration prefix and proves upgrade,
replay, fresh-connection readback and continued gap rejection; that test and the valid143-prefix
populated migration/rollback/replay target now both pass. The original failure receipt is retained.
The143-prefix target matches the read-only inspected original baseline. Broad native
typing also encounters existing diagnostics outside the scoped typed modules. These are not hidden
under the passing subset, and neither infrastructure repair is included here.

## Browser proof and cleanup

Actual packaged native HTTP data is synthetic, with distinct canonical Persons and human-declared
Goals. A completed native saved answer is seeded with an existing deterministic authored adapter;
the serving process only reads it. There is no external model/provider or company API contact.
The [full browser record](artifacts/unified-release-20261106/browser-final.json) covers wrong-secret
correction, Alice's private original and cited answer, actual process restart, exact draft recovery,
two-tab change, cancel/discard review and Bob's public-only catalog. Desktop1280×720 and
phone390×844 views were exercised. The corrected review controls are44px and fit the phone view;
selected final browser console warnings/errors are0. This is a focused access journey, not a full
UX Audit, performance qualification or live semantic test.

![Delivered Bob session and authorized catalog](artifacts/unified-release-20261106/bob-catalog-delivered-06.jpg)

See [retirement.json](artifacts/unified-release-20261106/retirement.json) for both exact owned
DB/OID retirements, zero-client/absence checks, removed synthetic secrets/cookies, superseded
candidate removal, retained final artifact and free space. No company DB copy/backup was made.
Owned hosts exit cleanly and leave no clients/listener; their existing zero-timeout pool-close call
logs a worker-stop warning, so no warning-free shutdown claim is made. Original previews retain
their original PIDs. Test tabs are temporary; original user tabs are untouched.

## Remaining operational work

The user explicitly excludes deployment. Real roster/Person/source grants and private credential
delivery, selected target/data transfer and migration, US Linux installation, DNS/TLS, browser checks
over public HTTPS, privilege review, monitoring and backup/restore/rollback drills remain separate.
No existing human pause, original continuation, closed allowance or provider budget is reopened.
Live answer quality, latency/cost, autonomous Work and unfamiliar-work composition remain
unqualified; the existing unfamiliar-work failure is neither repaired nor relabeled by access proof.
Read-only local implementation is complete within these limits.
