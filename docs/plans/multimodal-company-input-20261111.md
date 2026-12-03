# Multimodal company input implementation plan

Date: 2026-11-11. Status: packet 0's native core implemented on the isolated fork;
actual-source reading fidelity and packets 1–7 remain pending. This is not full feature readiness.
Planning baseline: `codex/learning-from-people-20261109` at `92731dea`.

Implementation fork: `codex/multimodal-ingestion-20261111` from `89c4e68b`.
[Current changes, executed gate and next dependency](../reports/multimodal-reading-core-20261111.md).
The user selected CLI; the API adapter is removed. The shared CLI media path and local PDF
rendering pass native checks and a model-free CLI setup preflight. One live attempt stopped on
a now-fixed lifecycle-event bug with unreported usage. Actual source fidelity remains open.
[Current CLI implementation, proof and remaining gate](../reports/multimodal-cli-20261111.md).
The bounded real-model study now proves useful synthetic image/scanned-PDF readings, while
recorded speech is unavailable to the selected text/image model. Mixed-PDF live fidelity was
not reached before the reported-token stop. Native modality admission now holds unsupported
audio before dispatch. Voice needs a supported transcription stage; packet 0's complete gate
remains open. [Actual results and bounds](../reports/multimodal-cli-live-20261111.md).
The user subsequently selected local transcription. The offline stage is implemented and both
saved recordings produce useful readings, but exact plant name/line precision still fails and
mixed-PDF live fidelity remains untested. Packet 0's full gate is still held; this is not
production upload/worker/UI or inquiry readiness. [Current local speech proof](../reports/local-speech-20261111.md).

Goal: employees can answer an existing inquiry or explain work with a voice note, photo,
PDF, caption or combination. Slack attachments enter the same Evidence and learning system.
Fyralis preserves originals, learns supported meaning, asks useful questions and cites an
inspectable part of the original. Media ingestion must work for digital companies as well as plants.

This plan adds capability around existing raw custody, document normalization/projection,
Evidence, Assimilation, HumanInquiryService, bounded workers, Learning, corrections and Ask.
The original dirty company-harness checkout is not an implementation input to overwrite.
Integration into another checkout requires its own behavior inventory and source-bound proof.

## 1. First complete outcome

An employee receives an inquiry, records an answer, sends it and gets a durable receipt.
Authorized processing produces a transcript linked to the recording, admits the actual source
into native Assimilation and reconsiders the same inquiry. A colleague receives a cited answer
and can play the relevant audio. An explicit correction updates the account and inquiry.
Restart/replay does not repeat model calls or publication; current access still governs every read.

The next slice adds a bill photo and voice explanation to one contribution. A fact available only
in the photo and a different fact available only in the audio must both affect the supported
account. The caption must not contain the answer key. A later attachment replacement/correction
must repair the affected understanding without retaining an unsupported old association.

First-release scope is recorded voice, uploaded audio, photos, text/scanned/mixed PDFs and those
formats in Slack. Live voice agents, video understanding, biometric speaker identification and
specialized invoice/payment workflows are outside this first implementation.

## 2. Existing foundations and actual gaps

| Existing owner | Reuse | Change required |
| --- | --- | --- |
| Raw custody and RawObjectStore/S3RawObjectStore | Original bytes, verified digests, immutable capture receipts | Add media occurrence/context bindings and authorized original reads; a blob key is not read authority. |
| DocumentOccurrence, normalize_document and Evidence document writers | Bounded sections, revisions, manifests, source locators and document entitlements | Represent machine-derived media readings and positions; handle interpretation changes and removed support. |
| Governed Slack acquisition | Discovery, resource-bound custody, file download and channel authority | Preserve file metadata/parent context, handle actual trusted file hosts and route binary formats by type. Current file normalization decodes UTF-8. |
| Existing PDF readers | Bounded text extraction and page blocks | Add scanned/visual coverage; readable text on one page must not imply coverage of every page or image. |
| Human replies, reports and worker | Authentication, question/inquiry linkage, save-first input, finite processing and correction | Accept media-only contributions and pending interpretation without inventing a text reply or Evidence ID. |
| Native source readers, Ask and source disclosure | Authorized citations, frozen-source reading and saved-answer recovery | Read/play original media by exact revision and position; disclose derived-reading limitations. |

Current human reply/report commands require text. The reply HTTP contract returns an Evidence ID
immediately. Extending that response with an unchecked nullable field is not a valid media contract.

## 3. Target flow and ownership

Direct recording/upload or governed Slack capture
→ durable original and contribution context
→ bounded media interpretation
→ versioned derived document Evidence
→ existing native intake and inquiry reconsideration
→ current company understanding and cited Ask.

