# Alpen workflow through the actual app, with company APIs disconnected

## Scope and provenance

The human requested complete actual-app verification and fixes, with no company APIs connected.
The ordinary app bundle, protected session/CSRF, Ask interpretation application, grounded admission,
WorkService, dispatcher, action/readback/event journals, packet files, source verification and
outcome maintenance are exercised. Semantic Ask/work decisions, CI facts and external participants
are authored test inputs. These are not fresh model quality, real employee participation, elapsed
48-hour operation, security adequacy or production reliability claims.

Root branch starts at `e16eb8d7` on `codex/company-harness-20261023`; preexisting founder/Ask edits
remain outside the implementation commit. A finite test-only host uses a new empty owned database
and actual native stores. No original Alpen data, serving company host, account, prior allowance,
pause, historical migration or paid-call policy is changed. Requests browser work is coordinated
on an isolated checkout and disposable host; the real archived-evidence pilot is preserved.

See the [scope, owners and lifecycle inventory](../plans/company-harness-app-qualification-20261024.md).

## Requirements, affected paths and observed gaps

1. **Inspectable current progress.** Native frames already contain plans, observations and
   invalidated results, but the shared WorkReceipt omitted them. The existing Ask, Goal and
   Requests consumers now show the saved short plan, selected step, required revision, assessed
   outcome, recorded packet readiness/reviewer acceptance and explicitly historical results.
   WorkFrame adds optional projections of existing native fields, preserving older receipts.
2. **Authorized saved reads.** A denied progress read previously left cached work details and
   controls visible. The same panel now hides them on 401/403/404 and offers an explicit native
   read retry. Transient failures label cached progress, disable controls and continue bounded
   polling. Restored access must recover the same work without executing another command.
3. **Refresh recovery.** The actual browser submitted F-77 through ordinary Ask, showed Plan1
   and reached its external wait. Refresh returned Home with no way back, while native work
   stayed waiting at version30, six authored work contacts, four tools and one Ask contact.
   The saved completed conversation already supports native authorized replay; only its opaque
   identity was lost when the completed Ask cleared its generation-pending pointer. Keep the
   generation pointer separate from the saved work receipt and reuse that existing read path.
   The app now bookmarks only `?ask=<native receipt ID>`. Refresh/navigation reopen that exact
   authorized saved conversation; explicit access-restoration retry also uses GET. Dismissal
   removes the bookmark, not the work. No answer text or WorkFrame enters browser storage.
4. **Read/control correction.** A delayed older same-work frame could replace a newer control
   result; a 409 instructed refresh without offering a read retry in a nonpolling attention
   state. Props, reads and controls now accept monotonic native versions. Unconfirmed controls
   retain the draft and require a successful GET before another explicit control; permission
   denial hides the details immediately. No control is automatically resubmitted. The local
   accepted-frame reference also keeps polling decisions consistent with the retained frame.
5. **Session authority at issuance.** Delayed Ask/replay results must not publish after logout
   or actor change. Session epochs now fence them. A direct executable race exposed a further
   flaw in the existing working-copy CSRF retry: after person B was already bound, person A's
   late rejection could cause a second old POST under B. Capture actor/epoch at request start,
   check before and after the one session refresh, and preserve the exact same-actor command.
   The existing small CSRF retry is reused as a necessary dependency; unrelated founder/Ask
   work remains outside this change.
6. **Terminal wording.** Actual Stop/reload retained a historical wait question saying the
   condition was still being maintained. Hide the current wait question for terminal frames;
   preserve the original native wait and distinguish last assessed readiness from cancellation.
7. **Missing work versus internal failure.** The Requests interruption exposed a broad
   `KeyError` catch that reported an internal Learning fault as missing work. The native store
   now emits `WorkNotFound` only for an absent exact tenant/principal/work row. Requests and
   every other affected native read boundary use that sentinel: grounded preparation,
   Product work HTTP, conversational controls, due follow-ups and the finite worker. An internal
   resolver fault must not reprepare accepted work, become a 404/access message, or permanently
   skip a due follow-up. JSON/payload validation guards retain their existing fail-closed behavior.

The failure screenshot and original native checkpoint are retained under
`artifacts/company-harness-browser-20261024/controlled-browser-01/`.

## Actual app proof

The final successful native work is `product-ask:dfa8e708-2390-4d5a-88e1-acb6ecfa196a`.
Browser actions use CUA and the ordinary app composer/buttons. The only test-driver advances
are simulated external reports/reviews and the source change; they enter the existing native
readback/capture/event path and cannot mark product completion.

