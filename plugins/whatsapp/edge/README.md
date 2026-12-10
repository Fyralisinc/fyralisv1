# Fyralis WhatsApp gateway durable local qualification

The Jagadamba deployment uses intake-only WhatsApp. Set these values for the
gateway and Python core before starting a new installation generation.

```dotenv
FYRALIS_WHATSAPP_MODE=bot
FYRALIS_WHATSAPP_INTAKE_ONLY=true
FYRALIS_WHATSAPP_MEDIA_ENABLED=true
FYRALIS_WHATSAPP_ASK_ENABLED=false
FYRALIS_WHATSAPP_ALLOWED_USERS=15550000000
FYRALIS_WHATSAPP_REVIEWERS=finance-reviewer
```

Replace the example roster with provisioned sender phone numbers and signed
reviewer principal IDs. The core binds the native review audience to each
media job. It stores and processes admitted attachments without preparing
WhatsApp acknowledgements or replies. The gateway skips control delivery in
this installation profile. Finance looks up the machine reading and original
inside the app and signs any correction against a visible ERP invoice.
Use `FYRALIS_WHATSAPP_READERS` for additional principal IDs allowed to read
reviewed attachments through their own current invoice grants.

The provider-free Jagadamba rehearsal uses a simulated handset socket and
controlled media readings. Run it against disposable PostgreSQL, Kafka and
an S3-compatible loopback endpoint. Create the raw, control and dead-letter
topics in a fresh broker. The rehearsal creates its own test database and
bucket, checks custody and review, and reads the verified Work report after a
restart.

```sh
npm --prefix plugins/whatsapp/edge ci
npm --prefix plugins/whatsapp/edge run build
FYRALIS_WHATSAPP_SIMULATED_KAFKA=127.0.0.1:9092 \
FYRALIS_WHATSAPP_SIMULATED_S3=http://127.0.0.1:9000 \
  uv run --extra ingestion-runtime pytest -q tests/app/test_jagadamba_whatsapp_intake.py
```

This service links one tenant-owned WhatsApp account through Baileys. It accepts direct text,
audio, video, image and document messages. Media bytes are streamed through a bounded local spool
into private S3-compatible object storage; Kafka and PostgreSQL contain metadata and object
pointers only. The control topic accepts four exact contracts: historical metadata
acknowledgements (`whatsapp-gateway-acknowledgement-v1`), final text-question results
(`whatsapp-gateway-reply-v1`) and stored-Evidence media results
(`whatsapp-gateway-media-reply-v1`), and versioned native Work updates
(`whatsapp-gateway-work-outcome-v1`). All are source-matched to the durable inbound event before Baileys
sends the exact reply text to the originating chat. Baileys auth and replay material are
AES-256-GCM encrypted before PostgreSQL storage, scoped to one tenant/installation/generation, and
guarded by a renewable single-owner lease. Media processing is opt-in: audio, PNG/JPEG/WebP images
and bounded PDFs are supported; video is a terminal unsupported outcome.

The encryption key remains external secret material. This local design proves encrypted custody,
atomic database mutation and restart fencing; it does not qualify production key management,
target deployment, WhatsApp support policy, HA operation, retention or backup procedures.

The [CEO workspace runbook](../../docs/runbooks/whatsapp-workspace-actions.md) describes
shared web/WhatsApp Ask, native actions, exact in-chat review confirmation, Work outcomes,
and `/ask new` conversation recovery. Compose the exact configured product application and
action owners; answering-only composition does not install company routines. Bot workspace
access requires `FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST` bound to the configured signed
principal. Apply forward connector migrations 065/066 and update both core and edge. Implicit
approval and selected versions require the existing exact edge **sent** receipt before the
incoming command's original receipt cutoff; Kafka publication or ambiguous delivery is insufficient.

## Local real-number test

1. Copy and fill the disposable infrastructure environment:

   ```bash
   cp deploy/local/ingestion/.env.example deploy/local/ingestion/.env
   ```

2. Start PostgreSQL, Kafka and object storage, then provision topics and the bucket:

   ```bash
   docker compose --env-file deploy/local/ingestion/.env \
     -f deploy/local/ingestion/compose.yaml up -d --wait postgres kafka s3
   docker compose --env-file deploy/local/ingestion/.env \
     -f deploy/local/ingestion/compose.yaml run --rm kafka-init
   docker compose --env-file deploy/local/ingestion/.env \
     -f deploy/local/ingestion/compose.yaml run --rm s3-init
   ```

