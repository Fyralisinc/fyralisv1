import { createHash } from "node:crypto";
import { resolve } from "node:path";
import { WHATSAPP_INTAKE_ONLY } from "./release-profile.js";

export type GatewayMode = "company" | "bot" | "self-chat";

export interface GatewayConfig {
  tenantId: string;
  installationId: string;
  installationGeneration: number;
  mode: GatewayMode;
  intakeOnly: boolean;
  allowedUsers: ReadonlySet<string>;
  databaseUrl: string;
  custodyKey: Buffer;
  custodyKeyId: string;
  legacyAuthDirectory: string;
  legacyAcknowledgementPath: string;
  spoolDirectory: string;
  kafkaBrokers: string[];
  kafkaClientId: string;
  s3Bucket: string;
  s3Region: string;
  s3Endpoint?: string;
  s3ForcePathStyle: boolean;
  s3AllowInsecureHttp: boolean;
  maximumMediaBytes: number;
  maximumRetryAttempts: number;
  leaseSeconds: number;
  webVersion?: [number, number, number];
}

export function parseWebVersion(raw: string | undefined): [number, number, number] | undefined {
  if (raw === undefined) return undefined;
  const parts = raw.split(",");
  if (parts.length !== 3 || parts.some((part) => !/^\d+$/.test(part)
    || !Number.isSafeInteger(Number(part)) || Number(part) < 1)) {
    throw new Error("FYRALIS_WHATSAPP_WEB_VERSION requires three positive integer components");
  }
  return parts.map(Number) as [number, number, number];
}

function required(name: string): string {
  const value = process.env[name]?.trim();
  if (!value) throw new Error(`${name} is required`);
  return value;
}

function positiveInteger(name: string, fallback: number): number {
  const raw = process.env[name]?.trim();
  const value = raw ? Number(raw) : fallback;
  if (!Number.isSafeInteger(value) || value < 1) throw new Error(`${name} must be positive`);
  return value;
}

function custodyKey(): Buffer {
  const encoded = required("FYRALIS_WHATSAPP_CUSTODY_KEY");
  if (!/^[A-Za-z0-9+/]{43}=$/.test(encoded)) {
    throw new Error("FYRALIS_WHATSAPP_CUSTODY_KEY must be one Base64-encoded 32-byte key");
  }
  const decoded = Buffer.from(encoded, "base64");
  if (decoded.length !== 32 || decoded.toString("base64") !== encoded) {
    throw new Error("FYRALIS_WHATSAPP_CUSTODY_KEY must be one Base64-encoded 32-byte key");
  }
  return decoded;
}

function boolean(name: string, fallback: boolean): boolean {
  const raw = process.env[name]?.trim().toLowerCase();
  if (!raw) return fallback;
  if (raw === "true") return true;
  if (raw === "false") return false;
  throw new Error(`${name} must be true or false`);
}

export function normalizeUser(value: string): string {
  return value.replace(/\D/g, "");
}

export function loadConfig(): GatewayConfig {
  const mode = (process.env.FYRALIS_WHATSAPP_MODE ?? "company").trim();
  if (mode !== "company" && mode !== "bot" && mode !== "self-chat") {
    throw new Error("FYRALIS_WHATSAPP_MODE must be company, bot or self-chat");
  }
  const endpoint = process.env.FYRALIS_WHATSAPP_S3_ENDPOINT?.trim();
  const allowInsecure = boolean("FYRALIS_WHATSAPP_S3_ALLOW_INSECURE_HTTP", false);
  if (endpoint?.startsWith("http://") && !allowInsecure) {
    throw new Error("insecure S3 requires FYRALIS_WHATSAPP_S3_ALLOW_INSECURE_HTTP=true");
  }
  const allowed = new Set(
    (process.env.FYRALIS_WHATSAPP_ALLOWED_USERS ?? "")
      .split(",")
      .map(normalizeUser)
      .filter(Boolean),
  );
  if (mode === "bot" && allowed.size === 0) {
    throw new Error("bot mode requires FYRALIS_WHATSAPP_ALLOWED_USERS");
  }
  const intakeOnly = boolean("FYRALIS_WHATSAPP_INTAKE_ONLY", WHATSAPP_INTAKE_ONLY);
  if (WHATSAPP_INTAKE_ONLY && !intakeOnly) {
    throw new Error("this release requires intake-only WhatsApp");
  }
  if (intakeOnly && mode !== "bot") {
    throw new Error("intake-only WhatsApp requires allowlisted bot mode");
  }
  const root = resolve(process.env.FYRALIS_WHATSAPP_STATE_ROOT ?? ".fyralis-whatsapp");
  const tenantId = required("FYRALIS_TENANT_ID");
  const installationId = required("FYRALIS_WHATSAPP_INSTALLATION_ID");
  const generation = positiveInteger("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1);
  const scopeDigest = createHash("sha256")
    .update([tenantId, installationId, String(generation)].join("\0"))
    .digest("hex");
  const maximumMediaBytes = positiveInteger(
    "FYRALIS_WHATSAPP_MAXIMUM_MEDIA_BYTES",
    268_435_456,
  );
  if (maximumMediaBytes > 268_435_456) {
    throw new Error("FYRALIS_WHATSAPP_MAXIMUM_MEDIA_BYTES cannot exceed 268435456");
  }
  const config: GatewayConfig = {
    tenantId,
    installationId,
    installationGeneration: generation,
    mode,
    intakeOnly,
    allowedUsers: allowed,
    databaseUrl: required("FYRALIS_DATABASE_URL"),
    custodyKey: custodyKey(),
    custodyKeyId: required("FYRALIS_WHATSAPP_CUSTODY_KEY_ID"),
    legacyAuthDirectory: resolve(root, "auth"),
    legacyAcknowledgementPath: resolve(root, "state", "acknowledgements.json"),
    spoolDirectory: resolve(root, "spool", scopeDigest),
    kafkaBrokers: required("FYRALIS_KAFKA_BOOTSTRAP_SERVERS")
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean),
    kafkaClientId: `fyralis-whatsapp-${installationId}`,
    s3Bucket: required("FYRALIS_WHATSAPP_S3_BUCKET"),
    s3Region: process.env.AWS_DEFAULT_REGION?.trim() || "us-east-1",
    s3ForcePathStyle: boolean("FYRALIS_WHATSAPP_S3_FORCE_PATH_STYLE", true),
    s3AllowInsecureHttp: allowInsecure,
    maximumMediaBytes,
    maximumRetryAttempts: positiveInteger("FYRALIS_WHATSAPP_MAXIMUM_RETRY_ATTEMPTS", 10),
    leaseSeconds: positiveInteger("FYRALIS_WHATSAPP_LEASE_SECONDS", 30),
  };
  if (endpoint) config.s3Endpoint = endpoint;
  const version = parseWebVersion(process.env.FYRALIS_WHATSAPP_WEB_VERSION);
  if (version) config.webVersion = version;
  return config;
}
