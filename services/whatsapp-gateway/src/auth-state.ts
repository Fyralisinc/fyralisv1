import { createHash } from "node:crypto";
import { lstat, readFile, readdir, rm, stat } from "node:fs/promises";
import { basename, resolve } from "node:path";

import {
  BufferJSON,
  initAuthCreds,
  proto,
  type AuthenticationCreds,
  type AuthenticationState,
  type SignalDataSet,
  type SignalDataTypeMap,
} from "@whiskeysockets/baileys";

import type { GatewayConfig } from "./config.js";
import type { PostgresCustody, SessionSnapshot } from "./postgres-custody.js";

interface AuthSnapshotV1 {
  schema_version: "whatsapp-auth-snapshot-v1";
  creds: AuthenticationCreds;
  keys: Partial<Record<keyof SignalDataTypeMap, Record<string, unknown>>>;
}

interface LoadedLegacy {
  snapshot: AuthSnapshotV1;
  receipt: Record<string, unknown>;
}

const KEY_TYPES: (keyof SignalDataTypeMap)[] = [
  "app-state-sync-version",
  "app-state-sync-key",
  "sender-key-memory",
  "sender-key",
  "pre-key",
  "session",
];

function encode(snapshot: AuthSnapshotV1): Buffer {
  return Buffer.from(JSON.stringify(snapshot, BufferJSON.replacer), "utf8");
}

function decode(value: Buffer): AuthSnapshotV1 {
  const decoded: unknown = JSON.parse(value.toString("utf8"), BufferJSON.reviver);
  if (typeof decoded !== "object" || decoded === null || Array.isArray(decoded)) {
    throw new Error("invalid WhatsApp auth snapshot");
  }
  const snapshot = decoded as AuthSnapshotV1;
  if (
    snapshot.schema_version !== "whatsapp-auth-snapshot-v1"
    || typeof snapshot.creds !== "object"
    || snapshot.creds === null
    || typeof snapshot.keys !== "object"
    || snapshot.keys === null
  ) throw new Error("invalid WhatsApp auth snapshot");
  return snapshot;
}

async function pathExists(path: string): Promise<boolean> {
  return stat(path).then(() => true, () => false);
}

async function loadLegacy(directory: string): Promise<LoadedLegacy | null> {
  const credsPath = resolve(directory, "creds.json");
  if (!await pathExists(credsPath)) return null;
  const directoryStat = await lstat(directory);
  const credentialsStat = await lstat(credsPath);
  if (directoryStat.isSymbolicLink() || !directoryStat.isDirectory()
    || credentialsStat.isSymbolicLink() || !credentialsStat.isFile()) {
    throw new Error("legacy Baileys auth must contain only local regular files");
  }
  const entries = await readdir(directory, { withFileTypes: true });
  if (entries.some((item) => !item.isFile())) {
    throw new Error("legacy Baileys auth must contain only local regular files");
  }
  const files = entries.filter((item) => item.isFile()).map((item) => item.name).sort();
  const creds = JSON.parse(await readFile(credsPath, "utf8"), BufferJSON.reviver) as AuthenticationCreds;
  const keys: AuthSnapshotV1["keys"] = {};
  for (const file of files) {
    if (file === "creds.json" || !file.endsWith(".json")) continue;
    const type = KEY_TYPES.find((candidate) => file.startsWith(`${candidate}-`));
    if (!type) throw new Error(`unsupported legacy Baileys auth file: ${basename(file)}`);
    const id = file.slice(type.length + 1, -5);
    if (!id) throw new Error("legacy Baileys auth key lacks identity");
    const values = keys[type] ?? {};
    values[id] = JSON.parse(
      await readFile(resolve(directory, file), "utf8"),
      BufferJSON.reviver,
    );
    keys[type] = values;
  }
  const inventory = files.map((file) => file.replace(/[^A-Za-z0-9_.-]/g, "_")).join("\n");
  return {
    snapshot: { schema_version: "whatsapp-auth-snapshot-v1", creds, keys },
    receipt: {
      schema_version: "whatsapp-auth-migration-receipt-v1",
      source: "baileys-multi-file",
      file_count: files.length,
      inventory_digest: createHash("sha256").update(inventory).digest("hex"),
      migrated_at: new Date().toISOString(),
    },
  };
}