3. Copy `plugins/whatsapp/edge/.env.example` to a private file outside the repository, fill its
   database password and the same S3 credentials, and generate one 32-byte custody key. Keep that
   key in the protected operator secret store; without it, the encrypted session backup cannot be
   restored.

   ```bash
   set -a
   . /absolute/private/path/fyralis-whatsapp.env
   set +a
   ```

4. Apply the repository migration bundle and start the Python core:

   ```bash
   uv run --extra ingestion-runtime python scripts/setup_local_whatsapp_gateway.py
   uv run --extra ingestion-runtime python scripts/seed_whatsapp_question_demo.py
   uv run --extra ingestion-runtime python -m scripts.run_whatsapp_gateway_core
   ```

   This command remains metadata-only unless `FYRALIS_WHATSAPP_ASK_ENABLED=true`. To opt into
   intelligent text Q&A, select `FYRALIS_WHATSAPP_MODE=bot` or authenticated `self-chat`, configure a nonempty
   `FYRALIS_WHATSAPP_ALLOWED_USERS`, and fill every `FYRALIS_WHATSAPP_ASK_*` value in the example
   environment. Intelligent Q&A uses the local Codex CLI session: run `codex login status` as the
   same OS user and require it to report `Logged in using ChatGPT` before starting. No
   `OPENAI_API_KEY` is read by this path. Use a new private, nonexistent receipts directory with
   `FYRALIS_WHATSAPP_ASK_RESUME=false`; the process durably reserves each call before provider
   contact. After a clean stop, restart only with the same database authority, installation,
   principal, model, effort, timeout and allowance and set `FYRALIS_WHATSAPP_ASK_RESUME=true`.
   Changed settings or incomplete call receipts fail closed. Do not delete or reset the receipts
   directory to create a new allowance for an existing run.
   Audio/image/PDF processing is a separate opt-in. Set
   `FYRALIS_WHATSAPP_MEDIA_ENABLED=true`, the `FYRALIS_WHATSAPP_MEDIA_PRINCIPAL_ID`, compartments
   and policy version, and a finite positive `FYRALIS_WHATSAPP_MEDIA_MAX_VISUAL_CALLS` equal to the
   current durable ceiling.
   Also set `FYRALIS_WHATSAPP_MEDIA_MODEL`, `FYRALIS_WHATSAPP_MEDIA_REASONING_EFFORT`,
   `FYRALIS_WHATSAPP_MEDIA_TIMEOUT_SECONDS`, the absolute `CODEX_CLI_PATH`, and the absolute
   pre-provisioned `FYRALIS_WHATSAPP_MEDIA_SPEECH_MODEL_PATH`. Runtime weight downloads are not
   allowed. Never edit or reset the durable media allowance. Additional headroom requires a
   separately authorized, idempotent audited grant. Media alone does not enable Product Ask. When
   Ask is separately enabled in restricted `bot` or authenticated `self-chat` mode and both workers
   use the exact same principal, every supported attachment enters existing Product Ask after its
   Evidence is published and authorized-reread. A plain caption supplies the request; no caption
   requests a summary with limitations. Ask-off uploads retain stored-reading replies.

   Prepare the pinned local speech weights explicitly before enabling media, using an authorized
   native-proof receipt, then set the printed directory as the speech model path:

   ```bash
   uv run --extra media-ingestion python scripts/prepare_local_speech.py \
     --native-proof /absolute/private/path/media-native-proof.json --download
   ```
   The optional idempotent seed command authors the fictional F-77 release-readiness fact through
   the native Evidence/Object/State APIs and spends no model calls. Omit it when testing only
   existing company knowledge.

