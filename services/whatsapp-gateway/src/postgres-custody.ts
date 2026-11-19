import { randomBytes } from "node:crypto";

import { Pool, type PoolClient } from "pg";

import type { GatewayConfig } from "./config.js";
import { decryptState, encryptState } from "./crypto-state.js";
import type {
  WhatsAppControlDeliveryV1,
  WhatsAppFailureV1,
  WhatsAppInboundMessageV1,
} from "./contracts.js";
import { controlDeliveryId } from "./contracts.js";

export interface SessionSnapshot {
  encrypted: Buffer | null;
  revision: number;
  lifecycle: "pairing" | "active";
}

export interface InboundWork {
  eventId: string;
  encryptedMessage: Buffer;
  payload?: WhatsAppInboundMessageV1;
  attemptCount: number;
  state: "accepted" | "retry_wait" | "publish_pending" | "dlq_pending";
}

export interface ControlDeliveryWork {
  control: WhatsAppControlDeliveryV1;
  attemptCount: number;
}

interface KafkaReceipt {
  topic: string;
  partition: number;
  offset: string;
}

export class PostgresCustody {
  readonly pool: Pool;
  readonly ownerToken = randomBytes(32).toString("hex");

  constructor(readonly config: GatewayConfig, pool?: Pool) {
    this.pool = pool ?? new Pool({ connectionString: config.databaseUrl, max: 4 });
  }

  scope(label: string): string {
    return [
      "fyralis-whatsapp-custody-v1",
      this.config.tenantId,
      this.config.installationId,
      String(this.config.installationGeneration),
      label,
    ].join("\0");
  }

  encrypt(value: Buffer, label: string): Buffer {
    return encryptState(value, this.config.custodyKey, this.scope(label));
  }

  decrypt(value: Buffer, label: string): Buffer {
    return decryptState(value, this.config.custodyKey, this.scope(label));
  }

