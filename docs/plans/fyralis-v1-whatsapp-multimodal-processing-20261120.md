# WhatsApp multimodal processing and stored-source replies — 2026-11-20

## Status and objective

Status: ordinary-media implementation and one bounded paired-number qualification are complete.
Media-backed Ask is now provider-free implemented and the paired local runtime is prepared with
finite unused allowances, deterministic fixtures and a native mock-company seed. No prepared
media-backed Product Ask or media-reader call has run; those success gates remain open until the
user sends the four test messages. Earlier text, Ogg/Opus audio, JPEG and bounded-PDF ordinary-media
messages completed the live path from external WhatsApp sender through persistent native Evidence
to confirmed reply delivery. This is a bounded mechanics result, not production or broad media-
fidelity qualification.

Make every admitted direct WhatsApp message with a supported attachment enter one durable media
processing path, whether or not its caption invokes `@ask-fyralis`. Persist the original, its typed
machine interpretation and the resulting native Evidence before preparing a reply. A normal media
message receives a deterministic reply rendered from the authorized persisted Evidence. A
media-backed Ask receives a Product Ask answer whose frozen request explicitly includes that same
Evidence. Text-only behavior remains intact.

The first supported formats are:

- recorded/uploaded audio accepted by the ported media inspector;
- PNG, JPEG and WebP images; and
- bounded PDFs, including visual/scanned pages.

Video is explicitly deferred. A real video stream must receive an actionable unsupported-format
reply and must spend no speech/vision allowance. Audio-only MP4/M4A remains eligible only when the
ported inspector proves that it contains no video stream.

## Required outcome and success criteria

The user-visible acceptance criterion is:

> I should be able to send text, audio, files (images, PDF) to the registered WhatsApp number from
> another WhatsApp number and get a reply from Fyralis. For processed media, that reply must come
> from the actual persistent storage entry created when the media is processed.

This criterion is satisfied only when all of the following are true:

1. An admitted ordinary text message still receives the existing durable Fyralis acknowledgement.
2. An admitted text-only `@ask-fyralis <question>` still completes through the existing persisted
   Product Ask request and released-answer path.
3. An admitted audio, image or PDF message without an Ask command is captured, interpreted and
   published as native Evidence; the reply is prepared only by rereading that Evidence through an
   authorized reader. An in-memory model result cannot be used directly as the reply source.
4. An admitted audio, image or PDF whose caption is `@ask-fyralis <question>` follows the same
   media path first. The Product Ask request then freezes the resulting Evidence ID in
   `context_evidence_ids`, and the final answer is persisted and reread through Product Ask before
   delivery.
5. The persisted media job links the WhatsApp source event, exact raw-object digest, media
   occurrence, interpretation digest, published Evidence IDs, optional Product Ask request ID and
   exact final reply payload.
6. Duplicate Kafka delivery, worker restart or repeated polling creates no second media
   interpretation, Evidence publication, Product Ask request or WhatsApp control delivery.
7. Current authorization is checked when the stored media Evidence is reread and again before a
   stored Ask answer is released. Revoked access produces a generic unavailable reply rather than
   leaked content.
8. Unsupported video, unsupported documents, corrupt bytes, over-limit media and unreadable media
   return actionable typed outcomes. They do not masquerade as successful processing.
9. Provider-free component and recovery proof, bounded real-model media fidelity, actual WhatsApp
   delivery and production reliability remain separately reported gates.

## Violated requirement and current evidence

Required behavior:

> Attachment presence, not `@ask-fyralis`, triggers media processing. Both ordinary WhatsApp chat
> and Ask chat must use the same persisted media occurrence, interpretation and Evidence path.

Current behavior violates that requirement:

- the TypeScript edge downloads admitted media, verifies its digest/length metadata and stores it
  under the WhatsApp object prefix;
- the Python core records the inbound event but turns media only into a metadata acknowledgement;
- `WhatsAppQuestionBridgeV1` accepts text messages only, so media captions cannot invoke Product
  Ask and media cannot become request-scoped Ask context;
- no current worker reads the stored media bytes, calls the branch media readers, publishes media
  Evidence or rereads that Evidence for a WhatsApp reply; and
