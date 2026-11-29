// The design tokens and the self-hosted fonts in the browser (story E13-002).
import { expect, type Page, test } from "@playwright/test";
import { expectNoAccessibilityViolations } from "./helpers";

const PAPER = { light: "rgb(250, 248, 243)", dark: "rgb(26, 25, 23)" };
const INK = { light: "rgb(31, 28, 24)", dark: "rgb(236, 232, 225)" };

async function pageColours(page: Page) {
  return page.evaluate(() => {
    const style = getComputedStyle(document.documentElement);
    return { background: style.backgroundColor, color: style.color };
  });
}

test("the page asks for nothing from another origin, and the fonts come from Franca's server", async ({ page, baseURL }) => {
  const origins = new Set<string>();
  const fonts: string[] = [];
  page.on("request", (request) => {
    origins.add(new URL(request.url()).origin);
    if (request.resourceType() === "font") fonts.push(new URL(request.url()).pathname);
  });

  await page.goto("/sign-in");
  await expect(page.getByRole("heading", { level: 1, name: "Sign in to Franca" })).toBeVisible();
  const loaded = await page.evaluate(async () => {
    await document.fonts.ready;
    return [...document.fonts].filter((face) => face.status === "loaded").map((face) => `${face.family.replaceAll('"', "")} ${face.weight}`);
  });

  expect([...origins]).toEqual([new URL(baseURL!).origin]);
  expect(loaded).toContain("Jost 400");
  // The page has no Arabic script, so the Noto subset is not downloaded.
  expect(loaded.filter((face) => face.startsWith("Noto"))).toEqual([]);
  expect(fonts.length).toBeGreaterThan(0);
  for (const path of fonts) {
    expect(path).toMatch(/^\/assets\/[\w-]+\.woff2$/);
  }
});

test("the page is ink on paper in the light theme", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/sign-in");
  expect(await pageColours(page)).toEqual({ background: PAPER.light, color: INK.light });
  await expectNoAccessibilityViolations(page);
});

test("the page follows the device's dark setting and passes the contrast check there", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/sign-in");
  expect(await pageColours(page)).toEqual({ background: PAPER.dark, color: INK.dark });
  await expectNoAccessibilityViolations(page);
});

test("a theme on the html element is used whatever the device's setting", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/sign-in");
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", "light"));
  expect(await pageColours(page)).toEqual({ background: PAPER.light, color: INK.light });

  await page.emulateMedia({ colorScheme: "light" });
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", "dark"));
  expect(await pageColours(page)).toEqual({ background: PAPER.dark, color: INK.dark });
});
