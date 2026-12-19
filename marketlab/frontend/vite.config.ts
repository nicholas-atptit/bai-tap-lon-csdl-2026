import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Development: Vite proxies /api to the FastAPI process. Production: FastAPI serves the built files itself.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8010" } },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"], css: false },
});