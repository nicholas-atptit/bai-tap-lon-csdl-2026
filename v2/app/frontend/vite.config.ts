import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Dev: the Vite server proxies /v1 to the local FastAPI process, so the browser always talks to ONE origin (no CORS, no hard-coded host).
// Build: the static bundle is served by the API process itself (MARKETLAB_STATIC_DIR=app/frontend/dist).
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/v1": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"], css: false },
});
