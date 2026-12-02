// @vitest-environment node
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { RULE_CARD_POLICY } from "../src/components/rule-card/rule-html";
import { CADDYFILE, readMediaHeaders, readSecurityHeaders, securityHeaders } from "./security-headers";

const SNIPPET = [
  "(security_headers) {",
  "\t# A comment",
  "\theader {",
  "\t\tX-Content-Type-Options nosniff",
  "\t\tContent-Security-Policy \"default-src 'self'; script-src 'self'\"",
  "\t\t-Server",
  "\t}",
  "}",
  "",
  "(other) {",
  "\theader X-Other yes",
  "}",
].join("\n");

const MEDIA_SNIPPET = [
  "(media_headers) {",
  "\t# A comment",
  "\theader /api/v1/media/* {",
  "\t\tdefer",
  "\t\tContent-Security-Policy \"sandbox; default-src 'none'\"",
  "\t}",
  "\theader /api/v1/media/* {",
  "\t\tdefer",
  "\t\tmatch header Content-Type application/pdf",
  "\t\tContent-Disposition attachment",
  "\t}",
  "}",
].join("\n");

describe("readSecurityHeaders", () => {
  it("reads the headers of the (security_headers) snippet and leaves out removed headers", () => {
    expect(readSecurityHeaders(SNIPPET)).toEqual({
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'self'; script-src 'self'",
    });
  });

  it("stops with an error when the Caddyfile has no (security_headers) snippet", () => {
    expect(() => readSecurityHeaders(":8080 {\n\theader X-Content-Type-Options nosniff\n}\n")).toThrow(
      "no (security_headers) snippet",
    );
  });

  it("reads Franca's Caddyfile, which has a strict Content-Security-Policy with Trusted Types", () => {
    const headers = readSecurityHeaders(readFileSync(CADDYFILE, "utf-8"));

    const csp = headers["Content-Security-Policy"];
    expect(csp).toContain("require-trusted-types-for 'script'");
    expect(csp).not.toContain("unsafe-inline");
    expect(csp).not.toContain("unsafe-eval");
    expect(headers["X-Content-Type-Options"]).toBe("nosniff");
  });

  it("allows the Trusted Types policy of the rule card and no other in Franca's Caddyfile", () => {
    const csp = readSecurityHeaders(readFileSync(CADDYFILE, "utf-8"))["Content-Security-Policy"] ?? "";
    const trustedTypes = csp
      .split(";")
      .map((directive) => directive.trim().split(/\s+/))
      .find(([name]) => name === "trusted-types");

    expect(trustedTypes).toEqual(["trusted-types", RULE_CARD_POLICY]);
  });
});

/**
 * The text of the <style> elements that React Aria adds: one for pressable elements (usePress), and one while a modal
 * is open on iOS (usePreventScroll). The text is read from the installed react-aria, as the browser gets it.
 */
function reactAriaStyleTexts(): string[] {
  const reactAriaComponents = createRequire(import.meta.url).resolve("react-aria-components");
  const reactAria = dirname(createRequire(reactAriaComponents).resolve("react-aria/package.json"));
  return ["interactions/usePress.mjs", "overlays/usePreventScroll.mjs"].map((file) => {
    const source = readFileSync(join(reactAria, "dist", "private", file), "utf-8");
    const template = /style\.textContent = `([^`]*)`\.trim\(\)/.exec(source);
    expect(template, `the style text in ${file}`).not.toBeNull();
    const text = template![1]!.replace(/\$\{([\w$]+)\}/g, (_, name: string) => {
      const constant = new RegExp(`const ${name.replaceAll("$", "\\$")} = '([^']*)'`).exec(source);
      expect(constant, `the value of ${name} in ${file}`).not.toBeNull();
      return constant![1]!;
    });
    return text.trim();
  });
}

describe("the style hashes in the Content-Security-Policy", () => {
  it("are the hashes of the <style> elements that React Aria adds, and no others", () => {
    const csp = readSecurityHeaders(readFileSync(CADDYFILE, "utf-8"))["Content-Security-Policy"]!;
    const styleSources = /(?:^|;)\s*style-src ([^;]*)/.exec(csp)![1]!.split(" ");

    const hashes = reactAriaStyleTexts().map((text) => `'sha256-${createHash("sha256").update(text).digest("base64")}'`);

    // After an update of react-aria, a failure here means that its style text has changed. Put the new hashes in
    // infra/caddy/Caddyfile.
    expect(styleSources.filter((source) => source.startsWith("'sha"))).toEqual(hashes);
  });
});

