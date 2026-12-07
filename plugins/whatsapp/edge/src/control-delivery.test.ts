import assert from "node:assert/strict";
import { test } from "node:test";

import { deliverControl, type ControlDeliveryCustody } from "./control-delivery.js";
import type { WhatsAppFinalReplyV1 } from "./contracts.js";

function reply(): WhatsAppFinalReplyV1 {
  return {
    schema_version: "whatsapp-gateway-reply-v1",
    reply_id: "a".repeat(64),
    event_id: "b".repeat(64),
    tenant_id: "tenant",
    installation_id: "company-whatsapp",
    installation_generation: 1,
    provider_message_id: "original-provider-id",
    chat_jid: "15550000000@s.whatsapp.net",
    product_ask_request_id: `whatsapp-ask:${"b".repeat(64)}`,
    reply_kind: "answer",
    reply_text: "Grounded answer.\n\nSources:\n- [1] Release status",
    produced_at: "2026-11-19T00:00:00Z",
  };
}

function custody(calls: string[]): ControlDeliveryCustody {
  return {
    async markAcknowledgementRetry(id, code) { calls.push(`retry:${id}:${code}`); },
    async markAcknowledgementSending(id) { calls.push(`sending:${id}`); },
    async markAcknowledgementSent(id, providerId) { calls.push(`sent:${id}:${providerId}`); },
    async markAcknowledgementAmbiguous(id, code) { calls.push(`ambiguous:${id}:${code}`); },
  };
}

test("final reply is sent byte-for-byte to its originating chat", async () => {
  const control = reply();
  const calls: string[] = [];
  let sentChat = "";
  let sentText = "";
  const outcome = await deliverControl(control, {
    async sendMessage(chatJid, content) {
      sentChat = chatJid;
      sentText = content.text;
      return { key: { id: "outbound-provider-id" } };
    },
  }, custody(calls));

  assert.deepEqual(outcome, { state: "sent", providerMessageId: "outbound-provider-id" });
  assert.equal(sentChat, control.chat_jid);
  assert.equal(sentText, control.reply_text);
  assert.deepEqual(calls, [
    `sending:${control.reply_id}`,
    `sent:${control.reply_id}:outbound-provider-id`,
  ]);
});

test("provider send failure becomes ambiguous and is not retried", async () => {
  const control = reply();
  const calls: string[] = [];
  let attempts = 0;
  const outcome = await deliverControl(control, {
    async sendMessage() {
      attempts += 1;
      throw new Error("provider outcome unknown");
    },
  }, custody(calls));

  assert.equal(outcome.state, "ambiguous");
  assert.equal(attempts, 1);
  assert.deepEqual(calls, [
    `sending:${control.reply_id}`,
    `ambiguous:${control.reply_id}:provider_send_outcome_unknown`,
  ]);
});
