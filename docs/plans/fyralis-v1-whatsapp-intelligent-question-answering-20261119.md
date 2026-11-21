# WhatsApp intelligent question answering — 2026-11-19

## Status and objective

Status: provider-free implementation, local activation and one bounded real-number known-answer
exchange are complete in the managed worktree. The paired gateway runs in restricted `bot` mode
for one E.164 allowlisted sender, and the question worker uses the OS user's signed-in Codex CLI
session with a four-call durable allowance; no `OPENAI_API_KEY` is read. The F-77 command completed
with one Product Ask, one physical model call and one confirmed WhatsApp send. Clarification/
correction behavior and broader live/production reliability remain unqualified.

Turn an admitted direct WhatsApp text message beginning with the explicit `@ask-fyralis` command
into one existing Fyralis Product Ask question and return the resulting trusted answer,
clarification or safe failure to the originating chat. Reuse the current
`QuestionAnsweringService`, `PostgresProductRequests`, State/Evidence retrieval, canonical
citations, frozen snapshots, final access reauthorization, model/call budgets and provider-send
ambiguity controls. Do not create a second question-answering engine or a chat-specific truth store.

The first executable core is one self-contained text question followed by one final WhatsApp reply.
Voice, image, video and document understanding, proactive messages, groups, persistent conversation
memory and general multi-user IAM remain outside this change.

## Violated requirement and current evidence

Required behavior:

> An admitted WhatsApp sender can submit `@ask-fyralis <self-contained company question>` and
> receive Fyralis's authorized, grounded answer or actionable clarification through the same
> WhatsApp chat, with duplicate delivery, restart, access-revocation and provider-send ambiguity
> handled durably. Ordinary text without the command never enters Product Ask or spends a model
> allowance.

Current behavior stops before that boundary:

- Baileys captures admitted direct text/media and publishes `whatsapp-gateway-inbound-v1` on
  `fyralis.v1.raw.whatsapp`.
- The Python WhatsApp core validates the installation, stores inbound metadata and produces only a
  metadata acknowledgement.
- The TypeScript gateway consumes `fyralis.v1.control.whatsapp` and sends `reply_text` through
  Baileys, with durable custody work currently being strengthened on this branch.
- Product Ask independently authenticates a `PrincipalContext`, freezes a Question snapshot,
  journals the request in `semantic_runs.product_ask_requests`, reuses a stored answer or asks the
  native answering service, reauthorizes reads and returns `GroundedAnswer.rendered_text`.
- No active WhatsApp producer or consumer constructs a `QuestionRequest`, submits a Product Ask
  request, reads a released answer or publishes that answer to the WhatsApp control topic.

The missing component is therefore a durable transport adapter between the two existing systems,
not a new model prompt, retrieval stack, answer schema or semantic loop.

## Scope and safety boundary

### Included

- admitted direct **text** messages only;
- an exact leading `@ask-fyralis` command as the only Q&A trigger;
- one configured existing Fyralis principal for the installation, with the existing restricted
  sender allowlist used for the first pilot;
- ordinary read-only Product Ask questions with stored-answer reuse, clarification and synthesis;
- exact existing answer text, trusted coverage wording and canonical citation labels;
- durable submission, execution discovery, answer outbox, Kafka publication and provider delivery;
- safe user-visible failures and a corrected, self-contained follow-up question;
- provider-free integration proof followed by a separately authorized bounded live run.

The principal is server-owned installation configuration and has no CEO-specific semantics. This
plan deliberately does not build a general WhatsApp user directory or account system. Until a
separate sender-to-principal authority exists, intelligent Q&A must run only with the existing
restricted allowlist mode; open `company` admission continues its metadata-only behavior.

### Excluded

- transcription, OCR, vision, document extraction or using captions as questions;
- automatic ingestion of WhatsApp messages as Evidence or company truth;
- reports, corrections to company facts, Goal actions, Work execution or command confirmation;
- ambient multi-turn context, pronoun resolution from prior WhatsApp turns or chat-history model
  input;
- multiple replies such as “thinking…” followed by an answer;
- groups, broadcasts, newsletters, Status, outbound campaigns or proactive notifications;
- public source links, raw private source locators or a new browser deep-link service;
- new model providers, prompt versions, token/call ceilings, allowance resets or paid calls;
- claims that admitted State/Evidence has complete MCP history or operational near-live coverage.

