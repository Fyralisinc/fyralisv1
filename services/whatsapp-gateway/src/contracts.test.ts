import assert from "node:assert/strict";
import { test } from "node:test";

import kafkajs from "kafkajs";

import { inboundEventId, parseAcknowledgement } from "./contracts.js";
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
