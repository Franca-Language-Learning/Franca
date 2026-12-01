// The EN marks and the header switch in the browser (story E13-003), on the page of components in e2e/pages, under
// the Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile. A test fails on a violation of the policy
// (e2e/fixtures.ts).
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { expectNoAccessibilityViolations } from "./helpers";

/** The page of React Aria components, built and served by the third web server in playwright.config.ts. */
const COMPONENTS_PAGE = "http://localhost:4174/";

const mark = (page: Page, text: string) => page.getByRole("button", { name: `EN, English for: ${text}` });
const SENTENCE = "Fixture zin met een fixturewoordsamenstellingzonderspaties.";

for (const colorScheme of ["light", "dark"] as const) {
  test(`the EN marks pass the accessibility check in the ${colorScheme} theme, with the English hidden and shown`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto(COMPONENTS_PAGE);
    await expectNoAccessibilityViolations(page);

    await mark(page, "Fixture label").click();
    await mark(page, SENTENCE).click();
    await expectNoAccessibilityViolations(page);

    // The switch's input is hidden under its track, as React Aria builds it, so the test clicks the switch's name.
    await page.getByText("Fixture alles Engels").click();
    await expect(page.getByRole("switch", { name: "English for everything" })).toBeChecked();
    await expectNoAccessibilityViolations(page);
  });
}

test("a label's English is shown in its place, and a sentence's English under the sentence", async ({ page }) => {
  await page.goto(COMPONENTS_PAGE);

  await mark(page, "Fixture label").click();
  await expect(page.getByText("Fixture label in English")).toHaveAttribute("lang", "en");
  await expect(page.getByText("Fixture label", { exact: true })).toHaveCount(0);

  await mark(page, SENTENCE).click();
  const sentence = await page.getByText(SENTENCE).boundingBox();
  const english = await page.getByText("Fixture sentence in English.").boundingBox();
  expect(english!.y).toBeGreaterThanOrEqual(sentence!.y + sentence!.height);
});

test("the marks are one Tab stop with arrow keys between them, and Space shows the English", async ({ page }) => {
  await page.goto(COMPONENTS_PAGE);
  const toggle = page.getByRole("switch", { name: "Fixture alles Engels" });

  await toggle.focus();
  await page.keyboard.press("Tab");
  await expect(mark(page, "Fixture label")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  // The faded mark of "Fixture menu" is left out.
  await expect(mark(page, SENTENCE)).toBeFocused();
  await page.keyboard.press("End");
  await expect(mark(page, "Fixture derde zin.")).toBeFocused();
  await page.keyboard.press("Space");
  await expect(page.getByText("Fixture third sentence in English.")).toBeVisible();

  // Tab leaves the marks for the next control, the number field, and Shift+Tab comes back to the same mark.
  await page.keyboard.press("Tab");
  await expect(page.getByRole("textbox", { name: "Number" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(mark(page, "Fixture derde zin.")).toBeFocused();
});

test("the header switch is turned on with the keyboard and shows the English of every element", async ({ page }) => {
  await page.goto(COMPONENTS_PAGE);

  await page.keyboard.press("Tab");
  await expect(page.getByRole("switch", { name: "Fixture alles Engels" })).toBeFocused();
  await page.keyboard.press("Space");

  await expect(page.getByRole("switch", { name: "English for everything" })).toBeChecked();
  for (const english of ["Fixture label in English", "Fixture menu in English", "Fixture sentence in English.", "Fixture third sentence in English."]) {
    await expect(page.getByText(english)).toBeVisible();
  }
  await expect(mark(page, SENTENCE)).toHaveAttribute("aria-pressed", "true");
  await expect(mark(page, SENTENCE)).toBeDisabled();
});

test("the marks are styled from the style sheet, with no style attribute", async ({ page }) => {
  await page.goto(COMPONENTS_PAGE);
  await mark(page, SENTENCE).click();

  await expect(page.locator(".content-text [style], .en-mark[style], .english-switch__track[style]")).toHaveCount(0);
  const markStyle = await mark(page, "Fixture label").evaluate((element) => {
    const style = getComputedStyle(element);
    return { width: element.getBoundingClientRect().width, height: element.getBoundingClientRect().height, border: style.borderTopStyle };
  });
  // The target size of WCAG 2.5.8 is 24 by 24 CSS pixels.
  expect(markStyle.width).toBeGreaterThanOrEqual(24);
  expect(markStyle.height).toBeGreaterThanOrEqual(24);
  expect(markStyle.border).toBe("solid");
});

test("the header switch's handle can be seen in forced colours while the switch is off", async ({ page }) => {
  await page.emulateMedia({ forcedColors: "active" });
  await page.goto(COMPONENTS_PAGE);
  const colours = await page.evaluate(() => ({
    handle: getComputedStyle(document.querySelector(".english-switch__handle")!).backgroundColor,
    page: getComputedStyle(document.documentElement).backgroundColor,
  }));
  expect(colours.handle).not.toBe(colours.page);
});

test("a long compound word wraps inside a narrow screen, so the page does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto(COMPONENTS_PAGE);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBe(0);
});