The answer can only be as complete and current as the authorized State/Evidence already available
to Product Ask. The separate MCP history/near-live investigation and its bounded source gaps remain
unchanged.

## Existing affected producers, consumers and active wiring

### WhatsApp ingress and egress

1. Baileys `messages.upsert` is the provider event producer.
2. Admission rejects unsupported address families and gateway-authored replies; restricted mode
   applies the configured sender allowlist.
3. The TypeScript edge creates a deterministic installation-scoped event ID, completes object
   custody for media, durably stages the provider event and publishes the raw envelope to Kafka.
4. The Python WhatsApp core consumes the raw topic, validates the exact tenant/installation/
   generation and records inbound metadata.
5. The Python core currently produces `whatsapp-gateway-acknowledgement-v1` on the control topic.
6. The TypeScript edge durably accepts the control payload, calls Baileys `sendMessage`, records the
   provider message ID on success and preserves an ambiguous send without automatic retry.

### Product question answering

1. `ProductAskHttpApp` currently parses the web request and constructs the plain-product
   `QuestionRequest`.
2. `QuestionAnsweringService.freeze_product_request` freezes the authorized retrieval snapshot.
3. `PostgresProductRequests.submit` owns idempotent request admission by request/body/principal
   digest.
4. `PostgresProductRequests.run` owns stored-answer lookup, subject clarification, native synthesis,
   release receipt persistence, failure state and advisory-lock recovery.
5. `PostgresProductRequests.answer` reauthorizes a completed answer before it is shown again.
6. `GroundedAnswer.rendered_text` owns the trusted rendered answer, citation labels and coverage
   statement. WhatsApp must not ask another model to paraphrase it.

### Active branch dependency

The checkout currently contains an unfinished durable WhatsApp custody refactor: encrypted Baileys
session custody, edge inbox/outbox leasing and durable send receipts are being introduced while the
old entrypoint is removed. Implementation of intelligent replies must begin from one green,
reviewed post-refactor gateway baseline. Do not implement Q&A simultaneously against both the old
file-backed and new PostgreSQL custody architectures.

## Chosen architecture

```text
WhatsApp direct text
  -> Baileys admission and durable edge inbox
  -> fyralis.v1.raw.whatsapp
  -> exact leading @ask-fyralis command admission
  -> WhatsApp question bridge records event
  -> transport-neutral Product Question coordinator
  -> frozen QuestionRequest + semantic_runs.product_ask_requests
  -> existing stored-answer / clarification / grounded synthesis path
  -> final access reauthorization
  -> deterministic WhatsApp reply outbox
  -> fyralis.v1.control.whatsapp
  -> durable edge delivery
  -> Baileys sendMessage to original chat
```

### 1. Admit Q&A only through an explicit leading command

Use `@ask-fyralis` as a transport command, not as part of the semantic question. The parser applies
these deterministic rules before Product Ask submission:

- ignore leading Unicode whitespace, then require ASCII case-insensitive `@ask-fyralis` as the
  first token;
- require at least one whitespace character after the token and a nonblank suffix;
- accept the suffix only when it is at most the existing 4,000-character Product Ask limit;
- preserve the exact original inbound text in WhatsApp custody, but submit only the suffix as
  `QuestionRequest.question` and include both representations in the deterministic body digest;
- do not activate Q&A for a mention later in a sentence, quoted text, a question mark, a greeting,
  an acknowledgement or any other inferred linguistic intent;
- return a deterministic usage reply for a bare/empty command and spend zero Product Ask/model
  calls; and
- keep all other non-command text outside Product Ask. Its existing non-Q&A handling remains a
  separate transport policy and must not be relabelled as an intelligent response.

Examples:

| Inbound text | Q&A behavior |
| --- | --- |
| `@ask-fyralis What is blocking the Atlas launch?` | submit `What is blocking the Atlas launch?` |
| `  @ASK-FYRALIS\nWhat changed this week?` | submit `What changed this week?` |
| `@ask-fyralis` | deterministic usage reply; no Ask/model call |
| `hello`, `understood`, `thanks` | no Q&A submission |
| `Can someone ask @ask-fyralis later?` | no Q&A submission |
| `@ask-fyralis hello` | explicit Q&A submission; Product Ask may clarify or abstain |

The explicit command proves user intent to invoke Fyralis; it does not prove the suffix is
grammatically a question. Do not add a second classifier or heuristic question detector. Product
Ask remains responsible for clarification, abstention and grounded answering after explicit
admission.

