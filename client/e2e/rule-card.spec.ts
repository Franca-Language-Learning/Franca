// The rule card in the browser (story E15-004), against the built client and the real server, under the
// Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile. The HTML of the card goes through the policy
// franca-rule-card, which is the one policy the page can make. A test fails on any violation of the policy
// (e2e/fixtures.ts).
//
// The test server has no course with a lesson in it, so the lesson and the rule card are answered with the examples of
// getLesson and getRuleCard in contracts/openapi.yaml, and the run routes with 501, as in lesson-player.spec.ts.
import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { parse } from "yaml";
import { expect, test, watchPolicyViolations } from "./fixtures";
import { expectNoAccessibilityViolations, signInAsOwner } from "./helpers";

interface Contract {
  components: { schemas: Record<string, { examples: unknown[] }> };
}

interface RuleCardExample {
  explanations: { depth: string; section: string; bodyEnHtml: string; bodyTlHtml: string | null }[];
}

const contract = parse(readFileSync("../contracts/openapi.yaml", "utf-8")) as Contract;
const LESSON = contract.components.schemas.Lesson!.examples[0];
const RULE_CARD = contract.components.schemas.RuleCard!.examples[0] as RuleCardExample;
const NOTICE_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";

/**
 * HTML that the pack builder would not let through, as a pack file changed after it was built could have it. The
 * browser's cleaning keeps the paragraph, the emphasis and the https: link, and leaves out the rest.
 */
const HOSTILE_HTML =
  '<p>Fixture kept <strong>text</strong>.</p><img src="/api/v1/health?picture" onerror="document.documentElement.dataset.ran = \'img\'">' +
  '<script>document.documentElement.dataset.ran = "script"</script><p><a href="javascript:document.documentElement.dataset.ran = \'link\'">Fixture link text</a> ' +
  '<a href="https://example.org/fixture">Fixture address</a></p><svg><a href="javascript:x"><text>svg</text></a></svg>' +
  '<p style="color: rgb(1, 2, 3)" onclick="document.documentElement.dataset.ran = \'click\'">Fixture clicked</p>' +
  '<iframe srcdoc="<script>parent.document.documentElement.dataset.ran = \'iframe\'</script>"></iframe>' +
  '<meta http-equiv="refresh" content="0; url=https://example.org/fixture-refresh"><base href="https://example.org/fixture-base/">' +
  '<form action="https://example.org/fixture-form"><button>Fixture send</button></form>' +
  // A document made by DOMParser runs no scripts, so the content of noscript is parsed as elements there.
  '<noscript><img src="/api/v1/health?picture-noscript" onerror="document.documentElement.dataset.ran = \'noscript\'"></noscript>' +
  '<p><a href="data:text/html,<script>alert(1)</script>">Fixture data link</a></p><math><mi href="javascript:x">math</mi></math>';

async function openRuleCard(page: Page, card: unknown = RULE_CARD) {
  const notBuilt = { status: 501, json: { detail: "Not built yet: story E06-001" } };
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+$/, (route) => route.fulfill({ json: LESSON }));
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill(notBuilt));
  await page.route(/\/api\/v1\/lesson-runs\//, (route) => route.fulfill(notBuilt));
  await page.route(/\/api\/v1\/courses\/fx\/rule-cards\/[^/]+$/, (route) => route.fulfill({ json: card }));
  await page.goto(NOTICE_PATH);
  await page.getByRole("button", { name: "Continue" }).click();
  const region = page.getByRole("region", { name: /Fixture grammar point/ });
  await expect(region).toBeVisible();
  return region;
}

test.beforeEach(async ({ context }) => {
  await signInAsOwner(context);
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`shows the rule card at the full depth with its HTML as elements, and passes the accessibility check in the ${colorScheme} theme`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    const region = await openRuleCard(page);
    await expect(region.getByRole("radio", { name: "Full" })).toBeChecked();
    await expect(region.getByText("Fixture list in the target language.")).toBeVisible();
    await region.getByRole("button", { name: /^EN, English for the text of/ }).click();
    await expect(region.getByRole("listitem").filter({ hasText: "Fixture common error." })).toBeVisible();
    await expect(region.locator("mark")).toHaveText("example");
    await expectNoAccessibilityViolations(page);
  });
}

