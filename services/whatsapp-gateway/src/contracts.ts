import { createHash } from "node:crypto";

export const INBOUND_TOPIC = "fyralis.v1.raw.whatsapp";
export const ACK_TOPIC = "fyralis.v1.control.whatsapp";
export const DLQ_TOPIC = "fyralis.v1.dlq.whatsapp";

export type WhatsAppMessageKind = "text" | "audio" | "video" | "file";

export interface WhatsAppMediaV1 {
  object_key: string;
  sha256: string;
  byte_count: number;
  mime_type: string;
  file_name?: string;
  duration_seconds?: number;
  width?: number;
  height?: number;
}

export interface WhatsAppInboundMessageV1 {
  schema_version: "whatsapp-gateway-inbound-v1";
  event_id: string;
  tenant_id: string;
  installation_id: string;
  installation_generation: number;
  provider_message_id: string;
  chat_jid: string;
  sender_jid: string;
  admission_mode: "company" | "bot" | "self-chat";
  from_me: boolean;
  paired_account_digest: string;
  sender_identity_digest: string;
  received_at: string;
  message_kind: WhatsAppMessageKind;
  text?: string;
  caption?: string;
  media?: WhatsAppMediaV1;
  voice_note?: boolean;
}

export interface WhatsAppAcknowledgementV1 {
  schema_version: "whatsapp-gateway-acknowledgement-v1";
  acknowledgement_id: string;
  event_id: string;
  tenant_id: string;
  installation_id: string;
  installation_generation: number;
  provider_message_id: string;
  chat_jid: string;
  reply_text: string;
  acknowledged_at: string;
}

export interface WhatsAppFinalReplyV1 {
  schema_version: "whatsapp-gateway-reply-v1";
  reply_id: string;
  event_id: string;
  tenant_id: string;
  installation_id: string;
  installation_generation: number;
  provider_message_id: string;
  chat_jid: string;
  product_ask_request_id: string;
  reply_kind: "answer" | "clarification" | "unavailable";
  reply_text: string;
  produced_at: string;
}

export interface WhatsAppMediaReplyV1 {
  schema_version: "whatsapp-gateway-media-reply-v1";
  reply_id: string;
  media_job_id: string;
  event_id: string;
  tenant_id: string;
  installation_id: string;
  installation_generation: number;
  provider_message_id: string;
  chat_jid: string;
  reply_kind: "stored_reading" | "unsupported" | "unavailable";
  media_kind: "audio" | "image" | "pdf" | "video" | "unknown";
  evidence_ids: string[];
  reply_text: string;
  produced_at: string;
}

export interface WhatsAppWorkOutcomeV1 {
  schema_version: "whatsapp-gateway-work-outcome-v1";
  reply_id: string;
  event_id: string;
  tenant_id: string;
  installation_id: string;
  installation_generation: number;
  provider_message_id: string;
  chat_jid: string;
  product_ask_request_id: string;
  work_id: string;
  work_version: number;
  work_status: "waiting" | "needs_attention" | "completed" | "failed" | "cancelled";
  reply_text: string;
  produced_at: string;
}

export type WhatsAppControlDeliveryV1 =
  | WhatsAppAcknowledgementV1
  | WhatsAppFinalReplyV1
  | WhatsAppMediaReplyV1
  | WhatsAppWorkOutcomeV1;

export interface WhatsAppFailureV1 {
  schema_version: "whatsapp-gateway-failure-v1";
  failure_id: string;
  tenant_id: string;
  installation_id: string;
  installation_generation: number;
  stage: "inbound_capture" | "raw_delivery" | "control_delivery";
  work_id: string;
  reason: "invalid_contract" | "unauthorized" | "retry_exhausted";
  attempt_count: number;
  failed_at: string;
  source_topic?: string;
  source_partition?: number;
  source_offset?: number;
}

export function sha256(value: string | Buffer): string {
  return createHash("sha256").update(value).digest("hex");
}

export function inboundEventId(input: {
  tenantId: string;
  installationId: string;
  generation: number;
  providerMessageId: string;
  chatJid: string;
  senderJid: string;
}): string {
  return sha256(
    [
      "fyralis-whatsapp-event-v1",
      input.tenantId,
      input.installationId,
      String(input.generation),
      input.providerMessageId,
      input.chatJid,
      input.senderJid,
    ].join("\0"),
  );
}

export function chatPartitionKey(input: {
  tenantId: string;
  installationId: string;
  generation: number;
  chatJid: string;
}): string {
  return sha256([
    "fyralis-whatsapp-chat-v1",
    input.tenantId,
    input.installationId,
    String(input.generation),
    input.chatJid,
  ].join("\0"));
}

function requiredString(value: unknown, field: string, maximum = 8192): string {
  if (typeof value !== "string" || value.length < 1 || Array.from(value).length > maximum) {
    throw new Error(`invalid ${field}`);
  }
  return value;
}

function timezoneAwareTimestamp(value: unknown, field: string): string {
  const decoded = requiredString(value, field, 64);
  if (
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(decoded)
    || Number.isNaN(Date.parse(decoded))
  ) throw new Error(`invalid ${field}`);
  return decoded;
}