  async #transaction<T>(operation: (client: PoolClient) => Promise<T>): Promise<T> {
    const client = await this.pool.connect();
    try {
      await client.query("BEGIN");
      await client.query("SELECT set_config('fyralis.tenant_id', $1, true)", [
        this.config.tenantId,
      ]);
      const result = await operation(client);
      await client.query("COMMIT");
      return result;
    } catch (error) {
      await client.query("ROLLBACK").catch(() => undefined);
      throw error;
    } finally {
      client.release();
    }
  }

  #scopeValues(): [string, string, number] {
    return [
      this.config.tenantId,
      this.config.installationId,
      this.config.installationGeneration,
    ];
  }

  async acquireSession(): Promise<SessionSnapshot> {
    return this.#transaction(async (client) => {
      const scope = this.#scopeValues();
      await client.query(
        `INSERT INTO connector_runtime.whatsapp_gateway_sessions (
           tenant_id,installation_id,installation_generation,lifecycle_state,encryption_key_id
         ) VALUES ($1,$2,$3,'pairing',$4)
         ON CONFLICT (tenant_id,installation_id,installation_generation) DO NOTHING`,
        [...scope, this.config.custodyKeyId],
      );
      const selected = await client.query<{
        lifecycle_state: "pairing" | "active" | "revoked";
        auth_snapshot: Buffer | null;
        auth_revision: string;
        encryption_key_id: string;
        owner_token: string | null;
        lease_live: boolean;
      }>(
        `SELECT lifecycle_state,auth_snapshot,auth_revision,encryption_key_id,owner_token,
                lease_expires_at > now() AS lease_live
         FROM connector_runtime.whatsapp_gateway_sessions
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
         FOR UPDATE`,
        scope,
      );
      const row = selected.rows[0];
      if (!row) throw new Error("WhatsApp session row is unavailable");
      if (row.lifecycle_state === "revoked") {
        throw new Error("WhatsApp installation generation is revoked; use a successor generation");
      }
      if (row.encryption_key_id !== this.config.custodyKeyId) {
        throw new Error("WhatsApp custody key identity differs from the durable session");
      }
      if (row.owner_token && row.owner_token !== this.ownerToken && row.lease_live) {
        throw new Error("WhatsApp installation already has a live owner");
      }
      await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET owner_token=$4,lease_expires_at=now()+make_interval(secs => $5),updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3`,
        [...scope, this.ownerToken, this.config.leaseSeconds],
      );
      return {
        encrypted: row.auth_snapshot,
        revision: Number(row.auth_revision),
        lifecycle: row.lifecycle_state,
      };
    });
  }

  async renewSession(): Promise<boolean> {
    return this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET lease_expires_at=now()+make_interval(secs => $5),updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND owner_token=$4 AND lifecycle_state <> 'revoked'`,
        [...this.#scopeValues(), this.ownerToken, this.config.leaseSeconds],
      );
      return result.rowCount === 1;
    });
  }

  async saveAuthSnapshot(
    plaintext: Buffer,
    expectedRevision: number,
    migrationReceipt?: Record<string, unknown>,
  ): Promise<number> {
    const encrypted = this.encrypt(plaintext, "auth");
    return this.#transaction(async (client) => {
      const result = await client.query<{ auth_revision: string }>(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET auth_snapshot=$5,auth_revision=auth_revision+1,
             migration_receipt=COALESCE($6::jsonb,migration_receipt),updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND owner_token=$4 AND lease_expires_at > now()
           AND lifecycle_state <> 'revoked' AND auth_revision=$7
         RETURNING auth_revision`,
        [
          ...this.#scopeValues(),
          this.ownerToken,
          encrypted,
          migrationReceipt ? JSON.stringify(migrationReceipt) : null,
          expectedRevision,
        ],
      );
      const row = result.rows[0];
      if (!row) throw new Error("WhatsApp auth mutation lost its ownership or revision fence");
      return Number(row.auth_revision);
    });
  }

  async markActive(pairedAccountDigest: string): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET lifecycle_state='active',paired_account_digest=$5,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND owner_token=$4 AND lease_expires_at > now() AND auth_snapshot IS NOT NULL`,
        [...this.#scopeValues(), this.ownerToken, pairedAccountDigest],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp active transition lost its owner fence");
    });
  }

  async revoke(): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET lifecycle_state='revoked',auth_snapshot=NULL,owner_token=NULL,
             lease_expires_at=NULL,revoked_at=now(),updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND owner_token=$4`,
        [...this.#scopeValues(), this.ownerToken],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp revocation lost its owner fence");
    });
  }

  async importLegacyAcknowledgements(records: Record<string, unknown>): Promise<void> {
    await this.#transaction(async (client) => {
      for (const [id, raw] of Object.entries(records)) {
        if (!/^[a-f0-9]{64}$/.test(id) || typeof raw !== "object" || raw === null) {
          throw new Error("legacy acknowledgement state is invalid");
        }
        const record = raw as Record<string, unknown>;
        const status = record.status;
        const providerId = record.provider_message_id;
        if (status !== "sending" && status !== "sent") {
          throw new Error("legacy acknowledgement status is invalid");
        }
        if (status === "sent" && (typeof providerId !== "string" || !providerId)) {
          throw new Error("legacy sent acknowledgement lacks provider identity");
        }
        await client.query(
          `INSERT INTO connector_runtime.whatsapp_gateway_legacy_acknowledgements (
             tenant_id,installation_id,installation_generation,acknowledgement_id,state,
             provider_message_id
           ) VALUES ($1,$2,$3,$4,$5,$6)
           ON CONFLICT (tenant_id,installation_id,installation_generation,acknowledgement_id)
           DO UPDATE SET state=EXCLUDED.state,provider_message_id=EXCLUDED.provider_message_id`,
          [
            ...this.#scopeValues(),
            id,
            status === "sent" ? "sent" : "ambiguous",
            status === "sent" ? providerId : null,
          ],
        );
        if (status === "sent") {
          await client.query(
            `INSERT INTO connector_runtime.whatsapp_gateway_sent_provider_ids (
               tenant_id,installation_id,installation_generation,provider_message_id,
               acknowledgement_id,source
             ) VALUES ($1,$2,$3,$4,$5,'legacy')
             ON CONFLICT DO NOTHING`,
            [...this.#scopeValues(), providerId, id],
          );
        }
      }
    });
  }

  async sentProviderIds(): Promise<Set<string>> {
    return this.#transaction(async (client) => {
      const result = await client.query<{ provider_message_id: string }>(
        `SELECT provider_message_id
         FROM connector_runtime.whatsapp_gateway_sent_provider_ids
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3`,
        this.#scopeValues(),
      );
      return new Set(result.rows.map((row) => row.provider_message_id));
    });
  }

  async acceptInbound(
    message: Buffer,
    inbound: Pick<
      WhatsAppInboundMessageV1,
      | "event_id"
      | "provider_message_id"
      | "chat_jid"
      | "sender_jid"
      | "admission_mode"
      | "from_me"
      | "paired_account_digest"
      | "sender_identity_digest"
    >,
  ): Promise<void> {
    const encrypted = this.encrypt(message, `inbound:${inbound.event_id}`);
    await this.#transaction(async (client) => {
      const result = await client.query<{ encrypted_provider_message: Buffer }>(
        `INSERT INTO connector_runtime.whatsapp_gateway_edge_inbox (
           tenant_id,installation_id,installation_generation,event_id,provider_message_id,
           chat_jid,sender_jid,admission_mode,from_me,paired_account_digest,
           sender_identity_digest,encrypted_provider_message,state
         ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,'accepted')
         ON CONFLICT (tenant_id,installation_id,installation_generation,event_id)
         DO UPDATE SET updated_at=connector_runtime.whatsapp_gateway_edge_inbox.updated_at
         RETURNING encrypted_provider_message`,
        [
          ...this.#scopeValues(),
          inbound.event_id,
          inbound.provider_message_id,
          inbound.chat_jid,
          inbound.sender_jid,
          inbound.admission_mode,
          inbound.from_me,
          inbound.paired_account_digest,
          inbound.sender_identity_digest,
          encrypted,
        ],
      );
      const stored = result.rows[0]?.encrypted_provider_message;
      if (!stored) return;
      const decoded = this.decrypt(stored, `inbound:${inbound.event_id}`);
      if (!decoded.equals(message)) throw new Error("WhatsApp duplicate provider message differs");
    });
  }

  async claimInbound(): Promise<InboundWork | null> {
    return this.#transaction(async (client) => {
      const result = await client.query<{
        event_id: string;
        encrypted_provider_message: Buffer;
        inbound_payload: WhatsAppInboundMessageV1 | null;
        attempt_count: number;
        state: InboundWork["state"];
      }>(
        `WITH selected AS (
           SELECT event_id
           FROM connector_runtime.whatsapp_gateway_edge_inbox
           WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
             AND state IN ('accepted','retry_wait','publish_pending','dlq_pending')
             AND (next_attempt_at IS NULL OR next_attempt_at <= now())
             AND (lease_expires_at IS NULL OR lease_expires_at <= now() OR lease_owner=$4)
           ORDER BY created_at,event_id
           FOR UPDATE SKIP LOCKED LIMIT 1
         )
         UPDATE connector_runtime.whatsapp_gateway_edge_inbox work
         SET lease_owner=$4,lease_expires_at=now()+make_interval(secs => $5),updated_at=now()
         FROM selected WHERE work.tenant_id=$1 AND work.installation_id=$2
           AND work.installation_generation=$3 AND work.event_id=selected.event_id
         RETURNING work.event_id,work.encrypted_provider_message,work.inbound_payload,
                   work.attempt_count,work.state`,
        [...this.#scopeValues(), this.ownerToken, this.config.leaseSeconds],
      );
      const row = result.rows[0];
      if (!row) return null;
      const value: InboundWork = {
        eventId: row.event_id,
        encryptedMessage: this.decrypt(
          row.encrypted_provider_message,
          `inbound:${row.event_id}`,
        ),
        attemptCount: Number(row.attempt_count),
        state: row.state,
      };
      if (row.inbound_payload) value.payload = row.inbound_payload;
      return value;
    });
  }

  async markPublishPending(eventId: string, payload: WhatsAppInboundMessageV1): Promise<void> {
    await this.#updateOwnedInbound(
      eventId,
      `state='publish_pending',inbound_payload=$6::jsonb,next_attempt_at=NULL,
       last_failure_code=NULL`,
      [JSON.stringify(payload)],
    );
  }

  async markInboundFailure(eventId: string, failureCode: string): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_edge_inbox
         SET attempt_count=attempt_count+1,
             state=CASE WHEN attempt_count+1 >= $6 THEN 'dlq_pending' ELSE 'retry_wait' END,
             next_attempt_at=CASE WHEN attempt_count+1 >= $6 THEN NULL ELSE
               now()+make_interval(secs => LEAST(300, power(2, LEAST(attempt_count,8))::int)) END,
             last_failure_code=$7,lease_owner=NULL,lease_expires_at=NULL,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND event_id=$4 AND lease_owner=$5`,
        [
          ...this.#scopeValues(),
          eventId,
          this.ownerToken,
          this.config.maximumRetryAttempts,
          failureCode,
        ],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp inbound failure lost its lease");
    });
  }

  async markInboundPublished(eventId: string, receipt: KafkaReceipt): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_edge_inbox
         SET state='published',raw_topic=$6,raw_partition=$7,raw_offset=$8,
             encrypted_provider_message=NULL,lease_owner=NULL,lease_expires_at=NULL,
             next_attempt_at=NULL,last_failure_code=NULL,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND event_id=$4 AND lease_owner=$5 AND state='publish_pending'`,
        [
          ...this.#scopeValues(),
          eventId,
          this.ownerToken,
          receipt.topic,
          receipt.partition,
          receipt.offset,
        ],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp raw receipt lost its lease");
    });
  }

  async markInboundDeadLettered(eventId: string, receipt: KafkaReceipt): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_edge_inbox
         SET state='dead_lettered',dlq_topic=$6,dlq_partition=$7,dlq_offset=$8,
             encrypted_provider_message=NULL,lease_owner=NULL,lease_expires_at=NULL,
             next_attempt_at=NULL,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND event_id=$4 AND lease_owner=$5 AND state='dlq_pending'`,
        [
          ...this.#scopeValues(),
          eventId,
          this.ownerToken,
          receipt.topic,
          receipt.partition,
          receipt.offset,
        ],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp DLQ receipt lost its lease");
    });
  }

  async #updateOwnedInbound(
    eventId: string,
    assignments: string,
    extras: unknown[],
  ): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_edge_inbox SET ${assignments},updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND event_id=$4 AND lease_owner=$5`,
        [...this.#scopeValues(), eventId, this.ownerToken, ...extras],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp inbound mutation lost its lease");
    });
  }

  async acceptControlDelivery(
    control: WhatsAppControlDeliveryV1,
    encoded: Buffer,
    receipt: KafkaReceipt,
  ): Promise<void> {
    if (
      control.tenant_id !== this.config.tenantId
      || control.installation_id !== this.config.installationId
      || control.installation_generation !== this.config.installationGeneration
    ) throw new Error("WhatsApp control delivery installation differs");
    await this.#transaction(async (client) => {
      const inbound = await client.query<{ provider_message_id: string; chat_jid: string }>(
        `SELECT provider_message_id,chat_jid
         FROM connector_runtime.whatsapp_gateway_edge_inbox
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND event_id=$4 AND state='published'`,
        [...this.#scopeValues(), control.event_id],
      );
      const source = inbound.rows[0];
      if (
        !source
        || source.provider_message_id !== control.provider_message_id
        || source.chat_jid !== control.chat_jid
      ) throw new Error("WhatsApp control delivery has no matching durable inbound event");
      const digest = await import("node:crypto").then(({ createHash }) =>
        createHash("sha256").update(encoded).digest("hex"));
      const result = await client.query<{
        payload_digest: string;
        acknowledgement_payload: WhatsAppControlDeliveryV1;
      }>(
        `INSERT INTO connector_runtime.whatsapp_gateway_ack_deliveries (
           tenant_id,installation_id,installation_generation,acknowledgement_id,event_id,
           payload_digest,acknowledgement_payload,control_topic,control_partition,control_offset,state
         ) VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9,$10,'pending')
         ON CONFLICT (tenant_id,installation_id,installation_generation,acknowledgement_id)
         DO UPDATE SET updated_at=connector_runtime.whatsapp_gateway_ack_deliveries.updated_at
         RETURNING payload_digest,acknowledgement_payload`,
        [
          ...this.#scopeValues(),
          controlDeliveryId(control),
          control.event_id,
          digest,
          JSON.stringify(control),
          receipt.topic,
          receipt.partition,
          receipt.offset,
        ],
      );
      const stored = result.rows[0];
      if (!stored || stored.payload_digest !== digest) {
        throw new Error("WhatsApp control delivery duplicate differs");
      }
    });
  }

  async recoverAmbiguousAcknowledgements(): Promise<number> {
    return this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_ack_deliveries
         SET state='ambiguous',last_failure_code='restart_during_provider_send',
             lease_owner=NULL,lease_expires_at=NULL,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND state='sending'`,
        this.#scopeValues(),
      );
      return result.rowCount ?? 0;
    });
  }

  async claimControlDelivery(): Promise<ControlDeliveryWork | null> {
    return this.#transaction(async (client) => {
      const result = await client.query<{
        acknowledgement_payload: WhatsAppControlDeliveryV1;
        attempt_count: number;
      }>(
        `WITH selected AS (
           SELECT acknowledgement_id
           FROM connector_runtime.whatsapp_gateway_ack_deliveries
           WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
             AND state IN ('pending','retry_wait')
             AND (next_attempt_at IS NULL OR next_attempt_at <= now())
             AND (lease_expires_at IS NULL OR lease_expires_at <= now() OR lease_owner=$4)
           ORDER BY created_at,acknowledgement_id
           FOR UPDATE SKIP LOCKED LIMIT 1
         )
         UPDATE connector_runtime.whatsapp_gateway_ack_deliveries work
         SET lease_owner=$4,lease_expires_at=now()+make_interval(secs => $5),updated_at=now()
         FROM selected WHERE work.tenant_id=$1 AND work.installation_id=$2
           AND work.installation_generation=$3
           AND work.acknowledgement_id=selected.acknowledgement_id
         RETURNING work.acknowledgement_payload,work.attempt_count`,
        [...this.#scopeValues(), this.ownerToken, this.config.leaseSeconds],
      );
      const row = result.rows[0];
      return row ? {
        control: row.acknowledgement_payload,
        attemptCount: Number(row.attempt_count),
      } : null;
    });
  }

  async markAcknowledgementSending(id: string): Promise<void> {
    await this.#updateOwnedAcknowledgement(
      id,
      "state='sending',attempt_count=attempt_count+1,next_attempt_at=NULL,last_failure_code=NULL",
      [],
    );
  }

  async markAcknowledgementSent(id: string, providerMessageId: string): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_ack_deliveries
         SET state='sent',provider_message_id=$6,sent_at=now(),lease_owner=NULL,
             lease_expires_at=NULL,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND acknowledgement_id=$4 AND lease_owner=$5 AND state='sending'`,
        [...this.#scopeValues(), id, this.ownerToken, providerMessageId],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp sent receipt lost its lease");
      await client.query(
        `INSERT INTO connector_runtime.whatsapp_gateway_sent_provider_ids (
           tenant_id,installation_id,installation_generation,provider_message_id,
           acknowledgement_id,source
         ) VALUES ($1,$2,$3,$4,$5,'durable') ON CONFLICT DO NOTHING`,
        [...this.#scopeValues(), providerMessageId, id],
      );
    });
  }

  async markAcknowledgementAmbiguous(id: string, code: string): Promise<void> {
    await this.#updateOwnedAcknowledgement(
      id,
      "state='ambiguous',last_failure_code=$6,lease_owner=NULL,lease_expires_at=NULL",
      [code],
    );
  }

  async markAcknowledgementRetry(id: string, code: string): Promise<void> {
    await this.#updateOwnedAcknowledgement(
      id,
      `state='retry_wait',last_failure_code=$6,
       next_attempt_at=now()+make_interval(secs => LEAST(900,5*power(2,LEAST(attempt_count,7))::int)),
       lease_owner=NULL,lease_expires_at=NULL`,
      [code],
    );
  }

  async #updateOwnedAcknowledgement(
    id: string,
    assignments: string,
    extras: unknown[],
  ): Promise<void> {
    await this.#transaction(async (client) => {
      const result = await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_ack_deliveries SET ${assignments},updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND acknowledgement_id=$4 AND lease_owner=$5`,
        [...this.#scopeValues(), id, this.ownerToken, ...extras],
      );
      if (result.rowCount !== 1) throw new Error("WhatsApp acknowledgement mutation lost its lease");
    });
  }

  async release(): Promise<void> {
    await this.#transaction(async (client) => {
      await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_edge_inbox
         SET lease_owner=NULL,lease_expires_at=NULL
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND lease_owner=$4`,
        [...this.#scopeValues(), this.ownerToken],
      );
      await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_ack_deliveries
         SET lease_owner=NULL,lease_expires_at=NULL
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND lease_owner=$4 AND state <> 'sending'`,
        [...this.#scopeValues(), this.ownerToken],
      );
      await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET owner_token=NULL,lease_expires_at=NULL,updated_at=now()
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3
           AND owner_token=$4`,
        [...this.#scopeValues(), this.ownerToken],
      );
    });
  }

  async close(): Promise<void> {
    await this.pool.end();
  }

  failureForInbound(work: InboundWork): WhatsAppFailureV1 {
    return {
      schema_version: "whatsapp-gateway-failure-v1",
      failure_id: work.eventId,
      tenant_id: this.config.tenantId,
      installation_id: this.config.installationId,
      installation_generation: this.config.installationGeneration,
      stage: "inbound_capture",
      work_id: work.eventId,
      reason: "retry_exhausted",
      attempt_count: work.attemptCount,
      failed_at: new Date().toISOString(),
    };
  }
}
