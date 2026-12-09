import { controlDeliveryId, type WhatsAppControlDeliveryV1 } from "./contracts.js";

export interface ControlDeliveryCustody {
  markAcknowledgementRetry(id: string, code: string): Promise<void>;
  markAcknowledgementSending(id: string): Promise<void>;
  markAcknowledgementSent(id: string, providerMessageId: string): Promise<void>;
  markAcknowledgementAmbiguous(id: string, code: string): Promise<void>;
}

export interface ControlDeliverySocket {
  sendMessage(
    chatJid: string,
    content: { text: string },
  ): Promise<{ key: { id?: string | null } } | undefined>;
}

export type ControlDeliveryOutcome =
  | { state: "retry" }
  | { state: "sent"; providerMessageId: string }
  | { state: "ambiguous"; error: unknown };

export async function deliverControl(
  control: WhatsAppControlDeliveryV1,
  socket: ControlDeliverySocket | null,
  custody: ControlDeliveryCustody,
): Promise<ControlDeliveryOutcome> {
  const id = controlDeliveryId(control);
  if (!socket) {
    await custody.markAcknowledgementRetry(id, "socket_unavailable_before_send");
    return { state: "retry" };
  }
  await custody.markAcknowledgementSending(id);
  try {
    const sent = await socket.sendMessage(control.chat_jid, { text: control.reply_text });
    const providerMessageId = sent?.key.id;
    if (!providerMessageId) throw new Error("WhatsApp control send lacks provider identity");
    await custody.markAcknowledgementSent(id, providerMessageId);
    return { state: "sent", providerMessageId };
  } catch (error) {
    await custody.markAcknowledgementAmbiguous(id, "provider_send_outcome_unknown");
    return { state: "ambiguous", error };
  }
}
