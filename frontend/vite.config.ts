import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser only ever talks to this address; /api is passed on to the backend, so the login cookie stays same-site.
const api = { "/api": { target: process.env.BACKEND_URL ?? "http://127.0.0.1:8000", changeOrigin: false } };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, strictPort: true, proxy: api },
  preview: { port: 5173, strictPort: true, proxy: api },
  build: { chunkSizeWarningLimit: 700 },
});
