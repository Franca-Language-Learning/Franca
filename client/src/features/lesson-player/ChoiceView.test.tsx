// The choice activity in the lesson page (story E15-006): the answer is checked by the server (submitAttempt), and the
// help ladder comes from getHelp as gap 0. The lesson in the mock API is the example of getLesson in the contract,
// where the fourth activity is a choice with two options and the rungs 1 and 3.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { AppRoot } from "../../AppRoot";
import type { Lesson, LessonRun } from "../../api/client";
import { contract } from "../../mocks/handlers";
import { server } from "../../mocks/server";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";

const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";
const ATTEMPTS = "*/api/v1/lesson-runs/:runUuid/attempts";
const HELP = "*/api/v1/lesson-runs/:runUuid/activities/:activityId/help/:rung";
// The names of the rungs in the example of getInterfaceText, which the mock API answers with.
const HINT = "Fixture name one";
const STEP_BY_STEP = "Fixture name two";
const LESSON = contract.components!.schemas!.Lesson!.examples![0] as Lesson;
const RUN = contract.components!.schemas!.LessonRun!.examples![0] as LessonRun;

afterEach(() => server.events.removeAllListeners());

/** The hint, or for rung 3 the answer, with the grammar point that the answer links to. */
function answerHelp(grammarKey: string | null, rung: unknown) {
  return rung === "1"
      ? { slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint for the choice.", tl: null }, stepKey: null, grammarKey: null } }
      : { slot: 0, rung: 3, content: { kind: "answer", answer: "Fixture option one.", alsoAccepted: [], note: null, grammarKey, ruleKey: null } };
}

/** The step by step rung of the choice from getHelp: one step with two outcomes, of which the first is right. */
const STEPS_HELP = {
  slot: 0,
  rung: 2,
  content: {
    kind: "steps",
    grammarKey: null,
    rule: { key: "fx:grammar:niet-geen-rule", kind: "rule", label: { en: "Fixture rule", tl: "Fixture regel" } },
    steps: [
      {
        key: "fx:grammar:niet-geen-rule#ng-1",
        question: { en: "Fixture question one?", tl: null },
        outcomes: [
          { no: 1, answer: { en: "Fixture outcome yes.", tl: null } },
          { no: 2, answer: { en: "Fixture outcome no.", tl: null } },
        ],
        expectedOutcomeNo: 1,
      },
    ],
  },
};

type Verdict = "correct" | "wrong" | "not_checked";
type ChoiceResult = { no: number; correct: boolean; chosen: boolean; feedback: { en: string; tl: string | null } | null };

/** An answer from submitAttempt for a choice. */
function attemptResult(attemptUuid: string, verdict: Verdict, choices: ChoiceResult[], rung = 0) {
  return {
    attemptUuid,
    verdict,
    slots: [],
    choices,
    steps: [],
    feedback: [],
    ladder: { rung, next: verdict !== "wrong" || rung === 3 ? null : rung < 1 ? 1 : 3 },
    scheduled: [],
  };
}

/** Answers submitAttempt with the given verdict and option results, and keeps the bodies of the requests. */
function answerAttempts(answers: ((body: Record<string, unknown>) => { verdict: Verdict; choices: ChoiceResult[] })[]) {
  const bodies: Record<string, unknown>[] = [];
  server.use(
    http.post(ATTEMPTS, async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      bodies.push(body);
      const answer = answers[bodies.length - 1]!(body);
      return HttpResponse.json(attemptResult(body.attemptUuid as string, answer.verdict, answer.choices, body.helpRung as number));
    }),
  );
  return bodies;
}

/**
 * Opens the lesson, which resumes at the typed answer, and goes on to the choice. Continue is off until the typed answer
 * is done (story E15-005), so the run has it as done.
 */
async function openChoice() {
  const user = userEvent.setup();
  const typedDone = { ...RUN, activities: RUN.activities.map((state) => (state.activityId === "fill-gap" ? { ...state, done: true } : state)) };
  server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", () => HttpResponse.json(typedDone)));
  render(<AppRoot initialPath={LESSON_PATH} />);
  await screen.findByRole("button", { name: "Continue" });
  await user.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByRole("radiogroup");
  return user;
}

