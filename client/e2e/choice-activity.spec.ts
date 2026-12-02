// The choice activity in the browser (story E15-006), against the built client and the real server, under the
// Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile. As in lesson-player.spec.ts, the test server has no
// course with a lesson in it, so the lesson and its run are answered with the examples in contracts/openapi.yaml, and
// the answers and the help are answered here.
import { readFileSync } from "node:fs";
import type { Page, Route } from "@playwright/test";
import { parse } from "yaml";
import { expect, test } from "./fixtures";
import { expectNoAccessibilityViolations, signInAsOwner } from "./helpers";

interface Contract {
  components: { schemas: Record<string, { examples: unknown[] }> };
}

const contract = parse(readFileSync("../contracts/openapi.yaml", "utf-8")) as Contract;
const LESSON = contract.components.schemas.Lesson!.examples[0];
// The run resumes at the typed answer, whose Continue is off until it is done (story E15-005), so it is done here.
const EXAMPLE_RUN = contract.components.schemas.LessonRun!.examples[0] as { activities: { activityId: string; done: boolean }[] };
const RUN = { ...EXAMPLE_RUN, activities: EXAMPLE_RUN.activities.map((state) => (state.activityId === "fill-gap" ? { ...state, done: true } : state)) };
const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";
// The test server has no fx pack, so the interface text is the English of the client.
const HINT = "Hint";

/** Answers each answer with a verdict from the option chosen: the first option is the right one. */
async function answerAttempts(route: Route) {
  const body = route.request().postDataJSON() as { attemptUuid: string; choices: number[]; helpRung: number };
  const right = body.choices.length === 1 && body.choices[0] === 0;
  const choices = right
    ? [
        { no: 0, correct: true, chosen: true, feedback: null },
        { no: 1, correct: false, chosen: false, feedback: { en: "Fixture feedback on option two.", tl: null } },
      ]
    : body.choices.map((no) => ({ no, correct: no === 0, chosen: true, feedback: no === 1 ? { en: "Fixture feedback on option two.", tl: null } : null }));
  await route.fulfill({
    json: {
      attemptUuid: body.attemptUuid,
      verdict: right ? "correct" : "wrong",
      slots: [],
      choices,
      steps: [],
      feedback: [],
      ladder: { rung: body.helpRung, next: right ? null : 1 },
      scheduled: [],
    },
  });
}

async function openChoice(page: Page) {
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+$/, (route) => route.fulfill({ json: LESSON }));
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill({ json: RUN }));
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/[^/]+\/done$/, (route) => route.fulfill({ status: 204 }));
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/attempts$/, answerAttempts);
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/choose-sentence\/help\/1/, (route) =>
    route.fulfill({ json: { slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint for the choice.", tl: null }, stepKey: null, grammarKey: null } } }),
  );
  await page.goto(LESSON_PATH);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("radiogroup", { name: "Fixture choose the sentence that matches." })).toBeVisible();
}

test.describe("the choice activity", () => {
  test.beforeEach(async ({ context }) => {
    await signInAsOwner(context);
  });

  for (const colorScheme of ["light", "dark"] as const) {
    test(`shows a wrong answer and then a right one with the keyboard, and passes the accessibility check in the ${colorScheme} theme`, async ({ page }) => {
      await page.emulateMedia({ colorScheme });
      await openChoice(page);
      const first = page.getByRole("radio", { name: "Fixture option one." });
      const second = page.getByRole("radio", { name: "Fixture option two." });
      await first.focus();
      await page.keyboard.press("ArrowDown");
      await expect(second).toBeChecked();
      await page.keyboard.press("Tab");
      await expect(page.getByRole("button", { name: "Check" })).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(page.getByText("Not right yet. Change your answer and check it again, or open the help.")).toBeVisible();
      await expect(second).toHaveAccessibleDescription("Not right. Fixture feedback on option two.");
      await expectNoAccessibilityViolations(page);

      await page.getByRole("button", { name: HINT }).click();
      await expect(page.getByRole("heading", { name: HINT })).toBeFocused();
      await expect(page.getByRole("heading", { name: HINT })).toHaveAccessibleDescription("Fixture hint for the choice.");

      await second.focus();
      await page.keyboard.press("ArrowUp");
      await page.getByRole("button", { name: "Check" }).click();
      await expect(page.getByText("Right.", { exact: true })).toBeVisible();
      await expect(first).toBeFocused();
      await expect(first).toHaveAccessibleDescription("Right answer");
      await expectNoAccessibilityViolations(page);
    });
  }

  test("reflows with no horizontal scroll at 320 px", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await openChoice(page);
    // React Aria's radio input is hidden under its label, so the learner presses the label.
    await page.getByText("Fixture option two.").click();
    await page.getByRole("button", { name: "Check" }).click();
    await expect(page.getByText(/^Not right yet/)).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
});
