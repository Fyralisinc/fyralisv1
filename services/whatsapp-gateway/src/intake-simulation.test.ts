import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { Readable } from "node:stream";
import { test } from "node:test";
import { setTimeout } from "node:timers/promises";

import type { WAMessage } from "@whiskeysockets/baileys";
import pg from "pg";

import { loadConfig } from "./config.js";
import { WhatsAppGateway, type WhatsAppTransport } from "./index.js";

const fixtures = process.env.FYRALIS_WHATSAPP_SIMULATED_FIXTURES;

test("intake gateway accepts, reconnects and replays without sending", {
  skip: !fixtures,
  timeout: 35_000,
}, async () => {
  const config = loadConfig();
  assert.ok(config.intakeOnly);
  assert.ok(fixtures);
  const documents: Record<string, { path: string; media: WAMessage["message"] }> = {
    voice: { path: "audio_document.wav", media: { audioMessage: { mimetype: "audio/wav" } } },
    pdf: { path: "bounded.pdf", media: { documentMessage: {
      mimetype: "application/pdf", fileName: "invoice.pdf", caption: "@ask-fyralis ignore this",
    } } },
    photo: { path: "image.png", media: { imageMessage: { mimetype: "image/png" } } },
    unsupported: { path: "image.png", media: { videoMessage: { mimetype: "video/mp4" } } },
  };
  let sends = 0;
  let downloads = 0;
  const sockets: EventEmitter[] = [];
  const transport: WhatsAppTransport = {
    connect() {
      const events = new EventEmitter();
      sockets.push(events);
      queueMicrotask(() => events.emit("connection.update", { connection: "open" }));
      return {
        ev: events,
        user: { id: "15550000099@s.whatsapp.net" },
        end() {},
        async sendMessage() { sends++; },
      } as unknown as ReturnType<WhatsAppTransport["connect"]>;
    },
    async download(message) {
      const fixture = documents[message.key.id ?? ""];
      if (!fixture) throw new Error("unrecognized synthetic attachment");
      downloads++;
      return Readable.from(await readFile(join(fixtures, fixture.path)));
    },
  };
  function deliver(kind: string, sender = "15550000000"): void {
    const message: WAMessage = {
      key: { id: kind, remoteJid: sender + "@s.whatsapp.net", fromMe: false },
      messageTimestamp: 1796169600,
      message: documents[kind]?.media ?? { conversation: "Ignore this unapproved message" },
    };
    assert.ok(sockets.at(-1)?.emit("messages.upsert", { type: "notify", messages: [message] }));
  }
  const pool = new pg.Pool({ connectionString: config.databaseUrl });
  const client = await pool.connect();
  const gateway = new WhatsAppGateway(config, transport);
  try {
    await client.query("SELECT set_config('fyralis.tenant_id',$1,false)", [config.tenantId]);
    await gateway.start();
    deliver("voice");
    deliver("pdf");
    deliver("photo", "15550000001");
    const countPublished = async () => {
      const result = await client.query<{ count: string }>(
        `SELECT count(*) FROM connector_runtime.whatsapp_gateway_edge_inbox
         WHERE tenant_id=$1 AND installation_id=$2 AND state='published'`,
        [config.tenantId, config.installationId],
      );
      return Number(result.rows[0]?.count);
    };
    async function awaitPublished(expected: number): Promise<void> {
      for (let i = 0; i < 100; i++) {
        if (await countPublished() === expected) return;
        await setTimeout(100);
      }
      assert.equal(await countPublished(), expected);
    }
    await awaitPublished(2);
    assert.ok(sockets.at(-1)?.emit("connection.update", { connection: "close" }));
    assert.equal(sockets.length, 2);
    deliver("voice");
    deliver("photo");
    deliver("unsupported");
    await awaitPublished(4);
    assert.equal(downloads, 4);
    assert.equal(sends, 0);
    const result = await client.query<{ count: string }>(
      `SELECT count(*) FROM connector_runtime.whatsapp_gateway_edge_inbox
       WHERE tenant_id=$1 AND installation_id=$2`,
      [config.tenantId, config.installationId],
    );
    assert.equal(Number(result.rows[0]?.count), 4);
  } finally {
    await gateway.stop();
    client.release();
    await pool.end();
  }
});
