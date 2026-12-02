import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, onTestFinished } from "vitest";
import { AppRoot } from "../../AppRoot";
import type { AttemptResult, InterfaceText, LessonRun } from "../../api/client";
import { contract } from "../../mocks/handlers";
import { server } from "../../mocks/server";
import { expectNoAxeViolations } from "../../testing/axe";

const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";
const NOT_BUILT = () => HttpResponse.json({ detail: "Not built yet: story E06-001" }, { status: 501 });
const DONE_ROUTE = "*/api/v1/lesson-runs/:runUuid/activities/:activityId/done";
const SAVE_FAILED = "Your place in the lesson could not be saved. You can go on, and saving is tried again when you go to the next activity.";

afterEach(() => server.events.removeAllListeners());

/** The requests that save the learner's place: the starts of runs and the activities marked done. */
function recordSaves() {
  const saves: { starts: unknown[]; done: { activityId: string; body: unknown }[] } = { starts: [], done: [] };
  server.events.on("request:start", async ({ request }) => {
    const path = decodeURIComponent(new URL(request.url).pathname);
    if (request.method === "POST" && path.endsWith("/runs")) saves.starts.push(await request.clone().json());
    const done = /\/activities\/([^/]+)\/done$/.exec(path);
    if (request.method === "PUT" && done) saves.done.push({ activityId: done[1]!, body: await request.clone().json() });
  });
  return saves;
}

async function openLesson(path = LESSON_PATH) {
  render(<AppRoot initialPath={path} />);
  await screen.findByText("Loading the lesson…");
  await waitFor(() => expect(screen.queryByText("Loading the lesson…")).not.toBeInTheDocument());
}

/**
 * The run resumes at the typed answer, and Continue is off until it is done (story E15-005). This gives a right answer
 * to it. The second example of AttemptResult in the contract is a right answer.
 */
async function answerTypedActivity(user: ReturnType<typeof userEvent.setup>) {
  const right = (contract.components?.schemas?.AttemptResult?.examples ?? [])[1] as AttemptResult;
  server.use(http.post("*/api/v1/lesson-runs/:runUuid/attempts", () => HttpResponse.json(right)));
  await user.type(screen.getByRole("textbox", { name: "Your answer" }), "fixture answer{Enter}");
  await waitFor(() => expect(screen.getByRole("button", { name: /^(Continue|Fixture verder)$/ })).toBeEnabled());
}

