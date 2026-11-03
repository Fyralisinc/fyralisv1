# WhatsApp Business Platform as a production ingestion source

**Research snapshot:** 2026-11-03

**Scope:** official Meta/WhatsApp Business Platform capabilities only

**Purpose:** schema, connector, and architecture input; not implementation or production approval

## 1. Decision summary

WhatsApp is feasible as a high-value, low-latency source, but it is not a conventional historical
API. The production connector must be designed around durable webhook capture from the moment it is
installed.

The important conclusions are:

1. **Standard Cloud API has no general list/search/download API for message content.** The
   `/{PHONE_NUMBER_ID}/messages` edge sends messages and marks incoming messages read; it does not
   enumerate prior chats. Webhooks are the normal content ingress.
2. **There is one native content backfill, with a narrow eligibility envelope.** A Solution Partner
   or Tech Provider can use Embedded Signup coexistence to synchronize, once, up to 180 days of
   one-to-one WhatsApp Business app history when the business explicitly agrees. It excludes groups;
   media bytes are recoverable only for messages from the last 14 days; initiation must occur within
   24 hours of onboarding.
3. **The newer Message History Events API is not a content-history API.**
   `GET /{VERSION}/{MESSAGE_HISTORY_ID}/events` returns paginated delivery-status occurrences for a
   known message-history entry. It does not list chats, discover message-history IDs, or return
   bodies/media.
4. **Live ingestion is at-least-once and non-replayable after Meta's retry horizon.** Webhook
   payloads may be 3 MB. Meta retries non-`200` deliveries with decreasing frequency for up to seven
   days and explicitly warns of duplicates. No source cursor or general webhook replay API exists.
   Exact raw custody before `200`, idempotency, and independent gap detection are therefore hard
   requirements.
5. **The identity model changed materially in 2026.** Phone number is no longer a safe person key.
   Business-scoped user IDs (BSUIDs) are mandatory integration input; phone numbers may be omitted.
   The legacy WABA has also split into a WhatsApp account (WAAC: phone identity) and one or more
   Messaging accounts (templates, billing, analytics, and webhook subscriptions).
6. **WhatsApp exposes much more than chat text.** The surface includes media, replies, forwards,
   reactions, edits/revokes in coexistence, delivery/read/play/failure events, identity changes,
   contacts/vCards, locations, catalog/order data, Click-to-WhatsApp attribution, groups, calls,
   opt-in call recordings and word-level transcripts, Flows submissions, account/template/quality
   changes, configuration, and aggregate analytics.
7. **Fyralis has reusable infrastructure, not WhatsApp support.** Exact raw custody, generation
   fencing, DLQ/redrive, document normalization, media-document projection, immutable Evidence, and
   current-access overlays are reusable. No current source contract, normalizer, trusted authority,
   relationship namespace, access model, status journal, webhook subscription owner, or live runner
   recognizes WhatsApp.

Recommended first production scope: 1:1 Cloud API `messages` webhooks, message statuses, identity,
media hydration, account/phone/template snapshots, and pricing/messaging analytics. Add coexistence
history only for an explicit product requirement. Treat Groups, Calling, call recording/transcript,
Flows, commerce/payments, and multi-partner handover as separately certified capability rows, while
preserving their raw events from day one.

## 2. Official product surfaces

| Surface | Direction | Data exposed | Ingestion significance |
| --- | --- | --- | --- |
| Cloud API | Webhook + Graph API | Incoming messages, outbound status events, media, calls, group messages; send/mark-read responses | Primary live data plane |
| WhatsApp Business Management API | Graph API + webhooks | Accounts, phone numbers, profiles, templates, webhook subscriptions, commerce settings, QR codes, quality/capability/account changes, billing configuration | Authority and control-plane snapshots |
| Embedded Signup | Browser flow + Graph API + webhooks | Client asset IDs, token exchange, account sharing, coexistence history/contact sync, app-origin message echoes | Partner onboarding and only native message-content backfill |
| Flows API | Graph API + `flows`/`messages` webhooks + encrypted business endpoint | Flow definitions/lifecycle/health, submitted fields, dynamic data exchange | Structured form data; separate encrypted endpoint path |
| Groups API | Graph API + four group fields + `messages` | Group definition, invite/join state, membership/settings/lifecycle, messages/statuses, group analytics | Entitlement-gated, business-created groups only |
| Calling API | Graph API + `calls`/`messages` | Signaling, call lifecycle, permissions, optional recordings and transcripts, call analytics | Realtime and short-retention artifact path |
| Analytics fields | Graph API | Messaging, pricing, template, template-group, call, and group aggregate metrics | Pullable historical aggregates; never a body-level backfill |
| Message History Events API | Graph API | Delivery-status occurrences for one known message-history ID | Diagnostic status audit only |

The official Meta Postman workspace identifies Cloud API as the official API, separates Business
Management, Flows, and Embedded Signup, and marks the On-Premises API deprecated. A new integration
should not build on On-Premises API.

## 3. Authority and identity model

### 3.1 Account hierarchy

Persist these as distinct identities; do not overload a WABA ID:

| Identity | Semantics and constraints |
| --- | --- |
| Meta app ID | Owns the access token and webhook callback configuration. One app has one callback endpoint, although account/phone overrides exist. |
| Business portfolio ID (`business_id`) | Owns/shares assets and is the scope of a normal BSUID. |
| WhatsApp account ID (`waac_id`) | New account-model container for one phone number and, in future, one business username. IDs become API-visible in the Phase 2 Graph version planned for H1 2027; phone-number IDs remain current identifiers in 2026. |
| Messaging account ID | Templates, payment method, billing, analytics, and webhook subscriptions. The existing WABA ID becomes this ID and remains backward compatible. Multiple Messaging accounts may serve one phone number. |
| Business phone-number ID | Current data-plane resource identity. Different from the display/E.164 number and, eventually, from WAAC ID. Throughput and quality are phone-level. |
| Display phone number | Mutable/display attribute, not an internal key. |
| Connector installation + generation | Fyralis-owned trusted authority binding app, portfolio, Messaging account(s), phone-number IDs, subscribed fields, token reference, and enabled feature set. |

When a token can message through more than one Messaging account on a phone number, outbound calls
must carry `messaging_account_id` to make billing and analytics attribution unambiguous. The alias
`paid_messaging_account_id` is deprecated, with migration requested by 2026-12-31. Delivery
receipts return to the sending app, so the connector must retain the chosen Messaging account from
the send receipt rather than infer it later.

### 3.2 User identity

| Field | Meaning | Design rule |
| --- | --- | --- |
| `user_id` / BSUID | Portfolio-user identifier such as `US.1349...`; country prefix plus up to 128 alphanumeric characters; regenerated when the user changes phone number | Primary WhatsApp user key within one business portfolio |
| `parent_user_id` | Optional managed-business parent BSUID such as `US.ENT...`; usable across explicitly enrolled portfolios | Separate namespace; eligibility requires Meta approval |
| `wa_id` | WhatsApp user ID retained in current/legacy payloads; Meta warns it may not equal the phone number | Alias/observed identifier, not canonical cross-time identity |
| `from_user_id`, `recipient_user_id` | BSUID at message/status level | Prefer over a possibly absent phone number |
| `from`, `recipient_id`, phone fields | Phone number when Meta is permitted to disclose it; may disappear after username adoption | Nullable observation with first/last-seen and provenance |
| `profile.name`, `profile.username` | User-controlled display data | Mutable attributes, never authorization or identity proof |
| `identity_key_hash`, `recipient_identity_key_hash` | Present only when identity-change checking is enabled | Security observation, not a user key |

