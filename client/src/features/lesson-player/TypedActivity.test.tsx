// The typed answer in the lesson player (story E15-005). The mock lesson's run is at the activity fill-gap, which is a
// typed answer with one gap and the three rungs of the help ladder.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { AppRoot } from "../../AppRoot";
import type { AttemptResult, Help, LessonRun } from "../../api/client";
import { contract, responseExample } from "../../mocks/handlers";
import { server } from "../../mocks/server";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";

const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";
const ATTEMPTS = "*/api/v1/lesson-runs/:runUuid/attempts";
const HELP = "*/api/v1/lesson-runs/:runUuid/activities/:activityId/help/:rung";
// The mock pack's names of the first two rungs (InterfaceText in the contract). The third has its English name.
const HINT_NAME = "Fixture name one";
const STEPS_NAME = "Fixture name two";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;

/** The second example of AttemptResult in the contract is a right answer. The first, a wrong one, is the mock's answer. */
const [WRONG, RIGHT] = (contract.components?.schemas?.AttemptResult?.examples ?? []) as AttemptResult[];
const HINT = responseExample(contract.paths["/api/v1/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}"]!.get!) as Help;

const STEPS: Help = {
  slot: 0,
  rung: 2,
  content: {
    kind: "steps",
    grammarKey: "fx:grammar:niet-geen",
    rule: { key: "fx:grammar:niet-geen-rule", kind: "rule", label: { tl: "Fixture rule", en: "Fixture rule" } },
    steps: [
      {
        key: "fx:grammar:niet-geen-rule#ng-1",
        question: { en: "Fixture step question?", tl: null },
        outcomes: [
          { no: 1, answer: { en: "Fixture outcome one", tl: null } },
          { no: 2, answer: { en: "Fixture outcome two", tl: null } },
        ],
        expectedOutcomeNo: 2,
      },
    ],
  },
};

const ANSWER: Help = {
  slot: 0,
  rung: 3,
  content: { kind: "answer", answer: "fixture answer", alsoAccepted: [], note: null, grammarKey: null, ruleKey: null },
};

afterEach(() => server.events.removeAllListeners());

/** The bodies of the answers sent, and the rungs and gaps of the help asked for. */
function recordRequests() {
  const requests: { attempts: Record<string, unknown>[]; help: { rung: string; slot: string | null }[] } = { attempts: [], help: [] };
  server.events.on("request:start", async ({ request }) => {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname.endsWith("/attempts")) requests.attempts.push(await request.clone().json());
    const help = /\/help\/(\d)$/.exec(url.pathname);
    if (request.method === "GET" && help) requests.help.push({ rung: help[1]!, slot: url.searchParams.get("slot") });
  });
  return requests;
}

/** Answers each rung of the help ladder with its own content. */
function answerHelp() {
  server.use(
    http.get(HELP, ({ params }) => {
      const help = { "1": HINT, "2": STEPS, "3": ANSWER }[String(params.rung)];
      return help ? HttpResponse.json(help) : HttpResponse.json({ detail: "" }, { status: 404 });
    }),
  );
}

async function openLesson() {
  render(<AppRoot initialPath={LESSON_PATH} />);
  return screen.findByRole("textbox", { name: "Your answer" });
}

