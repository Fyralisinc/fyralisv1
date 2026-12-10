import { isNativeVoiceNote } from "./contracts.js";
import type { Readable } from "node:stream";
import { pathToFileURL } from "node:url";

import makeWASocket, {
  Browsers,
  BufferJSON,
  downloadMediaMessage,
  getContentType,
  jidNormalizedUser,
  normalizeMessageContent,
  type WAMessage,
  type WASocket,
} from "@whiskeysockets/baileys";
import { Kafka, logLevel, type Consumer, type Producer } from "kafkajs";
import pino from "pino";

import {
  isAdmittedDirectMessage,
  resolvedPhoneSender,
  authenticatedSelfChatSender,
} from "./admission.js";
import {
  bindDurableCredentialUpdates,
  DurableAuthState,
} from "./auth-state.js";
import { loadConfig, type GatewayConfig } from "./config.js";
import { deliverControl } from "./control-delivery.js";
import {
  classifyDisconnect,
  disconnectDetail,
  reconnectDelayMs,
  type DisconnectDecision,
} from "./disconnect-policy.js";
import "./kafka-codecs.js";
import {
  ACK_TOPIC,
  DLQ_TOPIC,
  INBOUND_TOPIC,
  chatPartitionKey,
  controlDeliveryId,
  inboundEventId,
  parseControlDelivery,
  sha256,
  type WhatsAppFailureV1,
  type WhatsAppInboundMessageV1,
  type WhatsAppMessageKind,
} from "./contracts.js";
import { identityDigest } from "./crypto-state.js";
import { WhatsAppObjectStore } from "./object-store.js";
import { PostgresCustody, type InboundWork } from "./postgres-custody.js";

const logger = pino({
  level: process.env.FYRALIS_WHATSAPP_LOG_LEVEL ?? "info",
  redact: [
    "qr",
    "*.mediaKey",
    "*.message",
    "*.auth_snapshot",
    "*.encrypted_provider_message",
    "*.chat_jid",
    "*.sender_jid",
    "*.provider_message_id",
  ],
});
const providerLogger = pino({ level: "silent" });

function safeErrorName(error: unknown): string {
  return error instanceof Error ? error.name : "NonErrorFailure";
}

function numberValue(value: unknown): number | undefined {
  if (value === null || value === undefined) return undefined;
  const result = Number(value);
  return Number.isSafeInteger(result) && result >= 0 ? result : undefined;
}

function textValue(value: unknown, maximum = 4096): string | undefined {
  return typeof value === "string" && value.length > 0
    ? value.slice(0, maximum)
    : undefined;
}