| Boundary | Executed positive/corrective interaction |
| --- | --- |
| Ask and plan | Ordinary composer submission creates one grounded work and saved Plan1 before effects; an opaque bookmark appears automatically. Provider waits offer steering/Stop, not requester-reply impersonation. |
| Refresh/native replay | Refresh -> saved-answer return -> same waiting work, version30, six authored work contacts, four tools, one Ask contact. Navigation preserves access; explicit dismissal removes only the URL pointer. |
| Source permission | Withdraw -> cached progress/controls disappear; full reload retains an explicit same-ID saved-work retry. Restore -> GET retry succeeds without reexecution. A separate mounted-panel withdrawal/restoration preserves an unsent draft and exact ready version154/contact31/tool20. |
| Wrong report | Actual recorded Slack correction says `Received R2; required R3` in the same DM. The R3 response creates a packet with exact current finding/test Evidence IDs. |
| Reviewer correction | Reviewer asks for changes; the next real local readback sends the exact packet ID and `security_adequacy: not_assessed`. Acceptance reaches R3 maintained readiness. |
| Source advance | R4 changes the current fix; the app shows executedR3 and readiness/acceptance unsatisfied. Earlier source and verification results are explicitly historical; the plan revises. |
| Repair | New R4 report -> exact R4 packet -> separate reviewer acceptance -> current fix/execution/accepted revision all R4, with readiness and acceptance satisfied. |
| Stop/recovery | Stop from two app views ends at one cancelled version249. Refresh/native replay retains cancellation, current controls disappear, and last assessed ready stays historical. Corrected terminal wording no longer claims active maintenance. |

Ready checkpoint: version248, 50/96 authored work contacts, 32/80 tool calls, ten saved plans,
19 invalidated historical results, three preparer replies and three reviewer replies. Cancellation,
refresh, source restoration and dismissal leave model/tool counts unchanged. The worker recorded
no errors. Physical model calls and external company API calls are both zero.

Evidence is under `artifacts/company-harness-browser-20261024/`: first failure in
`controlled-browser-01/`, positive steps/native checkpoints/screenshots in `controlled-browser-02/`,
and direct transport gates in `client-lifecycle/`. `qualification.json` identifies exact receipts.
The [verified receipt archive](artifacts/company-harness-app-qualification-20261024.tar.gz)
preserves 253 original files without ephemeral bearer tokens; its
[member hashes](artifacts/company-harness-app-qualification-20261024.json) were checked after
compression. The [actual R4-ready screen](artifacts/company-harness-browser-20261024/controlled-browser-02/14-r4-ready-desktop.jpg)
shows current fix/execution/acceptance, while the later native receipt records cancellation.

## Release boundaries and scoped verification

- The full repair cycle used `index-0xxRgj4E.js`; the final terminal-only correction was verified
  through the same native cancelled work on `index-Eup01VEJ.js`. The initial Ask/bookmark and
  denial-retry steps started on `index-D4ajsjv-.js` before the transport race correction; a
  protected test-only static reload preserved the same runtime/work and loaded the later bundle.
  These app assets include the preexisting founder/Ask working-copy changes. Scoped source/static
  hashes and tracked diffs are in the receipt snapshots. Native host startup source hashes were
  not captured; snapshot-time provenance is explicitly not relabeled as loaded-code identity.
  Both observed bundles are preserved with SHA256 receipts. The earlier full-cycle bundle was
  reconstructed from frozen UI source by reversing only the terminal-wait guard; its emitted
  filename exactly matches the asset observed in the browser. This is byte preservation, not
  another browser run. Final source hashes are separate from native startup provenance.
- `npm run build` passes for the current working copy. The owned App recovery was separately
  applied to HEAD without the unrelated founder changes; that candidate also builds
  (`index-DEjYJ9wg.js`). That separate build is a compilation gate, not transferred browser proof.
- The scoped native `tests/execution/test_alpen_work_browser_host.py` passes complete normal
  session/CSRF/Ask/Work correction, R4, revocation/restoration and cancellation, plus protected
  static reload with unchanged native frame/counters/runtime/worker/remote writes. Ruff and
  whitespace checks pass for the helper and test.
- Eight executed compiled-client lifecycle gates cover global/inline opaque bookmarks, native
  GET-only replay, access restoration, explicit dismissal, pending-command ownership, actor/logout
  fencing, the delayed old-actor CSRF rejection with one POST, and byte-identical same-actor retry.
- New DOM cases cover plan/outcome/history, denied reads/controls, delayed frames and explicit
  conflict -> read -> control correction. TypeScript passes. Vitest worker startup stalled before
  assertions; those component cases remain authored/typechecked, **not executed DOM proof**.
  Actual browser workflow proof above is separate. No test infrastructure was changed.
- Four executed native resolver-fault/correction gates preserve accepted admission, exact work,
  allowance/counters, controls and pending follow-ups, then complete/control the same work after
  correction. Fourteen distinct affected existing native checks also pass (the second selection repeats the
  new HTTP case). Strict typing and Ruff
  pass for the five narrowed source boundaries. Served HTTP500 rendering and a maintenance
  observation-callback fault were reviewed, not executed; do not transfer this native proof to them.
