import assert from "node:assert/strict";
import { test } from "node:test";

import type { WAMessageKey } from "@whiskeysockets/baileys";

import { authenticatedSelfChatSender, isAdmittedDirectMessage, selfChatSender } from "./admission.js";

function key(input: Partial<WAMessageKey>): WAMessageKey {
  return { remoteJid: "15550000001@s.whatsapp.net", fromMe: false, id: "inbound-1", ...input };
}

test("company mode accepts another number and rejects the paired account", () => {
  assert.equal(isAdmittedDirectMessage(key({}), "company", new Set(), new Set()), true);
  assert.equal(isAdmittedDirectMessage(key({ fromMe: true }), "company", new Set(), new Set()), false);
});

test("self-chat and restricted bot modes retain their exact admission boundaries", () => {
  assert.equal(isAdmittedDirectMessage(key({ fromMe: true }), "self-chat", new Set(), new Set()), true);
  assert.equal(isAdmittedDirectMessage(key({}), "self-chat", new Set(), new Set()), false);
  assert.equal(isAdmittedDirectMessage(key({}), "bot", new Set(["15550000001"]), new Set()), true);
  assert.equal(isAdmittedDirectMessage(key({}), "bot", new Set(["15550000002"]), new Set()), false);
});

test("all modes reject unsupported address families and gateway replies", () => {
  for (const remoteJid of ["1@g.us", "status@broadcast", "1@newsletter", "1@unknown"]) {
    assert.equal(isAdmittedDirectMessage(key({ remoteJid }), "company", new Set(), new Set()), false);
  }
  assert.equal(
    isAdmittedDirectMessage(key({ id: "sent-1" }), "company", new Set(), new Set(["sent-1"])),
    false,
  );
});

test("company accepts direct LIDs while phone allowlists fail closed for unresolved LIDs", () => {
  assert.equal(isAdmittedDirectMessage(key({ remoteJid: "123@lid" }), "company", new Set(), new Set()), true);
  assert.equal(
    isAdmittedDirectMessage(key({ remoteJid: "123@lid" }), "bot", new Set(["123"]), new Set()),
    false,
  );
  assert.equal(
    isAdmittedDirectMessage(
      key({ remoteJid: "123@lid", senderPn: "15550000001@s.whatsapp.net" }),
      "bot",
      new Set(["15550000001"]),
      new Set(),
    ),
    true,
  );
  assert.equal(
    isAdmittedDirectMessage(
      key({ remoteJid: "123@lid", participantPn: "15550000002:7@s.whatsapp.net" }),
      "bot",
      new Set(["15550000002"]),
      new Set(),
    ),
    true,
  );
});

test("self-chat LIDs bind only to the authenticated paired identity", () => {
  const phone = "15550000001:4@s.whatsapp.net";
  const lid = "123:4@lid";
  assert.equal(selfChatSender(key({fromMe: true, remoteJid: "123@lid"}), phone, lid),
    "15550000001@s.whatsapp.net");
  assert.equal(selfChatSender(key({fromMe: true}), phone, lid), "15550000001@s.whatsapp.net");
  assert.equal(selfChatSender(key({fromMe: false, remoteJid: "123@lid"}), phone, lid), null);
  assert.equal(selfChatSender(key({fromMe: true, remoteJid: "999@lid"}), phone, lid), null);
  assert.equal(selfChatSender(key({fromMe: true, remoteJid: "123@lid"}), phone), null);
  assert.equal(selfChatSender(key({fromMe: true, remoteJid: "15550000002@s.whatsapp.net"}), phone, lid), null);
});

test("self-chat uses refreshed authenticated credentials when socket.user predates the LID", () => {
  const socket = { id: "15550000001:4@s.whatsapp.net" };
  const fresh = { ...socket, lid: "123:4@lid" };
  const own = key({ fromMe: true, remoteJid: "123@lid" });
  assert.equal(authenticatedSelfChatSender(own, socket, undefined), null);
  assert.equal(authenticatedSelfChatSender(own, socket, fresh), "15550000001@s.whatsapp.net");
  assert.equal(authenticatedSelfChatSender(own, socket, { id: "15550000002@s.whatsapp.net", lid: fresh.lid }), null);
  assert.equal(authenticatedSelfChatSender(key({fromMe: true, remoteJid: "999@lid"}), socket, fresh), null);
  assert.equal(authenticatedSelfChatSender(key({fromMe: false, remoteJid: "123@lid"}), socket, fresh), null);
  assert.equal(authenticatedSelfChatSender(own, undefined, fresh), null);
});