### 2. Extract one transport-neutral Product Question coordinator

Move only the existing plain-question preparation/submission behavior out of
`ProductAskHttpApp` into a small product-layer coordinator shared by HTTP and WhatsApp. It accepts a
trusted `PrincipalContext`, exact user question, stable request ID and optional existing Product Ask
context fields; it constructs the same `QuestionRequest`, freezes the same snapshot, submits through
`PostgresProductRequests`, runs or reads the request and returns the existing `GroundedAnswer`.

The web adapter keeps navigation, visual queries, actions, Work and conversational-report behavior.
The coordinator does not own HTTP headers, Kafka, WhatsApp identifiers or Baileys. This prevents two
different Product Ask configurations or prompt versions from emerging.

Do not call the `/ask` HTTP endpoint internally. Internal HTTP would duplicate authentication,
introduce polling/session behavior into the worker and make recovery depend on another transport.

### 3. Add a durable WhatsApp question link and reply outbox

Add one additive connector-runtime record keyed by tenant, installation, generation and inbound
`event_id`. It stores:

- the deterministic Product Ask request ID (`whatsapp-ask:<event_id>`);
- the digest of the exact normalized question and configured principal;
- a minimal state: `received`, `ask_submitted`, `reply_prepared`, `reply_published` or
  `terminal_failed`;
- the exact versioned reply payload once prepared; and
- the control-topic partition/offset once publication is confirmed.

It does not copy the answer receipt, source contents or model transcript. Those remain owned by
`semantic_runs.product_ask_requests` and the existing semantic journal. It does not claim provider
delivery; the edge delivery table remains the authority for `pending`, `sending`, `sent` and
`ambiguous`.

Persist the link row before Product Ask submission. Submission then uses the deterministic request
ID and body digest. A crash at either boundary is recovered by reclaiming the link row and repeating
the same idempotent submission. Commit the raw Kafka offset only after the link is durable and the
request is either durably submitted or has a terminal non-question disposition.

### 4. Introduce a versioned final-reply control contract

Keep `whatsapp-gateway-acknowledgement-v1` for phase-one media acknowledgements and historical
receipts. Add `whatsapp-gateway-reply-v1` for a final text-question result. Its trusted fields are:

- deterministic reply ID and source event ID;
- tenant, installation and generation;
- original provider message ID and chat JID;
- Product Ask request ID;
- reply kind: `answer`, `clarification` or `unavailable`;
- exact bounded `reply_text`; and
- production timestamp.

Both contracts may share the existing control topic, but the decoder must discriminate by
`schema_version` and reject unknown or mixed payloads. One inbound event produces at most one
control reply in this version: media retains its metadata acknowledgement; admitted Q&A text gets a
final intelligent reply instead of the metadata acknowledgement.

The edge custody implementation must treat acknowledgement and final-reply payloads as typed
control deliveries while retaining the exact payload digest, source event match, send-state fence
and provider message ID. Historical acknowledgement rows and migration 050 remain immutable.

### 5. Run answering outside the raw Kafka consumer transaction

The raw consumer must not hold a Kafka delivery open for a model call. After durable submission, a
worker discovers linked requests in `ask_submitted`, invokes the existing
`PostgresProductRequests.run` path and observes the durable terminal status. Existing advisory locks
and native semantic journals remain the model-attempt authority.

For `completed`, the worker calls the existing authorized answer reader immediately before reply
preparation. Access loss or changed source authority therefore prevents stale private text from
entering the outbox. For `failed`, it prepares one generic `unavailable` response without exposing
exception names, source content, credentials or model output. Pending/running work remains
recoverable after process restart.

### 6. Render without another intelligence step

- `answer_origin == "clarification"` becomes reply kind `clarification`.
- Every other successfully reauthorized answer becomes reply kind `answer`.
- Use `GroundedAnswer.rendered_text` byte-for-byte apart from deterministic WhatsApp-safe newline
  normalization; preserve trusted citation labels and coverage wording.
- Never include raw `source_locator` values or create public URLs from them.
- Enforce the existing 8,192-character control boundary. Do not silently truncate or remove
  citations. If the complete trusted rendering exceeds the boundary, retain the answer in Product
  Ask and send an actionable `unavailable` reply asking for a narrower question. Multi-message
  answer chunking is not part of the smallest core.

