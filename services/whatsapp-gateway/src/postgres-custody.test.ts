import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { access, mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { test } from "node:test";

import { BufferJSON, initAuthCreds } from "@whiskeysockets/baileys";

import { DurableAuthState } from "./auth-state.js";
import type { GatewayConfig } from "./config.js";
import type {
  WhatsAppAcknowledgementV1,
  WhatsAppFinalReplyV1,
  WhatsAppInboundMessageV1,
} from "./contracts.js";
import { PostgresCustody } from "./postgres-custody.js";

const enabled = process.env.FYRALIS_WHATSAPP_POSTGRES_INTEGRATION === "1";

function config(installationId: string): GatewayConfig {
  return {
    tenantId: "whatsapp-postgres-custody-test",
    installationId,
    installationGeneration: 1,
    mode: "company",
    intakeOnly: false,
    allowedUsers: new Set(),
    databaseUrl: process.env.FYRALIS_DATABASE_URL ?? "",
    custodyKey: Buffer.alloc(32, 11),
    custodyKeyId: "test-key-v1",
    legacyAuthDirectory: "/nonexistent/auth",
    legacyAcknowledgementPath: "/nonexistent/acknowledgements.json",
    spoolDirectory: "/tmp/fyralis-whatsapp-test-spool",
    kafkaBrokers: ["127.0.0.1:9092"],
    kafkaClientId: "fyralis-whatsapp-test",
    s3Bucket: "unused",
    s3Region: "us-east-1",
    s3ForcePathStyle: true,
    s3AllowInsecureHttp: true,
    maximumMediaBytes: 1024,
    maximumRetryAttempts: 3,
    leaseSeconds: 30,
  };
}

function inbound(eventId: string, providerId: string): WhatsAppInboundMessageV1 {
  return {
    schema_version: "whatsapp-gateway-inbound-v1",
    event_id: eventId,
    tenant_id: "whatsapp-postgres-custody-test",
    installation_id: "replaced-by-test",
    installation_generation: 1,
    provider_message_id: providerId,
    chat_jid: "15550000001@s.whatsapp.net",
    sender_jid: "15550000001@s.whatsapp.net",
    admission_mode: "company",
    from_me: false,
    paired_account_digest: "b".repeat(64),
    sender_identity_digest: "c".repeat(64),
    received_at: "2026-11-19T00:00:00Z",
    message_kind: "text",
    text: "safe",
  };
}

test("PostgreSQL custody encrypts snapshots, fences owners and makes revocation terminal",
  { skip: !enabled }, async () => {
    const installationId = `custody-${randomBytes(8).toString("hex")}`;
    const first = new PostgresCustody(config(installationId));
    const second = new PostgresCustody(config(installationId));
    try {
      const initial = await first.acquireSession();
      assert.equal(initial.encrypted, null);
      const revision = await first.saveAuthSnapshot(Buffer.from("durable-secret-marker"), 0);
      assert.equal(revision, 1);
      await assert.rejects(second.acquireSession(), /live owner/);

      const client = await first.pool.connect();
      try {
        await client.query("BEGIN");
        await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [first.config.tenantId]);
        const row = await client.query<{ auth_snapshot: Buffer }>(
          `SELECT auth_snapshot FROM connector_runtime.whatsapp_gateway_sessions
           WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=1`,
          [first.config.tenantId, installationId],
        );
        assert.equal(row.rows[0]?.auth_snapshot.includes(Buffer.from("durable-secret-marker")), false);
        await client.query("ROLLBACK");
      } finally {
        client.release();
      }

      await first.release();
      const recovered = await second.acquireSession();
      assert.equal(
        second.decrypt(recovered.encrypted!, "auth").toString(),
        "durable-secret-marker",
      );
      await second.revoke();
      await assert.rejects(first.acquireSession(), /revoked/);
    } finally {
      const client = await first.pool.connect();
      try {
        await client.query("BEGIN");
        await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [first.config.tenantId]);
        await client.query(
          `DELETE FROM connector_runtime.whatsapp_gateway_sessions
           WHERE tenant_id=$1 AND installation_id=$2`,
          [first.config.tenantId, installationId],
        );
        await client.query("COMMIT");
      } finally {
        client.release();
      }
      await Promise.all([first.close(), second.close()]);
    }
  });

