import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { AppRoot } from "../../AppRoot";
import type { Lesson, RuleCard } from "../../api/client";
import { contract, responseExample } from "../../mocks/handlers";
import { server } from "../../mocks/server";
import { expectNoAxeViolations } from "../../testing/axe";

const RULE_CARD_ROUTE = "*/api/v1/courses/:language/rule-cards/:grammarKey";
const EXAMPLE = responseExample(contract.paths["/api/v1/courses/{language}/rule-cards/{grammarKey}"]!.get!) as RuleCard;
const LESSON_ROUTE = "*/api/v1/courses/:language/lessons/:lessonKey";
const LESSON = responseExample(contract.paths["/api/v1/courses/{language}/lessons/{lessonKey}"]!.get!) as Lesson;

/** The contract's lesson, with an instruction on its rule-card activity. */
function lessonWithRuleCardInstruction(): Lesson {
  return {
    ...LESSON,
    steps: LESSON.steps.map((step) => ({
      ...step,
      activities: step.activities.map((activity) =>
        activity.content.kind === "rule_card" ? { ...activity, prompt: { tl: "Fixture rule instruction.", en: "Fixture rule instruction in English." } } : activity,
      ),
    })),
  };
}

/** True when the first node comes before the second in the page. */
function comesBefore(first: Node, second: Node): boolean {
  return Boolean(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING);
}

/** Opens the lesson at its rule card, the second activity, and waits for the card. */
async function openRuleCard() {
  const user = userEvent.setup();
  render(<AppRoot initialPath="/courses/fx/lessons/fx:lesson:a1-u05-l03" />);
  await user.click(await screen.findByRole("link", { name: "Notice (done)" }));
  return user;
}

const card = () => screen.findByRole("region", { name: /Fixture grammar point/ });

describe("the rule card in the lesson player", () => {
  it("reads the card of the activity's grammar point for the lesson's course", async () => {
    const asked: string[] = [];
    server.events.on("request:start", ({ request }) => {
      const path = decodeURIComponent(new URL(request.url).pathname);
      if (path.includes("/rule-cards/")) asked.push(path);
    });
    try {
      await openRuleCard();
      await card();
      expect(asked).toEqual(["/api/v1/courses/fx/rule-cards/fx:grammar:niet-geen"]);
    } finally {
      server.events.removeAllListeners();
    }
  });

  it("shows the activity's heading, then its instruction, then the status line while the card is on its way, and the instruction before the card", async () => {
    let answer: () => void = () => {};
    server.use(
      http.get(LESSON_ROUTE, () => HttpResponse.json(lessonWithRuleCardInstruction())),
      http.get(RULE_CARD_ROUTE, () => new Promise<Response>((resolve) => (answer = () => resolve(HttpResponse.json(EXAMPLE))))),
    );
    await openRuleCard();
    const status = await screen.findByText("Loading the rule card…");
    const heading = screen.getByRole("heading", { level: 3, name: "Rule card" });
    const instruction = screen.getByText("Fixture rule instruction.");
    expect(comesBefore(heading, instruction)).toBe(true);
    expect(comesBefore(instruction, status)).toBe(true);
    answer();
    expect(comesBefore(screen.getByText("Fixture rule instruction."), await card())).toBe(true);
  });

  it("opens at the depth from the learner's course, full in the contract's example, with the sections at that depth", async () => {
    await openRuleCard();
    const region = await card();
    expect(within(region).getByRole("radio", { name: "Full" })).toBeChecked();
    expect(within(region).getByText("Fixture list in the target language.")).toBeInTheDocument();
    expect(within(region).queryByText(/Fixture explanation with/)).not.toBeInTheDocument();
    await expectNoAxeViolations(document.body);
  });

  it("opens at another depth when the learner's course has it", async () => {
    server.use(http.get(RULE_CARD_ROUTE, () => HttpResponse.json({ ...EXAMPLE, defaultDepth: "short" })));
    await openRuleCard();
    const region = await card();
    expect(within(region).getByRole("radio", { name: "Short" })).toBeChecked();
    expect(within(region).getByText("emphasis").tagName).toBe("STRONG");
  });

  it("changes the depth with the keyboard, without another request", async () => {
    let requests = 0;
    server.use(
      http.get(RULE_CARD_ROUTE, () => {
        requests += 1;
        return HttpResponse.json(EXAMPLE);
      }),
    );
    const user = await openRuleCard();
    const region = await card();
    within(region).getByRole("radio", { name: "Full" }).focus();
    await user.keyboard("{ArrowUp}");
    expect(within(region).getByRole("radio", { name: "Short" })).toBeChecked();
    expect(within(region).getByRole("radio", { name: "Short" })).toHaveFocus();
    expect(within(region).getByText(/Fixture explanation with/)).toBeInTheDocument();
    expect(within(region).queryByText("Fixture list in the target language.")).not.toBeInTheDocument();
    expect(requests).toBe(1);
  });

  it("shows the examples of the rules with their focus marked and their English behind an EN mark", async () => {
    const user = await openRuleCard();
    const region = await card();
    const examples = within(region).getByRole("list", { name: "Examples" });
    expect(examples.querySelector("mark")).toHaveTextContent("example");
    expect(within(examples).getByText("Worked example")).toBeInTheDocument();
    await user.click(within(examples).getByRole("button", { name: "EN, English for: Fixture example." }));
    expect(within(examples).getByText("Fixture example in English.")).toBeInTheDocument();
  });

  it("does not show the Markdown fields, which are deprecated", async () => {
    server.use(
      http.get(RULE_CARD_ROUTE, () =>
        HttpResponse.json({
          ...EXAMPLE,
          explanations: [{ depth: "full", section: "concept", bodyEnMd: "Markdown **only**", bodyTlMd: null, bodyEnHtml: "<p>From the HTML.</p>", bodyTlHtml: null }],
        }),
      ),
    );
    await openRuleCard();
    const region = await card();
    expect(within(region).getByText("From the HTML.")).toBeInTheDocument();
    expect(region.textContent).not.toContain("Markdown");
  });

  it("says that the card is loading while it is on its way", async () => {
    let answer: () => void = () => {};
    server.use(http.get(RULE_CARD_ROUTE, () => new Promise<Response>((resolve) => (answer = () => resolve(HttpResponse.json(EXAMPLE))))));
    await openRuleCard();
    expect(await screen.findByText("Loading the rule card…")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Rule card" })).toBeInTheDocument();
    answer();
    await card();
    expect(screen.queryByText("Loading the rule card…")).not.toBeInTheDocument();
  });

  it.each([[404], [500]])("says that the card could not be loaded when the server answers %i, and the learner can go on", async (status) => {
    server.use(http.get(RULE_CARD_ROUTE, () => HttpResponse.json({ detail: "fixture" }, { status })));
    const user = await openRuleCard();
    expect(await screen.findByText("The rule card could not be loaded. You can go on to the next activity, or reload the page to try again.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.getByRole("progressbar", { name: "Lesson progress" })).toHaveAttribute("aria-valuetext", "Activity 3 of 6"));
  });
});
