import { mkdir, rm } from "node:fs/promises";
import { resolve } from "node:path";
import type { Readable } from "node:stream";

import makeWASocket, {
  Browsers,
  DisconnectReason,
  downloadMediaMessage,
  getContentType,
  normalizeMessageContent,
  useMultiFileAuthState,
  type WAMessage,
  type WASocket,
} from "@whiskeysockets/baileys";
import { Kafka, logLevel, type Consumer, type Producer } from "kafkajs";
import pino from "pino";
import { toFile } from "qrcode";
import qrcode from "qrcode-terminal";

import { isAdmittedDirectMessage } from "./admission.js";
import { loadConfig, type GatewayConfig } from "./config.js";
import "./kafka-codecs.js";
import {
  ACK_TOPIC,
  INBOUND_TOPIC,
  inboundEventId,
  parseAcknowledgement,
  sha256,
  type WhatsAppInboundMessageV1,
  type WhatsAppMessageKind,
} from "./contracts.js";
import { WhatsAppObjectStore } from "./object-store.js";
import { SendState } from "./send-state.js";

const logger = pino({
  level: process.env.FYRALIS_WHATSAPP_LOG_LEVEL ?? "info",
  redact: ["qr", "*.mediaKey", "*.message"],
});

function numberValue(value: unknown): number | undefined {
  if (value === null || value === undefined) return undefined;
  const result = Number(value);
  return Number.isSafeInteger(result) && result >= 0 ? result : undefined;
}

function textValue(value: unknown, maximum = 4096): string | undefined {
  return typeof value === "string" && value.length > 0 ? value.slice(0, maximum) : undefined;
}

function mediaNode(content: Record<string, unknown>, type: string): Record<string, unknown> | null {
  const value = content[type];
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown>
    : null;
}

function classify(content: Record<string, unknown>): {
  kind: WhatsAppMessageKind;
  type: string;
  node: Record<string, unknown> | null;
  text?: string;
} | null {
  const type = getContentType(content as never);
  if (!type) return null;
  if (type === "conversation") {
    const text = textValue(content.conversation);
    return text ? { kind: "text", type, node: null, text } : null;
  }
  if (type === "extendedTextMessage") {
    const node = mediaNode(content, type);
    const text = textValue(node?.text);
    return text ? { kind: "text", type, node, text } : null;
  }
  const kinds: Record<string, WhatsAppMessageKind> = {
    audioMessage: "audio",
    videoMessage: "video",
    documentMessage: "file",
    imageMessage: "file",
  };
  const kind = kinds[type];
  if (!kind) return null;
  const node = mediaNode(content, type);
  return node ? { kind, type, node } : null;
}

class WhatsAppGateway {
  readonly #objects: WhatsAppObjectStore;
  readonly #state: SendState;
  readonly #kafka: Kafka;
  readonly #producer: Producer;
  readonly #consumer: Consumer;
  #socket: WASocket | null = null;
  #stopping = false;
  #inboundTail: Promise<void> = Promise.resolve();
  readonly #firstConnection: Promise<void>;
  #resolveFirstConnection: (() => void) | undefined;

