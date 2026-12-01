// The pages of React Aria components for the browser tests: index.html (e2e/announcer.spec.ts and e2e/en-marks.spec.ts)
// and library.html, the component library (e2e/component-library.spec.ts). They are built into e2e/pages/dist, apart
// from the client, and the preview server sends the security headers of infra/caddy/Caddyfile.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { securityHeaders } from "../../build/security-headers.ts";

export default defineConfig({
  root: import.meta.dirname,
  plugins: [react(), securityHeaders()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: { input: { index: `${import.meta.dirname}/index.html`, library: `${import.meta.dirname}/library.html` } },
  },
});
