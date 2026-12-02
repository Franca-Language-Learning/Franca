/**
 * The security headers in the browser tests (story E02-004).
 *
 * In the bundle, Caddy sends the security headers, among them the Content-Security-Policy with Trusted Types. They are
 * written in one place, the (security_headers) snippet of infra/caddy/Caddyfile. The browser tests run the built client
 * on Vite's preview server, so this plugin reads the snippet and adds the same headers to the preview server's answers.
 * A CSP violation in the browser tests is then a violation in the bundle too.
 *
 * The media files of packs get the headers of the (media_headers) snippet as well (story E01-026): a sandbox policy
 * that replaces the Content-Security-Policy, and Content-Disposition: attachment for PDF files. As in Caddy, they are
 * written when the answer is, because the PDF header depends on the Content-Type that the app gives.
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
// The lines of the (media_headers) snippet. infra/tests/security_headers.py knows the same lines, and any other line is
// refused by both, so that Caddy and the preview server cannot send different headers.
const MEDIA_BLOCK_START = /^\theader (\/\S*)\* \{$/;
const CONTENT_TYPE_MATCH = /^\t\tmatch header Content-Type (\S+)$/;
const MEDIA_HEADER_LINE = /^\t\t([A-Za-z][A-Za-z0-9-]*) (?:"((?:[^"\\]|\\.)*)"|(\S+))$/;

function headerLines(text: string): Record<string, string> {
  const headers: Record<string, string> = {};
  for (const [, name, quoted, bare] of text.matchAll(HEADER_LINE_PATTERN)) {
    if (name !== "header") {
      headers[name!] = quoted ?? bare!;
    }
  }
  return headers;
}

function unknownLine(line: string): Error {
  return new Error(`The (media_headers) snippet has a line that is not known: ${line.trim()}`);
}

/** The Content-Type of a header block of the (media_headers) snippet, or undefined, and its headers. */
function mediaBlock(lines: string[]): [string | undefined, Record<string, string>] {
  if (lines[0] !== "\t\tdefer") {
    throw new Error("A header block of the (media_headers) snippet is without defer as its first line.");
  }
  const contentType = CONTENT_TYPE_MATCH.exec(lines[1] ?? "")?.[1];
  const headers: Record<string, string> = {};
  for (const line of lines.slice(contentType === undefined ? 1 : 2)) {
    const header = MEDIA_HEADER_LINE.exec(line);
    if (header === null) {
      throw unknownLine(line);
    }
    headers[header[1]!] = header[2] ?? header[3]!;
  }
  return [contentType, headers];
}

/** Returns the headers of the (media_headers) snippet of a Caddyfile, or undefined when there is no such snippet. The
 * snippet has header blocks for one path that ends in *, each with defer as its first line. A block with
 * `match header Content-Type <type>` is for answers with that Content-Type. A line of another form is refused. */
export function readMediaHeaders(caddyfile: string): MediaHeaders | undefined {
  const snippet = MEDIA_SNIPPET_PATTERN.exec(caddyfile);
  if (snippet === null) {
    return undefined;
  }
  const paths = new Set<string>();
  const media: MediaHeaders = { pathPrefix: "", headers: {}, whenContentType: {} };
  let block: string[] | undefined;
  for (const line of snippet[0].split("\n").slice(1, -1)) {
    const start = MEDIA_BLOCK_START.exec(line);
    if (line.trim() === "" || line.trim().startsWith("#")) {
      continue;
    } else if (block === undefined && start !== null) {
      paths.add(start[1]!);
      block = [];
    } else if (block !== undefined && line === "\t}") {
      const [contentType, headers] = mediaBlock(block);
      if (contentType === undefined) {
        Object.assign(media.headers, headers);
      } else {
        media.whenContentType[contentType] = { ...media.whenContentType[contentType], ...headers };
      }
      block = undefined;
    } else if (block !== undefined) {
      block.push(line);
    } else {
      throw unknownLine(line);
    }
  }
  if (paths.size !== 1) {
    throw new Error(
      `The header blocks of the (media_headers) snippet have different paths, or none: ${[...paths].join(" ")}`,
    );
  }
  media.pathPrefix = [...paths][0]!;
  return media;
}

/** Writes the media headers into the answer just before its head is written, as Caddy's deferred headers are. */
function addMediaHeadersOnWrite(response: ServerResponse, media: MediaHeaders) {
  const writeHead = response.writeHead.bind(response) as (...args: unknown[]) => ServerResponse;
  response.writeHead = ((...args: unknown[]) => {
    for (const [name, value] of Object.entries(media.headers)) {
      response.setHeader(name, value);
    }
    const contentType = String(response.getHeader("Content-Type") ?? "");
    for (const [name, value] of Object.entries(media.whenContentType[contentType] ?? {})) {
      response.setHeader(name, value);
    }
    return writeHead(...args);
  }) as ServerResponse["writeHead"];
}

/**
 * A Vite plugin that adds the security headers of the Caddyfile to every answer of the preview server, and the media
 * headers to the answers of the media route. The middleware runs before the proxy, so the answers of the API have the
 * headers too, as they do through Caddy. Tests can give the Caddyfile's text; otherwise infra/caddy/Caddyfile is read.
 */
export function securityHeaders(caddyfile?: string): Plugin {
  return {
    name: "franca-security-headers",
    apply: "serve",
    configurePreviewServer(server) {
      const text = caddyfile ?? readFileSync(CADDYFILE, "utf-8");
      const headers = Object.entries(readSecurityHeaders(text));
      const media = readMediaHeaders(text);
      server.middlewares.use((request: IncomingMessage, response: ServerResponse, next: () => void) => {
        for (const [name, value] of headers) {
          response.setHeader(name, value);
        }
        // Caddy's path matcher is not case-sensitive.
        if (media && request.url?.toLowerCase().startsWith(media.pathPrefix)) {
          addMediaHeadersOnWrite(response, media);
        }
        next();
      });
    },
  };
}