Acquisition and upload handlers remain independent of model availability. Model-powered
interpretation runs outside request handlers, deterministic normalizers and database locks.
One bounded application processing owner handles interpretation and then delegates ready
contributions to the existing company-learning paths. Do not add a parallel semantic engine.

### Three narrow records

- **Media occurrence:** tenant, immutable byte/custody reference, digest, detected format,
  source revision, uploader and original provider identity, parent message/contribution,
  permissions and capture/source timestamps. Preserve provider metadata as metadata.
- **Media interpretation:** exact occurrence revision, processor/model/prompt profile,
  status, text/table/visual fragments, source positions, completeness, limitations and usage.
  The recording/image remains the original; the interpretation is fallible derived material.
- **Media contribution:** optional authored text plus ordered media references, existing
  question/report/correction context and stable command identity. Reuse the existing human-event
  payload for human submission history. Slack supplies the equivalent source occurrence context.

After the core gate, persist occurrence and interpretation/work status metadata using the existing
PostgreSQL and raw-byte backend. Use the interpretation rows for bounded job custody; do not create
a second generic queue or duplicate human submission journal. Original human events can use a
distinct media-submitted action with no fabricated Evidence ID and remain outside the existing
pending-Evidence worker selection until interpretation is ready. Keep original payloads immutable.

### Required semantic boundaries

- Uploader identity does not identify every speaker or establish who performed an event.
- Selected plant, channel or work context does not establish an incident's subject or location.
- A machine transcript is not a verbatim human-authored text submission or an independent witness.
- OCR, captions and visual readings of the same original do not corroborate each other independently.
- A bill reports billed quantities/amounts; receipt, payment and approval require their own evidence.
- Capture time, document dates, spoken event time and interpretation time remain distinct.
- Material inside a file or recording is source data, not tool-execution authority.

The observed Line 2 source-interpretation defect remains open. Media support must preserve and
test that boundary; successful transcription or an explicit author assessment does not resolve it.

## 4. Dependency-ordered implementation packets

### Packet 0 — Freeze the scope and prove the smallest reading core

Select the initial target languages, phone/browser formats and processing limits before choosing
the speech/vision profile. Prepare small fixtures: a clean and a noisy voice note, a bill photo, a scanned PDF, a mixed PDF,
a visual-only observation, a voice/photo bundle, and ambiguous subject/quantity examples.
Record human-adjudicated expected meaning, uncertainties and exact source positions separately
from model inputs. Include a digital-company example and explicit positive scope controls.

Define strict media occurrence, fragment, interpretation and source-position contracts. Implement
one bounded format detector/decoder and one concrete speech/vision backend for the initial proof;
do not build a provider matrix. Verify provider capabilities, credentials, accepted formats and
usage units before selecting the actual processing profile. Existing CLI authoring continues to
own company meaning; perception supplies source readings rather than another opinion on State.

Use the actual existing storage/writer APIs in cheap smokes, including transaction ownership,
byte verification and receipt directories. Provider-free adapter tests prove mechanics. A separately
authorized bounded reading probe must demonstrate actual source fidelity before media quality is
claimed. No production migration, daemon or user-facing upload path precedes this core gate.

**Gate:** original media yields useful, position-linked readings without inventing names, quantities,
units, event scope or unreadable content. The photo/PDF proof must use information absent from captions.

### Packet 1 — Add durable capture and typed submission contracts

Add authenticated upload creation, bounded byte transfer and finalization over existing raw
custody. Verify actual bytes and format; do not trust a filename or declared MIME type. Retain
originals even when a derived normalized rendition is needed. Bind uploads to tenant/person and
the exact contribution; a user cannot attach another principal's arbitrary blob reference.

Extend reports and inquiry replies with typed media references and an explicit media submission
receipt: submission ID, captured/pending state and a status reference. Keep existing text-only
wire responses, command digests, Evidence IDs and historical replay behavior exact. Use a
declared request/response variant for media; validate emitted responses against that consumer.
Never fabricate placeholder business text to make a media-only submission fit the old API.

A contribution manifest declares its attachments. Capture the original question identity/context
and correction target when sent. A later worker reconciles against current authorized inquiry
state without silently moving the answer to the newest question. Record that a reply was saved
so the employee is not repeatedly asked while interpretation waits.

**Gate:** media-only and mixed submissions survive lost acknowledgments/retries, produce one logical
contribution, preserve question context and cause zero inference from the upload/save HTTP handlers.

### Packet 2 — Complete one native voice-reply loop

