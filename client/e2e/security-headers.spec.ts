// The security headers in a real browser (story E02-004): the built client gets the headers of infra/caddy/Caddyfile,
// and the browser refuses injected code and resources from other hosts. The other browser tests fail on any
// violation of the policy (e2e/fixtures.ts), which shows that the client itself runs under it.
import { readFileSync } from "node:fs";
import { CADDYFILE, readSecurityHeaders } from "../build/security-headers";
import { expect, test, watchPolicyViolations } from "./fixtures";

test("the client and the API are served with the security headers of the Caddyfile", async ({ page }) => {
  const wanted = Object.entries(readSecurityHeaders(readFileSync(CADDYFILE, "utf-8"))).map(([name, value]) => [
    name.toLowerCase(),
    value,
  ]);

  for (const path of ["/", "/no-such-page", "/api/v1/health"]) {
    const response = await page.request.get(path);
    const headers = response.headers();
    expect(wanted.map(([name]) => [name, headers[name!]]), path).toEqual(wanted);
  }
});

test("injected code and resources from other hosts are refused and reported", async ({ browser }) => {
  const context = await browser.newContext();
  const violations: string[] = [];
  await watchPolicyViolations(context, violations);
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Franca" })).toBeVisible();

  const results = await page.evaluate(async () => {
    /** "refused" when the injection throws (Trusted Types throw a TypeError) or its promise is rejected. */
    const attempt = async (inject: () => unknown) => {
      try {
        await inject();
        return "allowed";
      } catch {
        return "refused";
      }
    };
    const style = document.createElement("style");
    style.textContent = "body { color: rgb(1, 2, 3); }";
    document.head.append(style);
    document.body.setAttribute("style", "background: rgb(4, 5, 6)");
    return {
      // Trusted Types refuse the string for the handler, and the CSP would refuse to run it.
      inlineHandler: (() => {
        const button = document.createElement("button");
        try {
          button.setAttribute("onclick", "document.documentElement.dataset.injected = 'yes'");
        } catch {
          return "refused";
        }
        button.click();
        return document.documentElement.dataset.injected === "yes" ? "allowed" : "refused";
      })(),
      innerHTML: await attempt(() => {
        document.body.insertAdjacentHTML("beforeend", "<img src=x>");
      }),
      scriptSource: await attempt(() => {
        const script = document.createElement("script");
        script.src = "https://scripts.example.org/injected.js";
        document.head.append(script);
      }),
      thirdPartyScript: await attempt(() => {
        const address: string = "https://scripts.example.org/module.js";
        return import(/* @vite-ignore */ address);
      }),
      thirdPartyFont: await attempt(() => new FontFace("Injected", "url(https://fonts.example.org/injected.woff2)").load()),
      textColour: getComputedStyle(document.body).color,
      background: getComputedStyle(document.body).backgroundColor,
    };
  });

  expect(results).toEqual({
    inlineHandler: "refused",
    innerHTML: "refused",
    scriptSource: "refused",
    thirdPartyScript: "refused",
    thirdPartyFont: "refused",
    textColour: expect.not.stringMatching("rgb\\(1, 2, 3\\)"),
    background: expect.not.stringMatching("rgb\\(4, 5, 6\\)"),
  });
  const reportedDirectives = () =>
    new Set(violations.filter((violation) => violation.startsWith("violation: ")).map((violation) => violation.split(" ")[1]));
  await expect
    .poll(reportedDirectives)
    .toEqual(new Set(["style-src-elem", "style-src-attr", "require-trusted-types-for", "script-src-elem", "font-src"]));
  await context.close();
});
