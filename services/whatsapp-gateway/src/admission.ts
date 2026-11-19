import type { WAMessageKey } from "@whiskeysockets/baileys";

import { normalizeUser, type GatewayMode } from "./config.js";

export function isAdmittedDirectMessage(
  key: WAMessageKey,
  mode: GatewayMode,
  allowedUsers: ReadonlySet<string>,
  sentProviderIds: ReadonlySet<string>,
): boolean {
  const chat = key.remoteJid;
  if (
    !chat
    || (!chat.endsWith("@s.whatsapp.net") && !chat.endsWith("@lid"))
  ) return false;
  if (key.id && sentProviderIds.has(key.id)) return false;
  if (mode === "self-chat") return key.fromMe === true;
  if (key.fromMe) return false;
  if (mode === "company") return true;
  const sender = key.participant ?? chat;
  if (!sender.endsWith("@s.whatsapp.net")) return false;
  return allowedUsers.has(normalizeUser(sender.split("@")[0] ?? ""));
}
