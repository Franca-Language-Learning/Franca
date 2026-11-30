// @vitest-environment node
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { CADDYFILE, readSecurityHeaders, securityHeaders } from "./security-headers";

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
});
