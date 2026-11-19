# Fyralis WhatsApp gateway phase one

This service links one tenant-owned WhatsApp account through Baileys. It accepts direct text,
audio, video, image and document messages. Media bytes are streamed through a bounded local spool
into private S3-compatible object storage; Kafka and PostgreSQL contain metadata and object
pointers only. The Fyralis core replies with a metadata acknowledgement. No Evidence, model,
transcription, vision or document extraction path is active.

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

3. Copy `services/whatsapp-gateway/.env.example` to an untracked file outside the repository or
   `.fyralis-whatsapp.env`, fill its database password and the same S3 credentials, then export it:

   ```bash
   set -a
   . ./.fyralis-whatsapp.env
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

   Scan the displayed QR through **WhatsApp → Linked devices → Link a device**. In the default
   `company` mode, message the paired company account from another number. Use `bot` for an
   explicit sender allowlist or `self-chat` for paired-account diagnostics. Groups, broadcasts,
   newsletters and Status are intentionally ignored in this phase.

6. Send one text, voice/audio, video, image and document message. Each accepted message receives a
   reply containing its type and metadata. Inspect all three custody boundaries with:

   ```bash
   uv run --extra ingestion-runtime python scripts/inspect_whatsapp_gateway.py
   ```

The inspection JSON shows full Kafka envelopes, PostgreSQL rows and object-store heads. Media bytes
exist only in object storage. Baileys linked-device state is under the configured state root and
must remain private. To pair another account, stop the gateway and move the exact state root to a
protected evidence location before starting a fresh installation generation; do not delete an
ambiguous live session while it may still own the linked device.
