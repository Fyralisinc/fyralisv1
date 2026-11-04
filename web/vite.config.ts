import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  return {
    plugins: [react()],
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
    },
  };
});
