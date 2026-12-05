import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { test } from "node:test";

import { bindDurableCredentialUpdates, DurableAuthState } from "./auth-state.js";
import type { GatewayConfig } from "./config.js";
import { PostgresCustody } from "./postgres-custody.js";

function config(installationId: string, generation = 1): GatewayConfig {
  const databaseUrl = process.env.FYRALIS_DATABASE_URL;
  if (!databaseUrl) {
    throw new Error("FYRALIS_DATABASE_URL is required for mandatory WhatsApp custody tests");
  }
  return {
    tenantId: "whatsapp-auth-state-test",
    installationId,
    installationGeneration: generation,
    mode: "company",
    intakeOnly: false,
    allowedUsers: new Set(),
    databaseUrl,
    custodyKey: Buffer.alloc(32, 31),
    custodyKeyId: "test-key-v1",
    legacyAuthDirectory: "/nonexistent/auth",
    legacyAcknowledgementPath: "/nonexistent/acknowledgements.json",
    spoolDirectory: "/tmp/fyralis-whatsapp-auth-state-test",
    kafkaBrokers: ["127.0.0.1:9092"],
    kafkaClientId: "fyralis-whatsapp-auth-state-test",
    s3Bucket: "unused",
    s3Region: "us-east-1",
    s3ForcePathStyle: true,
    s3AllowInsecureHttp: true,
    maximumMediaBytes: 1024,
    maximumRetryAttempts: 3,
    leaseSeconds: 30,
  };
}

async function deleteInstallation(custody: PostgresCustody): Promise<void> {
  const client = await custody.pool.connect();
  try {
    await client.query("BEGIN");
    await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [
      custody.config.tenantId,
    ]);
    await client.query(
      `DELETE FROM connector_runtime.whatsapp_gateway_sessions
       WHERE tenant_id=$1 AND installation_id=$2`,
      [custody.config.tenantId, custody.config.installationId],
    );
    await client.query("COMMIT");
  } catch (error) {
    await client.query("ROLLBACK").catch(() => undefined);
    throw error;
  } finally {
    client.release();
  }
}

test("creds.update and Signal key mutations survive encrypted restart", async () => {
  const values = config(`auth-restart-${randomBytes(8).toString("hex")}`);
  const first = new PostgresCustody(values);
  const second = new PostgresCustody(values);
  try {
    const opened = await DurableAuthState.open(values, first);
    opened.state.creds.registered = true;
    opened.state.creds.pairingCode = "ephemeral-pairing-code";
    let credentialUpdate: (() => void) | undefined;
    bindDurableCredentialUpdates({
      on(event, listener) {
        assert.equal(event, "creds.update");
        credentialUpdate = listener;
      },
    }, opened, (error) => { throw error; });
    assert.ok(credentialUpdate);
    credentialUpdate();
    await opened.state.keys.set({
      session: { "peer.0": Buffer.from("signal-session-that-must-restart") },
    });
    await opened.close();

    const client = await first.pool.connect();
    try {
      await client.query("BEGIN");
      await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [values.tenantId]);
      const row = await client.query<{ auth_snapshot: Buffer }>(
        `SELECT auth_snapshot FROM connector_runtime.whatsapp_gateway_sessions
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3`,
        [values.tenantId, values.installationId, values.installationGeneration],
      );
      const encrypted = row.rows[0]?.auth_snapshot;
      assert.ok(encrypted);
      assert.equal(encrypted.includes(Buffer.from("ephemeral-pairing-code")), false);
      assert.equal(encrypted.includes(Buffer.from("signal-session-that-must-restart")), false);
      await client.query("ROLLBACK");
    } finally {
      client.release();
    }

    await first.release();
    const restarted = await DurableAuthState.open(values, second);
    assert.equal(restarted.state.creds.registered, true);
    assert.equal(restarted.state.creds.pairingCode, "ephemeral-pairing-code");
    const sessions = await restarted.state.keys.get("session", ["peer.0"]);
    assert.deepEqual(Buffer.from(sessions["peer.0"]!),
      Buffer.from("signal-session-that-must-restart"));
    await restarted.close();
    await second.release();
  } finally {
    await deleteInstallation(first);
    await Promise.all([first.close(), second.close()]);
  }
});

test("expired owner lease is taken over and fences the stale credential writer", async () => {
  const values = config(`lease-takeover-${randomBytes(8).toString("hex")}`);
  const first = new PostgresCustody(values);
  const second = new PostgresCustody(values);
  try {
    await first.acquireSession();
    await first.saveAuthSnapshot(Buffer.from("revision-one"), 0);
    const client = await first.pool.connect();
    try {
      await client.query("BEGIN");
      await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [values.tenantId]);
      await client.query(
        `UPDATE connector_runtime.whatsapp_gateway_sessions
         SET lease_expires_at=now()-interval '1 second'
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3`,
        [values.tenantId, values.installationId, values.installationGeneration],
      );
      await client.query("COMMIT");
    } finally {
      client.release();
    }

    const recovered = await second.acquireSession();
    assert.equal(second.decrypt(recovered.encrypted!, "auth").toString(), "revision-one");
    await assert.rejects(first.saveAuthSnapshot(Buffer.from("stale"), 1), /ownership/);
    assert.equal(await second.saveAuthSnapshot(Buffer.from("revision-two"), 1), 2);
    await second.release();
  } finally {
    await deleteInstallation(first);
    await Promise.all([first.close(), second.close()]);
  }
});

