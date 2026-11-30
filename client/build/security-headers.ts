/**
 * The security headers in the browser tests (story E02-004).
 *
 * In the bundle, Caddy sends the security headers, among them the Content-Security-Policy with Trusted Types. They are
 * written in one place, the (security_headers) snippet of infra/caddy/Caddyfile. The browser tests run the built client
 * on Vite's preview server, so this plugin reads the snippet and adds the same headers to the preview server's answers.
 * A CSP violation in the browser tests is then a violation in the bundle too.
 *
 * The development server (`pnpm dev`) is left without the headers, because React's fast refresh needs inline scripts.
 * The Caddyfile is read when the preview server starts, not when the plugin is made, so the image build, which has the
 * client folder only, does not need it.
 */
import { readFileSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { fileURLToPath } from "node:url";
import type { Plugin } from "vite";

export const CADDYFILE = fileURLToPath(new URL("../../infra/caddy/Caddyfile", import.meta.url));

const SNIPPET_PATTERN = /^\(security_headers\) \{\n[\s\S]*?^\}$/m;
// A header line: the name, then the value in double quotes or as one word. Lines such as `-Server` remove a header.
const HEADER_LINE_PATTERN = /^\s*([A-Za-z][A-Za-z0-9-]*)\s+(?:"((?:[^"\\]|\\.)*)"|(\S+))\s*$/gm;

/** Returns the headers that the (security_headers) snippet of a Caddyfile adds, by name. */
export function readSecurityHeaders(caddyfile: string): Record<string, string> {
  const snippet = SNIPPET_PATTERN.exec(caddyfile);
  if (snippet === null) {
    throw new Error("The Caddyfile has no (security_headers) snippet.");
  }
  const headers: Record<string, string> = {};
  for (const [, name, quoted, bare] of snippet[0].matchAll(HEADER_LINE_PATTERN)) {
    if (name !== "header") {
      headers[name!] = quoted ?? bare!;
    }
  }
  return headers;
}

/**
 * A Vite plugin that adds the security headers of the Caddyfile to every answer of the preview server. The middleware
 * runs before the proxy, so the answers of the API have the headers too, as they do through Caddy. Tests can give the
 * Caddyfile's text; otherwise infra/caddy/Caddyfile is read.
 */
export function securityHeaders(caddyfile?: string): Plugin {
  return {
    name: "franca-security-headers",
    apply: "serve",
    configurePreviewServer(server) {
      const headers = Object.entries(readSecurityHeaders(caddyfile ?? readFileSync(CADDYFILE, "utf-8")));
      server.middlewares.use((_request: IncomingMessage, response: ServerResponse, next: () => void) => {
        for (const [name, value] of headers) {
          response.setHeader(name, value);
        }
        next();
      });
    },
  };
}