- the remote branch's later human-upload/Slack contribution stack does not match the current
  connector-runtime WhatsApp custody and must not be merged wholesale.

The missing work is a durable WhatsApp adapter around the reusable media core, followed by explicit
binding to the existing Product Ask coordinator. It is not a second semantic engine or a
WhatsApp-only truth store.

## Existing affected producers, consumers and active wiring

### WhatsApp ingress and object custody

1. Baileys `messages.upsert` produces provider events.
2. Existing admission rejects groups, broadcasts, provider-authored replies and unauthorized
   senders according to installation mode.
3. The TypeScript gateway classifies text/audio/video/file, downloads media as a stream and stores
   exact bytes with SHA-256, byte count and MIME metadata.
4. The edge stages `whatsapp-gateway-inbound-v1` durably before publishing it to
   `fyralis.v1.raw.whatsapp`.
5. The Python core validates tenant/installation/generation, stores inbound metadata and currently
   chooses either a metadata acknowledgement or the text-only question bridge.

### Existing Product Ask

1. `WhatsAppQuestionBridgeV1` parses explicit text commands and owns the durable
   event-to-Product-Ask link.
2. `ProductQuestionCoordinator` constructs the transport-neutral `QuestionRequest`.
3. `QuestionAnsweringService.freeze_product_request` authorizes and freezes exact source context.
4. `PostgresProductRequests` owns idempotent submission, execution, stored answers, receipts and
   release-time reauthorization.
5. The WhatsApp question worker stores one exact reply payload before control-topic publication.

### Reusable remote-branch media core

Selectively port the reusable core introduced by the remote branch rather than merging its later
human-contribution architecture:

- `fyralis.ingestion.media`: `MediaInspection`, `MediaOccurrence`, source positions, fragments,
  unit readings, usage and `MediaInterpretation`;
- `fyralis.connectors.media`: byte inspection, standard raw-object capture and conversion of a
  validated interpretation into a native document occurrence;
- `fyralis.app.media_reading`: bounded orchestration for local speech and Codex CLI vision;
- `fyralis.providers.local_speech`: pinned offline Faster Whisper profile; and
- `fyralis.providers.codex_media`: isolated read-only Codex CLI vision transport.

Do not import the remote human inquiry, browser upload, Slack media or semantic migration stack as
part of this change. Those producers and schemas solve a different acquisition boundary.

## Chosen architecture

```text
admitted WhatsApp event
  -> durable edge inbox and exact media object
  -> raw WhatsApp Kafka envelope
  -> durable WhatsApp media job (triggered by message.media)
  -> verified WhatsApp object read
  -> standard raw/v3 custody + MediaOccurrence
  -> bounded audio/image/PDF reader
  -> persisted MediaInterpretation
  -> media_document + native Evidence publication
  -> authorized reread of the stored Evidence
       -> ordinary media: deterministic stored-reading reply
       -> @ask-fyralis caption: Product Ask with context_evidence_ids
  -> one persisted WhatsApp control reply
  -> durable edge delivery
  -> Baileys sendMessage to the original chat
```

### Routing matrix

| Inbound message | Media work | Ask work | One final reply |
| --- | --- | --- | --- |
| Ordinary text | none | none | existing durable acknowledgement |
| Text `@ask-fyralis <question>` | none | existing Product Ask | stored Ask answer/clarification |
| Audio/image/PDF, no Ask caption | always | none | authorized preview of stored media Evidence |
| Audio/image/PDF with ordinary caption | always | none | authorized preview of stored media Evidence; preserve caption separately |
| Audio/image/PDF with `@ask-fyralis <question>` caption | always, first | after Evidence publication | stored Product Ask result grounded in that Evidence |
| Bare `@ask-fyralis` caption plus media | always | no model call | stored media preview plus deterministic Ask usage guidance |
| Video/unsupported/corrupt/over-limit media | terminal typed rejection | none | actionable unsupported/unavailable reply |

Do not infer Ask intent from speech, OCR or visible words inside an attachment. Only the explicit
caption command invokes Product Ask. This keeps ordinary media ingestion independent of Q&A and
prevents source content from granting execution authority.

## Data ownership and durable contracts

### 1. Preserve the existing inbound contract

