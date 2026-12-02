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
npm --prefix services/whatsapp-gateway ci
npm --prefix services/whatsapp-gateway run build
FYRALIS_WHATSAPP_SIMULATED_KAFKA=127.0.0.1:9092 \
FYRALIS_WHATSAPP_SIMULATED_S3=http://127.0.0.1:9000 \
  uv run --extra ingestion-runtime pytest -q tests/app/test_jagadamba_whatsapp_intake.py
```

This service links one tenant-owned WhatsApp account through Baileys. It accepts direct text,
audio, video, image and document messages. Media bytes are streamed through a bounded local spool
into private S3-compatible object storage; Kafka and PostgreSQL contain metadata and object
pointers only. The control topic accepts three exact contracts: historical metadata
acknowledgements (`whatsapp-gateway-acknowledgement-v1`), final text-question results
(`whatsapp-gateway-reply-v1`) and stored-Evidence media results
(`whatsapp-gateway-media-reply-v1`). All are source-matched to the durable inbound event before Baileys
sends the exact reply text to the originating chat. Baileys auth and replay material are
AES-256-GCM encrypted before PostgreSQL storage, scoped to one tenant/installation/generation, and
guarded by a renewable single-owner lease. Media processing is opt-in: audio, PNG/JPEG/WebP images
and bounded PDFs are supported; video is a terminal unsupported outcome.

The encryption key remains external secret material. This local design proves encrypted custody,
atomic database mutation and restart fencing; it does not qualify production key management,
target deployment, WhatsApp support policy, HA operation, retention or backup procedures.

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

3. Copy `services/whatsapp-gateway/.env.example` to a private file outside the repository, fill its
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
   intelligent text Q&A, first select `FYRALIS_WHATSAPP_MODE=bot`, configure a nonempty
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
   Ask is separately enabled in restricted `bot` mode and both workers use the exact same
   principal, a valid explicit caption runs the existing Product Ask path only after the exact
   attachment Evidence has been published and authorized-reread.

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
   cd services/whatsapp-gateway
   npm ci
   npm run build
   npm start
   ```

   On the first generation only, scan the terminal QR through **WhatsApp → Linked devices → Link a
   device**. No QR image is written to disk. On the first secure startup of an existing phase-one
   installation, the gateway imports its legacy Baileys files and acknowledgement state into the
   encrypted database transaction, records a non-secret inventory receipt, then removes the
   plaintext files. A conflicting legacy/encrypted snapshot fails closed.

   In the default `company` mode, message the paired company account from another number. Use `bot`
   for an explicit E.164 sender allowlist or `self-chat` for paired-account diagnostics. Intelligent
   `@ask-fyralis` text Q&A is intentionally enabled by the core only for the restricted `bot`
   allowlist pilot; open `company` mode retains metadata-only behavior. Groups,
   broadcasts, newsletters, Status and unknown JID families are ignored. Company mode admits direct
   phone and LID chats; bot mode rejects unresolved LIDs rather than guessing their phone identity.

6. From one number in `FYRALIS_WHATSAPP_ALLOWED_USERS`, send a self-contained command such as
   `@ask-fyralis What is blocking the F-77 release?`. Fyralis removes the prefix, runs one durable
   Product Ask request and returns the authorized answer, clarification or safe unavailable reply
   to that same chat. Plain `hello` remains metadata-only, while a bare `@ask-fyralis` returns usage
   guidance without a model call.

   For a media-backed question, attach supported media and place the same command in its caption.
   An audio question that needs a caption must be sent as a document rather than as a native voice
   note. The caption is parsed only as an explicit command; it is not supplied to speech or vision.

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
dead-lettered. Logout
cryptographically revokes the current session snapshot. Re-pairing requires a fresh installation
generation; a revoked generation cannot silently become a new identity.