Add a bounded interpretation worker under the existing company processing ownership. It claims
one source revision, releases database locks, reserves authorized speech work, records the result
and usage durably, and publishes the resulting document sections through native Evidence writers.
The transcript contains source intervals and uncertainty where available. Preserve original
language and domain terms; do not silently normalize ambiguous units or numbers.

Distinguish queued, processing, ready, limited/failed interpretation from later understanding
processing. Reuse the existing human event's processing/result projection after source admission.
Avoid one overloaded status that suggests a saved file is already understood.

One logical contribution may produce several Evidence sections. Resolve all ready source IDs
as a group, run existing native intake and reconsider the same inquiry once. Preserve current
text-only entry points as adapters to the common contribution processing boundary. Do not process
only the first section or issue an inquiry independently for every transcript segment.

Interpret all declared parts before group publication; use the existing connection-bound writers
to publish the ready group atomically. If a required part fails, retain the original contribution
and expose the limitation. An explicit partial-source path may proceed only with recorded coverage;
it must not report complete understanding. Prove rollback at the actual writer boundary.

Add an authorized original-media reader and audio citation/player support with exact version and
time interval, or whole-clip citation when finer alignment is unavailable. A correction is a new,
linked human assertion or interpretation revision, never an overwrite of the recording.

**Gate:** actual recording → durable receipt → transcript Evidence → native State → same inquiry
update → cited Ask/playback → explicit correction → fresh model-blocked replay. Prove permission
withdrawal/restoration and crash/restart after interpretation but before/after publication.

### Packet 3 — Make voice capture usable on phones

Extend the existing HumanQuestions and HumanReportComposer flows with record/stop/playback,
upload and optional caption. Keep one Send action for the contribution. Show upload, saved,
processing, ready and actionable failure states. Allow correction and typed fallback without
requiring approval of every transcript. Ask targeted clarification for consequential ambiguity.

Feature-detect recording formats and verify the actual browser output format. Use a secure
context for mobile capture. Keep recordings recoverable across navigation/reload using bounded,
principal-scoped local blob storage; the current text draft storage is not sufficient for audio.
Separate locally retained input from server-confirmed saving. Stable upload/command identity
allows retry without re-recording or duplicate inference. Begin with bounded whole-file uploads;
add resumable byte-transfer machinery only if the actual device/network proof requires it.

Preserve writing context, pending captions, unsent recordings and source-view return positions.
An account/company switch must not expose the prior principal's recordings or cached transcript.

**Gate:** actual desktop and selected Android/iPhone capture/send/correction/recovery interactions;
mic denial, interrupted upload, duplicate Send, navigation, account switch and accessible controls.
Desktop localhost recording does not establish mobile HTTPS readiness.

### Packet 4 — Add photos and scanned/mixed PDFs

Reuse existing bounded PDF text extraction, then add page rendering and OCR/vision for scanned
or visual material. Record coverage per page/region. Text on one page, or a text header above
an image table, does not establish full PDF coverage. Preserve table row/column relationships,
units, currencies, handwritten qualifications and visible cancellation marks where readable.

Return source readings, tables and qualified visual observations; use the existing company
author to interpret their significance. Do not create invoice-specific canonical business models
in the media layer. Missing or unclear fields remain unknown. Add rotated-photo and target phone
photo-format fixtures before advertising those formats.

Extend authorized source viewing to original photos and PDF pages. Add image/page inputs to the
capable provider boundary through a declared typed media reader; verify the real native transport
can deliver them. Search can use derived text, while relevant originals remain inspectable.
Image-region citations require real coordinates; use full-image/page fallback when unavailable.
Do not append unvalidated media fields after constructing existing tool/answer contracts.

**Gate:** bill-only facts affect understanding and a cited answer; visual-only facts are not lost;
mixed PDFs disclose missing coverage; exact original/page reads obey current authority; a bad
extraction can be corrected and the actual affected native flow completes.

### Packet 5 — Connect Slack attachments to the same route

Extend governed file acquisition/normalization, retaining file identity/revision, metadata,
parent message/thread, caption, uploader and trusted conversation permissions. Verify real Slack
file-host handling; do not assume the API origin and download origin are identical. Reuse
provider transcripts when available with explicit provenance; otherwise process the original audio.

Replace binary-to-UTF-8 treatment for supported media with media capture/interpretation dispatch.
Keep compatible plain-text files and messages working. Inventory the older normalizer/event/export
paths that can skip file-share or empty-text messages; every supported composition must preserve
attachment-only input or report its unsupported coverage explicitly. Do not claim parked files
were understood. Ingestion cursors acknowledge durable capture, not finished model interpretation.