Keep `whatsapp-gateway-inbound-v1` and the existing TypeScript object custody. Its `media` object is
the acquisition receipt; its optional `caption` is authored message context. Do not make the edge
run speech, OCR, PDF rendering, Product Ask or semantic publication.

The current WhatsApp object prefix is not accepted by `S3RawObjectStore`, which intentionally
accepts only standard `raw/v1..v3` keys. Add a narrow WhatsApp object reader that:

- reads only the object key bound to the durably stored inbound event;
- verifies object metadata, length and SHA-256 against the envelope;
- rejects tenant/installation/generation/source-event mismatch; and
- passes the verified bytes to the ported `capture_media`, which writes the supported original to
  standard immutable `raw/v3/<digest>` custody.

This bounded duplicate of supported originals is deliberate: the edge object remains provider
acquisition evidence while `raw/v3` remains the native media/Evidence byte authority. No dual-read
compatibility layer remains after successful capture.

### 2. Add one WhatsApp media-job record

Add an additive connector-runtime migration after current migration 053. Use a table keyed by
tenant, installation, generation and source event ID. Store:

- stable media job ID and exact inbound/media body digest;
- authenticated principal ID and required compartments used for publication;
- WhatsApp object key, byte digest, byte count and declared MIME;
- serialized validated `MediaOccurrence` and its digest;
- interpretation profile/digest, usage and exact serialized `MediaInterpretation`;
- state: `received`, `captured`, `interpreted`, `published`, `ask_submitted`, `reply_prepared`,
  `reply_published` or `terminal_failed`;
- published Evidence IDs;
- optional Product Ask request ID;
- exact versioned reply payload and Kafka publication receipt; and
- bounded redacted failure category and whether provider usage may have occurred.

The table is the connector workflow journal, not a replacement Evidence store. Raw bytes stay in
object storage, the interpretation remains a fallible derivative, native Evidence remains the
source read by product behavior, and `semantic_runs.product_ask_requests` remains the Ask/model
authority.

Do not create a second generic queue. Claim recoverable rows from this table with leases/advisory
ownership outside the raw Kafka transaction.

### 3. Installation principal and authorization

Media processing applies to every message already admitted by the gateway policy; it is not gated
by `WhatsAppQuestionBridgeV1.accepts`. Publication still requires a server-owned installation
principal and compartments. Add an explicit media principal configuration, validated to the same
tenant as the installation. For the first restricted-number qualification it may be the existing
WhatsApp Ask principal, but processing and Ask enablement remain separate configuration decisions.

Do not infer a Fyralis Person, speaker, author or business-event subject from a phone number,
uploader, caption, voice or image. Retain the authenticated sender locator and provider message ID
as provenance only.

### 4. Caption provenance

Preserve captions exactly in inbound custody. Parse the explicit Ask command from the caption
before media inference, but never include the caption, expected answer or company State in the
vision/speech perception prompt. This prevents a caption from laundering an answer into the
machine reading.

An ordinary caption may be published later as a separate human-authored sibling only when the
configured principal legitimately supplies that authorship. It must not be merged into the
machine-derived media document or treated as independent corroboration. Caption publication is not
required for the first media-processing success gate.

## Processing and publication behavior

### 1. Admit every supported attachment before command routing

Refactor the Python core decision in this order:

1. durably prepare the inbound event as today;
2. if `message.media` exists, create/recover the media job regardless of caption;
3. record any exact caption command disposition on that job;
4. commit the raw Kafka record after the job or terminal deterministic rejection is durable; and
5. let the media worker perform capture, inference, Evidence publication and reply preparation.

Text-only events retain the current acknowledgement/question behavior. Media events no longer emit
the old immediate metadata acknowledgement because the edge currently permits one control delivery
per source event. Their one reply is produced after processing reaches a durable terminal state.

### 2. Port and preserve the bounded media contract

Retain the branch limits unless a separately evidenced requirement changes them:

- maximum 12,000,000 bytes per supported media original;
- maximum 180 seconds for audio;
- maximum eight PDF pages;
- image and total rendered-PDF pixel ceilings from the ported core;
- whole-original positions for audio/images and exact page positions for PDFs;
- typed `complete`, `limited`, `unreadable` and `empty` coverage; and
- no invented speaker identity, timestamps, bounding boxes, event scope, quantities or unreadable
  content.

