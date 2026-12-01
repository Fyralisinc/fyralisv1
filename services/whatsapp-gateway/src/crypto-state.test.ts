import assert from "node:assert/strict";
import { test } from "node:test";

import { decryptState, encryptState, identityDigest } from "./crypto-state.js";

test("encrypted custody is randomized, scope-bound and tamper evident", () => {
  const key = Buffer.alloc(32, 7);
  const first = encryptState(Buffer.from("secret"), key, "tenant-a/install-a/1/auth");
  const second = encryptState(Buffer.from("secret"), key, "tenant-a/install-a/1/auth");
  assert.notDeepEqual(first, second);
  assert.equal(decryptState(first, key, "tenant-a/install-a/1/auth").toString(), "secret");
  assert.throws(() => decryptState(first, key, "tenant-b/install-a/1/auth"));
  first[first.length - 1] = (first[first.length - 1] ?? 0) ^ 1;
  assert.throws(() => decryptState(first, key, "tenant-a/install-a/1/auth"));
});

test("identity fingerprints are keyed and stable within one custody key", () => {
  const jid = "15550000001@s.whatsapp.net";
  assert.equal(identityDigest(jid, Buffer.alloc(32, 1)), identityDigest(jid, Buffer.alloc(32, 1)));
  assert.notEqual(identityDigest(jid, Buffer.alloc(32, 1)), identityDigest(jid, Buffer.alloc(32, 2)));
});