test("legacy auth and send state migrate once, delete plaintext and restart encrypted",
  { skip: !enabled }, async () => {
    const installationId = `migration-${randomBytes(8).toString("hex")}`;
    const root = await mkdtemp(resolve(tmpdir(), "fyralis-whatsapp-migration-"));
    const authDirectory = resolve(root, "auth");
    const stateDirectory = resolve(root, "state");
    await mkdir(authDirectory, { recursive: true, mode: 0o700 });
    await mkdir(stateDirectory, { recursive: true, mode: 0o700 });
    const creds = initAuthCreds();
    await writeFile(resolve(authDirectory, "creds.json"),
      JSON.stringify(creds, BufferJSON.replacer), { mode: 0o600 });
    await writeFile(resolve(authDirectory, "session-peer.0.json"),
      JSON.stringify(Buffer.from("legacy-session"), BufferJSON.replacer), { mode: 0o600 });
    const acknowledgementId = "e".repeat(64);
    await writeFile(resolve(stateDirectory, "acknowledgements.json"), JSON.stringify({
      [acknowledgementId]: { status: "sent", provider_message_id: "legacy-outbound" },
    }), { mode: 0o600 });

    const values = config(installationId);
    values.legacyAuthDirectory = authDirectory;
    values.legacyAcknowledgementPath = resolve(stateDirectory, "acknowledgements.json");
    const first = new PostgresCustody(values);
    const second = new PostgresCustody(values);
    try {
      const migrated = await DurableAuthState.open(values, first);
      assert.equal(migrated.state.creds.registrationId, creds.registrationId);
      await assert.rejects(access(authDirectory));
      await assert.rejects(access(values.legacyAcknowledgementPath));
      assert.deepEqual(await first.sentProviderIds(), new Set(["legacy-outbound"]));
      await migrated.close();
      await first.release();

      const restarted = await DurableAuthState.open(values, second);
      assert.equal(restarted.state.creds.registrationId, creds.registrationId);
      await restarted.close();
      await second.release();
    } finally {
      const client = await first.pool.connect();
      try {
        await client.query("BEGIN");
        await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [first.config.tenantId]);
        for (const table of [
          "whatsapp_gateway_legacy_acknowledgements",
          "whatsapp_gateway_sent_provider_ids",
          "whatsapp_gateway_sessions",
        ]) {
          await client.query(
            `DELETE FROM connector_runtime.${table} WHERE tenant_id=$1 AND installation_id=$2`,
            [first.config.tenantId, installationId],
          );
        }
        await client.query("COMMIT");
      } finally {
        client.release();
      }
      await Promise.all([first.close(), second.close()]);
      await rm(root, { recursive: true, force: true });
    }
  });