No immediate “thinking” message is sent. This preserves one durable outbound message per inbound
event and avoids changing the provider ambiguity model before the core path is proven.

### 7. Correction behavior

A clarification reply must state the missing subject, time range or source distinction already
identified by Product Ask. The user corrects the request by sending a new, self-contained WhatsApp
message. That message receives a new provider/event/request identity and traverses the normal path.

The proof must preserve the original clarification and show the corrected request completing with a
grounded answer. The adapter must not silently merge prior WhatsApp text into the new question or
invent conversation memory.

### 8. Seed one authored company fixture without preparing cached answers

Use one disposable, migrated database to build a coherent fictional company before exercising the
WhatsApp bridge. The fixture exists to prove that transport wiring and Product Ask can consume
already-admitted company knowledge without spending model calls to prepare it. It is not evidence
that ingestion, assimilation, live-model quality or production operation is complete.

Populate the fixture through the existing native writers rather than ad hoc SQL inserts:

- `EvidenceLedger` for source descriptors, source items, Evidence items and append receipts;
- `ObjectRegistry` for company Objects and authorized Evidence-to-Object bindings;
- `PostgresObjectLocalStateStore.apply_effects` for current object-local State entries and their
  complete Evidence support edges; and
- `PostgresRunJournal.begin_or_load` where the native State writer requires an assimilation scope
  and provenance record.

The last item may create provider-free `ASSIMILATE` journal rows while constructing the fixture.
Those rows are setup provenance, not model Think calls. Fixture preparation must assert zero
semantic-provider calls and must run once per isolated scenario rather than before every question.
Do not bypass these native boundaries merely to make the database appear to contain no setup runs;
direct inserts can omit versions, digests, access scope, lineage and citation closure.

Seed business facts and their support, not a Product Ask result. In particular:

- do not pre-populate `semantic_runs.product_ask_requests`, QUESTION runs, attempts, searches,
  release receipts or rendered answers;
- do not make a State entry's `dimension` the exact normalized question that the WhatsApp test will
  send, because exact current-question State is a stored answer and correctly returns with zero
  semantic calls;
- instead use fact-oriented dimensions such as `release readiness`, `supplier receipt status` or
  `rollback ownership`, with grounded statements and accessible Evidence; and
- make the test question a small synthesis over those facts, using exact company/object/source
  terms so the complete answer support is present in the initial frozen context without a search.

For example, seed `F-77 release readiness` and `F-77 test-report status`, then send
`@ask-fyralis What is blocking the F-77 release?`. The prefix is removed by the transport parser;
the suffix becomes the single Product Ask question.

Treat these as separate accounting assertions:

1. **One question semantic run:** the admitted WhatsApp event creates exactly one new
   `RunMode.QUESTION` run and one Product Ask request.
2. **One provider call in the controlled proof:** a scripted provider returns a valid cited answer
   on its first turn, with zero searches, protocol corrections and semantic repairs.

A semantic run is not generally the same as one physical model call. Current Product Ask policy
permits one search round, one protocol correction and one semantic repair. The provider-free test
can deterministically prove one first-turn call because its complete context and response are
controlled. A separately authorized live-model run may target and measure one call, but must not
claim that one call is guaranteed. Do not disable search or repair in production merely to satisfy
this measurement.

The complete fixture-backed proof is:

1. apply migrations to a disposable database and seed the authored company through native stores;
2. assert seed preparation made zero provider calls;
3. record baseline Product Ask and semantic-run identities/counts;
4. publish one admitted `@ask-fyralis <question>` WhatsApp event;
5. observe one durable Product Ask request, one new QUESTION run and one first-turn provider call;
6. assert zero searches, a released answer with valid canonical citations and no canonical company
   truth mutation during the question;
7. observe one exact final WhatsApp reply through the control and edge delivery boundaries; and
8. redeliver the identical provider/Kafka event and prove no additional request, run, provider call
   or reply is created.

Keep the initial fixture bounded to the smallest company story that supports the chosen questions.
Do not seed legacy Memory, question-index embeddings, Goals, Work or capabilities unless a concrete
test question requires that active read path. Add each later dataset only with a named consumer and
an assertion showing why Evidence/Object/State alone is insufficient.

## Failure and recovery invariants

- **Duplicate provider/Kafka event:** same event and body resolve to the same link/request/reply;
  differing bytes under the same identity fail closed.
