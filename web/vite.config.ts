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
      // Whole-App journeys include several real user interactions and renders.
      // Keep a finite journey deadline; individual find/wait assertions retain
      // their short failure deadlines. Bound workers to avoid CPU/memory contention.
      testTimeout: 15_000,
      maxWorkers: 1,
    },
  };
});