Audio uses the pinned offline Faster Whisper model on CPU/int8 with model weights prepared before
runtime; runtime downloads are forbidden. Images/PDF pages use the signed-in Codex CLI vision
transport with tools, shell, MCP, plugins and web disabled, read-only isolation and a strict output
schema. A contacted vision call may have spent usage even when parsing fails, so invalid output is
recorded and is never blindly retried.

### 3. Publish through native Evidence

After interpretation validation:

1. persist the exact interpretation before semantic publication;
2. call the ported `media_document` adapter to create machine-labelled source sections;
3. use the existing document normalization/writer and Evidence path, preserving the original media
   source locator, page/whole position, limitations, interpretation/profile digest and access;
4. record every resulting Evidence ID on the media job atomically with publication completion; and
5. on recovery, verify/reuse the exact existing revision rather than issuing a second interpretation
   or Evidence revision.

Media interpretation supplies source readings only. It does not directly issue canonical company
State, decide whether a bill was paid, infer an incident cause or claim independent corroboration.

### 4. Prepare ordinary-media replies from storage

Add a deterministic stored-media reply renderer. It accepts only an authorized native Evidence
read plus the media job's persisted Evidence IDs. It emits a bounded reply containing:

- the processed kind/title;
- persisted readable fragments in source order, bounded for WhatsApp delivery;
- page labels for PDFs;
- stored coverage and limitations; and
- an explicit unavailable/unreadable explanation when no readable fragment was published.

The renderer must not accept `MediaInterpretation` or provider output directly. The worker first
publishes, then rereads Evidence through current authorization, then renders and persists the exact
control payload. A test must mutate/discard the in-memory interpretation after publication and show
that the reply remains identical to the stored Evidence read.

### 5. Bind media-backed Ask to the same Evidence

Extend `ProductQuestionCoordinator.request` with an optional tuple of `context_evidence_ids`,
defaulting to empty so existing HTTP and text-only WhatsApp callers remain exact. The answering
service already validates and freezes this field.

For a valid Ask caption, the media worker must:

1. wait for Evidence publication;
2. authorize/reread every persisted media Evidence ID;
3. construct the deterministic request ID `whatsapp-ask:<event_id>` and a body digest that includes
   the normalized question plus ordered Evidence IDs;
4. submit Product Ask with those IDs in `QuestionRequest.context_evidence_ids`;
5. run/recover through the existing Product Ask journal and call allowance;
6. reread the stored answer through the existing release-time authorization path; and
7. persist one exact final WhatsApp reply.

If media capture, interpretation or publication fails, do not silently ask the caption as a
text-only question. Return an actionable media failure so the user can resend a supported original
or submit a deliberate text-only Ask.

## Reply and correction contracts

Add `whatsapp-gateway-media-reply-v1` or extend the existing final-reply discriminated union with a
media-specific typed variant. It contains source event/job identity, reply kind, persisted Evidence
IDs, optional Product Ask request ID and exact bounded reply text. The TypeScript edge must validate
the schema, source-match it against its durable inbound record and retain the existing
pending/sending/sent/ambiguous delivery fence.

One source event produces at most one control delivery:

- normal media: stored-reading reply;
- media-backed Ask: final stored Ask answer/clarification;
- terminal failure: actionable media failure; and
- bare Ask caption with successfully processed media: stored-reading reply plus deterministic usage
  guidance in the same payload.

An original mistaken request must be correctable through the native boundary:

- unsupported/corrupt/over-limit replies identify the accepted formats and limits;
- the user can resend a corrected attachment as a new source event;
- the corrected event produces a new media job and can complete normally;
- a duplicate of the original event remains the same terminal job; and
- no correction weakens authorization, byte verification, publication rejection or ambiguous-send
  controls.

Replacing semantic meaning in an already processed original is outside this first slice. Preserve
the original interpretation and Evidence as historical evidence; later correction/reprocessing
must be a new linked revision, never an overwrite.

## Runtime composition and budgets

Wire the media worker into the current Python WhatsApp runtime rather than creating a second
gateway runner. Add explicit environment/configuration for:

