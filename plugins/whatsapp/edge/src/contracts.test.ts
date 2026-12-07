import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

import kafkajs from "kafkajs";

import { inboundEventId, parseAcknowledgement, parseControlDelivery } from "./contracts.js";
import "./kafka-codecs.js";

test("Kafka Zstandard codec decodes Fyralis core batches", async () => {
  const input = Buffer.from("fyralis-whatsapp-control-v1");
  const codec = kafkajs.CompressionCodecs[kafkajs.CompressionTypes.ZSTD]();
  const compressed = await codec.compress({ buffer: input });
  const decoded = await codec.decompress(compressed);
  assert.deepEqual(Buffer.from(decoded), input);
});

test("event identity is deterministic and installation scoped", () => {
  const input = {
    tenantId: "tenant-a",
    installationId: "company-wa",
    generation: 1,
    providerMessageId: "message-1",
    chatJid: "15550000000@s.whatsapp.net",
    senderJid: "15550000000@s.whatsapp.net",
  };
  assert.equal(inboundEventId(input), inboundEventId(input));
  assert.notEqual(inboundEventId(input), inboundEventId({ ...input, generation: 2 }));
  assert.notEqual(inboundEventId(input), inboundEventId({ ...input, tenantId: "tenant-b" }));
});

test("acknowledgement parser rejects an unversioned reply", () => {
  assert.throws(() => parseAcknowledgement(Buffer.from('{"reply_text":"ok"}')));
});

test("acknowledgement parser accepts the exact v1 contract", () => {
  const value = parseAcknowledgement(Buffer.from(JSON.stringify({
    schema_version: "whatsapp-gateway-acknowledgement-v1",
    acknowledgement_id: "a".repeat(64),
    event_id: "b".repeat(64),
    tenant_id: "tenant",
    installation_id: "company-wa",
    installation_generation: 1,
    provider_message_id: "provider-1",
    chat_jid: "15550000000@s.whatsapp.net",
    reply_text: "Received text message.",
    acknowledged_at: "2026-11-19T00:00:00Z",
  })));
  assert.equal(value.reply_text, "Received text message.");
});

test("final reply parser accepts the shared exact v1 fixture", async () => {
  const encoded = await readFile(new URL(
    "../../../../tests/fixtures/whatsapp_gateway_reply_v1.json",
    import.meta.url,
  ));
  const value = parseControlDelivery(encoded);
  assert.equal(value.schema_version, "whatsapp-gateway-reply-v1");
  assert.equal(value.reply_kind, "answer");
  assert.equal(value.product_ask_request_id, `whatsapp-ask:${"b".repeat(64)}`);
});

test("media reply parser binds stored Evidence to the source event", () => {
  const eventId = "b".repeat(64);
  const replyId = "fyralis-whatsapp-media-reply-v1\0" + eventId;
  const jobId = "fyralis-whatsapp-media-job-v1\0" + eventId;
  const value = parseControlDelivery(Buffer.from(JSON.stringify({
    schema_version: "whatsapp-gateway-media-reply-v1",
    reply_id: (awaitHash(replyId)), media_job_id: (awaitHash(jobId)), event_id: eventId,
    tenant_id: "tenant-a", installation_id: "company-wa", installation_generation: 1,
    provider_message_id: "provider-1", chat_jid: "15550000000@s.whatsapp.net",
    reply_kind: "stored_reading", media_kind: "pdf", evidence_ids: ["evidence-1"],
    reply_text: "Stored reading", produced_at: "2026-11-20T00:00:00Z",
  })));
  assert.equal(value.schema_version, "whatsapp-gateway-media-reply-v1");
  assert.deepEqual(value.evidence_ids, ["evidence-1"]);
});

function awaitHash(value: string): string {
  return createHash("sha256").update(value).digest("hex");
}

test("control parser rejects unknown and mixed schemas", async () => {
  const fixture = JSON.parse((await readFile(new URL(
    "../../../../tests/fixtures/whatsapp_gateway_reply_v1.json",
    import.meta.url,
  ))).toString("utf8")) as Record<string, unknown>;
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    schema_version: "whatsapp-gateway-reply-v2",
  }))), /unsupported control schema/);
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    acknowledgement_id: "c".repeat(64),
  }))), /invalid control fields/);
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    reply_text: "x".repeat(8193),
  }))), /invalid reply_text/);
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    product_ask_request_id: `whatsapp-ask:${"c".repeat(64)}`,
  }))), /invalid product_ask_request_id/);
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    reply_id: "c".repeat(64),
  }))), /invalid reply_id/);
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    produced_at: "2026-11-19T00:00:00",
  }))), /invalid produced_at/);
});

test("final reply length boundary counts Unicode characters without truncation", async () => {
  const fixture = JSON.parse((await readFile(new URL(
    "../../../../tests/fixtures/whatsapp_gateway_reply_v1.json",
    import.meta.url,
  ))).toString("utf8")) as Record<string, unknown>;
  const exact = parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    reply_text: "🙂".repeat(8192),
  })));
  assert.equal(Array.from(exact.reply_text).length, 8192);
  assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({
    ...fixture,
    reply_text: "🙂".repeat(8193),
  }))), /invalid reply_text/);
});

import { isNativeVoiceNote } from "./contracts.js";
test("only explicit native push-to-talk audio becomes a spoken question", () => {
  assert.equal(isNativeVoiceNote("audioMessage", { ptt: true }), true);
  for (const node of [{}, { ptt: false }, { ptt: "true" }, null]) {
    assert.equal(isNativeVoiceNote("audioMessage", node), false);
  }
  assert.equal(isNativeVoiceNote("documentMessage", { ptt: true }), false);
});
