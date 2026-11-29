// The page of React Aria components for the browser tests (e2e/announcer.spec.ts). It is built into e2e/pages/dist,
// apart from the client, and the preview server sends the security headers of infra/caddy/Caddyfile.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { securityHeaders } from "../../build/security-headers.ts";

export default defineConfig({
  root: import.meta.dirname,
  plugins: [react(), securityHeaders()],
  build: { outDir: "dist", emptyOutDir: true },
});
