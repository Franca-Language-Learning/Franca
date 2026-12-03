// The lesson player in the browser (story E15-001), against the built client and the real server, under the
// Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile.
//
// The test server has no course with a lesson in it, so the lesson is answered with the example of getLesson in
// contracts/openapi.yaml. The routes of lesson runs are built (story E06-001), but they need the lesson in an installed
// pack. Loading the fixture pack into the test database would clash with the media tests, which put their own versions
// of the fx pack in place (media.spec.ts). So the run routes are answered here as well: with 501, for the player while
// saving is not available, and with the contract's examples, which resume the run at the third activity. One test
// sends the start to the real server, which answers 404 for a lesson it does not have, and checks that the server
// accepts the anti-forgery token.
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

async function answerRun(page: Page, run: unknown = RUN) {
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill({ status: 200, json: run }));
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/[^/]+\/done$/, (route) => route.fulfill({ status: 204 }));
}

/** Answers the routes of lesson runs with 501, as the server did before story E06-001. */
async function answerRunsNotBuilt(page: Page) {
  const notBuilt = { status: 501, json: { detail: "Not built yet: story E06-001" } };
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill(notBuilt));
  await page.route(/\/api\/v1\/lesson-runs\//, (route) => route.fulfill(notBuilt));
}

/** The run of the contract's example with the typed answer done, so that Continue is on at the resumed activity. */
const RUN_TYPED_DONE = {
  ...(RUN as { activities: { activityId: string; done: boolean }[] }),
  activities: (RUN as { activities: { activityId: string; done: boolean }[] }).activities.map((state) =>
    state.activityId === "fill-gap" ? { ...state, done: true } : state,
  ),
};

/** Gives a right answer to the typed answer at the resumed activity, which turns Continue on (story E15-005). */
async function answerTypedActivity(page: Page) {
  const right = contract.components.schemas.AttemptResult!.examples[1];
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/attempts$/, (route) => route.fulfill({ json: right }));
  await page.getByRole("textbox", { name: "Your answer" }).fill("fixture answer");
  await page.getByRole("textbox", { name: "Your answer" }).press("Enter");
  await expect(page.getByRole("button", { name: "Continue" })).toBeEnabled();
}

