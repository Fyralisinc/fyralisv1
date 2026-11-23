import assert from "node:assert/strict";
import { access, mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { test } from "node:test";

import type { GatewayConfig } from "./config.js";
import {
  createRepairAccessFile,
  operatorFailureMessage,
  requireInteractiveTerminal,
} from "./operator-repair.js";

const partialConfig = { installationGeneration: 7 } as GatewayConfig;

test("operator access grant is durable before mutation and removed on definite mutation failure",
  async () => {
    const root = await mkdtemp(resolve(tmpdir(), "fyralis-whatsapp-repair-"));
    const output = resolve(root, "access.json");
    let observedGrant = false;
    try {
      await assert.rejects(createRepairAccessFile({
        config: partialConfig,
        beginOperatorBootstrap: async () => { throw new Error("unused"); },
        beginOperatorRepair: async () => {
          const provisional = JSON.parse(await readFile(output, "utf8")) as Record<string, unknown>;
          observedGrant = provisional.successor_generation === 8
            && provisional.expires_at === null
            && typeof provisional.access_token === "string";
          throw new Error("definite database rejection");
        },
      }, output, 300), /definite database rejection/);
      assert.equal(observedGrant, true);
      await assert.rejects(access(output));
    } finally {
      await rm(root, { recursive: true, force: true });
    }
  });

test("operator access grant is finalized with the exact allocated generation and expiry", async () => {
  const root = await mkdtemp(resolve(tmpdir(), "fyralis-whatsapp-repair-"));
  const output = resolve(root, "access.json");
  try {
    await createRepairAccessFile({
      config: partialConfig,
      beginOperatorBootstrap: async () => { throw new Error("unused"); },
      beginOperatorRepair: async (requestId) => ({
        requestId,
        predecessorGeneration: 7,
        successorGeneration: 8,
        expiresAt: "2026-11-23T12:05:00.000Z",
      }),
    }, output, 300);
    const finalized = JSON.parse(await readFile(output, "utf8")) as Record<string, unknown>;
    assert.equal(finalized.successor_generation, 8);
    assert.equal(finalized.expires_at, "2026-11-23T12:05:00.000Z");
    assert.equal(typeof finalized.access_token, "string");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("QR delivery refuses redirected input or output before reading pairing material", () => {
  assert.throws(() => requireInteractiveTerminal({ isTTY: false }, { isTTY: true }), /interactive/);
  assert.throws(() => requireInteractiveTerminal({ isTTY: true }, { isTTY: false }), /interactive/);
  assert.doesNotThrow(() => requireInteractiveTerminal({ isTTY: true }, { isTTY: true }));
});

test("operator failures retain recovery instructions without emitting secret-shaped values", () => {
  assert.equal(
    operatorFailureMessage(new Error("stop the live successor gateway before reissuing pairing access")),
    "Error: stop the live successor gateway before reissuing pairing access",
  );
  const safe = operatorFailureMessage(new Error(
    "database postgresql://operator:secret@db.example/fyralis token ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmn",
  ));
  assert.doesNotMatch(safe, /operator:secret|ABCDEFGHIJKLMNOPQRSTUVWXYZ/);
  assert.match(safe, /\[redacted-url\].*\[redacted-token\]/);
});
