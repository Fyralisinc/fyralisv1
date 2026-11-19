import { createHash, randomBytes } from "node:crypto";
import { createReadStream, createWriteStream } from "node:fs";
import { chmod, mkdir, open, rm } from "node:fs/promises";
import { basename, resolve } from "node:path";
import { pipeline } from "node:stream/promises";
import { Transform, type Readable } from "node:stream";

import { HeadObjectCommand, PutObjectCommand, S3Client } from "@aws-sdk/client-s3";

import type { GatewayConfig } from "./config.js";
import type { WhatsAppMediaV1 } from "./contracts.js";

interface MediaDescription {
  eventId: string;
  mimeType: string;
  fileName?: string;
  durationSeconds?: number;
  width?: number;
  height?: number;
}

export class WhatsAppObjectStore {
  readonly #client: S3Client;

  constructor(readonly config: GatewayConfig, client?: S3Client) {
    const options = {
      region: config.s3Region,
      forcePathStyle: config.s3ForcePathStyle,
      ...(config.s3Endpoint ? { endpoint: config.s3Endpoint } : {}),
    };
    this.#client = client ?? new S3Client(options);
  }

  async put(stream: Readable, description: MediaDescription): Promise<WhatsAppMediaV1> {
    await mkdir(this.config.spoolDirectory, { recursive: true, mode: 0o700 });
    await chmod(this.config.spoolDirectory, 0o700);
    const temporaryName = `${description.eventId}-${randomBytes(8).toString("hex")}.part`;
    const temporary = resolve(this.config.spoolDirectory, temporaryName);
    if (basename(temporary) !== temporaryName) throw new Error("invalid spool path");
    const hash = createHash("sha256");
    let byteCount = 0;
    const meter = new Transform({
      transform: (chunk: Buffer, _encoding, callback) => {
        byteCount += chunk.length;
        if (byteCount > this.config.maximumMediaBytes) {
          callback(new Error("WhatsApp media exceeds configured maximum"));
          return;
        }
        hash.update(chunk);
        callback(null, chunk);
      },
    });
    try {
      await pipeline(stream, meter, createWriteStream(temporary, { flags: "wx", mode: 0o600 }));
      const digest = hash.digest("hex");
      const objectKey = [
        "whatsapp",
        "v1",
        encodeURIComponent(this.config.tenantId),
        encodeURIComponent(this.config.installationId),
        `generation-${this.config.installationGeneration}`,
        description.eventId,
        digest,
      ].join("/");
      const handle = await open(temporary, "r");
      try {
        await this.#client.send(new PutObjectCommand({
          Bucket: this.config.s3Bucket,
          Key: objectKey,
          Body: handle.createReadStream(),
          ContentLength: byteCount,
          ContentType: description.mimeType,
          IfNoneMatch: "*",
          Metadata: { sha256: digest, "byte-count": String(byteCount) },
        }));
      } catch (error) {
        const named = error as { name?: string; $metadata?: { httpStatusCode?: number } };
        if (named.name !== "PreconditionFailed" && named.$metadata?.httpStatusCode !== 412) throw error;
        const existing = await this.#client.send(new HeadObjectCommand({
          Bucket: this.config.s3Bucket,
          Key: objectKey,
        }));
        if (
          existing.Metadata?.sha256 !== digest
          || existing.ContentLength !== byteCount
          || existing.ContentType !== description.mimeType
        ) {
          throw new Error("existing WhatsApp media object differs");
        }
      } finally {
        await handle.close();
      }
      const result: WhatsAppMediaV1 = {
        object_key: objectKey,
        sha256: digest,
        byte_count: byteCount,
        mime_type: description.mimeType,
      };
      if (description.fileName) result.file_name = description.fileName;
      if (description.durationSeconds !== undefined) result.duration_seconds = description.durationSeconds;
      if (description.width !== undefined) result.width = description.width;
      if (description.height !== undefined) result.height = description.height;
      return result;
    } finally {
      await rm(temporary, { force: true });
    }
  }

  async close(): Promise<void> {
    this.#client.destroy();
  }
}