Phone disclosure is conditional. A username user’s number appears only when the specific business
phone number called/messaged that number in the preceding 30 days, received a call/message from it
in that period, or the portfolio contact book contains it. A normal BSUID is portfolio-scoped and
rotates when the user changes number; a system message announces the change. Authentication
templates using one-tap, zero-tap, or copy-code still require a phone number.

The optional Meta-hosted contact book maps BSUIDs to known phone numbers at portfolio scope. Its API
can check presence (not return the number) and delete a BSUID entry. Disabling the feature deletes
stored entries and they cannot be restored. Model this as mutable identity evidence, not message
content or a source of global identity.

## 4. Common live webhook envelope

The canonical outer shape is:

```json
{
  "object": "whatsapp_business_account",
  "entry": [{
    "id": "<MESSAGING_ACCOUNT_ID>",
    "time": 1760000000,
    "changes": [{
      "field": "messages",
      "value": {
        "messaging_product": "whatsapp",
        "metadata": {
          "display_phone_number": "1555...",
          "phone_number_id": "1065..."
        }
      }
    }]
  }]
}
```

Rules:

- One request can contain multiple `entry` and `changes` elements and multiple messages/statuses.
  Split only after exact-request custody; preserve request-to-child lineage.
- Treat `entry.id` as a Messaging account assertion and `metadata.phone_number_id` as the line.
  Reload both from the trusted installation; payload values do not select the tenant.
- Persist HTTP receive time, raw headers needed for verification, app/Graph version, raw SHA-256,
  object-store receipt, and every array ordinal. Provider timestamps are separate facts.
- The payload is versioned and feature-dependent. Strictly validate the typed projection, but keep
  the complete raw object and park unknown `field`, `type`, and enum values rather than dropping the
  whole delivery.

## 5. Message and event data catalog

### 5.1 Incoming message invariant

The current `messages` reference uses:

```text
value.contacts[]       sender profile and identity observations
value.messages[]       one or more incoming messages
messages[].from        nullable user phone/legacy identifier
messages[].from_user_id / from_parent_user_id  BSUID identities when enabled
messages[].id          WhatsApp message ID (`wamid...`)
messages[].timestamp   Unix seconds encoded as a string
messages[].type        discriminator
messages[].context     optional relation to another message/product/call
messages[].referral    optional Click-to-WhatsApp attribution
messages[].<type>      type-specific body
```

The `contacts[]` wrapper can include `profile.name`, `profile.username`, `wa_id`, `user_id`,
`parent_user_id`, and an optional `identity_key_hash`. Its cardinality is not a safe join rule;
join with the identifiers provided in the same change and preserve ambiguity if Meta emits more
than one contact.

### 5.2 Current message type surface

The official current message-reference tree exposes the following body types and orthogonal message
variants. Optional fields are omitted when the user/device/feature does not supply them.

| `type` | Typed payload | Semantics and constraints |
| --- | --- | --- |
| `text` | `text.body` | Plain user text. May also carry `context.referred_product`, forward flags, or `referral`. |
| `audio` | `audio.id`, `url`, `mime_type`, `sha256`, optional `voice` | Media descriptor; `voice` distinguishes a voice note. A later `played` status applies to outbound voice messages. |
| `image` | `image.id`, `url`, `mime_type`, `sha256`, optional `caption` | Hydrate bytes separately. |
| `video` | `video.id`, `url`, `mime_type`, `sha256`, optional `caption` | Hydrate bytes separately. |
| `document` | `document.id`, `url`, `mime_type`, `sha256`, optional `filename`, `caption` | A document occurrence, not text until bytes are retrieved and safely parsed. |
| `sticker` | `sticker.id`, `url`, `mime_type`, `sha256`, optional animation signal | WebP; keep as media unless image understanding is separately authorized. |
| `location` | `location.latitude`, `longitude`, optional `name`, `address` | Static location. Coexistence disables live-location messages. Coordinates are sensitive data. |
| `contacts` | Array of contact cards | Each card may contain `name`, `phones`, `emails`, `addresses`, `org`, `urls`, `birthday`; username rollout adds optional `vcard` and `origin` (`contact_request` or `other`). These are sender-supplied claims, not authoritative directory records. |
| `reaction` | `reaction.message_id`, `reaction.emoji` | Relationship to the target message. Empty emoji removes the prior reaction. |
| `button` | `button.text`, `button.payload`, plus `context` | Reply from a template quick-reply button. Treat payload as untrusted business-defined data. |
| `interactive` | `interactive.type` plus one matching object | Current base reference includes `button_reply{id,title}`, `list_reply{id,title,description?}`, and `product{retailer_id,title,description,currency_code,price_amount,sale_price_amount?,url}`. Feature extensions include `nfm_reply` and `call_permission_reply`. Prices are integer thousandths. |
| `order` | `order.catalog_id`, optional `text`, `product_items[]` | Items include `product_retailer_id`, `quantity`, `item_price`, and `currency`. Snapshot the values; catalog assets can change independently. |
| `system` | System discriminator and identity-change fields | Security/identity events such as a user changing number/BSUID; preserve all old/new identifiers and link aliases rather than rewriting history. |
| `edit` | Original message reference plus edited content | Coexistence-supported message edit. Store as a revision event; never mutate raw/original Evidence. |
| `revoke` | Original message reference | Coexistence-supported revoke. Store as an authoritative lifecycle event for the referenced item, not physical deletion of audit custody. |
| Group context (not a `type`) | Top-level `group_id` beside the normal type-specific body | Incoming group message identifies group and participant while `type` remains `text`, media, or another group-supported body type. Requires Groups API eligibility. |
| `unsupported` | `errors[]` and any provider detail | An observed message that Cloud API cannot represent. It is a terminal typed outcome, not a silent parse failure. |

The root reference also defines `errors` and `status` message-webhook variants. Older official
Postman examples include product enquiry and transaction/payment status objects. Payments are
country, account, and product-entitlement dependent; preserve `payment`, `order`, and unknown
commerce objects in raw custody and certify a typed projection only for an enabled market/payment
configuration.

### 5.3 Relations and attribution

| Object | Fields | Meaning |
| --- | --- | --- |
| `context` | `from`, `id` | Reply/button/call relation to a prior message or call. |
| Forward context | `forwarded`, `frequently_forwarded` | `forwarded` means forwarded five times or fewer; `frequently_forwarded` means more than five. These are flags, not the origin chain. |
| Product context | `referred_product.catalog_id`, `product_retailer_id` | User entered through a “Message business” product action. |
| Ad `referral` | `source_url`, `source_id`, `source_type`, `body`, `headline`, `media_type`, optional `image_url`/`video_url`/`thumbnail_url`, `ctwa_clid`, `welcome_message.text` | Click-to-WhatsApp attribution. `ctwa_clid` is omitted for WhatsApp Status placements. URLs are transient/external observations; copy needed metadata, do not make availability depend on them. |
| Business callback | `biz_opaque_callback_data` on status/call | Opaque value supplied by the sender, maximum governed by the sending API. Useful correlation data, never trusted authority. |