- **Non-command text:** no Product Ask row, semantic run or model call is created.
- **Bare or oversized command:** deterministic actionable reply, with no semantic run or model call.
- **Crash before Product Ask submission:** durable `received` link is reclaimed and submitted.
- **Crash after submission:** deterministic request/body/principal digests return the same request;
  no second semantic run is invented.
- **Crash during answering:** existing Product Ask and semantic journal recovery rules apply.
- **Crash after answer but before reply publication:** exact stored reply payload is republished once
  through the confirmed Kafka outbox boundary.
- **Access revoked before preparation:** authorized answer read fails and only the generic
  unavailable reply is prepared.
- **Provider send succeeds ambiguously:** edge marks the send ambiguous and never blindly retries.
- **Model or retrieval failure:** durable Product Ask failure remains inspectable server-side; the
  user receives no internal diagnostic.
- **Worker redelivery of a terminal failure:** it does not spend another model call. A genuinely new
  user message is required for another attempt.
- **Budget exhaustion:** preserve the existing ledger and failure; do not reset or enlarge it for
  WhatsApp.

## Work packages

### WQ-0 — Establish the gateway baseline

- Finish and review the active durable-custody replacement.
- Restore one runnable TypeScript entrypoint and prove text intake, control delivery, restart and
  ambiguous-send behavior without Q&A.
- Freeze the exact migrations/contracts that the bridge will consume.

Exit gate: one provider-free/local phase-one message completes through durable custody on the final
baseline; there is no old file-backed active wiring left except explicit one-time migration input.

### WQ-1 — Shared Product Question coordinator

- Add the deterministic leading-command parser and zero-call usage/non-command outcomes.
- Inventory every plain-question producer in `ProductAskHttpApp` and move only shared construction,
  freeze, submit, run/read and response admission into the coordinator.
- Keep web-only modes and effects in the HTTP adapter.
- Prove HTTP requests retain identical request config, answer bytes, citations, recovery and error
  behavior.

Exit gate: web Product Ask and a provider-free non-HTTP caller produce the same durable request and
released answer for the same principal/question/request ID; greetings, acknowledgements, embedded
mentions and malformed commands create no Product Ask request.

### WQ-2 — WhatsApp link, reply contract and outbox

- Add the additive connector-runtime migration and RLS policy.
- Add Python and TypeScript reply contracts with exact cross-language fixtures.
- Extend control delivery custody without weakening acknowledgement compatibility or provider-send
  ambiguity.

Exit gate: duplicate submission/publication, mismatched event/chat/installation and unknown schema
cases fail deterministically; historical acknowledgement fixtures still decode and deliver.

### WQ-3 — Question bridge worker

- Compose the existing Fyralis runtime/model configuration once for the configured tenant and
  principal.
- Add one native, provider-free authored company fixture containing only the Evidence, Objects,
  bindings and current State needed by the qualification questions; do not seed an exact stored
  answer or Product Ask journal output.
- Route admitted allowlisted text into the coordinator; route media and non-Q&A modes through their
  existing metadata-only path.
- Add durable discovery of submitted work and final reply projection.
- Add shutdown, lease and restart behavior without holding Kafka work during inference.

Exit gate: fixture preparation makes zero provider calls; one seeded provider-free company question
traverses raw Kafka, one new Product Ask request, one new QUESTION run, one first-turn provider
call, final reauthorization and the control topic with zero searches and zero canonical company
writes. Identical event replay adds no request, run, provider call or reply.

### WQ-4 — Actual edge delivery and correction proof

- Deliver the versioned final reply to the original chat through the durable edge sender.
- Exercise original ambiguous question → actionable clarification → explicit corrected question →
  cited answer.
- Exercise access denial, duplicate raw delivery, answer-worker restart, reply-publication restart
  and ambiguous provider send.

Exit gate: every known affected boundary has an executable proof; no test relies only on rejection
where successful correction is required.

### WQ-5 — Bounded live qualification

Only after provider-free gates pass, obtain explicit authorization for a small real-number run and
an unchanged finite model-call allowance. Send one known-answer text question and one clarification/
correction pair. Capture raw/control Kafka positions, Product Ask request/release receipt, citations,
provider message IDs, exact call usage and canonical row counts.

This proves one bounded installation and question set, not answer quality generally, source-history
completeness, sustained WhatsApp reliability or production readiness.

## Scoped verification matrix

