import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { controlDeliveryId, parseControlDelivery } from "./contracts.js";
import { deliverControl, type ControlDeliveryCustody } from "./control-delivery.js";

async function fixture() {
  return JSON.parse(await readFile(new URL(
    "../../../../tests/fixtures/whatsapp_work_outcome_v1.json", import.meta.url,
  ), "utf8"));
}

test("native outcome fixture binds exact event, work and version", async () => {
  const value = await fixture();
  const control = parseControlDelivery(Buffer.from(JSON.stringify(value)));
  assert.equal(control.schema_version, "whatsapp-gateway-work-outcome-v1");
  assert.equal(controlDeliveryId(control), value.reply_id);
  for (const patch of [
    { event_id: "c".repeat(64) }, { work_id: "other" }, { work_version: 4 },
    { work_version: 0 }, { work_status: "running" }, { unexpected: true },
    { product_ask_request_id: "another" },
  ]) assert.throws(() => parseControlDelivery(Buffer.from(JSON.stringify({ ...value, ...patch }))));
});

test("native outcome uses same-chat delivery and seals unknown provider sends as ambiguous", async () => {
  const value = await fixture();
  const control = parseControlDelivery(Buffer.from(JSON.stringify(value)));
  const calls: string[] = [];
  const custody: ControlDeliveryCustody = {
    async markAcknowledgementRetry() { calls.push("retry"); },
    async markAcknowledgementSending(id) { calls.push(`sending:${id}`); },
    async markAcknowledgementSent(id, providerId) { calls.push(`sent:${id}:${providerId}`); },
    async markAcknowledgementAmbiguous(id) { calls.push(`ambiguous:${id}`); },
  };
  let attempts = 0;
  const outcome = await deliverControl(control, {
    async sendMessage(chat, content) {
      attempts++;
      assert.equal(chat, value.chat_jid);
      assert.equal(content.text, value.reply_text);
      throw new Error("unknown provider outcome");
    },
  }, custody);
  assert.equal(outcome.state, "ambiguous");
  assert.equal(attempts, 1);
  assert.deepEqual(calls, [`sending:${value.reply_id}`, `ambiguous:${value.reply_id}`]);
});
