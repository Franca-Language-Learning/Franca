// The lesson player in the browser (story E15-001), against the built client and the real server, under the
// Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile.
//
// The test server has no course with a lesson in it, so the lesson is answered with the example of getLesson in
// contracts/openapi.yaml. The routes that start a run and mark activities done are built by story E06-001. Until then
// the real server answers them with 501, and the first tests check the player in that state. The other tests answer
// them with the contract's examples, which resume the run at the third activity.
import { readFileSync } from "node:fs";
import type { Locator, Page } from "@playwright/test";
import { parse } from "yaml";
import { expect, test } from "./fixtures";
import { expectNoAccessibilityViolations, signInAsOwner } from "./helpers";

interface Contract {
  components: { schemas: Record<string, { examples: unknown[] }> };
}

const contract = parse(readFileSync("../contracts/openapi.yaml", "utf-8")) as Contract;
const LESSON = contract.components.schemas.Lesson!.examples[0];
const RUN = contract.components.schemas.LessonRun!.examples[0];
const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";

async function answerLesson(page: Page) {
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+$/, (route) => route.fulfill({ json: LESSON }));
}

async function answerRun(page: Page) {
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill({ status: 200, json: RUN }));
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/[^/]+\/done$/, (route) => route.fulfill({ status: 204 }));
}

async function openResumedLesson(page: Page) {
  await answerLesson(page);
  await answerRun(page);
  await page.goto(LESSON_PATH);
  await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 3 of 6");
}

const progress = (page: Page) => page.getByRole("progressbar", { name: "Lesson progress" });
const stepHeading = (page: Page) => page.getByRole("heading", { level: 2 });
const stepLink = (page: Page, name: string) => page.getByRole("navigation", { name: "Steps of the lesson" }).getByRole("link", { name, exact: true });

async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

const computed = (locator: Locator, property: string) => locator.evaluate((element, name) => getComputedStyle(element).getPropertyValue(name), property);

test.describe("while the server cannot save runs yet", () => {
  test.beforeEach(async ({ context }) => {
    await signInAsOwner(context);
  });

  for (const colorScheme of ["light", "dark"] as const) {
    test(`says that saving is not available, opens at the first activity, and passes the accessibility check in the ${colorScheme} theme`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await answerLesson(page);
      await page.goto(LESSON_PATH);
      await expect(page.getByRole("status")).toHaveText(/^Saving is not available yet in this version of Franca\./);
      await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
      await expectNoAccessibilityViolations(page);
    });
  }

  test("goes on through the lesson, and asks before stopping because the place is not kept", async ({ page }) => {
    await answerLesson(page);
    await page.goto(LESSON_PATH);
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 2 of 6");
    await page.getByRole("button", { name: "Stop" }).click();
    const dialog = page.getByRole("alertdialog", { name: "Your place is not saved" });
    await expect(dialog).toBeVisible();
    await expectNoAccessibilityViolations(page);
    await dialog.getByRole("button", { name: "Go back to the lesson" }).click();
    await expect(dialog).toBeHidden();
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 2 of 6");
  });
});

test.describe("with a saved run", () => {
  test("resumes at the saved activity, with the steps before it done", async ({ page }) => {
    await openResumedLesson(page);
    await expect(stepHeading(page)).toHaveText("Practise");
    await expect(stepLink(page, "Practise")).toHaveAttribute("aria-current", "step");
    await expect(stepLink(page, "Input (done)")).toBeVisible();
    await expectNoAccessibilityViolations(page);
  });

  test("is used with the keyboard alone, with a visible focus ring and focus on the step heading after each change", async ({ page }) => {
    await openResumedLesson(page);
    const reached: string[] = [];
    for (let press = 0; press < 20 && !reached.includes("Continue"); press += 1) {
      await page.keyboard.press("Tab");
      reached.push(await page.evaluate(() => document.activeElement?.textContent?.trim() ?? ""));
    }
    expect(reached).toEqual(expect.arrayContaining(["Stop", "Input (done)", "Notice (done)", "Practise", "Your turn", "Previous activity", "Continue"]));
    const button = page.getByRole("button", { name: "Continue" });
    await expect(button).toBeFocused();
    expect(await computed(button, "outline-style")).toBe("solid");

    await page.keyboard.press("Enter");
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 4 of 6");
    await expect(stepHeading(page)).toBeFocused();

    await stepLink(page, "Input (done)").focus();
    expect(await computed(stepLink(page, "Input (done)"), "outline-style")).toBe("solid");
    await page.keyboard.press("Enter");
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
    await expect(stepHeading(page)).toBeFocused();
    await expect(stepHeading(page)).toHaveText("Input");

    await page.getByRole("button", { name: "Stop" }).focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/");
  });

  for (const width of [320, 768, 1440]) {
    test(`reflows with no horizontal scroll at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await openResumedLesson(page);
      await expectNoHorizontalScroll(page);
    });
  }

  test("keeps the current step and the progress visible in forced colours", async ({ page }) => {
    await page.emulateMedia({ forcedColors: "active" });
    await openResumedLesson(page);
    const current = await computed(stepLink(page, "Practise"), "border-block-end-color");
    const toDo = await computed(stepLink(page, "Your turn"), "border-block-end-color");
    const background = await page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
    expect(current).not.toBe(toDo);
    expect(toDo).toBe(background);
    const segments = page.locator(".lesson-progress__segment");
    expect(await computed(segments.nth(0), "background-color")).not.toBe(await computed(segments.nth(5), "background-color"));
    // No axe check here: in forced colours the device's theme has the colours, and axe measures the contrast of the
    // page's own colours, which are not shown. The Continue button is black on white in Chromium's forced colours.
    const button = page.getByRole("button", { name: "Continue" });
    expect(await computed(button, "color")).not.toBe(await computed(button, "background-color"));
  });

  test("has no animation when the device asks for reduced motion", async ({ page }) => {
    await openResumedLesson(page);
    const segment = page.locator(".lesson-progress__segment").first();
    expect(await computed(segment, "transition-duration")).toBe("0.15s");
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await computed(segment, "transition-duration")).toBe("0s");
  });
});