- media processing enabled;
- media principal ID and compartments;
- WhatsApp object reader bucket/prefix access;
- raw media object store;
- pinned local speech model path/profile;
- Codex CLI visual model/profile and finite media-call allowance; and
- worker lease/batch limits.

The text Product Ask allowance and visual media allowance require independent durable ledgers even
if both use the signed-in Codex CLI. Audio is local but still records duration and processor usage.
No implementation step may increase an existing allowance, make a paid call or resume a paused run.
A real-model or real-number qualification requires separate explicit authorization and a named
finite budget.

## Dependency-ordered implementation packets

### Packet 0 — Selectively port the media core

Port the contracts, inspector/capture adapter, media-to-document adapter, CLI vision reader and
local speech transport from the remote branch. Reconcile them against current foundation,
Evidence, raw-store and provider interfaces without importing unrelated human inquiry/Slack code.

**Gate:** focused branch media tests pass on the current branch; supported fixtures are admitted,
video/unsupported formats are rejected before provider dispatch, and all byte/page/duration limits
remain executable.

### Packet 1 — Add durable WhatsApp media admission and custody

Add the media-job migration/store, verified WhatsApp object reader, standard raw/v3 capture and
event-independent worker claim/recovery. Change the core so every admitted media event creates this
job before command routing.

**Gate:** audio/image/PDF raw envelopes durably create one job and one standard occurrence; corrupt,
foreign and mismatched objects fail before inference; duplicate delivery and restart do not create
another occurrence.

### Packet 2 — Interpret and publish native Evidence

Run local speech or CLI vision outside database/Kafka transactions, persist exact interpretations,
convert them to media documents and publish through current Evidence writers. Reconcile crash
points before inference, after contacted inference, after interpretation persistence and after
Evidence publication.

**Gate:** each supported fixture produces position-linked, limitation-preserving Evidence once.
An invalid contacted visual response is not automatically retried. Recovery reuses the recorded
interpretation/Evidence.

### Packet 3 — Return stored-media replies

Add the authorized Evidence reread and deterministic reply renderer, typed media control payload
and edge decoder/delivery support. Supersede immediate metadata acknowledgements only for media
events.

**Gate:** a normal audio/image/PDF reply is byte-for-byte derived from the persisted authorized
Evidence read; no provider result is available to the renderer. Access loss, unreadable content,
oversized output, duplicate control publication and ambiguous Baileys send retain safe behavior.

### Packet 4 — Add media-backed Product Ask

Expose `context_evidence_ids` through `ProductQuestionCoordinator`, parse Ask captions without
feeding them to perception, and submit Ask only after media Evidence exists. Reuse the existing
question journal, call ledger, released answer and control outbox.

**Gate:** a fact present only in the attachment, absent from the caption and other company context,
is answered and cited through the exact persisted media Evidence ID. Text-only Ask remains
unchanged. Media failure causes no text-only fallback call.

### Packet 5 — Complete actual WhatsApp qualification

After provider-free gates pass and the user separately authorizes the bounded live run, send from a
second allowlisted WhatsApp number to the registered number:

1. ordinary text;
2. text-only Ask;
3. an audio note without Ask;
4. an image without Ask;
5. a PDF without Ask;
6. audio/image/PDF with an Ask caption; and
7. one unsupported video control.

For each supported media event, inspect the durable chain before accepting the visible reply:

```text
edge inbound event
  = media job source event
  = verified object digest
  = MediaOccurrence digest
  = MediaInterpretation occurrence/profile digest
  = published Evidence ID(s)
  = authorized reply source
  = optional Product Ask context Evidence ID(s)
  = exact persisted control payload
  = confirmed provider delivery receipt
```

**Gate:** all requested text/audio/image/PDF cases receive the intended Fyralis reply, and every
media reply proves the exact persistent source chain above. The video control receives an
unsupported reply and spends zero media/Ask calls.

## Scoped verification inventory

### Component checks

- media inspector format, video-stream rejection and all byte/page/duration limits;
- WhatsApp object reader metadata/digest/source binding;
- media occurrence, interpretation and media-document contract round trips;
- caption command parsing for normal, Ask, bare and malformed captions;
- stored-Evidence reply renderer, output bound and limitations;
- coordinator propagation of `context_evidence_ids`; and
- TypeScript media-reply decoding/source matching.