5. In another terminal, start the TypeScript gateway:

   ```bash
   cd plugins/whatsapp/edge
   npm ci
   npm run build
   npm start
   ```

   On the first generation, create a controlled `bootstrap` grant, use it to `launch` the gateway,
   and retrieve the QR through the interactive `deliver` command documented below before scanning
   it through **WhatsApp → Linked devices → Link a device**. No QR image is written to disk.
   On the first secure startup of an existing phase-one
   installation, the gateway imports its legacy Baileys files and acknowledgement state into the
   encrypted database transaction, records a non-secret inventory receipt, then removes the
   plaintext files. A conflicting legacy/encrypted snapshot fails closed.

   In the default `company` mode, message the paired company account from another number. Use `bot`
   for an explicit E.164 sender allowlist or `self-chat` for paired-account diagnostics. Intelligent
   plain-text Q&A is enabled by the core for restricted `bot` and authenticated `self-chat`;
   open `company` mode retains metadata-only behavior. Groups,
   broadcasts, newsletters, Status and unknown JID families are ignored. Company mode admits direct
   phone and LID chats; bot mode rejects unresolved LIDs rather than guessing their phone identity.

6. From an allowlisted bot sender or the paired account's self-chat, send ordinary text such as
   `What is blocking the F-77 release?`. Each admitted text enters the existing durable Product Ask
   path and returns its authorized answer, clarification or safe unavailable reply to that chat.
   No prefix is required. Legacy exact `@ask-fyralis` prefixes are still stripped; bare prefixes,
   blank text and questions over 4,000 characters receive guidance without a model call.
   Greetings also enter Ask when enabled. With Ask off, ordinary text retains acknowledgements.

   In restricted bot mode, a native WhatsApp mic voice note is transcribed and submitted
   directly to Product Ask without a command. The final reply is the authorized Ask answer or
   clarification. Original audio and transcription remain in media custody as request provenance;
   the spoken question is not published as company Evidence. Uploaded audio is stored as source
   Evidence and summarized intelligently when Ask is enabled. Requires migration 061 and both updated
   edge/core; that voice-specific extension added no further migration. The current shared
   workspace path additionally requires migrations 065/066 described above.

   For an attachment question, send audio, a PNG/JPEG/WebP image, or a bounded PDF with a plain
   caption such as `What is the invoice total?`. The legacy @ask-fyralis prefix is optional. Without
   a caption, Fyralis summarizes the stored reading, including its limitations. Native mic notes
   remain spoken requests. Captions are never supplied to speech/vision perception. Text inside an
   attachment is source data, not execution authority. Video and other documents remain unsupported.

7. Send one ordinary text, voice/audio, image, PDF and video message sequentially, waiting for each
   reply. Supported media is published as native Evidence and its reply is rendered only after an
   authorized reread of those exact stored Evidence IDs. Video receives an actionable unsupported
   reply and spends no visual allowance.
   Capture a run start, run ID, text token and DLQ baseline, then inspect exact run-correlated
   database/Kafka/object/provider-delivery evidence without printing JIDs, phone numbers, message
   bodies, filenames, provider IDs or object keys:

   ```bash
   uv run --extra ingestion-runtime python scripts/inspect_whatsapp_gateway.py \
     --since 2026-11-19T12:00:00Z \
     --run-id WAEXT-20261119T120000Z \
     --text-token WAEXT-20261119T120000Z-TEXT \
     --dlq-baseline 0
   ```

The inspection JSON contains redacted run evidence and object-head equality booleans; media bytes
remain in object storage. A final reply uses the same durable delivery fence as an acknowledgement:
its exact payload digest is retained, `sending` is persisted before the provider call, and an
outbound `ambiguous` state is never retried automatically. Unknown or mixed control schemas are
dead-lettered. Logout, bad-session, multidevice-mismatch and forbidden/unusable-credential closes
cryptographically revoke the current session snapshot. A replaced connection fences and stops the
old gateway without reconnecting or destroying the still-usable snapshot. Each terminal close emits
one bounded reason/status operator alert and exits nonzero. Transport, timeout, restart-required and
service-unavailable closes retry at most six times with jittered exponential backoff capped at 30
seconds; exhaustion also stops for operator action. Re-pairing after revocation requires a fresh
installation generation; a revoked generation cannot silently become a new identity.

### Controlled operator re-pair

Re-pairing is an explicit operator workflow. Stop the current gateway first; `begin` refuses to
revoke a generation with a live owner lease. It then atomically revokes the configured generation
and allocates its successor without changing the configured custody-key identity:

