// The owner's Settings page, in a real browser against the real server (story E02-008): inviting someone, withdrawing
// the invitation, and switching a learner's account off and on again. The steps are taken with the keyboard. The other
// browser tests sign in learners of their own at the same moment, so each test names its learner by a new address.
import { randomUUID } from "node:crypto";
import { expect, test, watchPolicyViolations } from "./fixtures";
import { expectNoAccessibilityViolations, signInAsLearner, signInAsOwner } from "./helpers";

test("the owner invites someone and withdraws the invitation", async ({ page, context }) => {
  const email = `invited-${randomUUID()}@example.org`;
  await signInAsOwner(context);

  await page.goto("/");
  await page.getByRole("link", { name: "Settings" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 3, name: "Alex (you)" })).toBeVisible();
  await expectNoAccessibilityViolations(page);

  await page.getByRole("textbox", { name: "Address of the person’s Google account" }).focus();
  await page.keyboard.type(email);
  await page.keyboard.press("Enter");
  await expect(page.getByText(`You have invited ${email}.`)).toBeVisible();
  const invitation = page.getByRole("listitem").filter({ has: page.getByRole("heading", { level: 3, name: email, exact: true }) });
  await expect(invitation).toContainText("Open until");

  await invitation.getByRole("button", { name: `Withdraw the invitation for ${email}` }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(`You have withdrawn the invitation for ${email}.`)).toBeVisible();
  await expect(invitation).toContainText("Withdrawn.");
  await expect(page.getByRole("heading", { level: 2, name: "Invitations" })).toBeFocused();
  await expectNoAccessibilityViolations(page);
});

test("the owner switches a learner's account off, which signs the learner out, and on again", async ({ page, context, browser, policyViolations }) => {
  const learner = { email: `learner-${randomUUID()}@example.org`, name: "Sam", userAgent: "playwright" };
  const learnerContext = await browser.newContext();
  await watchPolicyViolations(learnerContext, policyViolations);
  await signInAsLearner(learnerContext, learner);
  const learnerPage = await learnerContext.newPage();
  await signInAsOwner(context);

  await page.goto("/settings");
  const switchOff = page.getByRole("button", { name: `Switch off the account of Sam (${learner.email})` });
  await switchOff.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Switch off Sam’s account" })).toBeFocused();
  await expectNoAccessibilityViolations(page);

  // The owner changes their mind first, and the focus goes back to the learner's button.
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Keep the account on" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(switchOff).toBeFocused();

  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  const switchOn = page.getByRole("button", { name: `Switch on the account of Sam (${learner.email})` });
  await expect(switchOn).toBeFocused();
  await expect(page.getByText("You have switched off Sam’s account. They are signed out on all their devices.")).toBeVisible();
  await expectNoAccessibilityViolations(page);

  await learnerPage.goto("/devices");
  await expect(learnerPage.getByText("You are not signed in.")).toBeVisible();

  await page.keyboard.press("Space");
  await expect(switchOff).toBeFocused();
  await expect(page.getByText("You have switched on Sam’s account. They need to sign in again on their devices.")).toBeVisible();
  await learnerPage.goto("/devices");
  await expect(learnerPage.getByText("You are not signed in.")).toBeVisible();
});