### PostgreSQL and recovery checks

- migration application, RLS/tenant isolation and exact replay;
- job idempotency across duplicate raw delivery;
- leases/recovery at every named processing boundary;
- one interpretation/Evidence publication per source revision;
- one Product Ask request for media-backed Ask;
- one control payload and one edge delivery row per source event;
- current-access revocation between publication and reply/answer release; and
- correction by a new supported attachment after a rejected original.

### Provider-free end-to-end checks

Use scripted speech/vision adapters and the actual object/PostgreSQL/Kafka boundaries to prove
normal media and media-backed Ask. The Ask fixture must place the answer only in the attachment and
must assert that the request snapshot contains the exact persisted media Evidence ID.

### Bounded live checks

Real local speech/CLI fidelity and actual WhatsApp delivery are distinct gates. A successful
synthetic provider-free run proves mechanics, not source-reading quality. A successful real CLI
reading proves bounded media fidelity, not provider delivery. One actual WhatsApp exchange proves
that exchange only, not production failure incidence, HA, monitoring or retention.

Do not run unrelated frontend, browser, connector or broad test suites. Expand verification only
when a changed shared boundary or observed regression identifies the dependency.

## Significant-change lifecycle accounting

### Add

- selectively ported media contracts, inspector/capture, readers and providers;
- one WhatsApp media-job migration/store and worker path;
- one verified WhatsApp-object reader;
- one stored-Evidence reply renderer;
- one typed media final-reply contract;
- media principal and bounded processor configuration; and
- focused component, PostgreSQL, Kafka, recovery and bounded live proof artifacts.

### Modify

- Python WhatsApp core routing so media admission precedes command routing;
- runtime composition/runner to host the media worker;
- Product Question coordinator to accept existing `context_evidence_ids`;
- TypeScript control union to deliver typed media replies; and
- operator/runbook documentation for formats, limits, weights, CLI authentication and budgets.

### Supersede

- immediate metadata-only acknowledgements for admitted media events; and
- the assumption that only text messages can participate in WhatsApp Product Ask.

### Retire/delete

- no historical migrations, raw objects, acknowledgements, question rows, receipts or failed proof
  bundles;
- no active text path; and
- no remote-branch human/Slack compatibility path, because it is never introduced.

After all active producers and consumers use the media job, delete any implementation-only draft
adapter that bypasses native Evidence or renders directly from provider output before merge. There
must not be two media reply architectures.

### Preserve deliberately

- `whatsapp-gateway-inbound-v1`, raw/control/DLQ topics and exact edge media objects;
- encrypted Baileys session custody and current admission policy;
- ordinary text acknowledgements and text-only Product Ask behavior;
- existing Product Ask journal, answer rendering, authorization and call budgets;
- standard raw object, document normalization, Evidence and source-reading authorities;
- provider-send ambiguity controls and historical migrations/receipts; and
- the remote branch and its proof artifacts as historical evidence.

### Explicitly deferred

- real video processing and frame/audio decomposition;
- DOCX, spreadsheets and arbitrary document formats;
- group/broadcast/Status media;
- inferring Ask intent from attachment contents;
- general sender-to-principal administration beyond configured installation authority;
- multi-turn WhatsApp conversation memory;
- human correction/reprocessing UI for an existing media interpretation;
- proactive messages and multiple progress replies; and
- production HA, monitoring, retention and broad failure-incidence qualification.

The video deferral owner is the multimodal ingestion maintainer. Its cleanup/entry gate is a
separate accepted plan defining bounded frame selection, audio extraction, temporal provenance,
processor budgets and actual video fixtures. Until that gate is implemented, video remains an
explicit terminal unsupported outcome rather than a parked or falsely processed event.

## Documentation closeout requirements

Implementation closeout must report requirement -> affected paths -> executed proof -> remaining
gaps, separating component, provider-free, live-model, actual WhatsApp and production claims.
Update the current-position and dated history in `journey.md`; update `decisions.md` if the accepted
architecture changes; update `todo.md` when the video or other explicit deferrals change; and add a
reusable lesson only if implementation produces one. Preserve this plan as the scope contract and
append links to versioned proof reports rather than rewriting historical evidence.