| Requirement | Smallest proof |
| --- | --- |
| Only explicit Q&A text enters Ask | prefix case/whitespace/boundary table plus zero Ask rows and zero model calls for non-command text |
| Text becomes the exact question | Cross-language fixture plus coordinator request assertion |
| Existing authorization is retained | principal digest, compartment visibility and final revocation cases |
| No second Q&A architecture | web/WhatsApp coordinator parity and one Product Ask journal row |
| Grounded answer reaches WhatsApp | seeded State/Evidence integration with canonical citations in final control payload |
| Fixture avoids preparatory Think calls | native authored Evidence/Object/State seed asserts zero provider calls and records setup ASSIMILATE rows separately |
| One query has bounded semantic work | exactly one new Product Ask request and QUESTION run; controlled provider answers in one call with zero searches/corrections/repairs |
| Question mode remains read-only | Evidence/Object/State/Memory canonical counts before and after |
| Duplicate safety | repeated provider event and Kafka delivery produce one Ask request, one reply payload and no extra semantic call |
| Restart recovery | failures at link, submit, answer, outbox and edge-send boundaries |
| Actionable correction | ambiguous request → clarification → explicit corrected request → answer |
| Access revocation | completed answer becomes unavailable before outbox; no leaked text |
| Delivery ambiguity | `sending` becomes durable `ambiguous`; no automatic duplicate send |
| Length boundary | exact fit passes; oversized answer receives explicit narrow-question guidance without truncation |
| Existing media behavior | audio/video/file continue metadata acknowledgement with no model call |

Run only the focused Python/TypeScript contract, Product Ask, WhatsApp core/custody and disposable
PostgreSQL/Kafka integration checks affected by these changes. Do not add frontend/Vitest work: no
frontend contract changes. Do not run unrelated connector or application suites merely for count.

## Significant-change lifecycle accounting

### Add

- one transport-neutral Product Question coordinator;
- one deterministic `@ask-fyralis` command parser and zero-call usage response;
- one durable WhatsApp event-to-Ask/outbox record and migration;
- one final-reply control contract;
- one WhatsApp question bridge/worker composition;
- focused provider-free and later bounded-live proof artifacts.

### Modify

- plain-question submission in `ProductAskHttpApp` to use the shared coordinator;
- WhatsApp Python core/runtime to submit text questions and project terminal replies;
- TypeScript control decoding/custody to deliver the new reply contract;
- local run/setup/inspection documentation and topic inspection output;
- migration manifest, public contract snapshots and operational records where actually affected.

### Supersede

- metadata-only acknowledgement as the terminal behavior for admitted allowlisted text questions;
- inferred treatment of every admitted text message as a possible intelligent query;
- HTTP ownership of the otherwise transport-neutral plain-question construction logic.

### Retire or delete

- no historical migration, receipt, raw event, failed run or phase-one proof artifact;
- no existing Q&A prompt, State/Evidence reader, semantic journal or Product Ask table;
- old file-backed WhatsApp runtime use only through the separately owned durable-custody removal gate.

### Preserve deliberately

- media metadata acknowledgements and object custody;
- raw/control/DLQ topics and installation-generation fencing;
- `semantic_runs.product_ask_requests`, native semantic journals and all model/call ledgers;
- trusted answer release, canonical citations, coverage wording and access checks;
- historical acknowledgement decoding and ambiguous-send evidence;
- all MCP/native source coverage limits and existing human pauses.

### Left for later

- general sender-to-principal administration and open `company`-mode Q&A;
- persistent WhatsApp conversation context and multi-message answer chunking;
- media understanding and ingestion;
- secure source-opening links;
- production deployment, monitoring, retention, backup/restore, rate/SLO and broad live quality.

These are scope exclusions, not claims that the underlying problems are solved. Any explicit later
authorization should update `docs/learnings/todo.md` and define its own cleanup gates.

## Closeout requirements

Implementation may close only with a requirement → affected paths → executed proof → remaining gaps
report. It must separately state:

- component contract status;
- provider-free end-to-end status;
- bounded live-model/real-number observations, if separately authorized; and
- production operation status.

Passing tests or one delivered reply must not be described as lower failure incidence, broad answer
quality, complete company knowledge or production reliability. Update Journey current position and
a dated entry; update Decisions only when implementation resolves a material choice beyond this plan;
update Learnings only for a reusable new lesson; and update TODO for work explicitly resumed,
completed or deferred.
