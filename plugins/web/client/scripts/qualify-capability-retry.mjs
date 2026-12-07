import assert from "node:assert/strict";
import { build } from "esbuild";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
const directory = await mkdtemp(join(tmpdir(), "fyralis-capability-retry-"));
const data = new Map();
globalThis.sessionStorage = {
  getItem: (k) => data.get(k) ?? null,
  setItem: (k, v) => {
    data.set(k, String(v));
    sessionStorage[k] = v;
  },
  removeItem: (k) => {
    data.delete(k);
    delete sessionStorage[k];
  },
};
try {
  const result = await build({
    stdin: {
      contents:
        'export {sendOperation,pendingOperation} from "./src/api/capabilityRequests"; export {api} from "./src/api/client";',
      resolveDir: process.cwd(),
      loader: "ts",
    },
    bundle: true,
    format: "esm",
    platform: "node",
    write: false,
  });
  const file = join(directory, "client.mjs");
  await writeFile(file, result.outputFiles[0].contents);
  const { sendOperation, pendingOperation, api } = await import(
    pathToFileURL(file)
  );
  const operation = {
    path: "/capability-requests/r/commands",
    body: { command_id: "same", expected_version: 4, action: "commit" },
  };
  const sent = [];
  let lose = true;
  globalThis.fetch = async (path, init) => {
    sent.push({ path, ...init });
    if (lose) {
      lose = false;
      throw new TypeError("connection interrupted");
    }
    return new Response(
      JSON.stringify({ request: { status: "committed" }, replayed: true }),
    );
  };
  await assert.rejects(
    sendOperation("maya", operation),
    /connection interrupted/,
  );
  const saved = pendingOperation("maya");
  assert.deepEqual(saved, operation);
  await assert.rejects(
    sendOperation("maya", {
      path: operation.path,
      body: { command_id: "new" },
    }),
    /saved pending/,
  );
  assert.equal(sent.length, 1);
  assert.equal((await sendOperation("maya", saved, true)).replayed, true);
  assert.equal(sent[0].body, sent[1].body);
  assert.equal(pendingOperation("maya"), null);
  globalThis.fetch = async () =>
    new Response(
      JSON.stringify({
        error: "capability_request_conflict",
        message: "Choose another resource window",
      }),
      { status: 409 },
    );
  await assert.rejects(
    sendOperation("maya", operation),
    /Choose another resource window/,
  );
  assert.equal(pendingOperation("maya"), null);
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ request: { status: "committed" } }));
  await sendOperation("maya", {
    ...operation,
    body: { command_id: "corrected" },
  });
  sessionStorage.setItem(
    "fyralis.operation.maya",
    JSON.stringify({ note: "private" }),
  );
  globalThis.fetch = async () => new Response('{"authenticated":false}');
  await api.logout();
  assert.equal(pendingOperation("maya"), null);
  console.log(
    "PASS: lost response -> exact retry; actionable conflict -> correction; logout clears pending data",
  );
} finally {
  await rm(directory, { recursive: true, force: true });
}