### 5.4 Outbound message receipts and status events

`POST /{PHONE_NUMBER_ID}/messages` returns `messaging_product`, normalized contact input/ID, and
`messages[].id`. This means accepted by the API, not delivered. The body of the outbound message is
not echoed in later status webhooks; a complete archive must persist the send request and response.

Current status payload fields are:

| Field | Semantics |
| --- | --- |
| `id` | Outbound `wamid`; join key to the owned send request. |
| `status` | `sent`, `delivered`, `read`, `played`, or `failed`. Current official examples also contain older/version-specific deletion notifications; accept unknown values. |
| `timestamp` | Provider event time, Unix seconds string. |
| `recipient_id`, `recipient_user_id` | Phone/legacy recipient and BSUID. Phone can be absent under usernames. |
| Group recipient fields | `recipient_type:"group"`, `recipient_participant_id`; delivery/read can be per participant. |
| `recipient_identity_key_hash` | Optional identity-check observation. |
| `biz_opaque_callback_data` | Business-supplied correlation value. |
| `conversation` | `id`, optional `expiration_timestamp`, `origin.type`. In Graph v24+ generally omitted except free-entry-point windows; do not require it. |
| `pricing` | `billable` (future deprecation), `pricing_model` (`PMP`; `CBP` only before 2025-07-01), `type`, `category`, optional `subtype`. |
| `errors[]` | `code`, `title`, `message`, `error_data.details`, optional `href`. |

Status events are not a total-order state machine. Meta may send `read` without `delivered` because
delivery is implied, and user read-receipt behavior can make read data incomplete. Store an
append-only status journal keyed by `(phone_number_id, wamid, status, timestamp, recipient)` and
derive a projection. A projection may infer “delivered or later” from `read`, but must not invent a
missing provider event.

Pricing categories currently include `authentication`, `authentication-international`,
`marketing`, `marketing_lite`, `service`, `utility`, `referral_conversion`, and group variants.
Types include `regular`, `free_customer_service`, `free_group_customer_service`, and
`free_entry_point`. Semantics changed on 2026-10-01; store the event, Graph version, and effective
date rather than baking old billing rules into the schema.

### 5.5 Errors

Capture all three official locations:

- `entry.changes.value.errors[]`: system, app, or account-level errors;
- `messages[].errors[]` with `type:"unsupported"`: incoming-message failures;
- `statuses[].errors[]`: outbound send/delivery failures.

Synchronous Graph errors add `error.message`, `type`, `code`, optional `error_subcode`,
`is_transient`, `error_user_title`, `error_user_msg`, `error_data`, and `fbtrace_id`. Keep
`fbtrace_id` in receipts and support bundles. Retry only classified transient/throttle/server
failures; validation, policy, permission, and recipient errors need a terminal/operator outcome.

## 6. Media and artifact lifecycle

### 6.1 Incoming and uploaded media

`GET /{MEDIA_ID}` returns:

```text
messaging_product, url, mime_type, sha256, file_size, id
```

The download URL requires the bearer token even though it is a URL, and expires after **five
minutes**. It can be refreshed while the media ID remains valid. Incoming webhook media IDs expire
after **seven days**. API-uploaded media IDs expire after **30 days**, and uploaded encrypted files
persist for 30 days unless deleted sooner. Media can be scoped/validated with
`phone_number_id`; always send it to prevent cross-line mistakes.

Supported current maxima:

| Class | Formats | Maximum / special constraints |
| --- | --- | --- |
| Audio | AAC, AMR, MP3, M4A, OGG | 16 MB; OGG must use Opus and mono input |
| Image | JPEG, PNG, static WebP | 5 MB; 8-bit RGB/RGBA; WebP above 4,096 px on an edge or undecodable/animated WebP is rejected as an image |
| Video | MP4, 3GPP | 16 MB; H.264 video and AAC audio; one audio stream or none |
| Document | TXT, XLS/XLSX, DOC/DOCX, PPT/PPTX, PDF | 100 MB |
| Sticker | static/animated WebP | 100 KB static; 500 KB animated |

An oversize inbound media message yields error `131052`; a MIME mismatch commonly yields `131053`.
Do not trust filename/extension. Stream to quarantine/object storage, enforce compressed and parsed
limits, verify returned byte length and digest, malware-scan, then make text extraction a separate
derived artifact.

### 6.2 Call recordings and transcripts

Calling can opt in per call to recording, transcription, both, or neither. Both participants hear a
legally required announcement using a mandatory purpose (maximum 250 characters) and chosen
announcement language before processing starts. Recording and transcription are independent.

After post-processing, normally under a minute:

- `calls[].event:"call_recording_available"` carries
  `call_recording.type:"audio"` and `audio{id,sha256,mime_type,url}`;
- `calls[].event:"call_transcription_available"` carries
  `call_transcript.document{id,sha256,mime_type:"application/json",url}`.

Both use five-minute URLs and seven-day media-ID/file retention. The transcript document exposes:

```text
metadata.processed_at
metadata.audio.{duration,sample_rate,channels,audio_format}
transcript.{text,language,duration,confidence}
transcript.segments[].{id,speaker,channel,start,end,text,confidence}
transcript.segments[].words[].{word,start,end,confidence,lang}
```

Channel `0` is Business and `1` Customer. A currently documented network-change issue can truncate
recording/transcript output. Recordings and transcription are free at this snapshot, but Meta says
separate future pricing is planned. Consent, purpose, jurisdiction, retention, legal hold, and
workforce access must be product gates, not merely connector settings.

## 7. Webhook field catalog

The current general webhook reference lists these Messaging-account subscription fields:

| Field | Data/trigger |
| --- | --- |
| `messages` | Incoming messages plus outbound status/error events. |
| `account_alerts` | Operational/account alerts. |
| `account_review_update` | Account review result changes. |
| `account_update` | Account/partner lifecycle, enforcement, ownership/disconnection events. |
| `automatic_events` | Automatically generated conversion/event signals for enabled products. |
| `business_capability_update` | Capability/messaging-limit changes. |
| `history` | One-time coexistence history chunks or declined-sharing error. |
| `message_template_components_update` | Template component changes. |
| `message_template_quality_update` | Template quality changes. |
| `message_template_status_update` | Template approval/rejection/paused/disabled status. |
| `messaging_handovers` | Primary/standby/handover routing between integrations. |
| `partner_solutions` | Partner-solution association events. |
| `payment_configuration_update` | Payment configuration changes where payments are supported. |
| `phone_number_name_update` | Display-name review/change result. |
| `phone_number_quality_update` | Quality, limit, and throughput events, including `THROUGHPUT_UPGRADE`. |
| `security` | Security notifications, including enabled identity-change behavior. |
| `smb_app_state_sync` | Coexistence Business app contact/state synchronization. |
| `smb_message_echoes` | Messages sent from the coexistence WhatsApp Business app. |
| `standby` | Events delivered to a non-primary integration in multi-integration routing. |
| `template_category_update` | Template category changes. |
| `user_preferences` | User marketing preference/opt-out updates. |

Feature-specific subscriptions extend this list:

- `calls` for signaling, lifecycle, recording, and transcript artifacts;
- `flows` for status/health alerts;
- `group_lifecycle_update`, `group_participants_update`, `group_settings_update`, and
  `group_status_update` for Groups API;
