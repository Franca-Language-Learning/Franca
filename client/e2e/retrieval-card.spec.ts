// The retrieval card in the browser (story E15-007), against the built client and the real server, under the
// Content-Security-Policy and Trusted Types of infra/caddy/Caddyfile.
//
// The test server has no course with a lesson in it, so the lesson is answered with the example of getLesson in
// contracts/openapi.yaml, and the run routes with the contract's examples, as in lesson-player.spec.ts. The run is at
// the recall card. The card's picture and the recording that comes with the word are answered here with files that
// the test writes, because the content guard refuses media files in the repository. The recording is not played: the
// media tests play audio on Franca's page (media.spec.ts).
import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { parse } from "yaml";
import { expect, test } from "./fixtures";
import { expectNoAccessibilityViolations, signInAsOwner } from "./helpers";

interface Contract {
  components: { schemas: Record<string, { examples: unknown[] }> };
}

interface SlotResult {
  slot: number;
  verdict: string;
  expected: string | null;
  expectedAudio: unknown;
}

const contract = parse(readFileSync("../contracts/openapi.yaml", "utf-8")) as Contract;
const LESSON = contract.components.schemas.Lesson!.examples[0];
const RUN = contract.components.schemas.LessonRun!.examples[0] as Record<string, unknown>;
const RIGHT = contract.components.schemas.AttemptResult!.examples[1] as { slots: SlotResult[] };
const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";
const AUDIO_URL = `/api/v1/media/${"a".repeat(64)}?expires=1764583200&signature=fixture`;
/** A picture made for the test: a frame with a filled square, 80 by 60. */
const PICTURE = '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="60"><rect width="80" height="60" fill="#ddd"/><rect x="20" y="10" width="40" height="40" fill="#333"/></svg>';

/** The right answer of the contract, with a recording of the word, as the server gives it for a recall card. */
const RIGHT_WITH_AUDIO = {
  ...RIGHT,
  slots: RIGHT.slots.map((slot) => ({
    ...slot,
    expectedAudio: { sha256: "a".repeat(64), mime: "audio/ogg", url: AUDIO_URL, expiresAt: "2026-12-01T10:00:00.000Z", durationMs: 900, width: null, height: null, alt: null, speaker: null },
  })),
};

/** Opens the lesson with the run at the recall card, and the answer route giving a right answer with a recording. */
async function openCard(page: Page) {
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+$/, (route) => route.fulfill({ json: LESSON }));
  await page.route(/\/api\/v1\/courses\/fx\/lessons\/[^/]+\/runs$/, (route) => route.fulfill({ json: { ...RUN, currentActivityId: "recall-word" } }));
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/activities\/[^/]+\/done$/, (route) => route.fulfill({ status: 204 }));
  await page.route(/\/api\/v1\/lesson-runs\/[^/]+\/attempts$/, (route) => route.fulfill({ json: RIGHT_WITH_AUDIO }));
  await page.route(/\/api\/v1\/media\//, (route) => route.fulfill({ contentType: "image/svg+xml", body: PICTURE }));
  await page.goto(LESSON_PATH);
  await expect(page.getByRole("heading", { level: 3, name: "Recall the word" })).toBeVisible();
}

test.describe("the retrieval card", () => {
  test.beforeEach(async ({ context }) => {
    await signInAsOwner(context);
  });

  test("shows the picture and the cue, and has no opaque key in the page, in both themes with no accessibility violations", async ({ page }) => {
    await openCard(page);
    const picture = page.getByRole("img", { name: "Fixture picture description" });
    await expect(picture).toBeVisible();
    expect(await picture.evaluate((element) => (element as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
    await expect(page.getByText("Fixture gloss")).toBeVisible();
    expect(await page.content()).not.toMatch(/fx:recall:/);
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      await expectNoAccessibilityViolations(page);
    }
  });

  test("checks the word with Enter, keeps focus in the field, reveals and announces the word, and turns Continue on", async ({ page }) => {
    await openCard(page);
    const next = page.getByRole("button", { name: "Continue" });
    await expect(next).toBeDisabled();
    const field = page.getByRole("textbox", { name: "The word" });
    await field.fill("fixture answer");
    await field.press("Enter");
    await expect(page.locator(".retrieval-card [role=status]")).toHaveText("Right. The word: fixture answer");
    await expect(field).toBeFocused();
    await expect(field).toHaveAttribute("readonly", "");
    await expect(page.getByRole("button", { name: "Listen to the word" })).toBeVisible();
    await expect(next).toBeEnabled();
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      await expectNoAccessibilityViolations(page);
    }
  });

  test("moves focus to the revealed word with a visible focus ring when the answer is checked with the Check button and the keyboard", async ({ page }) => {
    await openCard(page);
    await page.getByRole("textbox", { name: "The word" }).fill("fixture answer");
    await page.getByRole("button", { name: "Check" }).focus();
    await page.keyboard.press("Enter");
    const reveal = page.getByRole("group", { name: "The word" });
    await expect(reveal).toBeFocused();
    expect(await reveal.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe("none");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Listen to the word" })).toBeFocused();
  });

  test("reflows with no horizontal scroll at 320 px", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await openCard(page);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
});
