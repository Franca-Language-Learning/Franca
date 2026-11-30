// React Aria's live announcer under the Content-Security-Policy and Trusted Types (story E02-004). A number field
// clears the announcer with each change while it has focus. The test fails on a violation of the policy (e2e/fixtures.ts).
import { expect, test } from "./fixtures";

/** The page of React Aria components, built and served by the third web server in playwright.config.ts. */
const COMPONENTS_PAGE = "http://localhost:4174/";

test("a number field clears the live announcer with no violation of the policy", async ({ page }) => {
  await page.goto(COMPONENTS_PAGE);
  const field = page.getByRole("textbox", { name: "Number" });
  const announcements = page.locator("[data-live-announcer] [aria-live=assertive] > *");

  await field.focus();
  await field.press("ArrowUp");
  await expect(announcements).toHaveCount(1);
  await field.press("ArrowUp");

  await expect(field).toHaveValue("2");
  // The first announcement is removed when the announcer is cleared, so there is one, not two.
  await expect(announcements).toHaveCount(1);
  await expect(announcements).toHaveText("2");
});