- coexistence documentation also describes `account_offboarded` events;
- Calling settings documentation describes account-settings updates for call configuration.

The new account model plans a separate `whatsapp_account` topic in the H1 2027 Graph phase. It is a
future migration item, not a 2026 runtime dependency. At installation time, discover and store the
actual subscribable-field response for the pinned Graph version and entitled account. A static list
must not silently imply that an unavailable field is covered.

## 8. Feature-specific data

### 8.1 Coexistence contacts and echoes

`smb_app_state_sync` carries the Business app’s current WhatsApp contacts and subsequent add/edit/
remove state. `smb_message_echoes` mirrors messages the business sends through the Business app or
supported companions. Coexistence must ingest normal `messages`, history, app-state sync, echoes,
and account/offboarding events together or its thread view is incomplete.

Unsupported companion clients can produce no `messages` webhook; error `131060` is also expected
for some first-contact and unsupported-companion cases. This is an explicit source-coverage gap,
not a connector retry condition.

### 8.2 Groups

Groups API requires an Official Business Account, Cloud API rather than Business-app coexistence,
the four group subscriptions, the `whatsapp_business_messaging` permission, and explicit account
subscription. It manages business-created, invite-only groups; it is not an API for ingesting an
arbitrary user’s existing WhatsApp groups.

Exposed state/events include:

- create/delete success or failure: `timestamp`, `group_id`, `type`, `request_id`, `subject`,
  `description`, `invite_link`, `join_approval_mode`, `errors[]`;
- participant events: join-request create/revoke, approvals, invite-link joins, removal/leave,
  `join_request_id`, `reason`, `initiated_by`, `added_participants[]`, `removed_participants[]`,
  `failed_participants[]` and per-participant errors;
- settings: subject, description, profile-picture metadata/digest and per-setting success;
- group status/lifecycle and current group-management GET responses;
- incoming group messages and per-participant outbound statuses through `messages`;
- daily group analytics: `SENT`, `DELIVERED`, `READ`, `PARTICIPANTS_JOINED`,
  `PARTICIPANTS_LEFT`, by one requested group, with up to 90-day lookback.

Maintain an interval/event membership model. A current participant list cannot safely authorize
historical evidence, and read/delivery totals count participant deliveries rather than only unique
business messages.

### 8.3 Calling

The `calls` field exposes:

| Event | Fields |
| --- | --- |
| Connect | `id` (`wacid...`), `from`/`to`, BSUID fields, `event:"connect"`, `timestamp`, `direction`, optional `deeplink_payload`/`cta_payload`, `session{sdp_type,sdp}` |
| Terminate | Same identity plus `event:"terminate"`, `direction`, `status` (`Completed`/`Failed`), optional `start_time`, `end_time`, `duration`, errors and opaque callback data |
| Business-call status | `statuses[]` for ringing/accepted/rejected/failure states, recipient identity, and errors, depending on call flow |
| Recording/transcript ready | Artifact descriptors described above |

Graph/Webhook signaling uses WebRTC SDP and has roughly 30–60 seconds to accept an incoming call.
SIP is an alternative signaling integration and changes which webhooks are used. Audio codecs
include Opus and, where configured, PCMA/PCMU. The live media plane is not an ingestion artifact
unless recording/transcription is explicitly enabled.

Business-initiated calling requires permission or an eligible open conversation. Permission state
can be pulled as `permission{status,expiration_time?}` plus `actions[]` with limits. User decisions
arrive as a `messages` interactive `call_permission_reply{response,is_permanent?,
expiration_timestamp?,response_source}`. Temporary expiry sends no webhook, so query current state
when it matters.

### 8.4 Flows

The Flows control plane exposes:

```text
id, name, categories, status, validation_errors, json_version, data_api_version,
endpoint_uri, preview{preview_url,expires_at}, whatsapp_business_account,
application, health_status
```

Lifecycle states are `DRAFT`, `PUBLISHED`, `DEPRECATED`, `THROTTLED`, and `BLOCKED`. A throttled
Flow is limited to ten sends/hour. The `flows` webhook supplies `flow_id`, event
(`FLOW_STATUS_CHANGE`, `CLIENT_ERROR_RATE`, `ENDPOINT_ERROR_RATE`, `ENDPOINT_LATENCY`,
`ENDPOINT_AVAILABILITY`), message, old/new status, alert state, threshold/request counts,
error aggregates, error rate, and p50/p90 latency.

Flow completion is an ordinary `messages` webhook with `type:"interactive"`,
`interactive.type:"nfm_reply"`, and:

```text
nfm_reply.name = "flow"
nfm_reply.body = "Sent"
nfm_reply.response_json = JSON-encoded string containing flow_token and submitted values
```

The completion does **not** include `flow_id`; correlate with a high-entropy, business-generated
`flow_token` or explicit custom value. Parse `response_json` as untrusted nested JSON with independent
limits and PII controls.

Dynamic endpoint-powered Flows use a separate HTTPS request, not the WABA webhook. Its outer body is
`encrypted_flow_data`, `encrypted_aes_key`, and `initial_vector`. After RSA/AES decryption, the data
plane is `version`, `action` (`INIT`, `BACK`, `data_exchange`), optional `screen`, arbitrary `data`,
`flow_token`, and, on newer Flow/Data API versions, optional `flow_token_signature` JWT. Responses
select the next screen/data or `SUCCESS` and completion parameters. Keep endpoint request custody
separate from Meta webhook custody and never log decrypted arbitrary fields by default.

The older pullable Flow Metrics API was deprecated on 2026-04-30. Use Flow health status, `flows`
alerts, and first-party endpoint telemetry rather than designing a new dependency on that endpoint.

## 9. Pullable management and configuration data

This is current-state/control data, not message history.

| Resource | Representative exposed data |
| --- | --- |
| Business portfolio / owned and client accounts | Portfolio IDs, owned/shared Messaging accounts, asset relationship and paging |
| Messaging account | ID/name/timezone, template namespace where legacy, primary funding ID, analytics fields, subscribed apps, ownership/sharing |
| WhatsApp account / hierarchy | Phone identity and linked-account hierarchy as the new APIs roll out; business profile/catalog placement |
| Phone number | `id`, `display_phone_number`, `verified_name`, platform/registration/connectivity status, `is_on_biz_app`, quality rating/score, messaging limits, throughput, health status, display-name status, two-step/PIN state where applicable, callback override and local-storage settings |
| Business profile | `about`, `address`, `description`, `email`, `profile_picture_url`, `websites[]`, `vertical`, `messaging_product` |
| Message templates | ID, name, language, category, status, rejection reason, components/buttons, quality score, parameter format, send TTL, previous category, link-tracking setting; create/edit/delete/review lifecycle |
| Flow | Full control-plane fields in section 8.4 plus assets, publish/deprecate/clone, key-signature status |
| Commerce | Catalog association, catalog visibility/cart settings, product/catalog IDs surfaced in messages; full product truth remains in Meta Commerce APIs, not WhatsApp chat payloads |
| Block list | Blocked user IDs/BSUIDs and paging where entitled; block/unblock operations |
| QR codes/message links | QR/link ID, prefilled message, image/link state and lifecycle |
| Webhook configuration | Subscribed apps/fields, WABA/Messaging-account subscription, account/phone callback overrides |
| Calling configuration | Enablement, call icon/hours/callback controls, codec/SIP settings, health, per-user call-permission state |
| Payment/billing configuration | Funding/credit-line and payment configuration appropriate to owned/shared account role and supported market |
| Contact book / username | BSUID presence check/delete, business username/status/suggestions, username-change results |