  constructor(readonly config: GatewayConfig) {
    this.#objects = new WhatsAppObjectStore(config);
    this.#state = new SendState(config.stateDirectory);
    this.#kafka = new Kafka({
      clientId: config.kafkaClientId,
      brokers: config.kafkaBrokers,
      logLevel: logLevel.ERROR,
    });
    this.#producer = this.#kafka.producer({ idempotent: true, maxInFlightRequests: 5 });
    this.#consumer = this.#kafka.consumer({
      groupId: `${config.kafkaClientId}-ack-v1`,
      allowAutoTopicCreation: false,
    });
    this.#firstConnection = new Promise((resolve) => {
      this.#resolveFirstConnection = resolve;
    });
  }

  async start(): Promise<void> {
    await Promise.all([
      mkdir(this.config.authDirectory, { recursive: true, mode: 0o700 }),
      this.#state.load(),
      this.#producer.connect(),
      this.#consumer.connect(),
    ]);
    await this.#connectWhatsApp();
    await this.#firstConnection;
    logger.info({ topic: ACK_TOPIC }, "starting acknowledgement consumer");
    await this.#consumer.subscribe({ topic: ACK_TOPIC, fromBeginning: true });
    logger.info({ topic: ACK_TOPIC }, "acknowledgement consumer subscribed");
    await this.#consumer.run({
      autoCommit: false,
      eachMessage: async ({ topic, partition, message }) => {
        try {
          if (!message.value) throw new Error("empty acknowledgement");
          const acknowledgement = parseAcknowledgement(message.value);
          if (
            acknowledgement.tenant_id !== this.config.tenantId
            || acknowledgement.installation_id !== this.config.installationId
            || acknowledgement.installation_generation !== this.config.installationGeneration
          ) {
            throw new Error("acknowledgement installation differs");
          }
          const status = this.#state.status(acknowledgement.acknowledgement_id);
          if (status === "sending") {
            logger.error({ acknowledgement_id: acknowledgement.acknowledgement_id },
              "acknowledgement outcome requires reconciliation");
          } else if (status !== "sent") {
            const socket = this.#socket;
            if (!socket) throw new Error("WhatsApp socket is not connected");
            await this.#state.markSending(acknowledgement.acknowledgement_id);
            const sent = await socket.sendMessage(acknowledgement.chat_jid, {
              text: acknowledgement.reply_text,
            });
            const providerId = sent?.key.id;
            if (!providerId) throw new Error("WhatsApp acknowledgement lacks provider identity");
            await this.#state.markSent(acknowledgement.acknowledgement_id, providerId);
            logger.info({
              acknowledgement_id: acknowledgement.acknowledgement_id,
              provider_message_id: providerId,
            }, "acknowledgement sent");
          }
          await this.#consumer.commitOffsets([{
            topic,
            partition,
            offset: (BigInt(message.offset) + 1n).toString(),
          }]);
        } catch (error) {
          logger.error({ err: error, topic, partition, offset: message.offset },
            "acknowledgement delivery failed");
          throw error;
        }
      },
    });
    logger.info({ topic: ACK_TOPIC }, "acknowledgement consumer running");
  }

  async #connectWhatsApp(): Promise<void> {
    const pairingQrPath = resolve(this.config.stateDirectory, "pairing-qr.png");
    const { state, saveCreds } = await useMultiFileAuthState(this.config.authDirectory);
    const socket = makeWASocket({
      auth: state,
      browser: Browsers.ubuntu("Fyralis WhatsApp Gateway"),
      logger: logger.child({ subsystem: "baileys" }),
      printQRInTerminal: false,
      syncFullHistory: false,
      markOnlineOnConnect: false,
      generateHighQualityLinkPreview: false,
    });
    this.#socket = socket;
    socket.ev.on("creds.update", saveCreds);
    socket.ev.on("connection.update", (update) => {
      if (update.qr) {
        process.stdout.write("\nScan this QR in WhatsApp → Linked devices → Link a device:\n\n");
        qrcode.generate(update.qr, { small: true });
        void toFile(pairingQrPath, update.qr, { width: 480, margin: 2 })
          .then(() => logger.info({ pairing_qr_path: pairingQrPath }, "pairing QR image ready"))
          .catch((error: unknown) => logger.error({ err: error }, "pairing QR image failed"));
      }
      if (update.connection === "open") {
        void rm(pairingQrPath, { force: true });
        this.#resolveFirstConnection?.();
        this.#resolveFirstConnection = undefined;
        logger.info({ installation_id: this.config.installationId }, "WhatsApp gateway connected");
      }
      if (update.connection === "close" && !this.#stopping) {
        if (this.#socket === socket) this.#socket = null;
        const status = (update.lastDisconnect?.error as { output?: { statusCode?: number } })
          ?.output?.statusCode;
        if (status === DisconnectReason.loggedOut) {
          logger.error("WhatsApp linked device was logged out; pair again after retiring auth state");
          return;
        }
        logger.warn({ status }, "WhatsApp connection closed; reconnecting");
        this.#connectWhatsApp().catch((error: unknown) => logger.error({ err: error }, "reconnect failed"));
      }
    });
    socket.ev.on("messages.upsert", ({ messages, type }) => {
      if (type !== "notify") return;
      for (const message of messages) {
        this.#inboundTail = this.#inboundTail
          .then(() => this.#capture(message, socket))
          .catch((error: unknown) => logger.error({ err: error }, "inbound message capture failed"));
      }
    });
  }

  #admitted(message: WAMessage): boolean {
    return isAdmittedDirectMessage(
      message.key,
      this.config.mode,
      this.config.allowedUsers,
      this.#state.sentProviderIds(),
    );
  }

  async #capture(message: WAMessage, socket: WASocket): Promise<void> {
    if (!this.#admitted(message) || !message.message || !message.key.id || !message.key.remoteJid) {
      return;
    }
    const content = normalizeMessageContent(message.message);
    if (!content) return;
    const classified = classify(content as unknown as Record<string, unknown>);
    if (!classified) return;
    const senderJid = message.key.participant ?? message.key.remoteJid;
    const eventId = inboundEventId({
      installationId: this.config.installationId,
      generation: this.config.installationGeneration,
      providerMessageId: message.key.id,
      chatJid: message.key.remoteJid,
      senderJid,
    });
    const received = numberValue(message.messageTimestamp);
    const inbound: WhatsAppInboundMessageV1 = {
      schema_version: "whatsapp-gateway-inbound-v1",
      event_id: eventId,
      tenant_id: this.config.tenantId,
      installation_id: this.config.installationId,
      installation_generation: this.config.installationGeneration,
      provider_message_id: message.key.id,
      chat_jid: message.key.remoteJid,
      sender_jid: senderJid,
      received_at: new Date((received ?? Math.floor(Date.now() / 1000)) * 1000).toISOString(),
      message_kind: classified.kind,
    };
    if (classified.text) inbound.text = classified.text;
    const caption = textValue(classified.node?.caption);
    if (caption) inbound.caption = caption;
    if (classified.kind !== "text") {
      const downloaded = await downloadMediaMessage(
        message,
        "stream",
        {},
        { logger: logger.child({ subsystem: "media" }), reuploadRequest: socket.updateMediaMessage },
      );
      if (Buffer.isBuffer(downloaded)) throw new Error("Baileys returned buffered media");
      const node = classified.node ?? {};
      const description: Parameters<WhatsAppObjectStore["put"]>[1] = {
        eventId,
        mimeType: textValue(node.mimetype, 512) ?? "application/octet-stream",
      };
      const fileName = textValue(node.fileName, 1024);
      const duration = numberValue(node.seconds);
      const width = numberValue(node.width);
      const height = numberValue(node.height);
      if (fileName) description.fileName = fileName;
      if (duration !== undefined) description.durationSeconds = duration;
      if (width !== undefined) description.width = width;
      if (height !== undefined) description.height = height;
      inbound.media = await this.#objects.put(downloaded as Readable, description);
    }
    const encoded = Buffer.from(JSON.stringify(inbound));
    await this.#producer.send({
      topic: INBOUND_TOPIC,
      acks: -1,
      messages: [{
        key: eventId,
        value: encoded,
        headers: { "content-sha256": sha256(encoded) },
      }],
    });
    logger.info({ event_id: eventId, message_kind: inbound.message_kind }, "inbound message published");
  }

  async stop(): Promise<void> {
    this.#stopping = true;
    this.#socket?.end(undefined);
    await this.#inboundTail;
    await Promise.allSettled([
      this.#consumer.disconnect(),
      this.#producer.disconnect(),
      this.#objects.close(),
    ]);
  }
}

const gateway = new WhatsAppGateway(loadConfig());
for (const signal of ["SIGINT", "SIGTERM"] as const) {
  process.once(signal, () => {
    gateway.stop().then(() => process.exit(0), (error: unknown) => {
      logger.error({ err: error }, "gateway shutdown failed");
      process.exit(1);
    });
  });
}

gateway.start().catch((error: unknown) => {
  logger.error({ err: error }, "gateway startup failed");
  process.exitCode = 1;
});
