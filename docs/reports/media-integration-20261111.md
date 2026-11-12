# Upload, Slack and inquiry integration — 2026-11-11

Implemented on `codex/multimodal-ingestion-20261111`, starting at `d89da99e`.

Employees can submit voice notes, images and PDFs, optionally with text, as one contribution.
Saving captures immutable originals without inference. Explicitly authorized finite processing
reads them, publishes native document Evidence, runs the existing intake and inquiry review,
and exposes current understanding, citations and authorized original files. Company reasoning
and visual reading use Codex CLI; speech uses the existing pinned offline transcription runtime.

## Requirement → affected paths → executed proof

| Requirement | Affected paths | Proof |
|---|---|---|
| Authenticated, save-first capture with no invented Evidence | Product media ASGI routes, media service, existing human event journal, immutable raw adapter | `test_media_contributions.py`: actual upload/retry/original interfaces, principal/tenant isolation and disk restart/collision |
| One ordered contribution, original inquiry and correction context | `MediaSubmission`, existing human worker and shared identity batch, targeted Learning source reads | `test_media_inquiry_loop.py`: voice+image HTTP save → native publication/intake → same inquiry → cited Ask; typed correction changes understanding and cited answer without repeating perception |
| Whole manifest, successful recovery and bounded dispatch | Media worker inside the existing company-worker lock and publication scope | `test_media_delivery.py`: 20-section group, caption+files atomic claim, three crash boundaries, no partial publication, no unknown-usage retry, source-proof refusals, precontact allowance stop then permitted continuation, typed correction of unreadable input |
| Current access governs derived text, grounding, saved answer and originals | Existing document/grounding guards plus exact media membership; current Slack authority heads | Native inquiry proof withdraws/restores a document entitlement and reauthorizes the saved cited answer without a model rerun; Slack proof withdraws/restores installation access and refuses old-generation/removed-channel readings |
| Slack captures and updates the same native source route | Governed Slack acquisition/normalization, shared media journal, signed file events | `test_slack_media_loop.py`: actual loopback HTTP acquisition/custody → interpretation → native State/Learning → original; signed unshare/share → fresh acquisition/revision; duplicate event and old-history replay cannot reactivate old reading |
| One shared finite CLI allowance | Existing team processing launcher, roster authorizer, CLI pre-turn hook, conversation ledger | `test_team_human_processing.py` and provider tests: audit/stop refusal before reservation; actual team composition; media reserves the same ledger that then refuses another text contact; unsupported modality reserves zero contacts |
| Usable employee flow and recoverable drafts | Existing question/report components, attachment recorder, scoped IndexedDB, original viewer | Focused Vitest checks recording/denial/remove/restore, lost-response exact retry, and StrictMode caption/blob/command recovery. Browser uses actual native API and authored workers; saved → reviewed, cold recovery, original image and completed audio playback; 390 px content width equals viewport; no browser warnings/errors |

[Final source-bound gate](artifacts/media-integration-20261111/native-proof.json) passes all eight required checks and records exact
runtime/test/frontend inputs, commands and outcomes. It must pass every required check before
real dispatch. Passing it never grants spending authority or resumes paused work.
[Browser observations](artifacts/media-integration-20261111/browser-proof.json),
[native worker result](artifacts/media-integration-20261111/browser-processed.json),
[HTTP receipts](artifacts/media-integration-20261111/browser-http.jsonl) and
[rendered phone result](artifacts/media-integration-20261111/browser-mobile.png) are retained.
The browser harness is synthetic and uses the actual components and ASGI service; it is not a
production authentication or physical-device qualification.

## Small architecture and lifecycle inventory

- **Added:** one upload/work table; media columns on the existing human-event journal; typed
  upload/submission/status routes; a single-host adapter to the existing immutable raw-store
  interface; one finite media stage under the existing human worker; recording/upload/original
  controls and a principal-scoped, bounded local media draft cache (20 drafts/48 MB total).
- **Modified:** migration manifest (new migration 107 only), governed Slack file routing and
  official file-host admission, existing team composition and shared CLI accounting, exact-group
  native intake/targeted Learning, current read guards, public contract snapshots and source-bound
  qualification. Signal catalog v16 distinguishes fallible readings from human-authored captions:
  uploader/work context is not event location, confidence is not certified spelling/quantities,
  and a bill does not establish payment or approval.
