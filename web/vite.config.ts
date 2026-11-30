import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the BFF runs on :8000; the panel calls /api on the same origin through this proxy.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