async function loadLegacyAcknowledgements(path: string): Promise<Record<string, unknown> | null> {
  if (!await pathExists(path)) return null;
  const metadata = await lstat(path);
  if (metadata.isSymbolicLink() || !metadata.isFile()) {
    throw new Error("legacy acknowledgement state must be a local regular file");
  }
  const decoded: unknown = JSON.parse(await readFile(path, "utf8"));
  if (typeof decoded !== "object" || decoded === null || Array.isArray(decoded)) {
    throw new Error("invalid legacy acknowledgement state");
  }
  return decoded as Record<string, unknown>;
}

export class DurableAuthState {
  readonly state: AuthenticationState;
  #revision: number;
  #tail: Promise<void> = Promise.resolve();

  private constructor(
    readonly custody: PostgresCustody,
    readonly snapshot: AuthSnapshotV1,
    revision: number,
  ) {
    this.#revision = revision;
    this.state = {
      creds: snapshot.creds,
      keys: {
        get: async <T extends keyof SignalDataTypeMap>(type: T, ids: string[]) => {
          await this.#tail;
          const result: Partial<Record<string, SignalDataTypeMap[T]>> = {};
          for (const id of ids) {
            let value = this.snapshot.keys[type]?.[id] as SignalDataTypeMap[T] | undefined;
            if (type === "app-state-sync-key" && value) {
              value = proto.Message.AppStateSyncKeyData.fromObject(value) as unknown as SignalDataTypeMap[T];
            }
            if (value) result[id] = value;
          }
          return result as Record<string, SignalDataTypeMap[T]>;
        },
        set: async (data: SignalDataSet) => {
          await this.#enqueue(async () => {
            for (const [rawType, entries] of Object.entries(data)) {
              const type = rawType as keyof SignalDataTypeMap;
              const values = this.snapshot.keys[type] ?? {};
              for (const [id, value] of Object.entries(entries ?? {})) {
                if (value === null) delete values[id];
                else values[id] = value;
              }
              this.snapshot.keys[type] = values;
            }
            await this.#persist();
          });
        },
      },
    };
  }

  static async open(config: GatewayConfig, custody: PostgresCustody): Promise<DurableAuthState> {
    const session = await custody.acquireSession();
    const legacy = await loadLegacy(config.legacyAuthDirectory);
    let snapshot: AuthSnapshotV1;
    let revision = session.revision;
    if (session.encrypted) {
      snapshot = decode(custody.decrypt(session.encrypted, "auth"));
      if (legacy && !encode(legacy.snapshot).equals(encode(snapshot))) {
        throw new Error("legacy Baileys auth differs from encrypted durable custody");
      }
    } else if (legacy) {
      snapshot = legacy.snapshot;
      revision = await custody.saveAuthSnapshot(encode(snapshot), revision, legacy.receipt);
    } else {
      snapshot = {
        schema_version: "whatsapp-auth-snapshot-v1",
        creds: initAuthCreds(),
        keys: {},
      };
      revision = await custody.saveAuthSnapshot(encode(snapshot), revision);
    }

    if (legacy) {
      const acknowledgements = await loadLegacyAcknowledgements(config.legacyAcknowledgementPath);
      if (acknowledgements) await custody.importLegacyAcknowledgements(acknowledgements);
      await rm(config.legacyAuthDirectory, { recursive: true, force: true });
      await rm(config.legacyAcknowledgementPath, { force: true });
    }
    return new DurableAuthState(custody, snapshot, revision);
  }

  async saveCreds(): Promise<void> {
    await this.#enqueue(() => this.#persist());
  }

  async close(): Promise<void> {
    await this.#tail;
  }

  async #persist(): Promise<void> {
    this.#revision = await this.custody.saveAuthSnapshot(encode(this.snapshot), this.#revision);
  }

  async #enqueue(operation: () => Promise<void>): Promise<void> {
    const next = this.#tail.then(operation);
    this.#tail = next.catch(() => undefined);
    await next;
  }
}

export function bindDurableCredentialUpdates(
  events: { on(event: "creds.update", listener: () => void): void },
  auth: Pick<DurableAuthState, "saveCreds">,
  onFailure: (error: unknown) => void,
): void {
  events.on("creds.update", () => {
    void auth.saveCreds().catch(onFailure);
  });
}

export function newSessionSnapshotForTest(): Buffer {
  return encode({ schema_version: "whatsapp-auth-snapshot-v1", creds: initAuthCreds(), keys: {} });
}
