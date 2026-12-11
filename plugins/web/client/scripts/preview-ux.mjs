import { build } from "esbuild";
import { createServer } from "node:http";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";
const root = fileURLToPath(new URL("..", import.meta.url));
const out = resolve(root, ".ux-preview");
await mkdir(out, { recursive: true });
await build({
  absWorkingDir: root,
  entryPoints: ["src/preview/main.tsx"],
  bundle: true,
  loader: { ".woff2": "dataurl" },
  outfile: resolve(out, "main.js"),
  format: "esm",
  jsx: "automatic",
  define: {
    "import.meta.env.DEV": "false",
    "import.meta.env.VITE_FYRALIS_RELEASE_ID": "undefined",
    "process.env.NODE_ENV": '"production"',
  },
});
await writeFile(
  resolve(out, "index.html"),
  '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Fyralis · Synthetic founder workspace</title><link rel="stylesheet" href="/main.css"></head><body><div id="root"></div><script type="module" src="/main.js"></script></body></html>',
);
const files = {
  "/": ["index.html", "text/html"],
  "/main.js": ["main.js", "text/javascript"],
  "/main.css": ["main.css", "text/css"],
};
const server = createServer(async (req, res) => {
  const route = files[new URL(req.url, "http://localhost").pathname];
  if (!route || req.method !== "GET") {
    res.writeHead(404);
    res.end("Synthetic preview: no backend routes");
    return;
  }
  res.writeHead(200, { "Content-Type": route[1], "Cache-Control": "no-store" });
  res.end(await readFile(resolve(out, route[0])));
});
const port = Number(process.env.FYRALIS_PREVIEW_PORT ?? 5187);
server.listen(port, "127.0.0.1", () =>
  console.log(`Synthetic UI preview: http://127.0.0.1:${port}/`),
);
