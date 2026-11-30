/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { securityHeaders } from "./build/security-headers.ts";
import { thirdPartyLicenses } from "./build/third-party-licenses.ts";

// In development and in the browser tests, API calls go to the server on port 8000, so the client and the API
// share one origin. The build writes THIRD-PARTY-LICENSES.txt (build/third-party-licenses.ts), and the source maps are
// kept, because build/check-third-party-licenses.ts reads the bundled packages from them. The preview server, which the
// browser tests use, sends the security headers of infra/caddy/Caddyfile (build/security-headers.ts).
export default defineConfig({
  plugins: [react(), thirdPartyLicenses(), securityHeaders()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  preview: { proxy: { "/api": "http://127.0.0.1:8000" } },
  // No asset is inlined as a data: URL, because the Content Security Policy refuses data: fonts.
  build: { sourcemap: true, assetsInlineLimit: 0 },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}", "build/**/*.test.ts"],
    setupFiles: ["./src/test-setup.ts"],
    restoreMocks: true,
  },
});
