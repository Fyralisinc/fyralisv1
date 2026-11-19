import { createHash } from "node:crypto";

export const INBOUND_TOPIC = "fyralis.v1.raw.whatsapp";
export const ACK_TOPIC = "fyralis.v1.control.whatsapp";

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
  received_at: string;
  message_kind: WhatsAppMessageKind;
  text?: string;
  caption?: string;
  media?: WhatsAppMediaV1;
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

export function sha256(value: string | Buffer): string {
  return createHash("sha256").update(value).digest("hex");
}

export function inboundEventId(input: {
  installationId: string;
  generation: number;
  providerMessageId: string;
  chatJid: string;
  senderJid: string;
}): string {
  return sha256(
    [
      "fyralis-whatsapp-event-v1",
      input.installationId,
      String(input.generation),
      input.providerMessageId,
      input.chatJid,
      input.senderJid,
    ].join("\0"),
  );
}

function requiredString(value: unknown, field: string, maximum = 8192): string {
  if (typeof value !== "string" || value.length < 1 || value.length > maximum) {
    throw new Error(`invalid ${field}`);
  }
  return value;
}

export function parseAcknowledgement(value: Buffer): WhatsAppAcknowledgementV1 {
  const decoded: unknown = JSON.parse(value.toString("utf8"));
  if (typeof decoded !== "object" || decoded === null || Array.isArray(decoded)) {
    throw new Error("invalid acknowledgement");
  }
  const item = decoded as Record<string, unknown>;
  if (item.schema_version !== "whatsapp-gateway-acknowledgement-v1") {
    throw new Error("unsupported acknowledgement");
  }
  const generation = item.installation_generation;
  if (!Number.isSafeInteger(generation) || Number(generation) < 1) {
    throw new Error("invalid installation_generation");
  }
  return {
    schema_version: "whatsapp-gateway-acknowledgement-v1",
    acknowledgement_id: requiredString(item.acknowledgement_id, "acknowledgement_id", 64),
    event_id: requiredString(item.event_id, "event_id", 64),
    tenant_id: requiredString(item.tenant_id, "tenant_id", 200),
    installation_id: requiredString(item.installation_id, "installation_id", 200),
    installation_generation: Number(generation),
    provider_message_id: requiredString(item.provider_message_id, "provider_message_id", 512),
    chat_jid: requiredString(item.chat_jid, "chat_jid", 512),
    reply_text: requiredString(item.reply_text, "reply_text", 8192),
    acknowledged_at: requiredString(item.acknowledged_at, "acknowledged_at", 64),
  };
}