describe("the typed answer in the lesson player", () => {
  it("shows the instruction and the sentence with a field in the gap, in the course language", async () => {
    const field = await openLesson();
    expect(screen.getByRole("heading", { level: 3 })).toHaveTextContent("Typed answer");
    expect(screen.getByText("Fixture instruction.")).toBeInTheDocument();
    expect(field).toHaveAttribute("lang", FIXTURE_LANG);
    expect(field).toHaveAccessibleDescription("Fixture text before the gap … fixture text after the gap.");
    expect(screen.getByRole("button", { name: "EN, English for: Fixture text before the gap … fixture text after the gap." })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/fx:recall:/);
    await expectNoAxeViolations(document.body);
  });

  it("sends the answer to the checker when the learner presses Enter, and announces a wrong answer with its remark", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    const field = await openLesson();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Not right yet", { selector: ".verdict span" })).toBeInTheDocument();
    expect(requests.attempts).toEqual([
      {
        activityId: "fill-gap",
        attemptUuid: expect.stringMatching(UUID),
        inputMode: "typed",
        helpRung: 0,
        answers: [{ slot: 0, text: "fixture" }],
        steps: [],
        startedAt: expect.stringMatching(TIME),
        answeredAt: expect.stringMatching(TIME),
      },
    ]);
    expect(screen.getAllByText("Fixture feedback on the answer.").length).toBeGreaterThan(0);
    await expectNoAxeViolations(document.body);
  });

  it("checks again after a change, with a new answer UUID", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    const field = await openLesson();
    await user.type(field, "fixture{Enter}");
    await screen.findByText("Not right yet", { selector: ".verdict span" });
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(RIGHT)));
    await user.clear(field);
    await user.type(field, "fixture answer");
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Right", { selector: ".verdict span" })).toBeInTheDocument();
    expect(requests.attempts).toHaveLength(2);
    expect(requests.attempts[1]!.attemptUuid).not.toBe(requests.attempts[0]!.attemptUuid);
    expect(field).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: HINT_NAME })).not.toBeInTheDocument();
  });

  it("opens the rungs of the help ladder in turn, and sends the highest rung and the steps with the answer", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    answerHelp();
    const field = await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    const hint = await screen.findByRole("heading", { name: HINT_NAME });
    expect(hint).toHaveFocus();
    expect(hint).toHaveAccessibleDescription("Fixture hint.");

    await user.click(screen.getByRole("button", { name: STEPS_NAME }));
    expect(await screen.findByRole("heading", { name: STEPS_NAME })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Fixture outcome one" }));
    expect(screen.getByText(/Your choice/)).toBeInTheDocument();

    await user.type(field, "fixture{Enter}");
    await waitFor(() => expect(requests.attempts).toHaveLength(1));
    expect(requests.help).toEqual([
      { rung: "1", slot: "0" },
      { rung: "2", slot: "0" },
    ]);
    expect(requests.attempts[0]).toMatchObject({ helpRung: 2, steps: [{ stepKey: "fx:grammar:niet-geen-rule#ng-1", outcomeNo: 1 }] });

    // The steps belong to the answer they came before, so the next answer does not send them again.
    await screen.findByText("Not right yet", { selector: ".verdict span" });
    await user.type(field, "s{Enter}");
    await waitFor(() => expect(requests.attempts).toHaveLength(2));
    expect(requests.attempts[1]).toMatchObject({ helpRung: 2, steps: [] });
  });

  it("shows the answer on the last rung, and keeps the gap open so the learner types it", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    answerHelp();
    const field = await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    await user.click(await screen.findByRole("button", { name: STEPS_NAME }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    expect(await screen.findByRole("heading", { name: "Answer" })).toHaveAccessibleDescription("fixture answer");
    expect(screen.queryByRole("button", { name: "Answer" })).not.toBeInTheDocument();
    expect(field).not.toHaveAttribute("readonly");
    await user.type(field, "fixture answer{Enter}");
    await waitFor(() => expect(requests.attempts).toHaveLength(1));
    expect(requests.attempts[0]).toMatchObject({ helpRung: 3 });
  });

  it("has no link to a rule card on the last rung when the answer links to none", async () => {
    const user = userEvent.setup();
    answerHelp();
    await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    await user.click(await screen.findByRole("button", { name: STEPS_NAME }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    await screen.findByRole("heading", { name: "Answer" });
    expect(screen.queryByRole("button", { name: "Open the rule card" })).not.toBeInTheDocument();
  });

  it("opens the rule card that the answer links to in a dialog, for the lesson's course, and closes it again", async () => {
    const user = userEvent.setup();
    const asked: string[] = [];
    server.events.on("request:start", ({ request }) => {
      const path = decodeURIComponent(new URL(request.url).pathname);
      if (path.includes("/rule-cards/")) asked.push(path);
    });
    answerHelp();
    const linked: Help = { ...ANSWER, content: { ...(ANSWER.content as Extract<Help["content"], { kind: "answer" }>), grammarKey: "fx:grammar:niet-geen" } };
    // The last rung links to a rule card. The other rungs fall through to answerHelp.
    server.use(http.get(HELP, ({ params }) => (String(params.rung) === "3" ? HttpResponse.json(linked) : undefined)));
    await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    await user.click(await screen.findByRole("button", { name: STEPS_NAME }));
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

  it("says in the dialog that the learner can close it when the rule card cannot be loaded", async () => {
    const user = userEvent.setup();
    answerHelp();
    const linked: Help = { ...ANSWER, content: { ...(ANSWER.content as Extract<Help["content"], { kind: "answer" }>), grammarKey: "fx:grammar:niet-geen" } };
    server.use(
      http.get(HELP, ({ params }) => (String(params.rung) === "3" ? HttpResponse.json(linked) : undefined)),
      http.get("*/api/v1/courses/:language/rule-cards/:grammarKey", () => HttpResponse.json({ title: "Not found" }, { status: 404 })),
    );
    await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    await user.click(await screen.findByRole("button", { name: STEPS_NAME }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    await user.click(await screen.findByRole("button", { name: "Open the rule card" }));
    const dialog = await screen.findByRole("dialog", { name: "Rule card" });
    expect(await within(dialog).findByText("The rule card could not be loaded. You can close the rule card and go on with your answer.")).toBeInTheDocument();
    expect(within(dialog).queryByText(/go on to the next activity/)).not.toBeInTheDocument();
  });

  it("says when the answer could not be checked, and the learner can check it again", async () => {
    const user = userEvent.setup();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json({ detail: "" }, { status: 500 })));
    const field = await openLesson();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Your answer could not be checked. Try again in a moment.")).toBeInTheDocument();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(RIGHT)));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("Right", { selector: ".verdict span" })).toBeInTheDocument();
    expect(screen.queryByText("Your answer could not be checked. Try again in a moment.")).not.toBeInTheDocument();
  });

  it("says when a rung of the help could not be loaded, and leaves the rung closed", async () => {
    const user = userEvent.setup();
    server.use(http.get(HELP, () => HttpResponse.json({ detail: "" }, { status: 500 })));
    await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    expect(await screen.findByText("The help could not be loaded. Try again in a moment.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: HINT_NAME })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: HINT_NAME })).toBeInTheDocument();
  });

  it("shows the verdict word of an almost answer when a gap is accepted with a slip", async () => {
    const user = userEvent.setup();
    const almost: AttemptResult = { ...RIGHT!, slots: [{ slot: 0, verdict: "almost", expected: "fixture answer", expectedAudio: null }] };
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(almost)));
    const field = await openLesson();
    await user.type(field, "fixture anser{Enter}");
    expect(await screen.findByText("Right, with a small spelling mistake", { selector: ".verdict span" })).toBeInTheDocument();
    expect(screen.getByText("fixture answer", { selector: "dd span" })).toBeInTheDocument();
  });

  it("turns Continue off until the answer is right", async () => {
    const user = userEvent.setup();
    const field = await openLesson();
    const next = screen.getByRole("button", { name: "Continue" });
    expect(next).toBeDisabled();
    await user.type(field, "fixture{Enter}");
    await screen.findByText("Not right yet", { selector: ".verdict span" });
    expect(next).toBeDisabled();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(RIGHT)));
    await user.clear(field);
    await user.type(field, "fixture answer{Enter}");
    await screen.findByText("Right", { selector: ".verdict span" });
    expect(next).toBeEnabled();
  });

  it("turns Continue on after an answer that comes after the answer rung, even when it is wrong", async () => {
    const user = userEvent.setup();
    answerHelp();
    const afterAnswerRung: AttemptResult = { ...WRONG!, ladder: { rung: 3, next: null } };
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(afterAnswerRung)));
    const field = await openLesson();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    await user.click(await screen.findByRole("button", { name: STEPS_NAME }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    await screen.findByRole("heading", { name: "Answer" });
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
    await user.type(field, "fixture{Enter}");
    await screen.findByText("Not right yet", { selector: ".verdict span" });
    expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
  });

  it("has Continue on for a typed answer that the run has as done", async () => {
    const run = contract.components?.schemas?.LessonRun?.examples?.[0] as LessonRun;
    const done = { ...run, activities: run.activities.map((state) => (state.activityId === "fill-gap" ? { ...state, done: true } : state)) };
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", () => HttpResponse.json(done)));
    await openLesson();
    expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
  });

  it("says that the answer cannot be checked when the run could not be started, and sends nothing", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", () => HttpResponse.json({ detail: "" }, { status: 501 })));
    render(<AppRoot initialPath={LESSON_PATH} />);
    await user.click(await screen.findByRole("link", { name: "Practise" }));
    const field = screen.getByRole("textbox", { name: "Your answer" });
    expect(screen.queryByRole("button", { name: HINT_NAME })).not.toBeInTheDocument();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Your answer cannot be checked, because your place in the lesson is not saved. You can go on to the next activity.")).toBeInTheDocument();
    expect(requests.attempts).toEqual([]);
    expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
  });
});