/** Gives a right answer to the choice, the fourth activity, which turns Continue on (story E15-006). */
async function answerChoiceActivity(user: ReturnType<typeof userEvent.setup>) {
  server.use(
    http.post("*/api/v1/lesson-runs/:runUuid/attempts", async ({ request }) => {
      const { attemptUuid } = (await request.json()) as { attemptUuid: string };
      return HttpResponse.json({
        attemptUuid,
        verdict: "correct",
        slots: [],
        choices: [
          { no: 0, correct: true, chosen: true, feedback: null },
          { no: 1, correct: false, chosen: false, feedback: null },
        ],
        steps: [],
        feedback: [],
        ladder: { rung: 0, next: null },
        scheduled: [],
      });
    }),
  );
  await user.click(screen.getByRole("radio", { name: "Fixture option one." }));
  await user.click(screen.getByRole("button", { name: "Check" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled());
}

/** Gives a right answer to the recall card, the fifth activity, which turns Continue on (story E15-007). */
async function answerRetrievalActivity(user: ReturnType<typeof userEvent.setup>) {
  const right = (contract.components?.schemas?.AttemptResult?.examples ?? [])[1] as AttemptResult;
  server.use(http.post("*/api/v1/lesson-runs/:runUuid/attempts", () => HttpResponse.json(right)));
  await user.type(screen.getByRole("textbox", { name: "The word" }), "fixture answer{Enter}");
  await waitFor(() => expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled());
}

const progress = () => screen.getByRole("progressbar", { name: "Lesson progress" });
const stepHeading = () => screen.getByRole("heading", { level: 2 });

describe("the lesson player", () => {
  it("resumes the run at its current activity, with the steps before it done", async () => {
    await openLesson();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Fixture lesson three");
    expect(stepHeading()).toHaveTextContent("Practise");
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 3 of 6");
    const nav = screen.getByRole("navigation", { name: "Steps of the lesson" });
    expect(within(nav).getAllByRole("link").map((link) => link.textContent)).toEqual(["Input (done)", "Notice (done)", "Practise", "Your turn"]);
    expect(within(nav).getByRole("link", { name: "Practise" })).toHaveAttribute("aria-current", "step");
    await expectNoAxeViolations(document.body);
  });

  it("sends the mode from the address and a run UUID made on the device when it starts the run", async () => {
    const saves = recordSaves();
    await openLesson(`${LESSON_PATH}?mode=preview`);
    await waitFor(() => expect(saves.starts).toHaveLength(1));
    expect(saves.starts[0]).toEqual({
      mode: "preview",
      runUuid: expect.stringMatching(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/),
      deviceKind: expect.stringMatching(/^(desktop|tablet|phone)$/),
      startedAt: expect.stringMatching(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/),
    });
  });

  it("starts the run without waiting for the interface text and the preferences", async () => {
    // With an anti-forgery cookie in the browser, the API client has no answers to wait for before the start.
    document.cookie = "franca_csrf=test-token; path=/";
    onTestFinished(() => {
      document.cookie = "franca_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    });
    const saves = recordSaves();
    let preferencesAnswered = false;
    server.use(
      http.get("*/api/v1/me/preferences", async () => {
        await delay(150);
        preferencesAnswered = true;
        return NOT_BUILT();
      }),
    );
    render(<AppRoot initialPath={LESSON_PATH} />);
    await waitFor(() => expect(saves.starts).toHaveLength(1));
    expect(preferencesAnswered).toBe(false);
  });

  it("marks the activity done and goes to the next one with Continue, and moves focus to the step heading", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    await openLesson();
    await answerTypedActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 4 of 6");
    expect(stepHeading()).toHaveFocus();
    await waitFor(() => expect(saves.done).toHaveLength(1));
    expect(saves.done[0]).toEqual({ activityId: "fill-gap", body: { doneAt: expect.stringMatching(/Z$/) } });
  });

  it("goes back to the previous activity, and has no way back from the first one", async () => {
    const user = userEvent.setup();
    await openLesson();
    await user.click(screen.getByRole("button", { name: "Previous activity" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 2 of 6");
    expect(stepHeading()).toHaveTextContent("Notice");
    await user.click(screen.getByRole("button", { name: "Previous activity" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
    expect(screen.queryByRole("button", { name: "Previous activity" })).not.toBeInTheDocument();
  });

  it("saves an activity once when the learner goes back to it and presses Continue again", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    await openLesson();
    await answerTypedActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await user.click(screen.getByRole("button", { name: "Previous activity" }));
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await answerChoiceActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(saves.done).toHaveLength(2));
    await delay(50);
    expect(saves.done.map((save) => save.activityId)).toEqual(["fill-gap", "choose-sentence"]);
  });

  it("saves each activity once when Continue is pressed twice in quick succession", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    await openLesson();
    await answerTypedActivity(user);
    await user.dblClick(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(saves.done.length).toBeGreaterThan(0));
    await delay(50);
    const ids = saves.done.map((save) => save.activityId);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("opens the first activity of a step chosen in the step navigation", async () => {
    const user = userEvent.setup();
    await openLesson();
    await user.click(screen.getByRole("link", { name: "Your turn" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 6 of 6");
    await user.click(screen.getByRole("link", { name: "Input (done)" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
    expect(stepHeading()).toHaveFocus();
  });

  it("shows a view for each kind of activity, a placeholder for those not built yet, and no hidden item keys", async () => {
    const user = userEvent.setup();
    await openLesson();
    await user.click(screen.getByRole("link", { name: "Input (done)" }));
    const names: string[] = [];
    for (let activity = 1; activity <= 6; activity += 1) {
      // The rule card (story E15-004, rule-card-activity.test.tsx), the typed answer (story E15-005,
      // TypedActivity.test.tsx), the choice (story E15-006, ChoiceView.test.tsx) and the retrieval card (story E15-007,
      // RetrievalActivity.test.tsx) are built. Continue is off until the typed answer, the choice and the retrieval card
      // are answered.
      if (activity === 2) {
        expect(await screen.findByRole("region", { name: /^Fixture grammar point/ })).toBeInTheDocument();
        names.push("Rule card");
      } else {
        const name = screen.getByRole("heading", { level: 3 }).textContent ?? "";
        names.push(name);
        if (name === "Typed answer") await answerTypedActivity(user);
        else if (name === "Choose the answer") await answerChoiceActivity(user);
        else if (name === "Recall the word") await answerRetrievalActivity(user);
        else expect(screen.getByText("This activity is not in Franca yet. You can go on to the next one.")).toBeInTheDocument();
      }
      expect(document.body.textContent).not.toMatch(/fx:recall:/);
      await user.click(screen.getByRole("button", { name: "Continue" }));
    }
    expect(names).toEqual(["Watch and listen", "Rule card", "Typed answer", "Choose the answer", "Recall the word", "Coming later"]);
  });

  it("shows the instruction in the course language with its EN mark", async () => {
    const user = userEvent.setup();
    await openLesson();
    expect(screen.getByText("Fixture instruction.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "EN, English for: Fixture instruction." }));
    expect(screen.getByText("Fixture instruction in English.")).toBeInTheDocument();
  });

  it("shows the end of the lesson after the last activity, with a link home and the steps to go back to", async () => {
    const user = userEvent.setup();
    await openLesson();
    await user.click(screen.getByRole("link", { name: "Your turn" }));
    await user.click(screen.getByRole("button", { name: "Continue" }));
    const end = screen.getByRole("heading", { level: 2, name: "End of the lesson" });
    expect(end).toHaveFocus();
    expect(screen.getByRole("link", { name: "Back to the home page" })).toHaveAttribute("href", "/");
    await expectNoAxeViolations(document.body);

    await user.click(screen.getByRole("link", { name: "Notice (done)" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 2 of 6");
    expect(stepHeading()).toHaveFocus();
  });

  it("stops and goes to the home page when the place in the lesson is saved", async () => {
    const user = userEvent.setup();
    await openLesson();
    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Franca" })).toBeInTheDocument();
  });
});

describe("the lesson player while saving is not available", () => {
  it("says so when the run cannot be started, and the learner can still go through the lesson from the start", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", NOT_BUILT));
    await openLesson();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Saving is not available yet in this version of Franca. You can do the lesson, but your place in it is not kept when you leave.",
    );
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 1 of 6");
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 2 of 6");
    expect(saves.done).toEqual([]);
    await expectNoAxeViolations(document.body);
  });

  it("keeps the learner's place when an activity cannot be marked done", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    server.use(http.put(DONE_ROUTE, NOT_BUILT));
    await openLesson();
    await answerTypedActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(/^Saving is not available yet/)).toBeInTheDocument();
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 4 of 6");
    await answerChoiceActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 5 of 6");
    // The route is not built, so nothing more is sent to it.
    await delay(50);
    expect(saves.done).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(screen.getByRole("alertdialog", { name: "Your place is not saved" })).toHaveTextContent("If you stop now, you go on from an earlier activity next time.");
  });

  it("says that the place could not be saved after another failure, and sends the activity again with the next one", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    let failures = 1;
    server.use(
      http.put(DONE_ROUTE, () => {
        if (failures === 0) return new HttpResponse(null, { status: 204 });
        failures -= 1;
        return HttpResponse.json({ detail: "" }, { status: 500 });
      }),
    );
    await openLesson();
    await answerTypedActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(SAVE_FAILED)).toBeInTheDocument();
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 4 of 6");

    await user.click(screen.getByRole("button", { name: "Stop" }));
    const dialog = screen.getByRole("alertdialog", { name: "Your place is not saved" });
    expect(dialog).toHaveTextContent("If you stop now, you go on from an earlier activity next time.");
    await user.click(within(dialog).getByRole("button", { name: "Go back to the lesson" }));

    await answerChoiceActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByText(SAVE_FAILED)).not.toBeInTheDocument());
    expect(saves.done.map((save) => save.activityId)).toEqual(["fill-gap", "fill-gap", "choose-sentence"]);
    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Franca" })).toBeInTheDocument();
  });

  it("tries a save again after a lost connection, with no message when it then works", async () => {
    const user = userEvent.setup();
    const saves = recordSaves();
    let lost = 1;
    server.use(
      http.put(DONE_ROUTE, () => {
        if (lost === 0) return new HttpResponse(null, { status: 204 });
        lost -= 1;
        return HttpResponse.error();
      }),
    );
    await openLesson();
    await answerTypedActivity(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(saves.done).toHaveLength(2), { timeout: 3000 });
    expect(screen.queryByText(SAVE_FAILED)).not.toBeInTheDocument();
  });

  it("says that the place is not kept when the run could not be started, and that a reload tries again", async () => {
    const user = userEvent.setup();
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", () => HttpResponse.json({ detail: "" }, { status: 500 })));
    await openLesson();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Your place in the lesson could not be saved. You can do the lesson, but your place in it is not kept when you leave. Reload the page to try again.",
    );
    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(screen.getByRole("alertdialog", { name: "Your place is not saved" })).toHaveTextContent("If you stop now, you lose your place in this lesson.");
  });

  it("asks before stopping, because the place is not kept, and goes back to the lesson or home", async () => {
    const user = userEvent.setup();
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", NOT_BUILT));
    await openLesson();
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await user.click(screen.getByRole("button", { name: "Stop" }));
    const dialog = screen.getByRole("alertdialog", { name: "Your place is not saved" });
    expect(dialog).toHaveTextContent("If you stop now, you start this lesson from the beginning next time.");
    await expectNoAxeViolations(document.body);
    await user.click(within(dialog).getByRole("button", { name: "Go back to the lesson" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 2 of 6");

    await user.click(screen.getByRole("button", { name: "Stop" }));
    await user.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Stop anyway" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Franca" })).toBeInTheDocument();
  });
});

describe("the interface text of the lesson player", () => {
  const DUTCH_NAMES: InterfaceText = {
    language: "fx",
    packVersion: "0.1.0",
    elementNames: {
      step_practise: { tl: "Fixture oefenen", en: "Practise" },
      continue: { tl: "Fixture verder", en: "Continue" },
    },
    messages: { "lesson.activity_of": "Fixture opdracht {index} van {count}" },
    glossary: [],
  };

  it("takes the names of the steps and buttons from the pack, with EN marks", async () => {
    const user = userEvent.setup();
    server.use(http.get("*/api/v1/courses/:language/interface-text", () => HttpResponse.json(DUTCH_NAMES)));
    await openLesson();
    expect(stepHeading()).toHaveTextContent("Fixture oefenen");
    expect(progress()).toHaveAttribute("aria-valuetext", "Fixture opdracht 3 van 6");
    expect(screen.getByRole("button", { name: "Fixture verder" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fixture oefenen" })).toHaveAttribute("aria-current", "step");
    const activity = screen.getByRole("region", { name: "Fixture oefenen" });
    await user.click(within(activity).getByRole("button", { name: "EN, English for: Fixture oefenen" }));
    expect(stepHeading()).toHaveTextContent("Practise");
    await expectNoAxeViolations(document.body);
  });

  it("uses the English names when the pack's interface text cannot be loaded", async () => {
    server.use(http.get("*/api/v1/courses/:language/interface-text", NOT_BUILT), http.get("*/api/v1/me/preferences", NOT_BUILT));
    await openLesson();
    expect(stepHeading()).toHaveTextContent("Practise");
    expect(screen.getByRole("button", { name: "Continue" })).toBeInTheDocument();
  });

  it("shows the English of everything when the learner's header switch is on", async () => {
    server.use(
      http.get("*/api/v1/courses/:language/interface-text", () => HttpResponse.json(DUTCH_NAMES)),
      http.get("*/api/v1/me/preferences", () =>
        HttpResponse.json({ enMarks: "everywhere", englishSwitch: true, grammarSwitch: false, timeZone: "Europe/Brussels", typoTolerance: "strict" }),
      ),
    );
    await openLesson();
    expect(stepHeading()).toHaveTextContent("Practise");
    expect(screen.getByRole("switch", { name: "English for everything" })).toBeChecked();
  });
});

describe("the lesson player with the keyboard", () => {
  it("reaches Stop, the steps, Continue and then Previous activity with Tab, and goes on with Enter", async () => {
    const user = userEvent.setup();
    // A run that has the typed answer done, so that Continue is on from the start.
    const run = contract.components?.schemas?.LessonRun?.examples?.[0] as LessonRun;
    const done = { ...run, activities: run.activities.map((state) => (state.activityId === "fill-gap" ? { ...state, done: true } : state)) };
    server.use(http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", () => HttpResponse.json(done)));
    await openLesson();
    const reached: string[] = [];
    for (let press = 0; press < 12; press += 1) {
      await user.tab();
      reached.push(document.activeElement?.getAttribute("aria-label") ?? document.activeElement?.textContent ?? "");
    }
    const order = ["Stop", "Input (done)", "Notice (done)", "Practise", "Your turn", "Continue", "Previous activity"].map((name) => reached.indexOf(name));
    expect(order).not.toContain(-1);
    expect(order).toEqual([...order].sort((a, b) => a - b));
    screen.getByRole("button", { name: "Continue" }).focus();
    await user.keyboard("{Enter}");
    expect(progress()).toHaveAttribute("aria-valuetext", "Activity 4 of 6");
    expect(stepHeading()).toHaveFocus();
  });
});

describe("a lesson that cannot be opened", () => {
  it("asks the learner to sign in when nobody is signed in", async () => {
    server.use(http.get("*/api/v1/courses/:language/lessons/:lessonKey", () => new HttpResponse(null, { status: 401 })));
    await openLesson();
    expect(screen.getByRole("heading", { level: 1, name: "Lesson" })).toBeInTheDocument();
    expect(screen.getByText("You are not signed in. Sign in, then open this lesson again.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in");
  });

  it("says that there is no such lesson", async () => {
    server.use(http.get("*/api/v1/courses/:language/lessons/:lessonKey", () => HttpResponse.json({ detail: "Not found" }, { status: 404 })));
    await openLesson();
    expect(screen.getByText("There is no such lesson in your courses. Check the address, or go back to the home page.")).toBeInTheDocument();
    await expectNoAxeViolations(document.body);
  });
});