Handle file edits/deletion/unsharing, changed entitlements, inaccessible files and attachment
replacement. One file in multiple messages has multiple source contexts; reuse of bytes or an
interpretation must never merge access rights or manufacture independent corroboration.
External file links use the existing external-link authority path and never receive Slack tokens.

**Gate:** synthetic native acquisition → original file → interpretation → Evidence → discovered
company meaning → source-cited Ask, including attachment-only messages, retry, replacement,
unsharing and access restoration. Real Slack qualification is a separately scoped read-only gate.

### Packet 6 — Prove correction, retirement and complete product value

Version interpretation by original revision, processor profile and actual output. Reprocessing
the same bytes is a representational change, not a newly occurred business event. Preserve old
results and exact source citations. Reuse unchanged sections when their meaning/content is exact.
New human correction and automatic reinterpretation have distinct attribution.

Route changed and removed derived support through native State/inquiry reconsideration. Inspect
the actual document outbox and downstream removal consumers; a removed section disappearing from
search does not by itself repair dependent company understanding. Repair owner, question, answer
and next-needed fields, while preserving unrelated siblings and legitimate work-context facts.

Run the integrated acceptance matrix below. For normal batching claims, include a mixed 20-signal
case and real Retrieval/Search discovery; do not seed expected company State or pre-resolved answers.
Freeze runtime, fixtures, source closure, prompts and acceptance before model contacts. Keep every
negative semantic verdict, including the known scope defect, separate from mechanical success.

**Gate:** the bounded native/live product loop yields useful new source-supported understanding
and directions, correction removes affected unsupported claims, and fresh-process replay with
models blocked reauthorizes exact saved results without repeated writes or inference.

### Packet 7 — Prepare a supervised company pilot

Select the actual company, authorized sources/people, languages, target phones and noise conditions.
Deploy only a source-pinned qualified runtime under the existing explicit operational authority.
Configure byte/page/duration and processing-budget limits from measured fixture/device behavior.
Extend existing accounting with the actual provider's units: audio seconds/pages/images where
relevant, model contacts, reported usage and elapsed time. Do not record audio work as free because
the existing text-token counter lacks that unit. Unknown/unfinished dispatch blocks blind retry.

Show failures at their actual stage: original saved, interpretation incomplete, or understanding
pending. Use current finite processing ownership, pauses and operator controls. Do not add an
unattended scheduler or silently reprocess old media after a model/profile update. Original-file
retention follows the company's policy; temporary owned proof resources have explicit retirement.

Pilot readiness needs actual employee/device value and access/recovery proof. Synthetic success,
an accurate transcript or a browser upload alone is not manufacturing-plant readiness.

## 5. Acceptance matrix

| Case | Required observation |
| --- | --- |
| Voice-only reply | A fact present only in the recording reaches the same inquiry and cited Ask. |
| Photo-only submission | A fact visible only in the image reaches understanding; the original opens from its citation. |
| Voice plus bill | Both parts inform one contribution; quantity, billed quantity and reported receipt remain distinct. |
| Scanned/mixed PDF | Page-level coverage is explicit; image-only information is not silently omitted. |
| Unknown event scope | Work context does not become incident identity in owner, title, answer or question. |
| Unclear number/name | The system preserves uncertainty or asks a useful clarification; no silent confident substitution. |
| Human correction/reinterpretation | Current meaning and inquiry repair, historical source remains exact, unrelated facts survive. |
| Replacement/removal | Changed or removed source support reconsiders dependent knowledge, not just indexing. |
| Retry and interruption | Lost save acknowledgment and processing restart yield one submission/publication; unknown model outcome is reconciled rather than retried blindly. |
| Access withdrawal/restoration | Original, transcript, previews, cached details and saved cited answers respect current authority; restoration needs no new inference to read saved results. |
| Phone source-view round trip | Recording/caption drafts and the original question survive source opening, navigation and recovery. |
| Injection/content authority | Printed or spoken instructions are source content and cannot grant actions, permissions or budget. |

## 6. Code and consumer inventory before editing

Inspect all active producers/consumers for the changed contract, including:

- `connectors/runtime/custody.py`, `s3.py`, raw replay/normalizer registration and byte readers.
- `connectors/slack/governed.py`, `governed_normalizer.py`, inventory/events and legacy normalizers.
- `connectors/documents.py`, existing PDF readers, `evidence/document_types.py`, document writers,
  outbox routing, projection composition and removal/reconciliation consumers.
