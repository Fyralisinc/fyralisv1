import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [
      react(),
      {
        name: "fyralis-release-identity",
        generateBundle() {
          if (env.VITE_FYRALIS_RELEASE_ID)
            this.emitFile({
              type: "asset",
              fileName: "release-id.json",
              source: JSON.stringify({
                release_id: env.VITE_FYRALIS_RELEASE_ID,
              }),
            });
        },
      },
    ],
    server: {
      proxy: {
        "/api": {
          target: env.FYRALIS_API_ORIGIN ?? "http://127.0.0.1:8765",
          changeOrigin: false,
          rewrite: (path) => path.replace(/^\/api/, ""),
        },
      },
    },
    test: {
      css: true,
      environment: "jsdom",
      setupFiles: "./src/test/setup.ts",
      // Prototype checks consume a developer-owned snapshot outside the repository.
      // Keep the reproducible application suite independent of local preview data.
      exclude: ["**/node_modules/**", "**/dist/**", "src/prototypes/**"],
      // Whole-App journeys include several real user interactions and renders.
      // Keep a finite journey deadline with enough room for complete App flows
      // on loaded runners; individual find/wait assertions retain their short
      // failure deadlines. Bound workers to avoid CPU/memory contention.
      testTimeout: 30_000,
      maxWorkers: 1,
    },
  };
});