function mediaNode(
  content: Record<string, unknown>,
  type: string,
): Record<string, unknown> | null {
  const value = content[type];
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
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

function errorCode(stage: "capture" | "publish", error: unknown): string {
  if (stage === "publish") return "raw_kafka_unavailable";
  if (error instanceof Error && error.message.includes("configured maximum"))
    return "media_size_rejected";
  return "media_or_object_unavailable";
}

type GatewaySocket = Pick<
  WASocket,
  "ev" | "end" | "sendMessage" | "updateMediaMessage" | "user"
>;

export interface WhatsAppTransport {
  connect(options: Parameters<typeof makeWASocket>[0]): GatewaySocket;
  download(message: WAMessage, socket: GatewaySocket): Promise<Readable>;
}

const baileysTransport: WhatsAppTransport = {
  connect: makeWASocket,
  async download(message, socket) {
    const stream = await downloadMediaMessage(
      message,
      "stream",
      {},
      { logger: providerLogger, reuploadRequest: socket.updateMediaMessage },
    );
    if (Buffer.isBuffer(stream))
      throw new Error("Baileys returned buffered media");
    return stream as Readable;
  },
};

export class WhatsAppGateway {
  readonly #objects: WhatsAppObjectStore;
  readonly #custody: PostgresCustody;
  readonly #kafka: Kafka;
  readonly #producer: Producer;
  readonly #consumer: Consumer;
  #auth: DurableAuthState | null = null;
  #socket: GatewaySocket | null = null;
  #stopping = false;
  #revoked = false;
  #sentProviderIds = new Set<string>();
  #inboundTail: Promise<void> = Promise.resolve();
  #inboundDraining = false;
  #ackDraining = false;
  #workTimer: NodeJS.Timeout | null = null;
  #leaseTimer: NodeJS.Timeout | null = null;
  #reconnectTimer: NodeJS.Timeout | null = null;
  #reconnectAttempts = 0;
  readonly #firstConnection: Promise<void>;
  #resolveFirstConnection: (() => void) | undefined;

  constructor(
    readonly config: GatewayConfig,
    readonly transport = baileysTransport,
  ) {
    this.#objects = new WhatsAppObjectStore(config);
    this.#custody = new PostgresCustody(config);
    this.#kafka = new Kafka({
      clientId: config.kafkaClientId,
      brokers: config.kafkaBrokers,
      logLevel: logLevel.ERROR,
    });
    this.#producer = this.#kafka.producer({
      idempotent: true,
      maxInFlightRequests: 5,
    });
    this.#consumer = this.#kafka.consumer({
      groupId: `${config.kafkaClientId}-ack-v1`,
      allowAutoTopicCreation: false,
    });
    this.#firstConnection = new Promise((resolve) => {
      this.#resolveFirstConnection = resolve;
    });
  }

  async start(): Promise<void> {
    this.#auth = await DurableAuthState.open(this.config, this.#custody);
    this.#leaseTimer = setInterval(
      () => void this.#renewLease(),
      Math.max(1_000, Math.floor((this.config.leaseSeconds * 1_000) / 3)),
    );
    this.#leaseTimer.unref();
    this.#sentProviderIds = await this.#custody.sentProviderIds();
    if (this.config.intakeOnly) {
      await this.#producer.connect();
    } else {
      const ambiguous = await this.#custody.recoverAmbiguousAcknowledgements();
      if (ambiguous)
        logger.error(
          { ambiguous_count: ambiguous },
          "outbound sends require reconciliation",
        );
      await Promise.all([this.#producer.connect(), this.#consumer.connect()]);
    }
    await this.#connectWhatsApp();
    await this.#firstConnection;
    if (!this.config.intakeOnly) await this.#startControlConsumer();
    this.#workTimer = setInterval(() => {
      void this.#drainInbound();
      void this.#drainAcknowledgements();
    }, 1_000);
    this.#workTimer.unref();
    this.#leaseTimer = setInterval(
      () => void this.#renewLease(),
      Math.max(1_000, Math.floor((this.config.leaseSeconds * 1_000) / 3)),
    );
    this.#leaseTimer.unref();
    await this.#drainInbound();
    await this.#drainAcknowledgements();
    logger.info(
      { inbound_topic: INBOUND_TOPIC, intake_only: this.config.intakeOnly },
      "WhatsApp durable workers running",
    );
  }

  async #startControlConsumer(): Promise<void> {
    await this.#consumer.subscribe({ topic: ACK_TOPIC, fromBeginning: true });
    await this.#consumer.run({
      autoCommit: false,
      eachMessage: async ({ topic, partition, message }) => {
        if (!message.value) {
          await this.#deadLetterControl(
            topic,
            partition,
            message.offset,
            Buffer.alloc(0),
          );
        } else {
          try {
            const control = parseControlDelivery(message.value);
            if (
              control.tenant_id === this.config.tenantId &&
              control.installation_id === this.config.installationId &&
              control.installation_generation ===
                this.config.installationGeneration
            ) {
              await this.#custody.acceptControlDelivery(
                control,
                message.value,
                { topic, partition, offset: message.offset },
              );
            }
          } catch (error) {
            logger.warn(
              {
                error_name: safeErrorName(error),
                topic,
                partition,
                offset: message.offset,
              },
              "invalid control delivery moved to WhatsApp DLQ",
            );
            await this.#deadLetterControl(
              topic,
              partition,
              message.offset,
              message.value,
            );
          }
        }
        await this.#consumer.commitOffsets([
          {
            topic,
            partition,
            offset: (BigInt(message.offset) + 1n).toString(),
          },
        ]);
        void this.#drainAcknowledgements();
      },
    });
    this.#workTimer = setInterval(() => {
      void this.#drainInbound();
      void this.#drainAcknowledgements();
    }, 1_000);
    this.#workTimer.unref();
    await this.#drainInbound();
    await this.#drainAcknowledgements();
    logger.info(
      { inbound_topic: INBOUND_TOPIC, control_topic: ACK_TOPIC },
      "WhatsApp durable workers running",
    );
  }

  async #renewLease(): Promise<void> {
    try {
      if (!(await this.#custody.renewSession()))
        throw new Error("owner lease was fenced");
    } catch (error) {
      logger.fatal(
        { error_name: safeErrorName(error) },
        "WhatsApp owner lease lost",
      );
      await this.stop();
      process.exitCode = 1;
    }
  }

  #failClosed(error: unknown, message: string): void {
    if (this.#stopping) return;
    logger.fatal({ error_name: safeErrorName(error) }, message);
    process.exitCode = 1;
    void this.stop().catch((stopError: unknown) =>
      logger.fatal(
        { error_name: safeErrorName(stopError) },
        "WhatsApp fail-closed shutdown failed",
      ),
    );
  }

  async #connectWhatsApp(): Promise<void> {
    const auth = this.#auth;
    if (!auth) throw new Error("durable WhatsApp auth is unavailable");
    const socket = this.transport.connect({
      ...(this.config.webVersion ? { version: this.config.webVersion } : {}),
      auth: auth.state,
      browser: Browsers.ubuntu("Fyralis WhatsApp Gateway"),
      logger: providerLogger,
      syncFullHistory: false,
      markOnlineOnConnect: false,
      generateHighQualityLinkPreview: false,
    });
    this.#socket = socket;
    bindDurableCredentialUpdates(socket.ev, auth, (error: unknown) =>
      this.#failClosed(error, "durable WhatsApp credential write failed"),
    );
    socket.ev.on("connection.update", (update) => {
      if (update.qr) {
        void this.#custody
          .publishOperatorQr(update.qr)
          .then((published) => {
            if (!published)
              throw new Error("no active controlled WhatsApp pairing grant");
            logger.info(
              "WhatsApp pairing material is ready for controlled operator delivery",
            );
          })
          .catch((error: unknown) =>
            this.#failClosed(error, "controlled pairing delivery failed"),
          );
      }
      if (update.connection === "open") {
        this.#reconnectAttempts = 0;
        const pairedJid = socket.user?.id
          ? jidNormalizedUser(socket.user.id)
          : null;
        if (!pairedJid) {
          socket.end(
            new Error("connected WhatsApp socket lacks paired identity"),
          );
          return;
        }
        void this.#custody
          .markActive(identityDigest(pairedJid, this.config.custodyKey))
          .then(() => {
            this.#resolveFirstConnection?.();
            this.#resolveFirstConnection = undefined;
            logger.info(
              { installation_id: this.config.installationId },
              "WhatsApp gateway connected",
            );
          })
          .catch((error: unknown) =>
            this.#failClosed(error, "WhatsApp active-session custody failed"),
          );
      }
      if (update.connection === "close" && !this.#stopping) {
        if (this.#socket === socket) this.#socket = null;
        const status = (
          update.lastDisconnect?.error as { output?: { statusCode?: number } }
        )?.output?.statusCode;
        logger.warn(
          { status, detail: disconnectDetail(update.lastDisconnect?.error) },
          "WhatsApp disconnect observed",
        );
        const decision = classifyDisconnect(status);
        if (decision.kind === "terminal") {
          void this.#handleTerminalDisconnect(decision, status);
          return;
        }
        this.#scheduleReconnect(decision.reason, status);
      }
    });
    socket.ev.on("messages.upsert", ({ messages, type }) => {
      logger.info(
        { event_type: type, message_count: messages.length },
        "WhatsApp message batch observed",
      );
      if (type !== "notify") return;
      for (const message of messages) {
        this.#inboundTail = this.#inboundTail
          .then(() => this.#accept(message, socket))
          .catch((error: unknown) =>
            this.#failClosed(error, "inbound WhatsApp custody failed"),
          );
      }
    });
  }

  #scheduleReconnect(reason: string, status: number | undefined): void {
    if (this.#stopping || this.#reconnectTimer) return;
    this.#reconnectAttempts += 1;
    const delayMs = reconnectDelayMs(this.#reconnectAttempts);
    if (delayMs === null) {
      logger.fatal(
        {
          disconnect_reason: reason,
          status,
          attempt_count: this.#reconnectAttempts - 1,
        },
        "WhatsApp reconnect attempts exhausted; operator action required",
      );
      process.exitCode = 1;
      void this.stop();
      return;
    }
    logger.warn(
      {
        disconnect_reason: reason,
        status,
        attempt_count: this.#reconnectAttempts,
        delay_ms: delayMs,
      },
      "WhatsApp connection closed; bounded reconnect scheduled",
    );
    this.#reconnectTimer = setTimeout(() => {
      this.#reconnectTimer = null;
      this.#connectWhatsApp().catch((error: unknown) => {
        logger.error(
          {
            error_name: safeErrorName(error),
            attempt_count: this.#reconnectAttempts,
          },
          "WhatsApp reconnect attempt failed before socket startup",
        );
        this.#scheduleReconnect("socket_start_failed", undefined);
      });
    }, delayMs);
    this.#reconnectTimer.unref();
  }

  async #handleTerminalDisconnect(
    decision: Extract<DisconnectDecision, { kind: "terminal" }>,
    status: number | undefined,
  ): Promise<void> {
    try {
      if (decision.revokeCredentials) {
        await this.#custody.revoke();
        this.#revoked = true;
      }
      logger.fatal(
        {
          disconnect_reason: decision.reason,
          status,
          credentials_revoked: decision.revokeCredentials,
        },
        "WhatsApp terminal disconnect; gateway fenced, operator action required",
      );
      await this.stop();
      process.exitCode = 1;
    } catch (error) {
      logger.fatal(
        {
          error_name: safeErrorName(error),
          disconnect_reason: decision.reason,
        },
        "WhatsApp terminal disconnect handling failed",
      );
      process.exitCode = 1;
      await this.stop().catch(() => undefined);
    }
  }

  #admitted(message: WAMessage): boolean {
    return isAdmittedDirectMessage(
      message.key,
      this.config.mode,
      this.config.allowedUsers,
      this.#sentProviderIds,
    );
  }

  #baseInbound(
    message: WAMessage,
    socket: GatewaySocket,
  ): WhatsAppInboundMessageV1 | null {
    if (
      !this.#admitted(message) ||
      !message.message ||
      !message.key.id ||
      !message.key.remoteJid
    )
      return null;
    const content = normalizeMessageContent(message.message);
    if (!content || !classify(content as unknown as Record<string, unknown>))
      return null;
    const chatJid = jidNormalizedUser(message.key.remoteJid);
    const pairedJid = socket.user?.id
      ? jidNormalizedUser(socket.user.id)
      : null;
    if (!pairedJid) throw new Error("paired WhatsApp identity is unavailable");
    const senderJid =
      this.config.mode === "self-chat"
        ? authenticatedSelfChatSender(message.key, socket.user, this.#auth?.state.creds.me)
        : (resolvedPhoneSender(message.key) ??
          jidNormalizedUser(message.key.participant ?? message.key.remoteJid));
    if (!senderJid) {
      logger.warn(
        {
          mode: this.config.mode,
          from_me: message.key.fromMe === true,
          paired_lid_available: Boolean(this.#auth?.state.creds.me?.lid),
        },
        "WhatsApp self-chat route not authorized",
      );
      return null;
    }
    const received = numberValue(message.messageTimestamp);
    return {
      schema_version: "whatsapp-gateway-inbound-v1",
      event_id: inboundEventId({
        tenantId: this.config.tenantId,
        installationId: this.config.installationId,
        generation: this.config.installationGeneration,
        providerMessageId: message.key.id,
        chatJid,
        senderJid,
      }),
      tenant_id: this.config.tenantId,
      installation_id: this.config.installationId,
      installation_generation: this.config.installationGeneration,
      provider_message_id: message.key.id,
      chat_jid: chatJid,
      sender_jid: senderJid,
      admission_mode: this.config.mode,
      from_me: message.key.fromMe === true,
      paired_account_digest: identityDigest(pairedJid, this.config.custodyKey),
      sender_identity_digest: identityDigest(senderJid, this.config.custodyKey),
      received_at: new Date(
        (received ?? Math.floor(Date.now() / 1_000)) * 1_000,
      ).toISOString(),
      message_kind: "text",
    };
  }

  async #accept(message: WAMessage, socket: GatewaySocket): Promise<void> {
    const inbound = this.#baseInbound(message, socket);
    if (!inbound) {
      logger.info(
        {
          mode: this.config.mode,
          from_me: message.key.fromMe === true,
          has_content: Boolean(message.message),
          has_provider_id: Boolean(message.key.id),
          admitted_direct: this.#admitted(message),
        },
        "WhatsApp message filtered before custody",
      );
      return;
    }
    await this.#custody.acceptInbound(
      Buffer.from(JSON.stringify(message, BufferJSON.replacer), "utf8"),
      inbound,
    );
    logger.info(
      { event_id: inbound.event_id },
      "inbound message durably accepted",
    );
    void this.#drainInbound();
  }

  async #captureWork(
    work: InboundWork,
    socket: GatewaySocket,
  ): Promise<WhatsAppInboundMessageV1> {
    if (work.payload) return work.payload;
    const message = JSON.parse(
      work.encryptedMessage.toString("utf8"),
      BufferJSON.reviver,
    ) as WAMessage;
    const inbound = this.#baseInbound(message, socket);
    if (!inbound || inbound.event_id !== work.eventId || !message.message) {
      throw new Error(
        "durable inbound message no longer satisfies its admission contract",
      );
    }
    const content = normalizeMessageContent(message.message);
    if (!content) throw new Error("durable inbound content is unavailable");
    const classified = classify(content as unknown as Record<string, unknown>);
    if (!classified) throw new Error("durable inbound content is unsupported");
    inbound.message_kind = classified.kind;
    if (isNativeVoiceNote(classified.type, classified.node))
      inbound.voice_note = true;
    if (classified.text) inbound.text = classified.text;
    const caption = textValue(classified.node?.caption);
    if (caption) inbound.caption = caption;
    if (classified.kind !== "text") {
      const downloaded = await this.transport.download(message, socket);
      const node = classified.node ?? {};
      const description: Parameters<WhatsAppObjectStore["put"]>[1] = {
        eventId: inbound.event_id,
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
      inbound.media = await this.#objects.put(downloaded, description);
    }
    await this.#custody.markPublishPending(work.eventId, inbound);
    return inbound;
  }

  async #drainInbound(): Promise<void> {
    if (this.#inboundDraining || this.#stopping) return;
    this.#inboundDraining = true;
    try {
      for (;;) {
        const work = await this.#custody.claimInbound();
        if (!work) return;
        if (work.state === "dlq_pending") {
          try {
            const failure = this.#custody.failureForInbound(work);
            const receipt = await this.#publish(
              DLQ_TOPIC,
              failure.failure_id,
              Buffer.from(JSON.stringify(failure)),
            );
            await this.#custody.markInboundDeadLettered(work.eventId, receipt);
          } catch (error) {
            logger.error(
              { error_name: safeErrorName(error), event_id: work.eventId },
              "WhatsApp inbound DLQ publication failed",
            );
            return;
          }
          continue;
        }
        let payload = work.payload;
        try {
          const socket = this.#socket;
          if (!socket) throw new Error("WhatsApp socket is disconnected");
          payload = await this.#captureWork(work, socket);
        } catch (error) {
          await this.#custody.markInboundFailure(
            work.eventId,
            errorCode("capture", error),
          );
          logger.warn(
            { error_name: safeErrorName(error), event_id: work.eventId },
            "WhatsApp inbound capture deferred",
          );
          continue;
        }
        try {
          const encoded = Buffer.from(JSON.stringify(payload));
          const receipt = await this.#publish(
            INBOUND_TOPIC,
            chatPartitionKey({
              tenantId: payload.tenant_id,
              installationId: payload.installation_id,
              generation: payload.installation_generation,
              chatJid: payload.chat_jid,
            }),
            encoded,
            { "content-sha256": sha256(encoded), "event-id": payload.event_id },
          );
          await this.#custody.markInboundPublished(work.eventId, receipt);
          logger.info(
            { event_id: work.eventId, message_kind: payload.message_kind },
            "inbound message published",
          );
        } catch (error) {
          await this.#custody.markInboundFailure(
            work.eventId,
            errorCode("publish", error),
          );
          logger.warn(
            { error_name: safeErrorName(error), event_id: work.eventId },
            "WhatsApp raw publication deferred",
          );
        }
      }
    } finally {
      this.#inboundDraining = false;
    }
  }

  async #drainAcknowledgements(): Promise<void> {
    if (this.config.intakeOnly || this.#ackDraining || this.#stopping) return;
    this.#ackDraining = true;
    try {
      for (;;) {
        const work = await this.#custody.claimControlDelivery();
        if (!work) return;
        const control = work.control;
        const socket = this.#socket;
        const outcome = await deliverControl(control, socket, this.#custody);
        if (outcome.state === "retry") {
          return;
        }
        const controlId = controlDeliveryId(control);
        if (outcome.state === "sent") {
          this.#sentProviderIds.add(outcome.providerMessageId);
          logger.info(
            { control_id: controlId, schema_version: control.schema_version },
            "control delivery sent",
          );
        } else {
          logger.error(
            {
              error_name: safeErrorName(outcome.error),
              control_id: controlId,
              schema_version: control.schema_version,
            },
            "control delivery send is ambiguous and will not be retried automatically",
          );
        }
      }
    } finally {
      this.#ackDraining = false;
    }
  }

  async #deadLetterControl(
    topic: string,
    partition: number,
    offset: string,
    value: Buffer,
  ): Promise<void> {
    const workId = sha256(
      [topic, String(partition), offset, sha256(value)].join("\0"),
    );
    const failure: WhatsAppFailureV1 = {
      schema_version: "whatsapp-gateway-failure-v1",
      failure_id: sha256(
        `fyralis-whatsapp-failure-v1\0${workId}\0control_delivery`,
      ),
      tenant_id: this.config.tenantId,
      installation_id: this.config.installationId,
      installation_generation: this.config.installationGeneration,
      stage: "control_delivery",
      work_id: workId,
      reason: "invalid_contract",
      attempt_count: 1,
      failed_at: new Date().toISOString(),
      source_topic: topic,
      source_partition: partition,
      source_offset: Number(offset),
    };
    await this.#publish(
      DLQ_TOPIC,
      failure.failure_id,
      Buffer.from(JSON.stringify(failure)),
    );
  }

  async #publish(
    topic: string,
    key: string,
    value: Buffer,
    headers?: Record<string, string>,
  ): Promise<{ topic: string; partition: number; offset: string }> {
    const result = await this.#producer.send({
      topic,
      acks: -1,
      messages: [{ key, value, ...(headers ? { headers } : {}) }],
    });
    const receipt = result[0];
    if (
      !receipt ||
      typeof receipt.baseOffset !== "string" ||
      receipt.baseOffset === "-1"
    ) {
      throw new Error("Kafka did not confirm WhatsApp publication");
    }
    return { topic, partition: receipt.partition, offset: receipt.baseOffset };
  }

  async stop(): Promise<void> {
    if (this.#stopping) return;
    this.#stopping = true;
    if (this.#workTimer) clearInterval(this.#workTimer);
    if (this.#leaseTimer) clearInterval(this.#leaseTimer);
    if (this.#reconnectTimer) clearTimeout(this.#reconnectTimer);
    this.#socket?.end(undefined);
    await this.#inboundTail;
    await this.#auth?.close();
    await Promise.allSettled([
      this.#consumer.disconnect(),
      this.#producer.disconnect(),
      this.#objects.close(),
    ]);
    if (!this.#revoked) await this.#custody.release();
    await this.#custody.close();
  }
}

if (
  process.argv[1] &&
  pathToFileURL(process.argv[1]).href === import.meta.url
) {
  // Baileys can write credential or message diagnostics through the global console.
  const suppressProviderConsole = (..._values: unknown[]): void => {};
  console.debug = suppressProviderConsole;
  console.info = suppressProviderConsole;
  console.log = suppressProviderConsole;
  console.warn = suppressProviderConsole;
  console.error = suppressProviderConsole;
  const gateway = new WhatsAppGateway(loadConfig());
  for (const signal of ["SIGINT", "SIGTERM"] as const) {
    process.once(signal, () => {
      gateway.stop().then(
        () => process.exit(0),
        (error: unknown) => {
          logger.error(
            { error_name: safeErrorName(error) },
            "gateway shutdown failed",
          );
          process.exit(1);
        },
      );
    });
  }
  gateway.start().catch((error: unknown) => {
    logger.error(
      { error_name: safeErrorName(error) },
      "gateway startup failed",
    );
    process.exitCode = 1;
  });
}
