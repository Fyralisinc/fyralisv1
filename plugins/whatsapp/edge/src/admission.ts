import { jidNormalizedUser, type Contact, type WAMessageKey } from "@whiskeysockets/baileys";

import { normalizeUser, type GatewayMode } from "./config.js";

export function resolvedPhoneSender(key: WAMessageKey): string | null {
  for (const candidate of [key.participantPn, key.senderPn, key.participant, key.remoteJid]) {
    if (candidate?.endsWith("@s.whatsapp.net")) return jidNormalizedUser(candidate);
  }
  return null;
}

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
  const sender = resolvedPhoneSender(key);
  if (!sender) return false;
  return allowedUsers.has(normalizeUser(sender.split("@")[0] ?? ""));
}

// The self-chat route must match an authenticated account alias, not any fromMe chat.
export function selfChatSender(
  key: WAMessageKey, pairedJid: string, pairedLid?: string,
): string | null {
  if (!key.fromMe || !key.remoteJid) return null;
  const chat = jidNormalizedUser(key.remoteJid);
  const paired = jidNormalizedUser(pairedJid);
  if (chat === paired || (pairedLid && chat === jidNormalizedUser(pairedLid))) return paired;
  return null;
}

// Baileys replaces creds.me on login; socket.user can retain the earlier object.
// Only the same authenticated account may contribute its current LID alias.
export function authenticatedSelfChatSender(
  key: WAMessageKey, socketUser: Contact | undefined, currentAccount: Contact | undefined,
): string | null {
  if (!socketUser?.id) return null;
  const paired = jidNormalizedUser(socketUser.id);
  const account = currentAccount && jidNormalizedUser(currentAccount.id) === paired
    ? currentAccount : undefined;
  return selfChatSender(key, paired, account?.lid ?? socketUser.lid);
}