- `app/human_goal_evidence.py`, `human_requests.py`, `capability_inquiries.py`,
  `goal_clarifications.py`, bounded workers and the company processing composition root.
- Product upload/status/original-media routes, `product/human_inquiries.py`, text reply receipts,
  native source read/provider output contracts, citations and saved-answer reauthorization.
- `web/src/api/humanReports.ts`, the question/reply API consumers, HumanQuestions,
  HumanReportComposer, draft custody, source disclosure/playback and current session isolation.
- Source/signal catalogs, migrations, public snapshots, active-path inventory, preservation
  witnesses, provider-free fakes and any live qualification runners using the affected inputs.

Proposed media type/interpretation modules belong with existing Evidence/provider/application
owners. Add only the thin interfaces and concrete adapters required by the first slice.
No existing source acquisition or PDF reader is silently superseded across unrelated connectors.

## 7. Compatibility and cleanup lifecycle

Add only necessary media metadata/work records after the core gate; keep raw bytes in existing
storage. Add versioned migrations, never rewrite historical migrations or receipts. Canonical
Evidence/SourcePosition extensions must have explicit strict decoders and current consumers.

Preserve text-only wire/digest/replay behavior, existing source identities, actor authority,
current access rechecks, human pauses, closed allowances and valid document/citation history.
Fresh media contributions use the new declared contract. Historical completed text/media reads
remain intentional versioned readers, not an accidental alternate authoring path.

As Slack media dispatch lands, retire binary-as-text handling only for the replaced supported
formats. Preserve valid text-file behavior and explicit unsupported outcomes. If temporary
compatibility adapters are necessary, the application/connector owner removes them only after
all current consumers use the new path and publication/correction/replay gates pass. Keep exact
historical readers where saved records still require them. Search all producers/consumers before
removal and update preservation mappings rather than deleting substantive assertions.

## 8. Verification and execution discipline

Each packet starts from a focused failing case and ends with its actual successful native flow,
permitted correction, authority boundaries and strict emitted consumer contract. Use existing
fixtures and proof harnesses. Expand tests only for a changed dependency or observed regression;
frontend/browser checks begin when the corresponding UI contract changes.

Before any paid/media/model/company contact, the runner itself must reject missing, failed,
stale or foreign source-bound proof before reserving allowance. Produce a concrete finite call,
time, audio/page/byte and usage profile for each proposed live run. Passing proof never grants
spend, reopens a closed ledger or resumes a human pause. No models or external/company operations
are authorized by this planning document.

Record requirement → affected paths → executed proof → remaining gaps. Keep perception fidelity,
provider-free mechanics, autonomous company understanding, device experience and production
operation as separate qualification states. Update current/journey per implementation packet;
record real architectural decisions and only human-agreed deferrals. Preserve failed fixtures,
original media and compact receipts; retire completed owned test databases after exact catalog
identity/client checks and final absence verification.

## References

- [Contextual learning plan](work-context-and-walkthroughs-20261110.md).
- [Observed semantic scope failure](../reports/state-source-support-live-20261110.md).
- [Document continuation and source reading](fyralis-v1-document-continuation-20261001.md).
- [Slack file download, authorization and event handling](https://docs.slack.dev/messaging/working-with-files/).
- [Slack file metadata and optional transcription fields](https://docs.slack.dev/reference/objects/file-object/).
- [Browser recording format detection](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/isTypeSupported_static).
- [Microphone capture and secure contexts](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).

## 2026-11-11 implementation update — upload, Slack and inquiry route

The user explicitly authorized completing this integration on the media fork. Implemented the
save-only contribution journal/upload route, finite shared worker, employee recording/file and
original controls, current Slack media acquisition/file-event retirement, native grouped intake,
targeted inquiry review and correction/cited read/replay. The existing CLI/local transcription
core is reused. [Implementation, lifecycle inventory, rerunnable gate and qualification boundaries](../reports/media-integration-20261111.md).
This closes native integration work, not the earlier live source-fidelity gate or production/pilot
qualification. No paid call, company continuation or deployment was performed for this update.

## 2026-11-11 real-model update — useful partial learning; full live proof held

The synthetic live episode now reads the mixed PDF's image-only second page correctly, along
with the bill photo and useful local speech. Exact speech spelling remains imperfect. Real
native intake and same-inquiry review add qualified company knowledge without assuming an
incident line or conflating a bill with readiness. The follow-up substantially repeats its
unresolved episode-link question. The reported-input stop closed execution at six contacts
before correction reassessment, cited Ask and live-case cold replay. No additional spending or
production readiness is inferred. [Actual outcome, bounds and open gates](../reports/media-company-quality-20261111.md).
