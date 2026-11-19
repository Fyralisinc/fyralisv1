import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

type SendStatus = "sending" | "sent";
interface SendRecord { status: SendStatus; provider_message_id?: string }
type SendRecords = Record<string, SendRecord>;

export class SendState {
  readonly #path: string;
  #records: SendRecords = {};

  constructor(readonly directory: string) {
    this.#path = resolve(directory, "acknowledgements.json");
  }

  async load(): Promise<void> {
    await mkdir(this.directory, { recursive: true, mode: 0o700 });
    try {
      const decoded: unknown = JSON.parse(await readFile(this.#path, "utf8"));
      if (typeof decoded !== "object" || decoded === null || Array.isArray(decoded)) {
        throw new Error("invalid acknowledgement state");
      }
      this.#records = decoded as SendRecords;
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
    }
  }

  status(id: string): SendStatus | undefined {
    return this.#records[id]?.status;
  }

  sentProviderIds(): Set<string> {
    return new Set(
      Object.values(this.#records)
        .map((item) => item.provider_message_id)
        .filter((item): item is string => Boolean(item)),
    );
  }

  async markSending(id: string): Promise<void> {
    this.#records[id] = { status: "sending" };
    await this.#save();
  }

  async markSent(id: string, providerMessageId: string): Promise<void> {
    this.#records[id] = { status: "sent", provider_message_id: providerMessageId };
    await this.#save();
  }

  async #save(): Promise<void> {
    const temporary = `${this.#path}.new`;
    await writeFile(temporary, JSON.stringify(this.#records), { encoding: "utf8", mode: 0o600 });
    await rename(temporary, this.#path);
  }
}
