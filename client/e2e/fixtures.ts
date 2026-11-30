// The test function of the browser tests, with a check of the Content-Security-Policy and Trusted Types (story
// E02-004). The preview server sends the security headers of infra/caddy/Caddyfile (build/security-headers.ts), so the
// built client runs under the same policy as in the bundle. A test fails when the browser reports a violation of the
// policy, or writes an error about the policy or Trusted Types to the console.
import { type BrowserContext, test as base, expect } from "@playwright/test";

export { expect };

/** Console errors and page errors about the policy. Chromium writes "Refused to ... Content Security Policy ..." and
 * "This document requires 'TrustedHTML' assignment", for example. */
const POLICY_MESSAGE = /Content[- ]Security[- ]Policy|Trusted ?Type/i;

/** The name of the function that the page calls for each securitypolicyviolation event. */
const REPORT_BINDING = "__francaReportPolicyViolation";

/**
 * Collects the policy violations of every page in a browser context into `violations`: the securitypolicyviolation
 * events (as "violation: directive refused address"), and console errors and page errors about the policy. The default
 * context of each test is watched by the fixture below. A test that opens another context passes it here with
 * `policyViolations`.
 */
export async function watchPolicyViolations(context: BrowserContext, violations: string[]) {
  await context.exposeBinding(REPORT_BINDING, (_source, violation: string) => {
    violations.push(violation);
  });
  await context.addInitScript((binding) => {
    document.addEventListener(
      "securitypolicyviolation",
      (event) => {
        const report = (window as unknown as Record<string, (violation: string) => void>)[binding];
        const where = `${event.sourceFile}:${event.lineNumber}`;
        report?.(`violation: ${event.effectiveDirective} refused ${event.blockedURI || "inline"} (${where})`);
      },
      { capture: true },
    );
  }, REPORT_BINDING);
  context.on("console", (message) => {
    if (message.type() === "error" && POLICY_MESSAGE.test(message.text())) {
      violations.push(`console: ${message.text()}`);
    }
  });
  context.on("weberror", (webError) => {
    if (POLICY_MESSAGE.test(webError.error().message)) {
      violations.push(`page error: ${webError.error().message}`);
    }
  });
}

export const test = base.extend<{ policyViolations: string[] }>({
  policyViolations: [
    async ({ context }, use) => {
      const violations: string[] = [];
      await watchPolicyViolations(context, violations);
      await use(violations);
      expect(violations, "violations of the Content-Security-Policy or Trusted Types").toEqual([]);
    },
    { auto: true },
  ],
});