Snapshot the requested field list, Graph version, request/response bytes, paging cursor, retrieval time,
and authority generation. Missing fields can mean omitted permissions, inapplicable feature, older
version, or null—not deletion.

## 10. Analytics data surface

All analytics are aggregate and approximate. They cannot reconstruct messages or recipients.

| Field/edge | Filters/dimensions | Returned data and retention |
| --- | --- | --- |
| `analytics` | `start`, `end`, `granularity` (`HALF_HOUR`, `DAY`, `MONTH`), phone numbers, product types (`0` template outbound, `2` non-template outbound, `100` incoming), country codes | Phone/country/granularity and points `{start,end,sent,delivered}`; maximum lookback one year |
| `pricing_analytics` | Time, `HALF_HOUR`/`DAILY`/`MONTHLY`, phone/country, pricing category/type, dimensions including tier | Points may include `{start,end,phone_number,country,tier,pricing_type,pricing_category,volume,cost}`; one-year lookback; cost unavailable when billed through some Solution Partner credit lines |
| `template_analytics` | Daily, max ten template IDs, metric types, product type, optional WABA timezone | `{template_id,start,end,sent,delivered,read,clicked[],cost[],conversion metrics...}` with paging; 90-day lookback; read/click events accrue only for seven days after send; EU/Japan limitations documented; must explicitly enable insights and cannot later disable the account-level setting |
| `template_group_analytics` | Daily, max ten group IDs, metric types, optional WABA timezone | Sent/delivered/read/click/cost points per template group; 90-day lookback |
| `call_analytics` | Time, `HALF_HOUR`/`DAILY`/`MONTHLY`, phone, country, direction, dimensions, metrics | `COUNT`, `COST`, `AVERAGE_DURATION` points and breakdowns |
| `group_analytics` | Daily, one group ID, selected metrics | Sent/delivered/read and participant joins/leaves; 90-day lookback |
| `conversation_analytics` | Legacy conversation categories/types/directions/dimensions | Deprecated with conversation pricing and unavailable beginning 2026-11-01; do not build a new connector on it |

Template click objects include button type/content/count (including unique URL clicks), and cost
objects include `amount_spent`, `cost_per_delivered`, and `cost_per_url_button_click` where
available. Offsite conversion metrics are limited to specifically onboarded Marketing Messages API
businesses. Preserve metric name and dimensional key set as data, because Meta adds categories.

## 11. Historical ingestion feasibility

| Need | Native availability | Limits/conditions | Architecture decision |
| --- | --- | --- | --- |
| All historical 1:1 Cloud API message bodies | **No** general API | No list/search/read edge for message content | Start durable capture at installation; disclose pre-install gap |
| Business app history at partner onboarding | **Yes, coexistence only** | Business-app number; Solution Partner/Tech Provider; explicit share consent; initiate within 24h; once per onboarding; app should remain open; up to 180 days; no groups | Optional bounded backfill lane, never advertised as universal history |
| Coexistence media bytes | Partial | History sends placeholders; separate asset-bearing history webhook only for messages within 14 days of onboarding; media ID then expires in seven days | High-priority media queue; older content remains a typed unavailable placeholder |
| Coexistence contacts | Yes, once plus future deltas | One initial request per onboarding, future `smb_app_state_sync`; re-run requires disruptive offboard/re-onboard | Separate contact state stream |
| New Business-app-origin messages | Yes | `smb_message_echoes`; supported companion clients only | Merge with normal message stream by source occurrence, not receive order |
| Delivery events for a known history entry | Yes | `/{MESSAGE_HISTORY_ID}/events`, `whatsapp_business_management`, cursor paging; statuses `ACCEPTED`, `SENT`, `DELIVERED`, `READ`, `ERROR` plus occurrence/status time, app, webhook URI/update state | Diagnostic pull, not discovery/backfill |
| Old message aggregate counts/costs | Yes | One year messaging/pricing; 90 days template/group; dimensions and entitlement limitations | Analytics fact tables, explicitly non-content |
| Current account/template/phone state | Yes | Permissions and owned/shared role | Periodic snapshots; cannot infer prior states before capture |
| Missed webhooks after seven-day retry horizon | No general replay | No sequence/cursor and no message listing | Declare unrecoverable content gap; use reconciliation only for pullable control/analytics state |
| Call recording/transcript | Only if opted in on the call | Delivered after call; seven-day retention | Immediate artifact custody; no retroactive generation |

Coexistence history organization is explicit:

- phase `0`: onboarding day 0–1;
- phase `1`: day 1–90;
- phase `2`: day 90–180;
- `chunk_order` orders chunks within a phase, which can arrive out of order;
- `progress:100` marks overall completion;
- a phase with no data emits no webhook;
- one webhook can contain thousands of messages;
- history status values include `DELIVERED`, `ERROR`, `PENDING`, `PLAYED`, `READ`, and `SENT`;
- declined sharing produces error `2593109`.

Completion therefore needs an explicit sync request ID, observed phase/chunk set, progress, idle
timeout, and terminal declined/complete/incomplete state. A missing phase event is not a gap by
itself. Offboard/re-onboard solely to repeat the one-time sync is operationally disruptive and is
not a normal retry strategy.

Unsupported approaches are intentionally out of scope: WhatsApp Web scraping, browser automation,
reverse-engineered client protocols, consumer backups, and personal-account device extraction are
not official Business Platform ingestion channels.

## 12. Live ingestion contract and reliability

### 12.1 Enrollment

1. Create/approve a Business-type Meta app and business portfolio relationship.
2. Obtain App Review/Advanced Access appropriate to the operating model:
   `whatsapp_business_messaging`, `whatsapp_business_management`, and `business_management` only
   where the business-level asset query requires it.
3. Use a System User access token for production; user tokens are short-lived. Store only a secret
   reference and bind token/app/portfolio/account/phone permissions to installation generation.
4. Use current Embedded Signup (v5 preferred at this snapshot; v2/v3 were deprecated
   2026-10-15) for partner onboarding. Capture the exact session completion assets and code exchange.
5. Register/confirm the phone as required, but follow the new account-model transition: 2FA PIN is
   being removed for eligible numbers while the registration contract still asks callers to send a
   valid six-digit value until Meta changes the API.
6. Configure callback verification, subscribe the app to every required field, and subscribe the
   app to each Messaging account. Store and periodically audit `subscribed_apps` and any account or
   phone webhook override.

### 12.2 HTTP acceptance

- Verification GET: validate the configured verify token and return `hub.challenge` only for the
  expected `hub.mode=subscribe` request.
- Event POST: retain exact bytes, verify `X-Hub-Signature-256` as HMAC-SHA-256 with the app secret,
  then bind the payload account/phone to current trusted installation authority.
- Support mTLS. Do not depend solely on Meta IP allowlists because Meta states the ranges change.
- Enforce the 3 MB request limit before parsing; bound nesting, object counts, strings, and child
  fan-out after custody.
- Return exactly HTTP `200` only after object-store and raw-broker confirmation. Parsing,
  normalization, media fetch, OCR, Flow processing, and Evidence writes are asynchronous.
