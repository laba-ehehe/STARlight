import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The browser talks to one origin; the dev server passes API calls to FastAPI.
const api = process.env.STARLIGHT_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/sessions": api, "/health": api } },
  test: { environment: "jsdom", include: ["tests/**/*.test.{ts,tsx}"], restoreMocks: true },
});
