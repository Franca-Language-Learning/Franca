// The component library in the browser (story E13-004), on the page of stories in e2e/pages/library.html, under the
// Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile. A test fails on a violation of the policy
// (e2e/fixtures.ts). The page shows the story of each component in the language given by ?language=.
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { expectNoAccessibilityViolations } from "./helpers";

/** The page of the library's stories, built and served by the third web server in playwright.config.ts. */
const LIBRARY_PAGE = "http://localhost:4174/library.html";

const LANGUAGES = ["nl", "en", "stretched", "rtl"] as const;

const component = (page: Page, name: string) => page.locator(`[data-component="${name}"]`);

/** The elements that the library styles. React Aria's own hidden inputs have a style attribute, so they are left out. */
const LIBRARY_ELEMENTS = [
  ".control-unit",
  ".control-label",
  ".button",
  ".link",
  ".field",
  ".field__input",
  ".choice",
  ".choice__control",
  ".switch__track",
  ".select",
  ".select__button",
  ".tabs__tab",
  ".tabs__panel",
  ".dialog",
  ".stack",
  ".cluster",
  ".grid",
  ".panel",
].map((selector) => `${selector}[style]`);

for (const language of LANGUAGES) {
  for (const colorScheme of ["light", "dark"] as const) {
    test(`the library's ${language} stories pass the accessibility check in the ${colorScheme} theme`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await page.goto(`${LIBRARY_PAGE}?language=${language}`);
      await expect(component(page, "Button").getByRole("button").first()).toBeVisible();
      await expectNoAccessibilityViolations(page);
      await expect(page.locator(LIBRARY_ELEMENTS.join(", "))).toHaveCount(0);
    });
  }

  test(`the library's ${language} stories fit a 320 px wide screen without scrolling sideways`, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await page.goto(`${LIBRARY_PAGE}?language=${language}`);
    await expect(component(page, "Button").getByRole("button").first()).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBe(0);
  });
}

test("the dialog, the popover and the list of the select pass the accessibility check while they are open", async ({ page }) => {
  await page.goto(LIBRARY_PAGE);

  await component(page, "Select").getByRole("button", { name: /^(?!EN,).*Variant/ }).click();
  await expect(page.getByRole("listbox")).toBeVisible();
  await expectNoAccessibilityViolations(page);
  await page.getByRole("option", { name: "Suriname" }).click();
  await expect(component(page, "Select").getByRole("button", { name: /Suriname/ })).toBeVisible();

  await component(page, "Popover").getByRole("button", { name: "huis" }).click();
  await expect(page.getByRole("dialog", { name: "Woordkaart" })).toBeVisible();
  await expectNoAccessibilityViolations(page);
  await page.keyboard.press("Escape");

  await component(page, "Dialog").getByRole("button", { name: "Stoppen", exact: true }).click();
  const dialog = page.getByRole("alertdialog", { name: "Stoppen met de les?" });
  await expect(dialog).toBeVisible();
  await expectNoAccessibilityViolations(page);
  // An alert dialog needs an answer, so Escape leaves it open.
  await page.keyboard.press("Escape");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Doorgaan", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(component(page, "Dialog").getByRole("button", { name: "Stoppen", exact: true })).toBeFocused();
});

test("the popover opens with the keyboard, takes focus, and gives it back to the word after Escape", async ({ page }) => {
  await page.goto(LIBRARY_PAGE);
  const word = component(page, "Popover").getByRole("button", { name: "huis" });
  await word.focus();
  await page.keyboard.press("Enter");
  const card = page.getByRole("dialog", { name: "Woordkaart" });
  await expect(card).toBeVisible();
  await expect(card).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(card).toBeHidden();
  await expect(word).toBeFocused();
});

test("from right to left, the page is mirrored and the right arrow key moves to the tab before", async ({ page }) => {
  await page.goto(`${LIBRARY_PAGE}?language=rtl`);
  await expect(page.locator(".story-frame")).toHaveAttribute("dir", "rtl");
  const tabs = component(page, "Tabs");
  const first = tabs.getByRole("tab", { name: "متن" });
  const second = tabs.getByRole("tab", { name: "واژه‌ها" });
  const [firstBox, secondBox] = [await first.boundingBox(), await second.boundingBox()];
  expect(secondBox!.x).toBeLessThan(firstBox!.x);

  await first.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(second).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowRight");
  await expect(first).toHaveAttribute("aria-selected", "true");
});

test("a label's English is shown in place of the label inside a button, after its EN mark is pressed", async ({ page }) => {
  await page.goto(LIBRARY_PAGE);
  const buttons = component(page, "Button");
  await buttons.getByRole("button", { name: "EN, English for: Controleren" }).click();
  await expect(buttons.getByRole("button", { name: "Check", exact: true })).toBeVisible();
  await expect(buttons.getByRole("button", { name: "Check", exact: true }).locator("[lang]")).toHaveAttribute("lang", "en");
});

test("the grid has columns side by side on a wide screen and one column on a narrow screen", async ({ page }) => {
  const columns = () =>
    component(page, "Grid")
      .locator(".grid")
      .evaluate((grid) => getComputedStyle(grid).gridTemplateColumns.split(" ").length);
  await page.setViewportSize({ width: 1240, height: 800 });
  await page.goto(LIBRARY_PAGE);
  expect(await columns()).toBeGreaterThan(1);
  await page.setViewportSize({ width: 320, height: 640 });
  expect(await columns()).toBe(1);
});

test("the controls are at least 24 by 24 CSS pixels, the target size of WCAG 2.5.8", async ({ page }) => {
  await page.goto(LIBRARY_PAGE);
  const sizes = await page
    .locator(".button, .select__button, .field__input, .choice__control, .tabs__tab")
    .evaluateAll((elements) => elements.map((element) => element.getBoundingClientRect()).map(({ width, height }) => ({ width, height })));
  expect(sizes.length).toBeGreaterThan(10);
  for (const { width, height } of sizes) {
    expect(width).toBeGreaterThanOrEqual(24);
    expect(height).toBeGreaterThanOrEqual(24);
  }
});