- A bad signature/unknown authority is not acknowledged as accepted. A valid but unknown schema is
  durably quarantined, then acknowledged to avoid an unproductive seven-day retry storm.

### 12.3 Delivery semantics

Meta's retry contract creates at-least-once delivery. Dedupe at two layers:

1. exact delivery/body digest to absorb identical HTTP retry;
2. semantic child identity, normally `(phone_number_id, wamid, event kind, provider timestamp,
   recipient)`, because Meta can rebatch the same object into different request bytes.

Do not use request arrival order. Statuses, coexistence chunks, media-bearing history follow-ups,
Flow alerts, and account changes can race or arrive out of order. The source has no global sequence.
Each typed event needs provider time, receive time, and deterministic source identity.

### 12.4 Capacity and rate behavior

- Each registered number supports 80 messages/second by default and eligible automatic upgrade to
  1,000 mps. Coexistence numbers are fixed at 20 mps.
- Throughput includes inbound and outbound messages of all types and is also constrained by account
  rate limits, pair limits, template/messaging limits, quality, and policy enforcement.
- An over-throughput request returns `130429`; an upgrade transition can temporarily return
  `131057` for up to roughly one minute.
- Meta's capacity guidance is webhook capacity of 3x outbound traffic plus 1x expected inbound,
  median response latency at or below 250 ms, and fewer than 1% above one second.
- For a 1,000 mps sender with 30% response rate, design for about 3,300 webhook events/second before
  safety headroom, plus large coexistence chunks and media work.
- Use Graph usage headers and classified errors for adaptive backoff. Preserve per-phone and
  per-Messaging-account budgets; the account-model allows partners to share one phone's throughput.

### 12.5 Completeness model

There is no provider cursor against which to prove that all live messages arrived. The strongest
honest state is:

```text
every accepted HTTP delivery -> exact raw receipt -> every child normalized or quarantined
```

Monitor callback reachability, last delivery by enabled phone, signature failures, raw-to-normalized
lag, duplicate ratio, retry age, unknown enums, media deadline, WABA subscription drift, account
quality/capability events, and outbound send/status mismatch. A send receipt without a status after
an agreed window is an anomaly; it is not proof the message never reached Meta. A callback outage
older than seven days creates an explicit unrecoverable live-content gap.

## 13. Fyralis fit: existing coverage and gaps

Evidence is based on current code, migrations, and tests, not only plans.

| Requirement | Existing Fyralis support | WhatsApp gap/action |
| --- | --- | --- |
| Trusted installation/generation | `AcquisitionInstallationV1`, generation/authority digest, secret references, leases | Add WhatsApp authority with app, portfolio, Messaging account(s), phone/WAAC IDs, fields, feature flags, Graph version; never trust payload tenant |
| Exact raw custody | `RawCaptureCommandV2`, immutable content-addressed raw object, confirmed raw broker receipt | Reuse. Add HTTP headers/signature receipt and request authority; `resource_id` should be delivery digest, not a guessed wamid |
| Acknowledge after custody | Fireflies `accept_fireflies_webhook_v2` proves exact-byte HMAC then shared custody | Reuse pattern. Implement Meta verification/HMAC/mTLS and only-200 contract; app-secret rotation and account overrides are new |
| Normalization/DLQ/redrive | Shared strict normalizer and durable normalized/control/DLQ receipts | Reuse. WhatsApp requires tolerant outer expansion, child fan-out lineage, unknown-field quarantine, and feature-specific typed variants |
| Pull/backfill lanes | Shared live/backfill resources, leases, cursor/checkpoint, bounded ranges | Standard message history cannot use this. Coexistence needs phase/chunk/progress state, not a normal page cursor. Management/analytics can use pull lanes |
| Message normalization | Slack and Telegram have source-specific message models; Evidence supports `MESSAGE` | No WhatsApp model/normalizer/adapter. Add BSUID identity, context graph, status journal, edit/revoke, commerce, and history occurrence semantics |
| Media descriptor/custody | Telegram media descriptors, availability states, limits, document adaptation and app-level access/projection | Reuse concepts, not Telegram contracts. Add five-minute URL renewal, seven-day deadline, SHA-256/size verification, call artifacts, and media-unavailable reason |
| Document projection | Shared `DocumentOccurrence`, deterministic structural normalization, entitlement updates | Suitable after safe hydration for text/PDF and call-transcript JSON. Office/media extraction remains separately gated; contact cards/Flow JSON are not automatically documents |
| Lifecycle | Telegram lifecycle state/mutations and immutable Evidence/current overlays | Add message revoke/edit, identity rotation, account/partner removal, media expiry, group membership, Flow lifecycle, and phone/account capability controls |
| Access | Evidence access assertions and trusted source authority; Telegram dialog audiences; document entitlements | WhatsApp exposes no internal-agent/per-message ACL for 1:1 chats. Define trusted tenant compartments per business phone/Messaging account. Groups membership is customer membership, not Fyralis-user authorization |
| Normalized envelope | V1 supports evidence snapshot, access, item lifecycle, project lifecycle; source relationships/namespaces are closed literals | Extend with WhatsApp relationship/namespace and trusted authority or introduce a governed WhatsApp adapter contract. Current types cannot represent phone/thread/media/call/Flow primary objects |
| Adapter/coordinator | Jira/GitHub/Slack adapters and shared coordinator durable outcomes | Add WhatsApp adapter and composition wiring. Existing adapter result unions do not include WhatsApp |
| Reconciliation | Pull connectors can compare provider inventory/head/access | No live message inventory exists. Reconcile only owned sends/statuses, management assets, analytics, groups/Flows where APIs support it; report content completeness as unprovable |
| Deployment/live proof | Repository records local/provider-free connector gates and no broad production qualification | No WhatsApp package, tests, migrations, run command, credentials, sandbox/live proof, rate/capacity proof, or operations receipt exists |

### 13.1 Required relationship additions

The current `SourceGroundedPrimaryObjectClaimV1` has only Telegram dialog/media relationships for a
chat-like source. WhatsApp needs explicitly governed values such as:

```text
message_belongs_to_whatsapp_thread  / whatsapp.thread.identity.v1
document_is_whatsapp_media_occurrence / whatsapp.media.identity.v1
call_belongs_to_whatsapp_thread / whatsapp.call.identity.v1
document_is_whatsapp_call_transcript / whatsapp.call_transcript.identity.v1
flow_response_belongs_to_whatsapp_thread / whatsapp.flow_response.identity.v1
```

Do not reuse Telegram namespaces. A WhatsApp thread key should be based on trusted phone-number ID
and portfolio-scoped BSUID (or group ID), not on a mutable/optional phone number.

## 14. Recommended canonical schema

Keep raw provider payloads immutable and project them into narrow relational/event contracts.

### 14.1 Installation and authority

```text
whatsapp_installation(
  tenant_id, source_instance_id, connector_installation_id, generation,
  app_id, business_portfolio_id, graph_version,
  messaging_account_ids[], phone_number_ids[], waac_ids[],
  token_secret_ref, app_secret_ref, enabled_features[], subscribed_fields[],
  authority_digest, enabled, valid_from, revoked_at
)
```

One phone can have multiple Messaging accounts; model the association table with partner/app role,
webhook role (primary/standby), billing attribution, and effective interval.