// Chromium reports the style attribute and the base element in the hostile HTML as violations of style-src and
// base-uri when the HTML is parsed, in the document of DOMParser, and refuses them there. So this test has a browser
// context of its own, where those reports are expected and no other violation is.
test("cleans HTML that the pack builder would not let through, and runs none of it", async ({ browser }) => {
  const context = await browser.newContext();
  const violations: string[] = [];
  await watchPolicyViolations(context, violations);
  await signInAsOwner(context);
  const page = await context.newPage();
  const pictures: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("picture")) pictures.push(request.url());
  });
  const card = { ...RULE_CARD, explanations: [{ ...RULE_CARD.explanations[1]!, bodyTlHtml: null, bodyEnHtml: HOSTILE_HTML }] };
  const region = await openRuleCard(page, card);
  await expect(region.getByText(/Fixture kept/)).toBeVisible();
  await expect(region.locator(".rule-card__html strong")).toHaveText("text");
  await expect(region.getByRole("link", { name: "Fixture address" })).toHaveAttribute("href", "https://example.org/fixture");
  await expect(region.getByRole("link", { name: "Fixture address" })).toHaveAttribute("rel", "noopener noreferrer");
  await expect(region.getByText("Fixture link text")).toBeVisible();
  await expect(region.getByRole("link", { name: "Fixture link text" })).toHaveCount(0);
  await region.getByText("Fixture clicked").click();
  const html = region.locator(".rule-card__html");
  await expect(html.locator("img, script, svg, math, iframe, meta, base, form, button, noscript, [style], [onclick], [onerror]")).toHaveCount(0);
  await expect(region.getByText("Fixture data link")).toBeVisible();
  await expect(region.getByRole("link", { name: "Fixture data link" })).toHaveCount(0);
  await expect(region.getByText("Fixture send")).toBeVisible();
  expect(new URL(page.url()).pathname).toBe(NOTICE_PATH);
  expect(await page.evaluate(() => document.documentElement.dataset.ran ?? null)).toBeNull();
  expect(pictures).toEqual([]);
  expect(violations.filter((violation) => !/style-src-attr|Applying inline style|base-uri|document's base URI/.test(violation))).toEqual([]);
  await context.close();
});

test("changes the depth with the arrow keys and shows the sections at the new depth", async ({ page }) => {
  const region = await openRuleCard(page);
  const full = region.getByRole("radio", { name: "Full" });
  for (let press = 0; press < 30 && !(await full.evaluate((element) => element === document.activeElement)); press += 1) await page.keyboard.press("Tab");
  await expect(full).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(region.getByRole("radio", { name: "Short" })).toBeChecked();
  await expect(region.getByRole("radio", { name: "Short" })).toBeFocused();
  await expect(region.getByText(/Fixture explanation with/)).toBeVisible();
  await expect(region.getByText("Fixture list in the target language.")).toHaveCount(0);
});

// The refusals are violations of the policy, so this test has a browser context of its own, whose violations are
// expected, as in security-headers.spec.ts.
test("the page can make no other Trusted Types policy, and no second rule-card policy", async ({ browser }) => {
  const context = await browser.newContext();
  const violations: string[] = [];
  await watchPolicyViolations(context, violations);
  await signInAsOwner(context);
  const page = await context.newPage();
  await openRuleCard(page);
  expect(violations).toEqual([]);
  const results = await page.evaluate(() => {
    const factory = (window as unknown as { trustedTypes: { createPolicy: (name: string, rules: object) => unknown } }).trustedTypes;
    const attempt = (name: string) => {
      try {
        factory.createPolicy(name, { createHTML: (input: string) => input });
        return "made";
      } catch {
        return "refused";
      }
    };
    return { other: attempt("another"), second: attempt("franca-rule-card"), default: attempt("default") };
  });
  expect(results).toEqual({ other: "refused", second: "refused", default: "refused" });
  await expect.poll(() => violations.some((violation) => violation.includes("trusted-types"))).toBe(true);
  await context.close();
});

test("fits a 320 px wide screen without scrolling sideways", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await openRuleCard(page);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
