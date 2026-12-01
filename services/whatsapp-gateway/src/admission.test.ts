import assert from "node:assert/strict";
import { test } from "node:test";

import type { WAMessageKey } from "@whiskeysockets/baileys";

import { isAdmittedDirectMessage } from "./admission.js";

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
