/**
 * The security headers in the browser tests (story E02-004).
 *
 * In the bundle, Caddy sends the security headers, among them the Content-Security-Policy with Trusted Types. They are
 * written in one place, the (security_headers) snippet of infra/caddy/Caddyfile. The browser tests run the built client
 * on Vite's preview server, so this plugin reads the snippet and adds the same headers to the preview server's answers.
 * A CSP violation in the browser tests is then a violation in the bundle too.
 *
 * The media files of packs get the headers of the (media_headers) snippet as well (story E01-026): a sandbox policy that
 * replaces the Content-Security-Policy, and Content-Disposition: attachment for PDF files. As in Caddy, they are written
 * when the answer is, because the PDF header depends on the Content-Type that the app gives.
 *
 * The development server (`pnpm dev`) is left without the headers, because React's fast refresh needs inline scripts.
 * The Caddyfile is read when the preview server starts, not when the plugin is made, so the image build, which has the
 * client folder only, does not need it.
 */
import { readFileSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { fileURLToPath } from "node:url";
import type { Plugin } from "vite";

export const CADDYFILE = fileURLToPath(
  new URL("../../infra/caddy/Caddyfile", import.meta.url),
);

const SNIPPET_PATTERN = /^\(security_headers\) \{\n[\s\S]*?^\}$/m;
// A header line: the name, then the value in double quotes or as one word. Lines such as `-Server` remove a header.
const HEADER_LINE_PATTERN =
  /^\s*([A-Za-z][A-Za-z0-9-]*)\s+(?:"((?:[^"\\]|\\.)*)"|(\S+))\s*$/gm;

/** Returns the headers that the (security_headers) snippet of a Caddyfile adds, by name. */
export function readSecurityHeaders(caddyfile: string): Record<string, string> {
  const snippet = SNIPPET_PATTERN.exec(caddyfile);
  if (snippet === null) {
    throw new Error("The Caddyfile has no (security_headers) snippet.");
  }
  return headerLines(snippet[0]);
}

/** The headers of the (media_headers) snippet: the start of the media route's path, the headers of its answers, and the
 * headers for answers with a Content-Type, by that Content-Type. */
export interface MediaHeaders {
  pathPrefix: string;
  headers: Record<string, string>;
  whenContentType: Record<string, Record<string, string>>;
}

const MEDIA_SNIPPET_PATTERN = /^\(media_headers\) \{\n[\s\S]*?^\}$/m;
const MEDIA_MATCHER_PATTERN = /^\t@media path (\S+)\*$/m;
const MEDIA_BLOCK_PATTERN = /^\theader @media \{\n([\s\S]*?)^\t\}$/gm;
const CONTENT_TYPE_MATCH_PATTERN = /^\s*match header Content-Type (\S+)$/m;

function headerLines(text: string): Record<string, string> {
  const headers: Record<string, string> = {};
  for (const [, name, quoted, bare] of text.matchAll(HEADER_LINE_PATTERN)) {
    if (name !== "header") {
      headers[name!] = quoted ?? bare!;
    }
  }
  return headers;
}

/** Returns the headers of the (media_headers) snippet of a Caddyfile, or undefined when there is no such snippet. The
 * snippet has the named matcher @media with one path that ends in *, and header blocks for @media. A block with
 * `match header Content-Type <type>` is for answers with that Content-Type. */
export function readMediaHeaders(caddyfile: string): MediaHeaders | undefined {
  const snippet = MEDIA_SNIPPET_PATTERN.exec(caddyfile);
  if (snippet === null) {
    return undefined;
  }
  const path = MEDIA_MATCHER_PATTERN.exec(snippet[0]);
  if (path === null) {
    throw new Error(
      "The (media_headers) snippet has no @media matcher with a path that ends in *.",
    );
  }
  const media: MediaHeaders = {
    pathPrefix: path[1]!,
    headers: {},
    whenContentType: {},
  };
  for (const [, block] of snippet[0].matchAll(MEDIA_BLOCK_PATTERN)) {
    const contentType = CONTENT_TYPE_MATCH_PATTERN.exec(block!);
    const headers = headerLines(block!.replace(CONTENT_TYPE_MATCH_PATTERN, ""));
    if (contentType === null) {
      Object.assign(media.headers, headers);
    } else {
      media.whenContentType[contentType[1]!] = {
        ...media.whenContentType[contentType[1]!],
        ...headers,
      };
    }
  }
  return media;
}

/** Writes the media headers into the answer just before its head is written, as Caddy's deferred headers are. */
function addMediaHeadersOnWrite(response: ServerResponse, media: MediaHeaders) {
  const writeHead = response.writeHead.bind(response) as (
    ...args: unknown[]
  ) => ServerResponse;
  response.writeHead = ((...args: unknown[]) => {
    for (const [name, value] of Object.entries(media.headers)) {
      response.setHeader(name, value);
    }
    const contentType = String(response.getHeader("Content-Type") ?? "");
    for (const [name, value] of Object.entries(
      media.whenContentType[contentType] ?? {},
    )) {
      response.setHeader(name, value);
    }
    return writeHead(...args);
  }) as ServerResponse["writeHead"];
}

/**
 * A Vite plugin that adds the security headers of the Caddyfile to every answer of the preview server, and the media
 * headers to the answers of the media route. The middleware
 * runs before the proxy, so the answers of the API have the headers too, as they do through Caddy. Tests can give the
 * Caddyfile's text; otherwise infra/caddy/Caddyfile is read.
 */
export function securityHeaders(caddyfile?: string): Plugin {
  return {
    name: "franca-security-headers",
    apply: "serve",
    configurePreviewServer(server) {
      const text = caddyfile ?? readFileSync(CADDYFILE, "utf-8");
      const headers = Object.entries(readSecurityHeaders(text));
      const media = readMediaHeaders(text);
      server.middlewares.use(
        (
          request: IncomingMessage,
          response: ServerResponse,
          next: () => void,
        ) => {
          for (const [name, value] of headers) {
            response.setHeader(name, value);
          }
          // Caddy's path matcher is not case-sensitive.
          if (
            media &&
            request.url?.toLowerCase().startsWith(media.pathPrefix)
          ) {
            addMediaHeadersOnWrite(response, media);
          }
          next();
        },
      );
    },
  };
}