function sha256String(value: unknown, field: string): string {
  const decoded = requiredString(value, field, 64);
  if (!/^[a-f0-9]{64}$/.test(decoded)) throw new Error(`invalid ${field}`);
  return decoded;
}

function exactFields(item: Record<string, unknown>, fields: readonly string[]): void {
  const expected = new Set(fields);
  if (Object.keys(item).some((field) => !expected.has(field))
      || fields.some((field) => !(field in item))) {
    throw new Error("invalid control fields");
  }
}

function generation(item: Record<string, unknown>): number {
  const value = item.installation_generation;
  if (!Number.isSafeInteger(value) || Number(value) < 1) {
    throw new Error("invalid installation_generation");
  }
  return Number(value);
}

const ACKNOWLEDGEMENT_FIELDS = [
  "schema_version", "acknowledgement_id", "event_id", "tenant_id", "installation_id",
  "installation_generation", "provider_message_id", "chat_jid", "reply_text",
  "acknowledged_at",
] as const;

const FINAL_REPLY_FIELDS = [
  "schema_version", "reply_id", "event_id", "tenant_id", "installation_id",
  "installation_generation", "provider_message_id", "chat_jid", "product_ask_request_id",
  "reply_kind", "reply_text", "produced_at",
] as const;

const MEDIA_REPLY_FIELDS = [
  "schema_version", "reply_id", "media_job_id", "event_id", "tenant_id", "installation_id",
  "installation_generation", "provider_message_id", "chat_jid", "reply_kind", "media_kind",
  "evidence_ids", "reply_text", "produced_at",
] as const;

const WORK_OUTCOME_FIELDS = [
  "schema_version", "reply_id", "event_id", "tenant_id", "installation_id",
  "installation_generation", "provider_message_id", "chat_jid", "product_ask_request_id",
  "work_id", "work_version", "work_status", "reply_text", "produced_at",
] as const;

