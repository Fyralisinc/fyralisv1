import assert from "node:assert/strict";
import { test } from "node:test";

import { DisconnectReason } from "@whiskeysockets/baileys";

import {
  DISCONNECT_RETRY_LIMIT,
  classifyDisconnect,
  reconnectDelayMs,
} from "./disconnect-policy.js";

test("terminal authentication and ownership disconnects never reconnect", () => {
  assert.deepEqual(classifyDisconnect(DisconnectReason.badSession), {
    kind: "terminal", reason: "bad_session", revokeCredentials: true,
  });
  assert.deepEqual(classifyDisconnect(DisconnectReason.multideviceMismatch), {
    kind: "terminal", reason: "multidevice_mismatch", revokeCredentials: true,
  });
  assert.deepEqual(classifyDisconnect(DisconnectReason.loggedOut), {
    kind: "terminal", reason: "logged_out", revokeCredentials: true,
  });
  assert.deepEqual(classifyDisconnect(DisconnectReason.forbidden), {
    kind: "terminal", reason: "credentials_unusable", revokeCredentials: true,
  });
  assert.deepEqual(classifyDisconnect(DisconnectReason.connectionReplaced), {
    kind: "terminal", reason: "connection_replaced", revokeCredentials: false,
  });
});

test("transport and restart disconnects remain transient", () => {
  assert.equal(classifyDisconnect(DisconnectReason.connectionClosed).kind, "retry");
  assert.equal(classifyDisconnect(DisconnectReason.timedOut).kind, "retry");
  assert.equal(classifyDisconnect(DisconnectReason.restartRequired).kind, "retry");
  assert.equal(classifyDisconnect(DisconnectReason.unavailableService).kind, "retry");
  assert.deepEqual(classifyDisconnect(undefined), {
    kind: "retry", reason: "unknown_transient",
  });
});

test("reconnect delay is capped exponential backoff with bounded jitter", () => {
  assert.equal(reconnectDelayMs(1, () => 0), 800);
  assert.equal(reconnectDelayMs(1, () => 0.5), 1_000);
  assert.equal(reconnectDelayMs(2, () => 0.5), 2_000);
  assert.equal(reconnectDelayMs(6, () => 0.5), 30_000);
  assert.equal(reconnectDelayMs(6, () => 1), 30_000);
  assert.equal(reconnectDelayMs(DISCONNECT_RETRY_LIMIT + 1), null);
  assert.throws(() => reconnectDelayMs(0), /positive integer/);
});


test("disconnect diagnostics distinguish missing ACK without exposing provider data", async () => {
  const { disconnectDetail } = await import("./disconnect-policy.js");
  assert.equal(disconnectDetail(new Error("Stream Errored (ack)")), "stream_ack");
  assert.equal(disconnectDetail(new Error("Stream Errored (private-data)")), "stream_other");
  assert.equal(disconnectDetail(new Error("Connection Failure")), "connection_failure");
  assert.equal(disconnectDetail(new Error("private token or number")), "unknown");
  assert.equal(disconnectDetail({message: "Stream Errored (ack)"}), "unknown");
});
