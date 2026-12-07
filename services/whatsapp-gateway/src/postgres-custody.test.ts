import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";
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
import { parseControlDelivery } from "./contracts.js";
import { PostgresCustody } from "./postgres-custody.js";

function config(installationId: string): GatewayConfig {
  if (!process.env.FYRALIS_DATABASE_URL) {
    throw new Error("FYRALIS_DATABASE_URL is required for mandatory WhatsApp custody tests");
  }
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
  async () => {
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

test("fresh installation pairs only through a controlled bootstrap grant and restores", async () => {
  const installationId = `bootstrap-${randomBytes(8).toString("hex")}`;
  const values = config(installationId);
  const bootstrap = new PostgresCustody(values);
  const restarted = new PostgresCustody(values);
  const accessToken = randomBytes(32).toString("base64url");
  const requestId = "323e4567-e89b-42d3-a456-426614174000";
  try {
    const request = await bootstrap.beginOperatorBootstrap(
      requestId,
      createHash("sha256").update(accessToken).digest("hex"),
      300,
    );
    assert.equal(request.predecessorGeneration, null);
    assert.equal(request.successorGeneration, 1);

    const session = await bootstrap.acquireSession();
    assert.equal(session.lifecycle, "pairing");
    assert.equal(await bootstrap.publishOperatorQr("bootstrap-qr-payload"), true);
    assert.deepEqual(await bootstrap.readOperatorQr(requestId, accessToken), {
      kind: "qr",
      material: "bootstrap-qr-payload",
      successorGeneration: 1,
    });
    await bootstrap.saveAuthSnapshot(Buffer.from("bootstrap-auth"), 0);
    await bootstrap.markActive("d".repeat(64));
    await bootstrap.markOperatorQrConsumed(requestId, accessToken);
    await bootstrap.release();

    const recovered = await restarted.acquireSession();
    assert.equal(recovered.lifecycle, "active");
    assert.equal(restarted.decrypt(recovered.encrypted!, "auth").toString(), "bootstrap-auth");
    await restarted.markActive("d".repeat(64));
    await assert.rejects(restarted.markActive("e".repeat(64)), /paired-identity fence/);
  } finally {
    const client = await bootstrap.pool.connect();
    try {
      await client.query("BEGIN");
      await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [values.tenantId]);
      await client.query(
        `DELETE FROM connector_runtime.whatsapp_gateway_repair_requests
         WHERE tenant_id=$1 AND installation_id=$2`,
        [values.tenantId, installationId],
      );
      await client.query(
        `DELETE FROM connector_runtime.whatsapp_gateway_sessions
         WHERE tenant_id=$1 AND installation_id=$2`,
        [values.tenantId, installationId],
      );
      await client.query("COMMIT");
    } finally {
      client.release();
    }
    await Promise.all([bootstrap.close(), restarted.close()]);
  }
});

for (const terminalRevoked of [false, true]) {
test(`operator repair allocates one successor (terminal revoked=${terminalRevoked}) and restores only its paired identity`,
  async () => {
    const installationId = `repair-${randomBytes(8).toString("hex")}`;
    const predecessorConfig = config(installationId);
    const predecessor = new PostgresCustody(predecessorConfig);
    const successorConfig = { ...predecessorConfig, installationGeneration: 2 };
    const successor = new PostgresCustody(successorConfig);
    const restarted = new PostgresCustody(successorConfig);
    const accessToken = randomBytes(32).toString("base64url");
    const requestId = "123e4567-e89b-42d3-a456-426614174000";
    const resumedToken = randomBytes(32).toString("base64url");
    const resumedRequestId = "223e4567-e89b-42d3-a456-426614174000";
    try {
      await predecessor.acquireSession();
      await predecessor.saveAuthSnapshot(Buffer.from("predecessor-auth"), 0);
      await predecessor.markActive("a".repeat(64));
      await assert.rejects(
        predecessor.beginOperatorRepair(requestId, "f".repeat(64), 300),
        /stop the live predecessor gateway/,
      );
      if (terminalRevoked) await predecessor.revoke();
      await predecessor.release();
      const request = await predecessor.beginOperatorRepair(
        requestId,
        createHash("sha256").update(accessToken).digest("hex"),
        300,
      );
      assert.equal(request.predecessorGeneration, 1);
      assert.equal(request.successorGeneration, 2);
      await assert.rejects(predecessor.acquireSession(), /revoked/);
      await assert.rejects(
        predecessor.beginOperatorRepair(randomUUID(), "f".repeat(64), 300),
        /not the latest installation generation/,
      );

      const expireClient = await predecessor.pool.connect();
      try {
        await expireClient.query("BEGIN");
        await expireClient.query("SELECT set_config('fyralis.tenant_id',$1,true)",
          [predecessor.config.tenantId]);
        await expireClient.query(
          `UPDATE connector_runtime.whatsapp_gateway_repair_requests
           SET expires_at=now()-interval '1 minute'
           WHERE tenant_id=$1 AND installation_id=$2 AND request_id=$3`,
          [predecessor.config.tenantId, installationId, requestId],
        );
        await expireClient.query("COMMIT");
      } finally {
        expireClient.release();
      }
      const resumed = await predecessor.reissueOperatorRepair(
        requestId,
        accessToken,
        resumedRequestId,
        createHash("sha256").update(resumedToken).digest("hex"),
        300,
      );
      assert.equal(resumed.successorGeneration, 2);
      const initial = await successor.acquireSession();
      assert.equal(initial.lifecycle, "pairing");
      assert.equal(await successor.publishOperatorQr("private-qr-payload"), true);
      await assert.rejects(
        predecessor.consumeOperatorQr(resumedRequestId, "wrong-token"),
        /unavailable, expired, consumed or unauthorized/,
      );
      const delivery = await predecessor.consumeOperatorQr(resumedRequestId, resumedToken);
      assert.deepEqual(delivery, {
        kind: "qr",
        material: "private-qr-payload",
        successorGeneration: 2,
      });
      await assert.rejects(
        predecessor.consumeOperatorQr(resumedRequestId, resumedToken),
        /unavailable, expired, consumed or unauthorized/,
      );
      await successor.saveAuthSnapshot(Buffer.from("successor-auth"), 0);
      await successor.markActive("b".repeat(64));
      const expiryClient = await predecessor.pool.connect();
      try {
        await expiryClient.query("BEGIN");
        await expiryClient.query("SELECT set_config('fyralis.tenant_id',$1,true)",
          [predecessor.config.tenantId]);
        await expiryClient.query(
          `UPDATE connector_runtime.whatsapp_gateway_repair_requests
           SET expires_at=now()-interval '1 minute'
           WHERE tenant_id=$1 AND installation_id=$2 AND request_id=$3`,
          [predecessor.config.tenantId, installationId, resumedRequestId],
        );
        await expiryClient.query("COMMIT");
      } finally {
        expiryClient.release();
      }
      const paired = await predecessor.operatorRepairStatus(resumedRequestId, resumedToken);
      assert.equal(paired.state, "paired");
      assert.equal(paired.successorGeneration, 2);
      assert.equal(paired.pairedAccountDigest, "b".repeat(64));
      await successor.release();

      const recovered = await restarted.acquireSession();
      assert.equal(recovered.lifecycle, "active");
      assert.equal(restarted.decrypt(recovered.encrypted!, "auth").toString(), "successor-auth");
      await restarted.markActive("b".repeat(64));
      await assert.rejects(
        restarted.markActive("c".repeat(64)),
        /paired-identity fence/,
      );
    } finally {
      const client = await predecessor.pool.connect();
      try {
        await client.query("BEGIN");
        await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [predecessor.config.tenantId]);
        await client.query(
          `DELETE FROM connector_runtime.whatsapp_gateway_repair_requests
           WHERE tenant_id=$1 AND installation_id=$2`,
          [predecessor.config.tenantId, installationId],
        );
        await client.query(
          `DELETE FROM connector_runtime.whatsapp_gateway_sessions
           WHERE tenant_id=$1 AND installation_id=$2`,
          [predecessor.config.tenantId, installationId],
        );
        await client.query("COMMIT");
      } finally {
        client.release();
      }
      await Promise.all([predecessor.close(), successor.close(), restarted.close()]);
    }
  });

}