test("PostgreSQL edge work reaches DLQ and preserves ambiguous versus sent outcomes",
  { skip: !enabled }, async () => {
    const installationId = `edge-${randomBytes(8).toString("hex")}`;
    const values = config(installationId);
    values.maximumRetryAttempts = 1;
    const custody = new PostgresCustody(values);
    try {
      await custody.acquireSession();
      await custody.saveAuthSnapshot(Buffer.from("auth"), 0);

      const failed = { ...inbound("1".repeat(64), "provider-1"), installation_id: installationId };
      await custody.acceptInbound(Buffer.from("provider-wire-1"), failed);
      const claimed = await custody.claimInbound();
      assert.equal(claimed?.state, "accepted");
      await custody.markInboundFailure(failed.event_id, "object_unavailable");
      const exhausted = await custody.claimInbound();
      assert.equal(exhausted?.state, "dlq_pending");
      await custody.markInboundDeadLettered(failed.event_id, {
        topic: "fyralis.v1.dlq.whatsapp", partition: 0, offset: "1",
      });

      const published = { ...inbound("2".repeat(64), "provider-2"), installation_id: installationId };
      await custody.acceptInbound(Buffer.from("provider-wire-2"), published);
      assert.ok(await custody.claimInbound());
      await custody.markPublishPending(published.event_id, published);
      await custody.markInboundPublished(published.event_id, {
        topic: "fyralis.v1.raw.whatsapp", partition: 1, offset: "2",
      });
      const acknowledgement: WhatsAppAcknowledgementV1 = {
        schema_version: "whatsapp-gateway-acknowledgement-v1",
        acknowledgement_id: "a".repeat(64),
        event_id: published.event_id,
        tenant_id: published.tenant_id,
        installation_id: installationId,
        installation_generation: 1,
        provider_message_id: published.provider_message_id,
        chat_jid: published.chat_jid,
        reply_text: "received",
        acknowledged_at: "2026-11-19T00:00:01Z",
      };
      const encoded = Buffer.from(JSON.stringify(acknowledgement));
      await custody.acceptControlDelivery(acknowledgement, encoded, {
        topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "3",
      });
      assert.ok(await custody.claimControlDelivery());
      await custody.markAcknowledgementSending(acknowledgement.acknowledgement_id);
      assert.equal(await custody.recoverAmbiguousAcknowledgements(), 1);
      assert.equal(await custody.claimControlDelivery(), null);

      const sentInbound = { ...inbound("3".repeat(64), "provider-3"), installation_id: installationId };
      await custody.acceptInbound(Buffer.from("provider-wire-3"), sentInbound);
      assert.ok(await custody.claimInbound());
      await custody.markPublishPending(sentInbound.event_id, sentInbound);
      await custody.markInboundPublished(sentInbound.event_id, {
        topic: "fyralis.v1.raw.whatsapp", partition: 1, offset: "4",
      });
      const finalReply: WhatsAppFinalReplyV1 = {
        schema_version: "whatsapp-gateway-reply-v1",
        reply_id: "d".repeat(64),
        event_id: sentInbound.event_id,
        tenant_id: sentInbound.tenant_id,
        installation_id: installationId,
        installation_generation: 1,
        provider_message_id: sentInbound.provider_message_id,
        chat_jid: sentInbound.chat_jid,
        product_ask_request_id: `whatsapp-ask:${sentInbound.event_id}`,
        reply_kind: "answer",
        reply_text: "grounded answer",
        produced_at: "2026-11-19T00:00:02Z",
      };
      const finalEncoded = Buffer.from(JSON.stringify(finalReply));
      await custody.acceptControlDelivery(finalReply, finalEncoded, {
        topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "5",
      });
      await custody.acceptControlDelivery(finalReply, finalEncoded, {
        topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "5",
      });
      await assert.rejects(custody.acceptControlDelivery(
        { ...finalReply, reply_text: "different" },
        Buffer.from(JSON.stringify({ ...finalReply, reply_text: "different" })),
        { topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "6" },
      ), /duplicate differs/);
      await assert.rejects(custody.acceptControlDelivery(
        { ...finalReply, reply_id: "e".repeat(64), chat_jid: "other@s.whatsapp.net" },
        Buffer.from("{}"),
        { topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "7" },
      ), /no matching durable inbound event/);
      await assert.rejects(custody.acceptControlDelivery(
        { ...finalReply, tenant_id: "other-tenant" },
        finalEncoded,
        { topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "8" },
      ), /installation differs/);
      const finalWork = await custody.claimControlDelivery();
      assert.equal(finalWork?.control.schema_version, "whatsapp-gateway-reply-v1");
      await custody.markAcknowledgementSending(finalReply.reply_id);
      await custody.markAcknowledgementSent(finalReply.reply_id, "outbound-provider-id");
      assert.deepEqual(await custody.sentProviderIds(), new Set(["outbound-provider-id"]));
      assert.equal(await custody.claimControlDelivery(), null);
    } finally {
      const client = await custody.pool.connect();
      try {
        await client.query("BEGIN");
        await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [custody.config.tenantId]);
        for (const table of [
          "whatsapp_gateway_sent_provider_ids",
          "whatsapp_gateway_ack_deliveries",
          "whatsapp_gateway_edge_inbox",
          "whatsapp_gateway_sessions",
        ]) {
          await client.query(
            `DELETE FROM connector_runtime.${table} WHERE tenant_id=$1 AND installation_id=$2`,
            [custody.config.tenantId, installationId],
          );
        }
        await client.query("COMMIT");
      } finally {
        client.release();
      }
      await custody.close();
    }
  });