### 14.2 Raw delivery and child lineage

```text
whatsapp_webhook_delivery(
  installation_generation, raw_object_key, raw_sha256, received_at,
  signature_key_version, signature_valid, mtls_identity,
  http_metadata_digest, declared_object, graph_version, custody_receipt
)

whatsapp_webhook_change(
  raw_sha256, entry_ordinal, change_ordinal, entry_id,
  field, phone_number_id, provider_time, typed_state, quarantine_reason
)
```

### 14.3 Messaging

```text
whatsapp_user_observation(
  portfolio_id, bsuid, parent_bsuid?, wa_id?, phone_number?,
  profile_name?, username?, identity_key_hash?, observed_at, source_delivery
)

whatsapp_message_occurrence(
  phone_number_id, wamid, thread_key, direction, source_channel,
  sender_bsuid?, sender_phone?, sender_wa_id?, type,
  provider_timestamp, received_at, raw_child_locator,
  content_json, content_digest, context_wamid?, source_created_at
)

whatsapp_message_relation(
  source_wamid, relation_type, target_wamid_or_call_id,
  product_catalog_id?, product_retailer_id?, relation_payload
)

whatsapp_message_lifecycle_event(
  original_wamid, event_kind, event_wamid?, provider_timestamp,
  replacement_content_digest?, source_channel, raw_child_locator
)

whatsapp_status_event(
  phone_number_id, wamid, recipient_key, status, provider_timestamp,
  conversation_json?, pricing_json?, errors_json?, callback_data?, raw_child_locator
)
```

`source_channel` distinguishes Cloud API inbound, owned outbound request, ordinary status,
coexistence history, SMB echo, group, and any future official surface. A message observed in history
and later in a live/echo event should converge by trusted phone identity plus `wamid`, while retaining
both occurrences and their different provider metadata.

### 14.4 Artifacts and optional products

```text
whatsapp_media_occurrence(
  phone_number_id, owner_kind, owner_id, ordinal, media_id,
  media_kind, declared_mime, declared_sha256, declared_size,
  url_expires_at, media_id_expires_at, capture_state, blob_digest?, failure_reason?
)

whatsapp_history_sync(
  request_id, phone_number_id, requested_at, consent_outcome,
  phases_seen[], max_progress, terminal_state, completed_at?, error_json?
)

whatsapp_group_event(... group_id, type, membership/settings payload, provider_timestamp ...)
whatsapp_call_event(... wacid, event, direction, times, status, SDP digest, identities ...)
whatsapp_flow_response(... wamid, flow_token_digest, response_json, context_wamid ...)
whatsapp_management_snapshot(resource_kind, resource_id, requested_fields, as_of, raw_lineage)
whatsapp_analytics_point(metric, dimensions_json, interval_start, interval_end, values_json, as_of)
```

Never store an access token, app secret, Flow private RSA key, raw SDP, short-lived media URL, or
decrypted Flow submission in ordinary logs/metrics. SDP may reveal network information; store exact
raw only in restricted custody and expose a digest/typed subset operationally.

### 14.5 Revision and Evidence semantics

- Ordinary incoming chat messages: `IMMUTABLE_EVENT`.
- Coexistence edit: new revision/lifecycle event linked to the original; do not rewrite raw bytes.
- Revoke: restrictive lifecycle transition; current serving hides content immediately while audit
  custody remains under retention policy.
- Status/pricing/read/play events: operational/event facts, not new message-body revisions and not
  standalone semantic Evidence by default.
- Contact cards, coordinates, orders, Flows submissions, calls, and transcripts require explicit
  semantic-use and privacy decisions before entering model-visible Evidence.
- Management/analytics snapshots belong in operational/control stores unless a named product need
  authorizes semantic Evidence.

## 15. Production requirements and easy-to-miss risks

### Authentication and onboarding

- Advanced Access/App Review differs for a business's own assets versus a solution provider acting
  for clients. Test the exact owned/shared account path.
- Store system-user token expiry/rotation and app-secret version. HMAC verification needs the app
  secret even when Graph calls use a different token.
- Callback verification, app-level field subscription, and Messaging-account subscription are
  separate steps. Audit all three plus overrides.
- Embedded Signup session logging and version are contractual dependencies. Persist the completion
  event, returned asset IDs, code-exchange receipt, and generation.
- On offboarding/`PARTNER_REMOVED`/token invalidation, fence new capture and hide current Evidence
  immediately; retain immutable custody only under policy.

### Privacy, policy, and compliance

- Follow the WhatsApp Business Messaging Policy and obtain opt-in before business-initiated
  messages; honor user preference/opt-out events. CTWA attribution is not a universal marketing
  consent record.
- Establish purpose, retention, deletion/DSAR, legal hold, and access policies for chat content,
  phone/BSUID aliases, contact cards, locations, payments, recordings, and transcripts.
- Cloud API delivers content to the business/system. Do not describe business-side stored copies as
  inaccessible end-to-end ciphertext.
- Default-deny model exposure for arbitrary Flow fields, vCards, coordinates, payment/order data,
  and call artifacts. Minimize and redact before indexing.
- The source does not expose which internal human agent may read each 1:1 conversation. Fyralis
  authorization must be configured from trusted business ownership/compartments, never inferred
  from participants.

### Data residency

WhatsApp Local Storage is configured per phone number. Message text, media, and template parameters
can be localized at rest, while Cloud API may process them internationally for up to 60 minutes.
Enabling/changing the setting requires the number to be unregistered and then re-registered; media
is phone-scoped. Monitor `settings.storage_configuration` and `data_localization_region`.

The Meta-hosted contact book is an explicit exception to assume through: when a user shares contact
information, Meta may extract and store the phone number on Meta data centers even for Local Storage
businesses. Review this with residency/privacy owners before enabling contact-book behavior.

### Media and parsing

- Queue media immediately after raw custody, with deadline/SLO well inside seven days.
- Retry an expired URL by requesting a fresh one; a `404` after refresh/token renewal becomes an
  explicit unavailable outcome.
- Verify digest/size, sniff MIME, scan malware, and parse in a resource-limited sandbox. Store original
  bytes and derived text separately with lineage.
- History media placeholders older than 14 days are permanent source limitations, not connector
  failures.
- Recording/transcript availability is seven days from its availability webhook, not call start.

### Versioning and lifecycle

- Pin Graph version per installation/capture and maintain N/N-1 payload fixtures. Meta fields and
  enum sets evolve independently of repository releases.
- Preserve unknown fields/enums and alert; reject unsafe typed use without losing custody.
- Account-model migration is mid-rollout at the conceptual/API boundary: current IDs work, WAAC APIs
  and `whatsapp_account` webhook are planned for 2027, and phone-path APIs plan mandatory WAAC use in
  H1 2028. Keep both slots now.
- Do not treat missing management data as deletion. Require an authoritative delete/offboarding
  event or certified complete inventory.
- Standard Cloud API generally cannot reconcile edits/deletes of earlier inbound content by pull.
  Absence never means revoked.

### Monitoring and runbooks

At minimum expose privacy-safe metrics for:

