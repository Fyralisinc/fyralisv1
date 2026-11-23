import { createHash, randomBytes, randomUUID } from "node:crypto";
import { open, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";

import qrcode from "qrcode-terminal";

import { loadConfig } from "./config.js";
import { PostgresCustody } from "./postgres-custody.js";

interface RepairAccessFileV1 {
  schema_version: "whatsapp-operator-repair-access-v1";
  request_id: string;
  predecessor_generation: number | null;
  successor_generation: number;
  expires_at: string | null;
  access_token: string;
}

function option(name: string): string {
  const index = process.argv.indexOf(name);
  const value = index >= 0 ? process.argv[index + 1] : undefined;
  if (!value || value.startsWith("--")) throw new Error(`${name} is required`);
  return value;
}

function optionalInteger(name: string, fallback: number): number {
  const index = process.argv.indexOf(name);
  if (index < 0) return fallback;
  const value = Number(process.argv[index + 1]);
  if (!Number.isSafeInteger(value)) throw new Error(`${name} must be an integer`);
  return value;
}

async function writePrivate(path: string, value: string): Promise<void> {
  await writeFile(resolve(path), value, { encoding: "utf8", mode: 0o600, flag: "wx" });
}

function renderQr(material: string): Promise<string> {
  return new Promise((resolveQr) => qrcode.generate(material, { small: true }, resolveQr));
}

export async function createRepairAccessFile(
  custody: Pick<PostgresCustody, "config" | "beginOperatorRepair" | "beginOperatorBootstrap">,
  output: string,
  ttl: number,
  operation: "bootstrap" | "repair" = "repair",
): Promise<void> {
  const requestId = randomUUID();
  const accessToken = randomBytes(32).toString("base64url");
  const targetPath = resolve(output);
  const target = await open(targetPath, "wx", 0o600);
  const provisional: RepairAccessFileV1 = {
    schema_version: "whatsapp-operator-repair-access-v1",
    request_id: requestId,
    predecessor_generation: operation === "bootstrap" ? null : custody.config.installationGeneration,
    successor_generation: operation === "bootstrap" ? 1 : custody.config.installationGeneration + 1,
    expires_at: null,
    access_token: accessToken,
  };
  await target.writeFile(`${JSON.stringify(provisional)}\n`, "utf8");
  await target.sync();
  let request;
  try {
    request = await custody[operation === "bootstrap" ? "beginOperatorBootstrap" : "beginOperatorRepair"](
      requestId,
      createHash("sha256").update(accessToken).digest("hex"),
      ttl,
    );
  } catch (error) {
    await target.close();
    await rm(targetPath, { force: true });
    throw error;
  }
  const access: RepairAccessFileV1 = {
    ...provisional,
    predecessor_generation: request.predecessorGeneration,
    successor_generation: request.successorGeneration,
    expires_at: request.expiresAt,
  };
  await target.truncate(0);
  await target.write(`${JSON.stringify(access)}\n`, 0, "utf8");
  await target.sync();
  await target.close();
}

async function begin(custody: PostgresCustody): Promise<void> {
  await createRepairAccessFile(
    custody,
    option("--access-file"),
    optionalInteger("--ttl-seconds", 300),
  );
}

async function bootstrap(custody: PostgresCustody): Promise<void> {
  await createRepairAccessFile(
    custody,
    option("--access-file"),
    optionalInteger("--ttl-seconds", 300),
    "bootstrap",
  );
}

async function resume(custody: PostgresCustody): Promise<void> {
  const previous = parseAccess(await readFile(resolve(option("--previous-access-file")), "utf8"));
  const output = resolve(option("--access-file"));
  const ttl = optionalInteger("--ttl-seconds", 300);
  const requestId = randomUUID();
  const accessToken = randomBytes(32).toString("base64url");
  const target = await open(output, "wx", 0o600);
  const provisional: RepairAccessFileV1 = {
    schema_version: "whatsapp-operator-repair-access-v1",
    request_id: requestId,
    predecessor_generation: previous.predecessor_generation,
    successor_generation: previous.successor_generation,
    expires_at: null,
    access_token: accessToken,
  };
  await target.writeFile(`${JSON.stringify(provisional)}\n`, "utf8");
  await target.sync();
  let request;
  try {
    request = await custody.reissueOperatorRepair(
      previous.request_id,
      previous.access_token,
      requestId,
      createHash("sha256").update(accessToken).digest("hex"),
      ttl,
    );
  } catch (error) {
    await target.close();
    await rm(output, { force: true });
    throw error;
  }
  await target.truncate(0);
  await target.write(`${JSON.stringify({
    ...provisional,
    predecessor_generation: request.predecessorGeneration,
    successor_generation: request.successorGeneration,
    expires_at: request.expiresAt,
  })}\n`, 0, "utf8");
  await target.sync();
  await target.close();
}

function parseAccess(raw: string): RepairAccessFileV1 {
  const value = JSON.parse(raw) as Partial<RepairAccessFileV1>;
  if (value.schema_version !== "whatsapp-operator-repair-access-v1"
    || typeof value.request_id !== "string"
    || typeof value.access_token !== "string"
    || (value.predecessor_generation !== null && !Number.isSafeInteger(value.predecessor_generation))
    || !Number.isSafeInteger(value.successor_generation)
    || (value.expires_at !== null && typeof value.expires_at !== "string")) {
    throw new Error("invalid operator repair access file");
  }
  return value as RepairAccessFileV1;
}

async function deliver(custody: PostgresCustody): Promise<void> {
  requireInteractiveTerminal(process.stdin, process.stdout);
  const access = parseAccess(await readFile(resolve(option("--access-file")), "utf8"));
  const delivery = await custody.readOperatorQr(access.request_id, access.access_token);
  if (delivery.successorGeneration !== access.successor_generation) {
    throw new Error("repair delivery generation differs from the access grant");
  }
  const rendered = await renderQr(delivery.material);
  try {
    process.stdout.write("\u001b[?1049h\u001b[2J\u001b[H");
    process.stdout.write("Scan this one-time WhatsApp linked-device QR, then press Enter.\n\n");
    process.stdout.write(rendered);
    await new Promise<void>((resolveInput) => {
      process.stdin.resume();
      process.stdin.once("data", () => resolveInput());
    });
  } finally {
    process.stdout.write("\u001b[2J\u001b[H\u001b[?1049l");
  }
  await custody.markOperatorQrConsumed(access.request_id, access.access_token);
}

export function requireInteractiveTerminal(
  input: { isTTY?: boolean },
  output: { isTTY?: boolean },
): void {
  if (!input.isTTY || !output.isTTY) throw new Error("QR delivery requires an interactive terminal");
}

export function operatorFailureMessage(error: unknown): string {
  if (!(error instanceof Error)) return "NonErrorFailure: operator action failed";
  const detail = error.message
    .replace(/(?:postgres(?:ql)?|https?):\/\/\S+/gi, "[redacted-url]")
    .replace(/[A-Za-z0-9_-]{40,}/g, "[redacted-token]")
    .replace(/[\r\n]+/g, " ")
    .slice(0, 240);
  return `${error.name}: ${detail || "operator action failed"}`;
}

async function status(custody: PostgresCustody): Promise<void> {
  const access = parseAccess(await readFile(resolve(option("--access-file")), "utf8"));
  const current = await custody.operatorRepairStatus(access.request_id, access.access_token);
  if (current.successorGeneration !== access.successor_generation) {
    throw new Error("repair status generation differs from the access grant");
  }
  await writePrivate(option("--status-file"), `${JSON.stringify({
    schema_version: "whatsapp-operator-repair-status-v1",
    request_id: access.request_id,
    state: current.state,
    successor_generation: current.successorGeneration,
    expires_at: current.expiresAt,
    paired_account_digest: current.pairedAccountDigest,
  })}\n`);
}

async function launch(custody: PostgresCustody): Promise<void> {
  let successorGeneration: number;
  try {
    const access = parseAccess(await readFile(resolve(option("--access-file")), "utf8"));
    const current = await custody.operatorRepairStatus(access.request_id, access.access_token);
    if (current.successorGeneration !== access.successor_generation) {
      throw new Error("repair launch generation differs from the access grant");
    }
    successorGeneration = current.successorGeneration;
  } finally {
    await custody.close();
  }
  const child = spawn(process.execPath, [resolve(import.meta.dirname, "index.js")], {
    env: {
      ...process.env,
      FYRALIS_WHATSAPP_INSTALLATION_GENERATION: String(successorGeneration),
    },
    stdio: "inherit",
  });
  const exitCode = await new Promise<number>((resolveExit, reject) => {
    child.once("error", reject);
    child.once("exit", (code, signal) => {
      if (signal) reject(new Error(`successor gateway exited from signal ${signal}`));
      else resolveExit(code ?? 1);
    });
  });
  process.exitCode = exitCode;
}

async function main(): Promise<void> {
  const command = process.argv[2];
  if (command !== "bootstrap" && command !== "begin" && command !== "resume" && command !== "launch"
    && command !== "deliver" && command !== "status") {
    throw new Error("usage: operator-repair <bootstrap|begin|resume|launch|deliver|status> --access-file PATH");
  }
  const custody = new PostgresCustody(loadConfig());
  try {
    if (command === "bootstrap") await bootstrap(custody);
    else if (command === "begin") await begin(custody);
    else if (command === "resume") await resume(custody);
    else if (command === "launch") await launch(custody);
    else if (command === "deliver") await deliver(custody);
    else await status(custody);
  } finally {
    if (command !== "launch") await custody.close();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((error: unknown) => {
    process.stderr.write(`WhatsApp operator repair failed: ${operatorFailureMessage(error)}\n`);
    process.exitCode = 1;
  });
}
