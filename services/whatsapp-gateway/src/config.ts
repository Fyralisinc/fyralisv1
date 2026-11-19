import { resolve } from "node:path";

export type GatewayMode = "company" | "bot" | "self-chat";

export interface GatewayConfig {
  tenantId: string;
  installationId: string;
  installationGeneration: number;
  mode: GatewayMode;
  allowedUsers: ReadonlySet<string>;
  authDirectory: string;
  stateDirectory: string;
  spoolDirectory: string;
  kafkaBrokers: string[];
  kafkaClientId: string;
  s3Bucket: string;
  s3Region: string;
  s3Endpoint?: string;
  s3ForcePathStyle: boolean;
  s3AllowInsecureHttp: boolean;
  maximumMediaBytes: number;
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
  const root = resolve(process.env.FYRALIS_WHATSAPP_STATE_ROOT ?? ".fyralis-whatsapp");
  const config: GatewayConfig = {
    tenantId: required("FYRALIS_TENANT_ID"),
    installationId: required("FYRALIS_WHATSAPP_INSTALLATION_ID"),
    installationGeneration: positiveInteger("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1),
    mode,
    allowedUsers: allowed,
    authDirectory: resolve(root, "auth"),
    stateDirectory: resolve(root, "state"),
    spoolDirectory: resolve(root, "spool"),
    kafkaBrokers: required("FYRALIS_KAFKA_BOOTSTRAP_SERVERS")
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean),
    kafkaClientId: `fyralis-whatsapp-${required("FYRALIS_WHATSAPP_INSTALLATION_ID")}`,
    s3Bucket: required("FYRALIS_WHATSAPP_S3_BUCKET"),
    s3Region: process.env.AWS_DEFAULT_REGION?.trim() || "us-east-1",
    s3ForcePathStyle: boolean("FYRALIS_WHATSAPP_S3_FORCE_PATH_STYLE", true),
    s3AllowInsecureHttp: allowInsecure,
    maximumMediaBytes: positiveInteger("FYRALIS_WHATSAPP_MAXIMUM_MEDIA_BYTES", 268_435_456),
  };
  if (endpoint) config.s3Endpoint = endpoint;
  return config;
}