test("legacy auth and send state migrate once, delete plaintext and restart encrypted",
  async () => {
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
  async () => {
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

      const secondLegacy = { ...finalReply, reply_id: "f".repeat(64) };
      await assert.rejects(custody.acceptControlDelivery(
        secondLegacy, Buffer.from(JSON.stringify(secondLegacy)),
        { topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "9" },
      ), /unique constraint/);

      // A later native Work version has a different identity from the event's V1
      // response, and retains the exact same durable inbound/chat guard.
      const { reply_kind: _kind, ...base } = finalReply;
      const outcomeBytes = Buffer.from(JSON.stringify({
        ...base, schema_version: "whatsapp-gateway-work-outcome-v1",
        reply_id: createHash("sha256").update(
          `fyralis-whatsapp-work-outcome-v1\0${sentInbound.event_id}\0native-work\0${3}`,
        ).digest("hex"),
        work_id: "native-work", work_version: 3, work_status: "completed",
        reply_text: "Native Work completed at version 3.",
      }));
      const nativeOutcome = parseControlDelivery(outcomeBytes);
      assert.equal(nativeOutcome.schema_version, "whatsapp-gateway-work-outcome-v1");
      await custody.acceptControlDelivery(nativeOutcome, outcomeBytes, {
        topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "9",
      });
      const nativeClaim = await custody.claimControlDelivery();
      assert.equal(nativeClaim?.control.schema_version, "whatsapp-gateway-work-outcome-v1");
      assert.equal(nativeClaim?.control.chat_jid, sentInbound.chat_jid);
      await custody.markAcknowledgementSending(nativeOutcome.reply_id);
      assert.equal(await custody.recoverAmbiguousAcknowledgements(), 1);
      await custody.acceptControlDelivery(nativeOutcome, outcomeBytes, {
        topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "10",
      });
      assert.equal(await custody.claimControlDelivery(), null);
      await assert.rejects(custody.acceptControlDelivery(
        { ...nativeOutcome, chat_jid: "other@s.whatsapp.net" }, outcomeBytes,
        { topic: "fyralis.v1.control.whatsapp", partition: 1, offset: "11" },
      ), /no matching durable inbound event/);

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