test("credential persistence crash windows retain only committed snapshots", async () => {
  const values = config(`auth-crash-${randomBytes(8).toString("hex")}`);
  const first = new PostgresCustody(values);
  const second = new PostgresCustody(values);
  const third = new PostgresCustody(values);
  try {
    const beforeCommit = await DurableAuthState.open(values, first);
    const originalFirstSave = first.saveAuthSnapshot.bind(first);
    first.saveAuthSnapshot = async () => {
      throw new Error("injected-before-commit");
    };
    await assert.rejects(async () => beforeCommit.state.keys.set({
      session: { "before-crash": Buffer.from("must-not-be-durable") },
    }), /injected-before-commit/);
    first.saveAuthSnapshot = originalFirstSave;
    await beforeCommit.close();
    await first.release();

    const afterBeforeCrash = await DurableAuthState.open(values, second);
    assert.deepEqual(await afterBeforeCrash.state.keys.get("session", ["before-crash"]), {});
    const originalSecondSave = second.saveAuthSnapshot.bind(second);
    second.saveAuthSnapshot = async (...args) => {
      await originalSecondSave(...args);
      throw new Error("injected-after-commit");
    };
    await assert.rejects(async () => afterBeforeCrash.state.keys.set({
      session: { "after-crash": Buffer.from("committed-before-process-loss") },
    }), /injected-after-commit/);
    second.saveAuthSnapshot = originalSecondSave;
    await afterBeforeCrash.close();
    await second.release();

    const afterCommittedCrash = await DurableAuthState.open(values, third);
    const sessions = await afterCommittedCrash.state.keys.get("session", ["after-crash"]);
    assert.deepEqual(Buffer.from(sessions["after-crash"]!),
      Buffer.from("committed-before-process-loss"));
    await afterCommittedCrash.close();
    await third.release();
  } finally {
    await deleteInstallation(first);
    await Promise.all([first.close(), second.close(), third.close()]);
  }
});

test("same-key encrypted backup restores and a changed local key identity fails closed", async () => {
  const values = config(`backup-restore-${randomBytes(8).toString("hex")}`);
  const first = new PostgresCustody(values);
  const restored = new PostgresCustody(values);
  let backup: { auth_snapshot: Buffer; auth_revision: string; encryption_key_id: string } | undefined;
  try {
    const opened = await DurableAuthState.open(values, first);
    opened.state.creds.registered = true;
    await opened.saveCreds();
    await opened.close();
    await first.release();

    const client = await first.pool.connect();
    try {
      await client.query("BEGIN");
      await client.query("SELECT set_config('fyralis.tenant_id',$1,true)", [values.tenantId]);
      const selected = await client.query<{
        auth_snapshot: Buffer;
        auth_revision: string;
        encryption_key_id: string;
      }>(
        `SELECT auth_snapshot,auth_revision,encryption_key_id
         FROM connector_runtime.whatsapp_gateway_sessions
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3`,
        [values.tenantId, values.installationId, values.installationGeneration],
      );
      backup = selected.rows[0];
      assert.ok(backup);
      await client.query(
        `DELETE FROM connector_runtime.whatsapp_gateway_sessions
         WHERE tenant_id=$1 AND installation_id=$2 AND installation_generation=$3`,
        [values.tenantId, values.installationId, values.installationGeneration],
      );
      await client.query(
        `INSERT INTO connector_runtime.whatsapp_gateway_sessions (
           tenant_id,installation_id,installation_generation,lifecycle_state,auth_snapshot,
           auth_revision,encryption_key_id
         ) VALUES ($1,$2,$3,'pairing',$4,$5,$6)`,
        [values.tenantId, values.installationId, values.installationGeneration,
          backup!.auth_snapshot, backup!.auth_revision, backup!.encryption_key_id],
      );
      await client.query("COMMIT");
    } finally {
      client.release();
    }

    const reopened = await DurableAuthState.open(values, restored);
    assert.equal(reopened.state.creds.registered, true);
    await reopened.close();
    await restored.release();

    const changedValues = { ...values, custodyKeyId: "test-key-v2", custodyKey: Buffer.alloc(32, 32) };
    const changed = new PostgresCustody(changedValues);
    try {
      await assert.rejects(changed.acquireSession(), /key identity differs/);
    } finally {
      await changed.close();
    }
  } finally {
    await deleteInstallation(first);
    await Promise.all([first.close(), restored.close()]);
  }
});