- **Superseded/removed:** binary-to-UTF8 handling only for recognized supported media; no second
  queue, semantic engine, general ingestion framework or model/API fallback. The default text
  reply/report wire and empty-group Learning serialization stay unchanged. Exact frozen mixed
  caption/document claims add no partial admission or widened default held-source batch.
- **Preserved:** historical migrations, receipts, failed studies, closed allowances, company
  records, human pauses and original source bytes. Existing SQL guards remain as the base of the
  new current media guard; this is one composed read path, not two alternative architectures.
  The opt-in `process_media` setting is a lasting authority boundary, not temporary compatibility.
- **Not added:** unattended scheduler, new company actions, deployment, automatic speech-model
  downloads, automatic reinterpretation of old media or a new allowance on each poll. No temporary
  dual write/read path requires later retirement.

[Reviewed preservation mapping](artifacts/media-integration-20261111/preservation-review.json)
retains all incoming guarantee IDs, witness/setup ASTs, assertions and named gates. Only reviewed
complete-input fingerprints changed. The static preservation checker does not establish live
semantic or large-data performance parity.

## Failures found and corrected

1. Native document sections needed a declared machine-reading signal type.
2. Mixed captions and document sections have different identity readiness. Exact frozen group
   claims now select both atomically through the same guarded outbox interface.
3. The team launcher needed reader/authority wiring; reports need an explicitly selected shared
   processor while retaining the authenticated employee's attribution and access.
4. Capture must never project an older installation generation over a newer access head. Signed
   file refreshes also need event idempotency and a stale-parent guard.
5. Final authority review reproduced old-generation Evidence visibility after a Slack reinstall.
   The existing SQL/current processing guards now check the exact connector installation and
   generation plus channel lifecycle; both withdrawal cases have complete native regressions.
6. The existing capability-operation authorizer returns a grant subtype. Dumping it directly
   into a human caption failed strict decoding on operation-only fields. The context producer
   now constructs the narrow typed human-attribution grant; native team reports cover both
   existing authorizer variants without transferring action authority.
7. Packaged releases use the existing installed source manifest. Real team composition now
   forwards that gate mode to media rather than reconstructing a development-only proof check.
   The installed-only team-report regression completes actual publication with no inference on save.
8. Browser StrictMode regenerates unsaved UUID defaults during render. Treating that as a user
   edit restored blobs but discarded caption/command. Recovery now checks actual editable fields,
   restores the original command, and has an executed regression plus cold-page browser proof.

[The earlier passing gate](artifacts/media-integration-20261111/pre-generation-native-proof.json)
and [its migration input](artifacts/media-integration-20261111/pre-generation-107.sql) are preserved
before the final generation/channel tightening. Browser UI source is unchanged by that SQL fix;
current native authority tests cover the added boundary.

The first full gate's only completed media failure was a missing catalog expectation for the new
human caption signal; the existing inquiry pass was deliberately interrupted after the browser
found the recovery defect. [Original failed/interrupted bundle](artifacts/media-integration-20261111/failed-native-proof-01.json)
is preserved; the final gate is a separate receipt.

## Operation and limits

Use the existing `media-ingestion` dependency extra and explicit local speech-model preparation.
The API and Slack normalizer only capture/save. In the trusted team processing configuration,
`process_media: true` installs the media reader through the same finite Ask/Learning contact
ledger and current roster authorizer. Configure the same `FYRALIS_MEDIA_ROOT` for capture and
processing on the single host. No existing company profile, allowance or pause was activated.

Provider-free mechanics and authored semantic integration are qualified separately from live
quality. This task makes **zero paid provider contacts** and uses no real Slack credentials or
company data. It does not establish live inquiry usefulness, transcription/visual fidelity,
physical-phone microphone behavior, multilingual/noisy-plant quality, large-data performance,
production object storage/backup/retention or deployment readiness. Earlier Whisper spelling
limits and the prior incident-location semantic failure remain open; this integration does not
claim to solve them. Inputs remain fallible, attributed sources and originals remain inspectable.
No unsupported file is silently treated as understood.

Only fresh synthetic pytest databases were created; their fixture checks exact owned OID and
active clients before dropping, then verifies absence. Both browser hosts exited with passing
fixture cleanup. No company database copy was created or retired. Final observed free space was 18 GiB.

Records: current context and journey updated; material decisions and reusable failure lessons
appended; original plan updated with implementation/proof status. No new deferral agreement was
made, so `todo.md` is unchanged.
