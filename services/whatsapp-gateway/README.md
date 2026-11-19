# Fyralis WhatsApp gateway durable local qualification

This service links one tenant-owned WhatsApp account through Baileys. It accepts direct text,
audio, video, image and document messages. Media bytes are streamed through a bounded local spool
into private S3-compatible object storage; Kafka and PostgreSQL contain metadata and object
pointers only. The Fyralis core replies with a metadata acknowledgement. Baileys auth and replay
material are AES-256-GCM encrypted before PostgreSQL storage, scoped to one tenant/installation/
generation, and guarded by a renewable single-owner lease. No Evidence, model, transcription,
vision or document extraction path is active.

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
   uv run --extra ingestion-runtime python scripts/run_whatsapp_gateway_core.py
   ```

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
   for an explicit E.164 sender allowlist or `self-chat` for paired-account diagnostics. Groups,
   broadcasts, newsletters, Status and unknown JID families are ignored. Company mode admits direct
   phone and LID chats; bot mode rejects unresolved LIDs rather than guessing their phone identity.

6. Send one text, voice/audio, video and document message sequentially, waiting for each reply.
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
remain in object storage. An outbound `ambiguous` state is never retried automatically. Logout
cryptographically revokes the current session snapshot. Re-pairing requires a fresh installation
generation; a revoked generation cannot silently become a new identity.