```text
webhook verify/signature/mTLS failures
HTTP status and p50/p95/p99 acknowledgement latency
delivery bytes, entries, changes, child fan-out and duplicates
last valid delivery by phone and subscribed field
raw/normalized/DLQ lag and oldest retry
unknown field/type/enum counts by Graph version
outbound accepted -> sent/delivered/read/played/failed aging
media queued/downloaded/verified/unavailable and nearest expiry
coexistence phase/chunk/progress and sync terminal state
subscription/override drift, token expiry, account capability/quality
Flow/call/group feature health and artifact deadlines
analytics polling watermark and revision/restatement rate
Meta delivery cost plus connector object-storage/egress/compute cost
```

Runbooks need signature-secret rotation, token expiry, account unsubscribe/offboarding, callback
outage, seven-day replay loss, subscription drift, mass duplicate retry, media backlog, unknown
schema, quality/policy enforcement, throughput upgrade pause, analytics restatement, and scoped purge.

### Cost

- WhatsApp pricing is per delivered message and varies by recipient market, message category, and
  effective date; pricing rules changed on 2026-10-01. Use status pricing plus pricing analytics,
  not a hardcoded calculator.
- Marketing, utility, authentication, authentication-international, service/free-tier, groups, and
  free-entry-point rules differ. Volume tiers apply to eligible utility/authentication traffic.
- Messages sent only to create probes or open windows can be billable. Test traffic must use official
  test numbers/sandboxes where possible.
- Calling, recording, and transcription have feature-specific pricing. Recording/transcription are
  documented free today with future charges planned.
- Meta API ingestion does not remove Fyralis costs: webhook compute, Kafka, raw/object retention,
  media egress/storage, malware/OCR/document parsing, transcript indexing, DLQ, and compliance purge.

## 16. Recommended delivery gates

| Gate | Smallest executable proof | Explicitly not claimed |
| --- | --- | --- |
| WA0 — contract | Current Graph-version fixtures for every enabled field/type; authority/account/BSUID model; unknown handling | Live compatibility |
| WA1 — webhook custody | Verify token, HMAC, optional mTLS, 3 MB limits, exact S3+Kafka custody before `200`, duplicate/retry tests | Typed Evidence or media success |
| WA2 — 1:1 core | Text/context/reaction/location/contact/interactive/order typed models; owned outbound archive; append-only status/error journal | History completeness, restricted-data model use |
| WA3 — media | Immediate metadata/download, URL refresh, digest/size/MIME verification, unavailable states, safe document projection | All formats OCR/understanding |
| WA4 — authority/control | Phone/profile/template/subscription snapshots, account/quality/template fields, pricing/messaging analytics | Message reconciliation |
| WA5 — coexistence (optional) | Current Embedded Signup, one-time contacts/history, phase/chunk/progress, echoes, 14-day media, offboarding | Universal history or group history |
| WA6 — optional feature rows | Independently certify Groups, Calling, recording/transcript, Flows, payments, and multi-partner routing | Cross-feature production readiness |
| WA7 — live shadow/canary | Consenting account/test number, webhook capacity, subscription drift, cost, privacy, outage/media-expiry drills, zero silent accepted-delivery loss | Broader tenant/account readiness |

Each enabled matrix row should be keyed at least by:

```text
connector=whatsapp
graph_version
account_model_phase
onboarding_mode = direct | partner | coexistence
resource = 1to1 | media | management | analytics | group | call | flow | payment
revision_mode
access_class
local_storage_region
```

## 17. Change lifecycle for this research artifact

- **Added:** this research/design input only.
- **Modified runtime paths:** none.
- **Contracts/schemas/migrations/configuration:** none.
- **Tests/proof artifacts:** none.
- **Superseded/retired/deleted:** none.
- **Preserved deliberately:** all current connector code, migrations, tests, receipts, and historical
  plans.
- **Compatibility paths/flags:** none introduced.
- **Deferred implementation:** not recorded as a repository TODO because no implementation scope or
  deferral was agreed in this research request. The gates above are recommendations, not authorized
  backlog items.

## 18. Primary-source registry

Meta documentation is versioned and some pages describe staged 2026–2028 rollouts. Re-check the
selected Graph version and account entitlement at implementation time.

### Platform, accounts, auth, and onboarding

- [Official Meta WhatsApp Business Platform Postman workspace](https://www.postman.com/meta/whatsapp-business-platform/overview)
- [WhatsApp Cloud API official collection](https://www.postman.com/meta/whatsapp-business-platform/documentation/wlk6lh4/whatsapp-cloud-api)
- [Cloud API messages collection](https://www.postman.com/meta/whatsapp-business-platform/folder/o48mro7/messages)
- [Account model evolution](https://developers.facebook.com/documentation/business-messaging/whatsapp/account-model-evolution/)
- [Managing Messaging accounts](https://developers.facebook.com/documentation/business-messaging/whatsapp/account-model-evolution/messaging/)
- [Embedded Signup official collection](https://www.postman.com/meta/whatsapp-business-platform/documentation/du6gzjv/embedded-signup)
- [Onboard WhatsApp Business app users / coexistence](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/onboarding-business-app-users)
- [Business-scoped user IDs and usernames](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids)

### Webhooks, messages, history, and media

- [Webhook overview and delivery contract](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview)
- [`messages` webhook reference](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages)
- [Current message subtype reference tree](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/text)
- [Status webhook reference](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/status)
- [Coexistence `history` webhook reference](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/history)
- [WhatsApp Business Message History Events API](https://developers.facebook.com/documentation/business-messaging/whatsapp/reference/message-history/whatsapp-business-message-history-events-api)
- [Media API, retention, and supported formats](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/media)
- [Official Postman media download request](https://www.postman.com/meta/whatsapp-business-platform/request/zsq66eh/download-media)
- [Throughput and webhook capacity](https://developers.facebook.com/documentation/business-messaging/whatsapp/throughput)

### Management, analytics, and optional products

- [WhatsApp Business Management API official collection](https://www.postman.com/meta/whatsapp-business-platform/documentation/3kru5r6/moved-whatsapp-business-management-api)
- [Analytics](https://developers.facebook.com/documentation/business-messaging/whatsapp/analytics)
- [Groups API: get started](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/get-started)
- [Groups webhooks](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/webhooks)
- [Cloud API Calling](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling)
- [User-initiated call flow and webhook fields](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/user-initiated-calls)
- [Business-initiated calls](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/business-initiated-calls)
- [Call permissions](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/user-call-permissions)
- [Call recording](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/call-recording)
- [Call transcription and transcript schema](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/call-transcription)
- [Flows API official collection](https://www.postman.com/meta/whatsapp-business-platform/documentation/y5swede/moved-whatsapp-flows-api)
- [Flows API control plane](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/flowsapi)
- [Flows webhooks and completion response](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/flowswebhooks)
- [Flow endpoint encryption/data exchange](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/implementingyourflowendpoint)
- [Flows encryption keys](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/whatsapp-business-encryption)

### Policy, privacy, residency, and pricing

- [WhatsApp Business Messaging Policy](https://www.whatsapp.com/legal/business-policy/)
- [WhatsApp Business terms index](https://www.whatsapp.com/legal/business-terms/)
- [Business Data Transfer Addendum](https://www.whatsapp.com/legal/business-data-transfer-addendum)
- [WhatsApp privacy questions](https://www.whatsapp.com/privacyquestions)
- [Local Storage](https://developers.facebook.com/documentation/business-messaging/whatsapp/local-storage)
- [WhatsApp Business Platform pricing](https://business.whatsapp.com/products/platform-pricing)