- Reviewed Requests checkpoint `29b7138e` is integrated. Six selected Requests HTTP/currentness/
  shared-work cases pass again in this combined working copy after the native catch changes.
  This is integration proof, separate from the coordinated Requests browser handoff.

The first host snapshots static files at construction, so merely rebuilding did not change its
served bundle. That failed refresh observation is retained, and its owned empty database was
retired before a fresh current-build scenario. The finite helper now provides protected
`reload-static` for this evidenced test need, retaining the exact product/runtime/work.

## Final Requests handoff and saved-result check

The coordinated [STR-4392 app proof](alpen-request-browser-20261024.md) completes the other native
path: gap -> named-recipient test answer -> capability publication/reassessment -> explicit
deadline and human reservation/commitment -> shared execution -> operator report -> separate
reviewer acceptance -> outcome Learning. It ends at Request revision14 / fulfilled and capability
version9 in a labelled simulation. Actual local archive reads complete; engineering delivery,
human declarations and semantic decisions are authored test inputs.

The final saved result opens through the combined `index-Eup01VEJ.js` UI and committed
`35b50106` backend, with its plan, local tool result, report, acceptance and Learning feedback
visible. Exact Request and both work frames match the saved pre-restart snapshots; each job
retains three authored decisions and one local read. No business command is posted or repeated.
This final readback is distinct from the mutating trace on the earlier frozen Requests frontend.
Docs/proof checkpoint `3f8ba326` is integrated selectively; all 82 archive member hashes verify.
Source, scripts and tests in that checkpoint are unchanged from `35b50106`.

The real original Request is exactly revision5 / needs information, capability version5, without
commitment, report or acceptance. Human input remains concrete:

1. Release owner: whether another STR-4392 backport is needed, and the exact branch/tag.
2. Engineering: compatibility, required tests/docs and current capacity.
3. Planner: agreed deadline and authorized resource reservation/commitment.
4. After actual work: operator result evidence and independent acceptance of that exact report.

## Cleanup and limits

No native schema, dependency, connection/account, scheduler, second execution engine or second
capability store is introduced. Test-only controls are authenticated localhost simulation inputs;
they do not mark a product workflow complete. Original evidence and journals must be exported
before the owned database is retired. Real current scope, capacity, deadline, commitments and
acceptance for STR-4392 require attributable humans; archive records do not answer them.

Both F-77 owned databases are retired after original journals and source/authority/Ask receipts:
`fyralis_alpen_browser_b646d138dd88` (OID563971150) and
`fyralis_alpen_browser_7017ed3d6c12` (OID564101118). Exact OIDs and zero active clients were
checked, no force was used, absence was verified, and free space at F-77 retirement was 33,953,845,248 bytes
(about31.62GiB). Their test workers/hosts and temporary browser tabs are closed. Original failed
and successful bundles remain; no company database or serving pilot was retired.

Requests separately retires all 13 exact owned browser-copy OIDs and nine temporary preparation/
restart dumps after preserving native/failure/browser receipts. Its final catalog has no unknown
browser copies; final free space is 35,016,060,928 bytes (32.61GiB). The retained working database
`fyralis_cap_autonomy_0062a2e8868f` (OID562604865, 21,003,287 bytes) serves the real saved-review app
on5198, with the original unanswered owner question still open. Test hosts are stopped. The
versioned [Requests archive and per-file manifest](artifacts/alpen-request-browser-20261024/manifest.json)
preserve exact cleanup/readback receipts. No forced clients or cluster-file deletion was used.
The final [read-only catalog and listener check](artifacts/company-harness-final-closeout-20261024.json)
again verifies all 15 exact names/OIDs absent, the retained real database unchanged in identity/size,
test ports5199/5200 closed and saved-review port5198 listening. Free space at that final check is
34,981,142,528 bytes; the receipt also carries the exact saved-result/counter comparison.

Current position and journey include both controlled app gates; decisions and learnings record
canonical readiness and explicit interrupted-review continuation. The existing TODO preserves the
human/API hold; no new deferral or compatibility path is invented. Removed now: owned test hosts,
15 total browser database copies, temporary build copies and nine restart dumps. Preserved:
original journals/failures/screenshots, finite test helper, historical migrations, real company
data/accounts/pauses and unrelated dirty founder/Ask work. No production schema, dependency,
configuration, scheduler or replacement execution architecture was added.

The empty test company intentionally has no populated Home/Goal projection; those entry views
are not qualified by this Ask/work proof. Real providers, real CI, employee adoption, security
adequacy, elapsed maintenance, production load and general reliability remain unverified.