async function openResumedLesson(page: Page, run: unknown = RUN) {
  await answerLesson(page);
  await answerRun(page, run);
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

/** Presses Tab until the locator has focus. */
async function tabTo(page: Page, locator: Locator) {
  for (let press = 0; press < 30; press += 1) {
    if (await locator.evaluate((element) => element === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  throw new Error("Tab did not reach the control in 30 presses");
}

/** The names of the elements that get focus with each press of the key, until focus leaves the page. */
async function focusPass(page: Page, key: "Tab" | "Shift+Tab"): Promise<string[]> {
  const names: string[] = [];
  for (let press = 0; press < 40; press += 1) {
    await page.keyboard.press(key);
    const name = await page.evaluate(() => {
      const active = document.activeElement;
      if (!active || active === document.body) return null;
      return active.getAttribute("aria-label") || active.textContent?.trim() || active.closest("label")?.textContent?.trim() || active.tagName;
    });
    if (name === null) return names;
    names.push(name);
  }
  throw new Error(`Focus was still in the page after 40 presses of ${key}: ${names.join(", ")}`);
}

const computed = (locator: Locator, property: string) => locator.evaluate((element, name) => getComputedStyle(element).getPropertyValue(name), property);

test.describe("while saving is not available", () => {
  test.beforeEach(async ({ context }) => {
    await signInAsOwner(context);
  });

  for (const colorScheme of ["light", "dark"] as const) {
    test(`says that saving is not available, opens at the first activity, and passes the accessibility check in the ${colorScheme} theme`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await answerLesson(page);
      await answerRunsNotBuilt(page);
      await page.goto(LESSON_PATH);
      await expect(page.getByRole("status")).toHaveText(/^Saving is not available yet in this version of Franca\./);
      await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
      await expectNoAccessibilityViolations(page);
    });
  }

  test("goes on through the lesson, and asks before stopping because the place is not kept", async ({ page }) => {
    await answerLesson(page);
    await answerRunsNotBuilt(page);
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

  test("asks before stopping when Stop is pressed with the keyboard, keeps focus in the question, and gives it back to Stop", async ({ page }) => {
    await answerLesson(page);
    await answerRunsNotBuilt(page);
    await page.goto(LESSON_PATH);
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
    const stop = page.getByRole("button", { name: "Stop" });
    await tabTo(page, stop);
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("alertdialog", { name: "Your place is not saved" });
    await expect(dialog).toBeVisible();
    const inDialog: boolean[] = [];
    for (let press = 0; press < 4; press += 1) {
      await page.keyboard.press("Tab");
      inDialog.push(await dialog.evaluate((element) => element.contains(document.activeElement)));
    }
    expect(inDialog).toEqual([true, true, true, true]);

    await tabTo(page, dialog.getByRole("button", { name: "Go back to the lesson" }));
    await page.keyboard.press("Enter");
    await expect(dialog).toBeHidden();
    await expect(stop).toBeFocused();

    await page.keyboard.press("Enter");
    await expect(dialog).toBeVisible();
    await tabTo(page, dialog.getByRole("button", { name: "Stop anyway" }));
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/");
  });
});

test.describe("against the real server's run routes", () => {
  test.beforeEach(async ({ context }) => {
    await signInAsOwner(context);
  });

  test("sends the start with a token that the server accepts, and says that the place is not kept when the lesson is not in a pack", async ({ page }) => {
    await answerLesson(page);
    const start = page.waitForResponse((response) => response.request().method() === "POST" && /\/lessons\/[^/]+\/runs$/.test(response.url()));
    await page.goto(LESSON_PATH);
    expect((await start).status()).toBe(404);
    await expect(page.getByRole("status")).toHaveText(/^Your place in the lesson could not be saved\. You can do the lesson/);
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
  });
});

test.describe("with a saved run", () => {
  test("marks each activity done in the run once, and stops without asking", async ({ page }) => {
    const done: string[] = [];
    await answerLesson(page);
    await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill({ status: 200, json: RUN }));
    await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/[^/]+\/done$/, (route) => {
      done.push(new URL(route.request().url()).pathname);
      return route.fulfill({ status: 204 });
    });
    await page.goto(LESSON_PATH);
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 3 of 6");
    const next = page.getByRole("button", { name: "Continue" });
    await expect(next).toBeDisabled();
    await answerTypedActivity(page);
    await next.click();
    await page.getByRole("button", { name: "Previous activity" }).click();
    await next.click();
    // The choice is off until it is answered as well (story E15-006). The attempts route gives a right answer.
    await expect(next).toBeDisabled();
    await page.getByText("Fixture option one.").click();
    await page.getByRole("button", { name: "Check" }).click();
    await expect(next).toBeEnabled();
    await next.click();
    await expect(progress(page)).toHaveAttribute("aria-valuetext", "Activity 5 of 6");
    const runUuid = (RUN as { runUuid: string }).runUuid;
    await expect.poll(() => done).toEqual([`/api/v1/lesson-runs/${runUuid}/activities/fill-gap/done`, `/api/v1/lesson-runs/${runUuid}/activities/choose-sentence/done`]);
    // Activity 5 is the recall card, which has status lines of its own (story E15-007), so the page's line is named.
    await expect(page.locator(".lesson-page__status")).toHaveText("");
    await page.getByRole("button", { name: "Stop" }).click();
    await expect(page).toHaveURL("/");
  });

  test("resumes at the saved activity, with the steps before it done", async ({ page }) => {
    await openResumedLesson(page);
    await expect(stepHeading(page)).toHaveText("Practise");
    await expect(stepLink(page, "Practise")).toHaveAttribute("aria-current", "step");
    await expect(stepLink(page, "Input (done)")).toBeVisible();
    await expectNoAccessibilityViolations(page);
  });

  test("is used with the keyboard alone, with a visible focus ring and focus on the step heading after each change", async ({ page }) => {
    await openResumedLesson(page, RUN_TYPED_DONE);
    const reached: string[] = [];
    for (let press = 0; press < 20 && !reached.includes("Continue"); press += 1) {
      await page.keyboard.press("Tab");
      reached.push(await page.evaluate(() => document.activeElement?.textContent?.trim() ?? ""));
    }
    expect(reached).toEqual(expect.arrayContaining(["Stop", "Input (done)", "Notice (done)", "Practise", "Your turn", "Continue"]));
    expect(reached).not.toContain("Previous activity");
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

  test("lets Tab and Shift+Tab go through the page and out of it, with Continue before Previous activity", async ({ page }) => {
    await openResumedLesson(page, RUN_TYPED_DONE);
    const forward = await focusPass(page, "Tab");
    const controls = ["Stop", "Input (done)", "Notice (done)", "Practise", "Your turn", "Continue", "Previous activity"].map((name) => forward.indexOf(name));
    expect(controls).not.toContain(-1);
    expect(controls).toEqual([...controls].sort((a, b) => a - b));
    expect(new Set(forward).size).toBe(forward.length);
    // Going back, Chromium can go round the page once more before focus leaves it.
    const backward = await focusPass(page, "Shift+Tab");
    expect(backward.slice(0, forward.length)).toEqual([...forward].reverse());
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

  test("checks a typed answer with Enter, and opens the hint, in both themes with no accessibility violations", async ({ page }) => {
    const attempt = contract.components.schemas.AttemptResult!.examples[0];
    const hint = { slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint.", tl: null }, stepKey: null, grammarKey: null } };
    await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/attempts$/, (route) => route.fulfill({ json: attempt }));
    await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/fill-gap\/help\/1/, (route) => route.fulfill({ json: hint }));
    await openResumedLesson(page);
    const field = page.getByRole("textbox", { name: "Your answer" });
    await field.fill("fixture");
    await field.press("Enter");
    await expect(page.locator(".typed-answer [role=status]")).toHaveText("Not right yet. Fixture feedback on the answer.");
    await page.locator(".help-ladder .button").click();
    await expect(page.getByRole("heading", { level: 4 })).toBeFocused();
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      await expectNoAccessibilityViolations(page);
    }
  });
});
