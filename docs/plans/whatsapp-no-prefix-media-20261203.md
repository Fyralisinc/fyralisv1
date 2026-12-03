# No-prefix intelligent WhatsApp media — 2026-12-03

Requirement: extend ordinary-text intelligent chat to all currently supported attachments, in
restricted bot/paired self-chat. Plain captions supply requests; no caption requests an intelligent
summary. Supported: audio uploads, PNG/JPEG/WebP, bounded PDFs including scans. Native mic notes
remain spoken questions. Video/arbitrary office documents are not newly supported by this change.

Inventory: Baileys text/caption/media envelope and provider byte custody (unchanged), Python strict
decoder/shared plain request parser, durable media admission/immutable input digest, verified object
read, original/interpretation storage, native Evidence publication and fresh reread, Product Ask
coordinator/frozen Evidence IDs/model budget, media job submission/recovery, authorized answer
release, exact control outbox and edge delivery. Company mode and disabled Ask remain source-reading
only for uncaptioned uploads. Same principal is required; no speaker/employee identity inference.

Add a shared plain-text parser extracted from current bridge logic. Modify existing caption
admission for bot/self-chat and published-source routing for no-caption summary. Summary question
is persisted atomically with Ask link; deterministic digest binds question, ordered exact Evidence
IDs, caption and principal. Duplicate admission compares full immutable original digest/metadata,
not mutable derived question fields, preserving exact historical job intent. Do not overwrite
original media, interpretations, Evidence, historical runs/migrations or old failure receipts.

No new schema, migration, dependency, service, model provider, flag, prompt version, budget or UI.
Supersede caption-prefix requirement and uncaptioned stored-preview reply only when Ask is enabled
and mode is authenticated. Retain legacy prefix as optional syntax and existing native-voice route.
Do not interpret instruction-like text in attachments as user requests: data is summarized, while
only authenticated caption/native mic carries intent. Perception still receives no caption.

Proof: focused shared parser/media/authorization components; provider-free audio/image/PDF exact
Evidence context and release; PostgreSQL legacy/plain/absent caption + Ask-off for all three kinds,
self-chat plain/absent, crash after committed Ask submit, new worker recovery, duplicate admission,
one stored request and final outbox. Preserve video/corrupt/limits and no-Ask fallback. Use actual
existing synthetic-data test DB fixtures and their OID/client/catalog teardown; no company copies.
No paid media/Ask calls or allowance grants are authorized by verification. Runtime may resume only
its existing bounded medium ledger; report real reader/model/delivery as separate unverified gates.

## Separately authorized live matrix

The owner subsequently authorized the full live matrix and approved25aggregate Ask calls (1already
spent) and8visual reads. Preserve old ledgers, allocate24capacity for the controlled generation2
successor and use only as needed. Twelve prepared cases and expected facts remain in the protected
all-media-live-20261203 manifest. Re-pairing needs a user scan; real sends and canonical delivery
chains remain pending until observed. Native terminal predecessor repair must allocate a successor
without unrevoking/reusing old credentials, preserve revoked_at and reject duplicate successors.

## Terminal reply custody repair

Observed real failure: control was sent, but marking a pre-Evidence failed job reply_published hit
success Evidence constraints, stopping the next image. Migration062adds a distinct completed-failure
state requiring typed failure metadata; preserve all existing success checks and historical SQL.
Native gates must prove durable acknowledgement, no re-claim, denied false success, corrected new
image completion and normal Ask preservation. Recovery of the already sent failure may replay its
internal control identity only; edge custody prevents another provider send. Existing resent image
is already queued and needs no new user send. Approved model budgets remain unchanged.
