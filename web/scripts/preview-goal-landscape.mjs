import { build } from "esbuild";
import { createServer, request as upstreamRequest } from "node:http";
import { readFile, writeFile, mkdir, appendFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { homedir } from "node:os";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";

const web = fileURLToPath(new URL("..", import.meta.url));
const repo = resolve(web, "..");
const output = resolve(
  homedir(),
  ".local/share/fyralis/previews/goal-landscape-20261108",
);
const evidence = resolve(
  repo,
  "docs/reports/artifacts/goal-landscape-prototype-20261108",
);
const saved = resolve(
  repo,
  "docs/reports/artifacts/goal-landscape-audit-20261108",
);
await mkdir(output, { recursive: true });
await mkdir(evidence, { recursive: true });
await build({
  absWorkingDir: web,
  entryPoints: ["src/prototypes/goal-landscape/snapshot.ts"],
  outfile: resolve(output, "snapshot-tools.mjs"),
  bundle: true,
  platform: "node",
  format: "esm",
});
const { snapshotSchema, focusSchema, copySchema, sourceIds } = await import(
  resolve(output, "snapshot-tools.mjs") + "?at=" + Date.now()
);
const copy = JSON.parse(
  await readFile(
    resolve(web, "src/prototypes/goal-landscape/content.json"),
    "utf8",
  ),
).map((value) => copySchema.parse(value));
const goals = [];
const sourceTenants = new Set();
for (const item of copy) {
  const original = await readFile(resolve(saved, item.source_file));
  const digest = createHash("sha256").update(original).digest("hex");
  if (digest !== item.source_sha256)
    throw new Error(
      "Prototype copy is not bound to this saved source: " + item.key,
    );
  const native = JSON.parse(original);
  if (!native.gap?.answer?.tenant_id)
    throw new Error("Saved source has no tenant identity");
  sourceTenants.add(native.gap.answer.tenant_id);
  goals.push({
    key: item.key,
    source_sha256: digest,
    copy: item,
    focus: focusSchema.parse(native),
  });
}
async function nativeRead(path) {
  const response = await fetch("http://127.0.0.1:5192" + path, {
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok)
    throw new Error(
      "Saved preview read unavailable: " + path + " (" + response.status + ")",
    );
  return response.json();
}
const [personal, waiting] = await Promise.all([
  nativeRead("/api/company/personal-goals"),
  nativeRead("/api/waiting-on-you"),
]);
if (sourceTenants.size !== 1)
  throw new Error("Saved sources belong to different tenants");
const snapshot = snapshotSchema.parse({
  schema_version: "fyralis-goal-landscape-preview-v4",
  captured_at: new Date().toISOString(),
  company_name: personal.company_name,
  tenant_id: [...sourceTenants][0],
  person_id: personal.person_id,
  waiting: waiting.items,
  goals,
});
const encoded = JSON.stringify(snapshot);
await writeFile(resolve(output, "snapshot.json"), encoded);
const allowedSources = new Set(sourceIds(snapshot));
await build({
  absWorkingDir: web,
  entryPoints: ["src/prototypes/goal-landscape/main.tsx"],
  outfile: resolve(output, "main.js"),
  bundle: true,
  format: "esm",
  jsx: "automatic",
  loader: { ".woff2": "dataurl" },
  define: { "process.env.NODE_ENV": '"production"' },
});
await writeFile(
  resolve(output, "index.html"),
  '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Fyralis · Goal landscape prototype</title><link rel="stylesheet" href="/main.css"></head><body><div id="root"></div><script type="module" src="/main.js"></script></body></html>',
);
await writeFile(
  resolve(evidence, "build-manifest.json"),
  JSON.stringify(
    {
      schema_version: snapshot.schema_version,
      captured_at: snapshot.captured_at,
      snapshot_sha256: createHash("sha256").update(encoded).digest("hex"),
      sources: goals.map((item) => ({
        key: item.key,
        goal_id: item.focus.goal.goal_id,
        version_id: item.focus.goal.version_id,
        assessment_id: item.focus.gap.assessment_id,
        sha256: item.source_sha256,
        condition_ids: item.focus.gap.conditions.map((c) => c.condition_id),
        intervention_count: item.focus.gap.conditions.reduce(
          (sum, c) => sum + c.interventions.length,
          0,
        ),
      })),
      waiting_count: snapshot.waiting.length,
      allowed_evidence_count: allowedSources.size,
      production_entry: "unchanged",
      writes: "rejected before dispatch",
      model_calls: "no provider or Ask route",
    },
    null,
    2,
  ),
);
console.log("Built source-bound saved-data Goal prototype.");
if (!process.argv.includes("--build-only")) {
  const files = {
    "/": ["index.html", "text/html"],
    "/main.js": ["main.js", "text/javascript"],
    "/main.css": ["main.css", "text/css"],
    "/snapshot.json": ["snapshot.json", "application/json"],
  };
  const log = (entry) =>
    appendFile(
      resolve(evidence, "http.jsonl"),
      JSON.stringify({ at: new Date().toISOString(), ...entry }) + "\n",
    );
  createServer(async (req, res) => {
    const url = new URL(req.url, "http://localhost");
    if (!["GET", "HEAD"].includes(req.method)) {
      await log({
        method: req.method,
        path: url.pathname,
        status: 405,
        forwarded: false,
      });
      res.writeHead(405, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          error: "read_only_prototype",
          message:
            "This prototype cannot send, save, adopt, reassess or execute company work.",
        }),
      );
      return;
    }
    if (url.pathname.startsWith("/api/evidence/")) {
      let id;
      try {
        id = decodeURIComponent(url.pathname.slice("/api/evidence/".length));
      } catch {
        res.writeHead(400);
        res.end();
        return;
      }
      if (!allowedSources.has(id)) {
        res.writeHead(403);
        res.end(JSON.stringify({ error: "source_outside_snapshot" }));
        return;
      }
      const q = upstreamRequest(
        {
          hostname: "127.0.0.1",
          port: 5192,
          path: "/api/evidence/" + encodeURIComponent(id),
          method: req.method,
        },
        (upstream) => {
          res.writeHead(upstream.statusCode, {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
          });
          upstream.pipe(res);
          void log({
            method: req.method,
            path: url.pathname,
            status: upstream.statusCode,
            forwarded: true,
          });
        },
      );
      q.setTimeout(20000, () => q.destroy(new Error("Source read timed out")));
      q.on("error", () => {
        if (!res.headersSent)
          res.writeHead(502, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error: "saved_source_unavailable" }));
      });
      res.on("close", () => q.destroy());
      q.end();
      return;
    }
    if (url.pathname === "/favicon.ico") {
      res.writeHead(204);
      res.end();
      return;
    }
    const file = files[url.pathname];
    if (!file) {
      res.writeHead(404);
      res.end();
      return;
    }
    res.writeHead(200, {
      "Content-Type": file[1],
      "Cache-Control": "no-store",
      "Content-Security-Policy":
        "default-src 'self'; font-src 'self' data:; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'",
    });
    res.end(
      req.method === "HEAD"
        ? undefined
        : await readFile(resolve(output, file[0])),
    );
  }).listen(5194, "127.0.0.1", () =>
    console.log("Read-only Goal prototype: http://127.0.0.1:5194/"),
  );
}