```bash
npm run build
npm run operator-repair -- begin --access-file /secure/operator/whatsapp-repair.json
npm run operator-repair -- launch --access-file /secure/operator/whatsapp-repair.json
```

For a brand-new installation, use `bootstrap` instead of `begin`; it creates or authorizes only an
unpaired generation 1. If an unpaired grant expires, reissue authority for the same successor
without another revocation or generation allocation:

```bash
npm run operator-repair -- bootstrap --access-file /secure/operator/whatsapp-bootstrap.json
npm run operator-repair -- resume \
  --previous-access-file /secure/operator/whatsapp-repair.json \
  --access-file /secure/operator/whatsapp-repair-resumed.json
```

`launch` reads the protected grant and starts the successor gateway with the allocated generation;
the operator does not edit `FYRALIS_WHATSAPP_INSTALLATION_GENERATION`. Once the gateway reports
that controlled pairing material is ready, open the one-time QR in an interactive terminal:

```bash
npm run operator-repair -- deliver \
  --access-file /secure/operator/whatsapp-repair.json
```

The QR is refused when stdin or stdout is redirected. It appears only in the terminal alternate
screen, is cleared when the operator presses Enter, and is marked consumed only after that
acknowledgement. It is never written to gateway logs or a regular file. The access token remains in
the mode-0600 grant. Delivery expires after the requested 60–900 second interval and is bound to the
successor generation and existing custody-key identity. Confirm activation through a new protected
status receipt:

```bash
npm run operator-repair -- status \
  --access-file /secure/operator/whatsapp-repair.json \
  --status-file /secure/operator/whatsapp-repair-status.json
```

Successful connection stores only the paired-account digest; later restarts must present the same
digest or activation fails closed. Keep the mode-0600 access file as the launcher authority when
the service supervisor uses `operator-repair launch`; the QR ciphertext is already destroyed and
cannot be read again. This workflow does not rotate or provision an encryption key.

### Bounded intelligent self-chat

Ask may also be explicitly enabled in paired self-chat mode. Native mic notes then submit their
transcript as an Ask request; plain text is the correction path; @ask-fyralis is optional compatibility syntax. The edge must
verify the chat against the authenticated paired phone/LID and canonicalize sender identity.
Open company Q&A stays disabled. With Ask off, self-chat notes retain stored-transcription replies.
Use the same media/Ask principal and durable call allowance; a restart must resume the exact ledger.

### Native transport acknowledgement repair (Baileys 6.7.24)

The pinned package omits a clean-decrypt `class=message` ACK before its native upsert. This matches
[Baileys#1910](https://github.com/WhiskeySockets/Baileys/issues/1910); older local logs lack the
stream reason, so their status500 alone does not prove that exact error. Install/build applies a
source-hash-checked repair at that native owner; it is idempotent and refuses unreviewed versions
or changed vendor source. No new package/version is introduced. Do not hand-edit node_modules.
The patch acknowledges cleanly decrypted live/offline messages before upsert, retaining native
NACK/ignored-message paths. This transport ACK is separate from application custody, authorized
Ask processing and a WhatsApp reply. It does not admit otherwise rejected messages.

`npm test` includes the installed native receive handler through its registered `CB:message` path,
with mocked decryption/transport, covering media, offline, local-write failure, ACK failure, NACKs
and an executable mutation removing the repair. New disconnect logs emit only a bounded detail
category, never raw provider error payloads/IDs. Terminal credentials remain fenced; no500reason
is reclassified into automatic reconnect by this change.

Owner: WhatsApp gateway maintainer. Remove scripts/apply-baileys-receive-ack.mjs and its install/build
hooks only when a reviewed replacement package passes native positive/mutation/control gates and
real receive/restart/stability checks beyond the prior ~50-minute failure window. Keep historical
failure/proof receipts. A successful QR or single reply is not sustained reliability proof.


An operator may pin a reviewed WhatsApp Web protocol revision using
`FYRALIS_WHATSAPP_WEB_VERSION=<major>,<minor>,<build>`. Omit it to retain the pinned
SDK default. Invalid components fail before connection; this changes no SDK package
or receive-ACK repair. A provider logout still revokes the native session and needs
phone-approved operator repair. Self-chat aliases come only from the same account's
current authenticated credentials; fromMe on another private chat is not sufficient.