export function parseControlDelivery(value: Buffer): WhatsAppControlDeliveryV1 {
  const decoded: unknown = JSON.parse(value.toString("utf8"));
  if (typeof decoded !== "object" || decoded === null || Array.isArray(decoded)) {
    throw new Error("invalid control delivery");
  }
  const item = decoded as Record<string, unknown>;
  if (item.schema_version === "whatsapp-gateway-acknowledgement-v1") {
    exactFields(item, ACKNOWLEDGEMENT_FIELDS);
    return {
      schema_version: "whatsapp-gateway-acknowledgement-v1",
      acknowledgement_id: sha256String(item.acknowledgement_id, "acknowledgement_id"),
      event_id: sha256String(item.event_id, "event_id"),
      tenant_id: requiredString(item.tenant_id, "tenant_id", 200),
      installation_id: requiredString(item.installation_id, "installation_id", 200),
      installation_generation: generation(item),
      provider_message_id: requiredString(item.provider_message_id, "provider_message_id", 512),
      chat_jid: requiredString(item.chat_jid, "chat_jid", 512),
      reply_text: requiredString(item.reply_text, "reply_text", 8192),
      acknowledged_at: timezoneAwareTimestamp(item.acknowledged_at, "acknowledged_at"),
    };
  }
  if (item.schema_version === "whatsapp-gateway-reply-v1") {
    exactFields(item, FINAL_REPLY_FIELDS);
    const replyKind = item.reply_kind;
    if (replyKind !== "answer" && replyKind !== "clarification" && replyKind !== "unavailable") {
      throw new Error("invalid reply_kind");
    }
    const eventId = sha256String(item.event_id, "event_id");
    const productAskRequestId = requiredString(
      item.product_ask_request_id,
      "product_ask_request_id",
      160,
    );
    if (productAskRequestId !== `whatsapp-ask:${eventId}`) {
      throw new Error("invalid product_ask_request_id");
    }
    const replyId = sha256String(item.reply_id, "reply_id");
    const expectedReplyId = sha256(Buffer.concat([
      Buffer.from("fyralis-whatsapp-reply-v1\0"),
      Buffer.from(eventId, "ascii"),
    ]));
    if (replyId !== expectedReplyId) throw new Error("invalid reply_id");
    return {
      schema_version: "whatsapp-gateway-reply-v1",
      reply_id: replyId,
      event_id: eventId,
      tenant_id: requiredString(item.tenant_id, "tenant_id", 200),
      installation_id: requiredString(item.installation_id, "installation_id", 200),
      installation_generation: generation(item),
      provider_message_id: requiredString(item.provider_message_id, "provider_message_id", 512),
      chat_jid: requiredString(item.chat_jid, "chat_jid", 512),
      product_ask_request_id: productAskRequestId,
      reply_kind: replyKind,
      reply_text: requiredString(item.reply_text, "reply_text", 8192),
      produced_at: timezoneAwareTimestamp(item.produced_at, "produced_at"),
    };
  }
  if (item.schema_version === "whatsapp-gateway-work-outcome-v1") {
    exactFields(item, WORK_OUTCOME_FIELDS);
    const eventId = sha256String(item.event_id, "event_id");
    const workId = requiredString(item.work_id, "work_id", 200);
    const version = item.work_version;
    if (typeof version !== "number" || !Number.isSafeInteger(version) || version < 1) {
      throw new Error("invalid work_version");
    }
    const status = item.work_status;
    if (status !== "waiting" && status !== "needs_attention" && status !== "completed"
        && status !== "failed" && status !== "cancelled") throw new Error("invalid work_status");
    const requestId = requiredString(item.product_ask_request_id, "product_ask_request_id", 160);
    if (requestId !== `whatsapp-ask:${eventId}`) throw new Error("invalid product_ask_request_id");
    const replyId = sha256String(item.reply_id, "reply_id");
    const expected = sha256(`fyralis-whatsapp-work-outcome-v1\0${eventId}\0${workId}\0${version}`);
    if (replyId !== expected) throw new Error("invalid reply_id");
    return {
      schema_version: "whatsapp-gateway-work-outcome-v1", reply_id: replyId,
      event_id: eventId, tenant_id: requiredString(item.tenant_id, "tenant_id", 200),
      installation_id: requiredString(item.installation_id, "installation_id", 200),
      installation_generation: generation(item),
      provider_message_id: requiredString(item.provider_message_id, "provider_message_id", 512),
      chat_jid: requiredString(item.chat_jid, "chat_jid", 512), product_ask_request_id: requestId,
      work_id: workId, work_version: version, work_status: status,
      reply_text: requiredString(item.reply_text, "reply_text", 8192),
      produced_at: timezoneAwareTimestamp(item.produced_at, "produced_at"),
    };
  }
  if (item.schema_version === "whatsapp-gateway-media-reply-v1") {
    exactFields(item, MEDIA_REPLY_FIELDS);
    const eventId = sha256String(item.event_id, "event_id");
    const replyId = sha256String(item.reply_id, "reply_id");
    const expectedReplyId = sha256(Buffer.concat([
      Buffer.from("fyralis-whatsapp-media-reply-v1\0"), Buffer.from(eventId, "ascii"),
    ]));
    if (replyId !== expectedReplyId) throw new Error("invalid reply_id");
    const mediaJobId = sha256String(item.media_job_id, "media_job_id");
    const expectedJobId = sha256(Buffer.concat([
      Buffer.from("fyralis-whatsapp-media-job-v1\0"), Buffer.from(eventId, "ascii"),
    ]));
    if (mediaJobId !== expectedJobId) throw new Error("invalid media_job_id");
    const replyKind = item.reply_kind;
    if (replyKind !== "stored_reading" && replyKind !== "unsupported" && replyKind !== "unavailable") {
      throw new Error("invalid reply_kind");
    }
    const mediaKind = item.media_kind;
    if (!["audio", "image", "pdf", "video", "unknown"].includes(String(mediaKind))) {
      throw new Error("invalid media_kind");
    }
    if (!Array.isArray(item.evidence_ids) || item.evidence_ids.length > 272
        || item.evidence_ids.some((id) => typeof id !== "string")) {
      throw new Error("invalid evidence_ids");
    }
    const evidenceIds = item.evidence_ids.map((id) => requiredString(id, "evidence_id", 200));
    if (new Set(evidenceIds).size !== evidenceIds.length) throw new Error("invalid evidence_ids");
    if ((replyKind === "stored_reading") !== (evidenceIds.length > 0)) {
      throw new Error("invalid evidence_ids for reply_kind");
    }
    return {
      schema_version: "whatsapp-gateway-media-reply-v1", reply_id: replyId,
      media_job_id: mediaJobId, event_id: eventId,
      tenant_id: requiredString(item.tenant_id, "tenant_id", 200),
      installation_id: requiredString(item.installation_id, "installation_id", 200),
      installation_generation: generation(item),
      provider_message_id: requiredString(item.provider_message_id, "provider_message_id", 512),
      chat_jid: requiredString(item.chat_jid, "chat_jid", 512), reply_kind: replyKind,
      media_kind: mediaKind as WhatsAppMediaReplyV1["media_kind"], evidence_ids: evidenceIds,
      reply_text: requiredString(item.reply_text, "reply_text", 8192),
      produced_at: timezoneAwareTimestamp(item.produced_at, "produced_at"),
    };
  }
  throw new Error("unsupported control schema");
}

export function controlDeliveryId(control: WhatsAppControlDeliveryV1): string {
  return control.schema_version === "whatsapp-gateway-acknowledgement-v1"
    ? control.acknowledgement_id : control.reply_id;
}

export function parseAcknowledgement(value: Buffer): WhatsAppAcknowledgementV1 {
  const control = parseControlDelivery(value);
  if (control.schema_version !== "whatsapp-gateway-acknowledgement-v1") {
    throw new Error("unsupported acknowledgement");
  }
  return control;
}

// Only authenticated native push-to-talk audio opts into spoken Ask.
export function isNativeVoiceNote(type: string, node: Record<string, unknown> | null): boolean {
  return type === "audioMessage" && node?.ptt === true;
}