describe("readMediaHeaders", () => {
  it("reads the path and the headers of the (media_headers) snippet", () => {
    expect(readMediaHeaders(MEDIA_SNIPPET)).toEqual({
      pathPrefix: "/api/v1/media/",
      headers: { "Content-Security-Policy": "sandbox; default-src 'none'" },
      whenContentType: {
        "application/pdf": { "Content-Disposition": "attachment" },
      },
    });
  });

  it("gives no media headers when the Caddyfile has no (media_headers) snippet", () => {
    expect(readMediaHeaders(SNIPPET)).toBeUndefined();
  });

  // infra/tests/security_headers.py reads the same snippet and refuses the same lines, so that Caddy and the preview
  // server cannot send different headers.
  it.each([
    ["\t\tContent-Disposition attachment", "\t\tmatch status 404", "line that is not known: match status 404"],
    ["\t\tdefer", "\t\t# defer is left out", "without defer as its first line"],
    ["\theader /api/v1/media/* {", "\theader /api/v1/other/* {", "different paths"],
    ["\theader /api/v1/media/* {", "\theader @media {", "line that is not known: header @media {"],
    ["\t# A comment", "\t@media path /api/v1/media/*", "line that is not known: @media path /api/v1/media/*"],
  ])("refuses a snippet in which %j is replaced by %j", (old, replacement, error) => {
    const lines = MEDIA_SNIPPET.split("\n");
    lines[lines.indexOf(old)] = replacement;

    expect(() => readMediaHeaders(lines.join("\n"))).toThrow(error);
  });

  it("reads Franca's Caddyfile, which has a sandbox policy for media files and sends PDF files as downloads", () => {
    const media = readMediaHeaders(readFileSync(CADDYFILE, "utf-8"))!;

    expect(media.pathPrefix).toBe("/api/v1/media/");
    expect(media.headers["Content-Security-Policy"]).toBe(
      "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; frame-ancestors 'none'",
    );
    expect(media.whenContentType).toEqual({
      "application/pdf": { "Content-Disposition": "attachment" },
    });
  });
});

/** The middleware that the plugin gives the preview server for a Caddyfile. */
function previewMiddleware(caddyfile: string) {
  const use = vi.fn();
  const hook = securityHeaders(caddyfile).configurePreviewServer as unknown as (server: {
    middlewares: { use: typeof use };
  }) => void;
  hook({ middlewares: { use } });
  return use.mock.calls[0]![0] as (request: unknown, response: unknown, next: () => void) => void;
}

/** A stand-in for Node's ServerResponse with the headers in a map, as the proxy writes them before writeHead. */
function fakeResponse(upstream: Record<string, string>) {
  const headers = new Map(Object.entries(upstream).map(([name, value]) => [name.toLowerCase(), value]));
  const writeHead = vi.fn();
  return {
    response: {
      setHeader: (name: string, value: string) => headers.set(name.toLowerCase(), value),
      getHeader: (name: string) => headers.get(name.toLowerCase()),
      writeHead,
    },
    headers,
    writeHead,
  };
}

describe("securityHeaders", () => {
  it("is used by the preview server only, so that the development server keeps Vite's inline scripts", () => {
    const plugin = securityHeaders();

    expect(plugin.apply).toBe("serve");
    expect(plugin.configureServer).toBeUndefined();
    expect(plugin.configurePreviewServer).toBeTypeOf("function");
  });

  it("adds the headers to every answer of the preview server, those of the proxied API included", () => {
    const use = vi.fn();
    const plugin = securityHeaders(SNIPPET);
    const hook = plugin.configurePreviewServer as unknown as (server: { middlewares: { use: typeof use } }) => void;

    hook({ middlewares: { use } });

    const middleware = use.mock.calls[0]![0] as (request: unknown, response: unknown, next: () => void) => void;
    const setHeader = vi.fn();
    const next = vi.fn();
    middleware({}, { setHeader }, next);
    expect(setHeader.mock.calls).toEqual([
      ["X-Content-Type-Options", "nosniff"],
      ["Content-Security-Policy", "default-src 'self'; script-src 'self'"],
    ]);
    expect(next).toHaveBeenCalledOnce();
  });

  it("sends the media headers on the media route when the answer is written, after the security headers", () => {
    const middleware = previewMiddleware(`${SNIPPET}\n\n${MEDIA_SNIPPET}\n`);
    const { response, headers, writeHead } = fakeResponse({});
    middleware({ url: "/api/v1/media/abc?expires=1&signature=x" }, response, vi.fn());
    expect(headers.get("content-security-policy")).toBe("default-src 'self'; script-src 'self'");

    headers.set("content-type", "image/svg+xml");
    (response.writeHead as (status: number) => void)(200);

    expect(headers.get("content-security-policy")).toBe("sandbox; default-src 'none'");
    expect(headers.has("content-disposition")).toBe(false);
    expect(writeHead).toHaveBeenCalledWith(200);
  });

  it("sends a PDF file from the media route as a download", () => {
    const middleware = previewMiddleware(`${SNIPPET}\n\n${MEDIA_SNIPPET}\n`);
    const { response, headers } = fakeResponse({});
    middleware({ url: "/api/v1/media/abc" }, response, vi.fn());
    headers.set("content-type", "application/pdf");

    (response.writeHead as (status: number) => void)(206);

    expect(headers.get("content-disposition")).toBe("attachment");
  });

  it("leaves the answers of other routes with the security headers", () => {
    const middleware = previewMiddleware(`${SNIPPET}\n\n${MEDIA_SNIPPET}\n`);
    const { response, headers, writeHead } = fakeResponse({});
    middleware({ url: "/api/v1/health" }, response, vi.fn());

    expect(response.writeHead).toBe(writeHead);
    expect(headers.get("content-security-policy")).toBe("default-src 'self'; script-src 'self'");
  });
});