const option = (name: string) => screen.getByRole("radio", { name });

describe("the choice activity in a lesson", () => {
  it("shows the options in the course language under the instruction, with the activity's heading", async () => {
    await openChoice();
    expect(screen.getByRole("heading", { level: 3, name: "Choose the answer" })).toBeInTheDocument();
    expect(screen.getByRole("radiogroup", { name: "Fixture choose the sentence that matches." })).toBeInTheDocument();
    expect(screen.getByText("Fixture option one.")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.queryByText("This activity is not in Franca yet. You can go on to the next one.")).not.toBeInTheDocument();
    await expectNoAxeViolations(document.body);
  });

  it("sends the chosen option to the server and shows the server's verdict and feedback at once", async () => {
    const bodies = answerAttempts([
      () => ({ verdict: "wrong", choices: [{ no: 1, correct: false, chosen: true, feedback: { en: "Fixture feedback on option two.", tl: null } }] }),
      () => ({
        verdict: "correct",
        choices: [
          { no: 0, correct: true, chosen: true, feedback: null },
          { no: 1, correct: false, chosen: false, feedback: { en: "Fixture feedback on option two.", tl: null } },
        ],
      }),
    ]);
    const user = await openChoice();
    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Not right yet. Change your answer and check it again, or open the help.")).toBeInTheDocument();
    expect(option("Fixture option two.")).toHaveAccessibleDescription("Not right. Fixture feedback on option two.");
    expect(bodies[0]).toEqual({
      activityId: "choose-sentence",
      attemptUuid: expect.stringMatching(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/),
      inputMode: "tapped",
      helpRung: 0,
      choices: [1],
      steps: [],
      startedAt: expect.stringMatching(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/),
      answeredAt: expect.stringMatching(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/),
    });

    // A change of answer takes the old result away, so that it is not read as the result of the new answer.
    await user.click(option("Fixture option one."));
    expect(screen.queryByText(/^Not right yet/)).not.toBeInTheDocument();
    expect(option("Fixture option two.")).not.toHaveAccessibleDescription();
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Right")).toBeInTheDocument();
    expect(bodies[1]).toMatchObject({ choices: [0], helpRung: 0 });
    expect(bodies[1]!.attemptUuid).not.toBe(bodies[0]!.attemptUuid);
    expect(option("Fixture option one.")).toHaveAccessibleDescription("Right answer");
    expect(option("Fixture option one.")).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Check" })).not.toBeInTheDocument();
    await expectNoAxeViolations(document.body);
  });

  it("takes the verdict from the server, because the lesson does not say which option is right", async () => {
    const choice = LESSON.steps.flatMap((step) => step.activities).find((activity) => activity.id === "choose-sentence")!;
    expect(JSON.stringify(choice.content)).not.toMatch(/correct/);
    answerAttempts([() => ({ verdict: "correct", choices: [{ no: 0, correct: false, chosen: false, feedback: null }, { no: 1, correct: true, chosen: true, feedback: null }] })]);
    const user = await openChoice();
    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Right")).toBeInTheDocument();
    expect(option("Fixture option two.")).toHaveAccessibleDescription("Right answer");
  });

  it("is answered with the keyboard alone", async () => {
    answerAttempts([() => ({ verdict: "correct", choices: [{ no: 0, correct: true, chosen: true, feedback: null }, { no: 1, correct: false, chosen: false, feedback: null }] })]);
    const user = await openChoice();
    for (let press = 0; press < 20 && document.activeElement?.getAttribute("type") !== "radio"; press += 1) await user.tab();
    expect(option("Fixture option one.")).toHaveFocus();
    await user.keyboard(" ");
    await user.tab();
    expect(screen.getByRole("button", { name: "Check" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(await screen.findByText("Right")).toBeInTheDocument();
  });
});

describe("the help ladder of the choice activity", () => {
  it("opens the hint and then the answer from getHelp as gap 0, and sends the highest rung with the answer", async () => {
    const asked: string[] = [];
    server.use(
      http.get(HELP, ({ request, params }) => {
        asked.push(`${String(params.activityId)} ${String(params.rung)} ${new URL(request.url).searchParams.get("slot")}`);
        if (params.rung === "1") return HttpResponse.json({ slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint for the choice.", tl: null }, stepKey: null, grammarKey: null } });
        return HttpResponse.json({
          slot: 0,
          rung: 3,
          content: { kind: "answer", answer: "Fixture option one.", alsoAccepted: [], note: { en: "Fixture note on the choice.", tl: null }, grammarKey: null, ruleKey: null },
        });
      }),
    );
    const bodies = answerAttempts([
      () => ({ verdict: "wrong", choices: [{ no: 0, correct: true, chosen: false, feedback: null }, { no: 1, correct: false, chosen: true, feedback: null }] }),
    ]);
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: HINT }));
    const hint = await screen.findByRole("heading", { name: HINT });
    expect(hint).toHaveFocus();
    expect(hint).toHaveAccessibleDescription("Fixture hint for the choice.");
    await user.click(screen.getByRole("button", { name: "Answer" }));
    expect(await screen.findByText("Fixture note on the choice.")).toBeInTheDocument();
    expect(asked).toEqual(["choose-sentence 1 0", "choose-sentence 3 0"]);

    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Not right. The right answer is marked.")).toBeInTheDocument();
    expect(bodies[0]).toMatchObject({ helpRung: 3, choices: [1] });
    expect(option("Fixture option one.")).toHaveAccessibleDescription("Right answer");
  });

  it("sends the outcomes chosen in step by step with the answer", async () => {
    const withSteps = structuredClone(LESSON);
    const choice = withSteps.steps.flatMap((step) => step.activities).find((activity) => activity.id === "choose-sentence")!;
    if (choice.content.kind === "choice") choice.content.rungs = [1, 2, 3];
    server.use(
      http.get("*/api/v1/courses/:language/lessons/:lessonKey", () => HttpResponse.json(withSteps)),
      http.get(HELP, ({ params }) =>
        params.rung === "1"
          ? HttpResponse.json({ slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint for the choice.", tl: null }, stepKey: null, grammarKey: null } })
          : HttpResponse.json({
              slot: 0,
              rung: 2,
              content: {
                kind: "steps",
                grammarKey: null,
                rule: { key: "fx:grammar:niet-geen-rule", kind: "rule", label: { en: "Fixture rule", tl: "Fixture regel" } },
                steps: [
                  {
                    key: "fx:grammar:niet-geen-rule#ng-1",
                    question: { en: "Fixture question one?", tl: null },
                    outcomes: [
                      { no: 1, answer: { en: "Fixture outcome yes.", tl: null } },
                      { no: 2, answer: { en: "Fixture outcome no.", tl: null } },
                    ],
                    expectedOutcomeNo: 1,
                  },
                ],
              },
            }),
      ),
    );
    const bodies = answerAttempts([() => ({ verdict: "correct", choices: [{ no: 0, correct: true, chosen: true, feedback: null }, { no: 1, correct: false, chosen: false, feedback: null }] })]);
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: HINT }));
    await user.click(await screen.findByRole("button", { name: STEP_BY_STEP }));
    await user.click(await screen.findByRole("button", { name: "Fixture outcome no." }));
    // A wrong choice is named at once, with the right one.
    expect(screen.getByText("Your choice")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Fixture outcome yes." })).not.toBeInTheDocument();
    await user.click(option("Fixture option one."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Right")).toBeInTheDocument();
    expect(bodies[0]).toMatchObject({ helpRung: 2, steps: [{ stepKey: "fx:grammar:niet-geen-rule#ng-1", outcomeNo: 2 }] });
  });

  it("sends the step answers with the answer they came before, and not again with the next one", async () => {
    const withSteps = structuredClone(LESSON);
    const choice = withSteps.steps.flatMap((step) => step.activities).find((activity) => activity.id === "choose-sentence")!;
    if (choice.content.kind === "choice") choice.content.rungs = [2, 3];
    server.use(
      http.get("*/api/v1/courses/:language/lessons/:lessonKey", () => HttpResponse.json(withSteps)),
      http.get(HELP, () => HttpResponse.json(STEPS_HELP)),
    );
    const wrong = () => ({ verdict: "wrong" as const, choices: [{ no: 1, correct: false, chosen: true, feedback: null }] });
    const bodies = answerAttempts([wrong, wrong]);
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: STEP_BY_STEP }));
    await user.click(await screen.findByRole("button", { name: "Fixture outcome yes." }));
    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    await screen.findByText(/^Not right yet/);
    await user.click(option("Fixture option one."));
    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[0]).toMatchObject({ helpRung: 2, steps: [{ stepKey: "fx:grammar:niet-geen-rule#ng-1", outcomeNo: 1 }] });
    expect(bodies[1]).toMatchObject({ helpRung: 2, steps: [] });
  });

  it("asks for a rung once when its button is pressed again while the rung is loading", async () => {
    const asked: string[] = [];
    server.use(
      http.get(HELP, async ({ params }) => {
        asked.push(String(params.rung));
        await delay(50);
        return HttpResponse.json({ slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint for the choice.", tl: null }, stepKey: null, grammarKey: null } });
      }),
    );
    const user = await openChoice();
    await user.dblClick(screen.getByRole("button", { name: HINT }));
    await screen.findByRole("heading", { name: HINT });
    expect(asked).toEqual(["1"]);
  });

  it("offers no more help once the answer is right", async () => {
    answerAttempts([() => ({ verdict: "correct", choices: [{ no: 0, correct: true, chosen: true, feedback: null }, { no: 1, correct: false, chosen: false, feedback: null }] })]);
    const user = await openChoice();
    expect(screen.getByRole("button", { name: HINT })).toBeInTheDocument();
    await user.click(option("Fixture option one."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    await screen.findByText("Right");
    expect(screen.queryByRole("button", { name: HINT })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Answer" })).not.toBeInTheDocument();
  });

  it("opens the rule card that the answer links to in a dialog, and closes it again", async () => {
    const asked: string[] = [];
    server.events.on("request:start", ({ request }) => {
      const path = decodeURIComponent(new URL(request.url).pathname);
      if (path.includes("/rule-cards/")) asked.push(path);
    });
    server.use(http.get(HELP, ({ params }) => HttpResponse.json(answerHelp("fx:grammar:niet-geen", params.rung))));
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: HINT }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    const link = await screen.findByRole("button", { name: "Open the rule card" });
    await user.click(link);
    const dialog = await screen.findByRole("dialog", { name: "Rule card" });
    expect(await within(dialog).findByRole("region", { name: /^Fixture grammar point/ })).toBeInTheDocument();
    expect(asked).toEqual(["/api/v1/courses/fx/rule-cards/fx:grammar:niet-geen"]);
    await expectNoAxeViolations(document.body);
    await user.click(within(dialog).getByRole("button", { name: "Close the rule card" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(link).toHaveFocus();
  });

  it("has no link to a rule card when the answer links to none", async () => {
    server.use(http.get(HELP, ({ params }) => HttpResponse.json(answerHelp(null, params.rung))));
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: HINT }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    await screen.findByRole("heading", { name: "Answer" });
    expect(screen.queryByRole("button", { name: "Open the rule card" })).not.toBeInTheDocument();
  });

  it("says so when a rung of help cannot be loaded", async () => {
    server.use(http.get(HELP, () => HttpResponse.json({ detail: "" }, { status: 500 })));
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: HINT }));
    expect(await screen.findByText("The help could not be loaded. Try again in a moment.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: HINT })).toBeInTheDocument();
  });
});

describe("Continue at the choice activity", () => {
  const continueButton = () => screen.getByRole("button", { name: "Continue" });

  it("is off until the answer is right", async () => {
    answerAttempts([
      () => ({ verdict: "wrong", choices: [{ no: 1, correct: false, chosen: true, feedback: null }] }),
      () => ({ verdict: "correct", choices: [{ no: 0, correct: true, chosen: true, feedback: null }, { no: 1, correct: false, chosen: false, feedback: null }] }),
    ]);
    const user = await openChoice();
    expect(continueButton()).toBeDisabled();
    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    await screen.findByText(/^Not right yet/);
    expect(continueButton()).toBeDisabled();
    await user.click(option("Fixture option one."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    await screen.findByText("Right");
    expect(continueButton()).toBeEnabled();
  });

  it("is on after an answer that comes after the answer rung, even when it is wrong", async () => {
    server.use(
      http.get(HELP, ({ params }) =>
        params.rung === "1"
          ? HttpResponse.json({ slot: 0, rung: 1, content: { kind: "hint", text: { en: "Fixture hint for the choice.", tl: null }, stepKey: null, grammarKey: null } })
          : HttpResponse.json({ slot: 0, rung: 3, content: { kind: "answer", answer: "Fixture option one.", alsoAccepted: [], note: null, grammarKey: null, ruleKey: null } }),
      ),
    );
    answerAttempts([() => ({ verdict: "wrong", choices: [{ no: 0, correct: true, chosen: false, feedback: null }, { no: 1, correct: false, chosen: true, feedback: null }] })]);
    const user = await openChoice();
    await user.click(screen.getByRole("button", { name: HINT }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    await screen.findByRole("heading", { name: "Answer" });
    expect(continueButton()).toBeDisabled();
    await user.click(option("Fixture option two."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    await screen.findByText("Not right. The right answer is marked.");
    expect(continueButton()).toBeEnabled();
  });

  it("is on when the activity is not checked, and the learner is told that the answer is saved", async () => {
    answerAttempts([() => ({ verdict: "not_checked", choices: [{ no: 0, correct: false, chosen: true, feedback: null }] })]);
    const user = await openChoice();
    await user.click(option("Fixture option one."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Your answer is saved. Answers to this activity are not checked.")).toBeInTheDocument();
    expect(continueButton()).toBeEnabled();
  });
});

describe("the choice activity when the answer cannot be checked", () => {
  it("says that the answer cannot be checked when there is no run, and sends nothing", async () => {
    const sent: string[] = [];
    server.events.on("request:start", ({ request }) => {
      if (request.method === "POST" && request.url.includes("/attempts")) sent.push(request.url);
    });
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", () => HttpResponse.json({ detail: "Not built yet" }, { status: 501 })));
    const user = userEvent.setup();
    render(<AppRoot initialPath={LESSON_PATH} />);
    await user.click(await screen.findByRole("link", { name: "Practise" }));
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await user.click(await screen.findByRole("radio", { name: "Fixture option one." }));
    // The help comes from the run as well, so there is none.
    expect(screen.queryByRole("button", { name: HINT })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Your answer cannot be checked, because your place in the lesson is not saved. You can go on to the next activity.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
    await delay(20);
    expect(sent).toEqual([]);
  });

  it("says that the answer could not be checked after a failure, and checks it again when asked", async () => {
    let failures = 1;
    server.use(
      http.post(ATTEMPTS, async ({ request }) => {
        const body = (await request.json()) as { attemptUuid: string };
        if (failures-- > 0) return HttpResponse.json({ detail: "" }, { status: 500 });
        return HttpResponse.json(attemptResult(body.attemptUuid, "correct", [{ no: 0, correct: true, chosen: true, feedback: null }, { no: 1, correct: false, chosen: false, feedback: null }]));
      }),
    );
    const user = await openChoice();
    await user.click(option("Fixture option one."));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Your answer could not be checked. Try again in a moment.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Right")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Your answer could not be checked. Try again in a moment.")).not.toBeInTheDocument());
  });
});
