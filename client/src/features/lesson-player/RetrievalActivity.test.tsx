// The retrieval card in the lesson player (story E15-007). The run in these tests is at the activity recall-word of
// the contract's lesson, a recall card with an English cue, a picture, no recording, and the rungs hint and answer.
// The word is not in the lesson (decision record 0010): it comes back in the result of the answer.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoot } from "../../AppRoot";
import type { AttemptResult, Help, Lesson, LessonActivity, LessonRun } from "../../api/client";
import { contract, responseExample } from "../../mocks/handlers";
import { server } from "../../mocks/server";
import { expectNoAxeViolations } from "../../testing/axe";
import { FIXTURE_LANG } from "../../testing/fixture-language";

const LESSON_PATH = "/courses/fx/lessons/fx:lesson:a1-u05-l03";
const LESSON_ROUTE = "*/api/v1/courses/:language/lessons/:lessonKey";
const RUNS = "*/api/v1/courses/:language/lessons/:lessonKey/runs";
const ATTEMPTS = "*/api/v1/lesson-runs/:runUuid/attempts";
const HELP = "*/api/v1/lesson-runs/:runUuid/activities/:activityId/help/:rung";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
// The mock pack's name of the first rung (InterfaceText in the contract). The answer rung has its English name.
const HINT_NAME = "Fixture name one";

const LESSON = responseExample(contract.paths["/api/v1/courses/{language}/lessons/{lessonKey}"]!.get!) as Lesson;
const RUN = contract.components?.schemas?.LessonRun?.examples?.[0] as LessonRun;
/** The second example of AttemptResult in the contract is a right answer to the recall card, and the first a wrong one. */
const [WRONG, RIGHT] = (contract.components?.schemas?.AttemptResult?.examples ?? []) as AttemptResult[];
const ANSWER: Help = {
  slot: 0,
  rung: 3,
  content: { kind: "answer", answer: "fixture answer", alsoAccepted: [], note: null, grammarKey: null, ruleKey: null },
};

/** A recording as the API gives one. The contract's examples and the fixture pack have no recording of a word. */
function recording(name: string) {
  return {
    sha256: name.repeat(64).slice(0, 64),
    mime: "audio/ogg",
    url: `/api/v1/media/${name.repeat(64).slice(0, 64)}?expires=1764583200&signature=fixture`,
    expiresAt: "2026-12-01T10:00:00.000Z",
    durationMs: 900,
    width: null,
    height: null,
    alt: null,
    speaker: null,
  };
}

/** The right answer of the contract, with the recording of the word that comes with it on a recall card. */
const RIGHT_WITH_AUDIO: AttemptResult = { ...RIGHT!, slots: RIGHT!.slots.map((slot) => ({ ...slot, expectedAudio: recording("a") })) };

afterEach(() => {
  server.events.removeAllListeners();
  vi.restoreAllMocks();
});

/** The contract's lesson with its recall card changed. */
function lessonWithCard(change: (activity: LessonActivity) => LessonActivity): Lesson {
  return {
    ...LESSON,
    steps: LESSON.steps.map((step) => ({
      ...step,
      activities: step.activities.map((activity) => (activity.content.kind === "retrieval" ? change(activity) : activity)),
    })),
  };
}

/** The contract's lesson with another description of the recall card's picture. */
function lessonWithPictureDescription(alt: { tl: string | null; en: string | null }): Lesson {
  return lessonWithCard((activity) => {
    const content = activity.content as Extract<LessonActivity["content"], { kind: "retrieval" }>;
    return { ...activity, content: { ...content, picture: { ...content.picture!, alt } } };
  });
}

/** The bodies of the answers sent, and the rungs and gaps of the help asked for. */
function recordRequests() {
  const requests: { attempts: Record<string, unknown>[]; help: { rung: string; slot: string | null }[]; done: string[] } = { attempts: [], help: [], done: [] };
  server.events.on("request:start", async ({ request }) => {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname.endsWith("/attempts")) requests.attempts.push(await request.clone().json());
    const help = /\/help\/(\d)$/.exec(url.pathname);
    if (request.method === "GET" && help) requests.help.push({ rung: help[1]!, slot: url.searchParams.get("slot") });
    const done = /\/activities\/([^/]+)\/done$/.exec(decodeURIComponent(url.pathname));
    if (request.method === "PUT" && done) requests.done.push(done[1]!);
  });
  return requests;
}

/** Opens the lesson with the run at the recall card, and waits for its field. */
async function openCard(name = "The word") {
  server.use(http.post(RUNS, () => HttpResponse.json({ ...RUN, currentActivityId: "recall-word" })));
  render(<AppRoot initialPath={LESSON_PATH} />);
  return screen.findByRole("textbox", { name });
}

const continueButton = () => screen.getByRole("button", { name: "Continue" });

describe("the retrieval card in the lesson player", () => {
  it("shows the heading, the picture, the English cue and a field for the word, with no opaque key in the page", async () => {
    const field = await openCard();
    expect(screen.getByRole("heading", { level: 3 })).toHaveTextContent("Recall the word");
    const picture = screen.getByRole("img", { name: "Fixture picture description" });
    expect(picture).toHaveAttribute("src", expect.stringMatching(/^\/api\/v1\/media\//));
    // The description of a recall card's picture is in English alone, so it is read as English.
    expect(picture).toHaveAttribute("lang", "en");
    expect(screen.getByText("Fixture gloss")).toHaveAttribute("lang", "en");
    expect(field).toHaveAttribute("lang", FIXTURE_LANG);
    expect(field).toHaveAccessibleDescription("Fixture gloss");
    expect(document.body.innerHTML).not.toMatch(/fx:recall:/);
    await expectNoAxeViolations(document.body);
  });

  it("passes the picture's description from the API unchanged, with the course-language text as its name", async () => {
    server.use(http.get(LESSON_ROUTE, () => HttpResponse.json(lessonWithPictureDescription({ tl: "Fixture beschrijving", en: "Fixture picture description" }))));
    await openCard();
    expect(screen.getByRole("img", { name: "Fixture beschrijving" })).toHaveAttribute("lang", FIXTURE_LANG);
    await expectNoAxeViolations(document.body);
  });

  it("describes the picture in the course language when the API has no English description", async () => {
    server.use(http.get(LESSON_ROUTE, () => HttpResponse.json(lessonWithPictureDescription({ tl: "Fixture beschrijving", en: null }))));
    await openCard();
    expect(screen.getByRole("img", { name: "Fixture beschrijving" })).toHaveAttribute("lang", FIXTURE_LANG);
  });

  it("shows the card's instruction under the heading when it has one", async () => {
    server.use(http.get(LESSON_ROUTE, () => HttpResponse.json(lessonWithCard((activity) => ({ ...activity, prompt: { tl: "Fixture opdracht.", en: "Fixture instruction for the card." } })))));
    await openCard();
    expect(screen.getByText("Fixture opdracht.")).toHaveAttribute("lang", FIXTURE_LANG);
  });

  it("has Continue off until the word is recalled, and sends a typed answer for gap 0 with the times", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    const field = await openCard();
    expect(continueButton()).toBeDisabled();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Not right yet", { selector: ".verdict span" })).toBeInTheDocument();
    expect(requests.attempts).toEqual([
      {
        activityId: "recall-word",
        attemptUuid: expect.stringMatching(UUID),
        inputMode: "typed",
        helpRung: 0,
        answers: [{ slot: 0, text: "fixture" }],
        steps: [],
        startedAt: expect.stringMatching(TIME),
        answeredAt: expect.stringMatching(TIME),
      },
    ]);
    // The mock's answer is the contract's wrong one, which has no word in it.
    expect(screen.queryByRole("group", { name: "The word" })).not.toBeInTheDocument();
    expect(field).not.toHaveAttribute("readonly");
    expect(continueButton()).toBeDisabled();
  });

  it("reveals the word from the result of a right answer, announces it, and turns Continue on", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(RIGHT)));
    const field = await openCard();
    await user.type(field, "fixture answer{Enter}");
    expect(await screen.findByText("fixture answer", { selector: "dd span" })).toHaveAttribute("lang", FIXTURE_LANG);
    expect(screen.getByText("Right", { selector: ".verdict span" })).toBeInTheDocument();
    expect(screen.getAllByRole("status").some((status) => status.textContent === "Right. The word: fixture answer")).toBe(true);
    expect(field).toHaveAttribute("readonly");
    // The contract's result has no recording, so there is nothing to listen to.
    expect(screen.queryByRole("button", { name: "Listen to the word" })).not.toBeInTheDocument();
    expect(continueButton()).toBeEnabled();
    await expectNoAxeViolations(document.body);
    await user.click(continueButton());
    await waitFor(() => expect(requests.done).toEqual(["recall-word"]));
  });

  it("plays the recording that comes with the word in the result of the answer", async () => {
    const user = userEvent.setup();
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(RIGHT_WITH_AUDIO)));
    const field = await openCard();
    await user.type(field, "fixture answer{Enter}");
    await user.click(await screen.findByRole("button", { name: "Listen to the word" }));
    expect(document.querySelector("audio")).toHaveAttribute("src", recording("a").url);
    expect(play).toHaveBeenCalledTimes(1);
    await expectNoAxeViolations(document.body);
  });

  it("does not send an answer again while one is being checked", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    let answer: () => void = () => {};
    server.use(http.post(ATTEMPTS, () => new Promise<Response>((resolve) => (answer = () => resolve(HttpResponse.json(RIGHT))))));
    const field = await openCard();
    await user.type(field, "fixture answer{Enter}");
    await waitFor(() => expect(requests.attempts).toHaveLength(1));
    await user.type(field, "{Enter}");
    await user.click(screen.getByRole("button", { name: "Check" }));
    answer();
    await screen.findByText("fixture answer", { selector: "dd span" });
    expect(requests.attempts).toHaveLength(1);
  });

  it("opens the hint and the answer for gap 0, then reveals the word after the answer rung, even when the answer is wrong", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    server.use(
      http.get(HELP, ({ params }) => (params.rung === "3" ? HttpResponse.json(ANSWER) : HttpResponse.json(responseExample(contract.paths["/api/v1/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}"]!.get!) as Help))),
      http.post(ATTEMPTS, () => HttpResponse.json({ ...WRONG!, feedback: [], ladder: { rung: 3, next: null }, slots: [{ slot: 0, verdict: "wrong", expected: "fixture answer", expectedAudio: recording("b") }] })),
    );
    const field = await openCard();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    await user.click(await screen.findByRole("button", { name: "Answer" }));
    expect(await screen.findByRole("heading", { name: "Answer" })).toHaveAccessibleDescription("fixture answer");
    expect(requests.help).toEqual([
      { rung: "1", slot: "0" },
      { rung: "3", slot: "0" },
    ]);
    await user.type(field, "fixture anser{Enter}");
    expect(await screen.findByText("fixture answer", { selector: "dd span" })).toBeInTheDocument();
    expect(requests.attempts[0]).toMatchObject({ helpRung: 3 });
    expect(screen.getByText("Not right yet", { selector: ".verdict span" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Listen to the word" })).toBeInTheDocument();
    expect(continueButton()).toBeEnabled();
  });

  it("reveals the meaning of a recognition card with the card's own recording", async () => {
    const user = userEvent.setup();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    server.use(
      http.get(LESSON_ROUTE, () =>
        HttpResponse.json(
          lessonWithCard((activity) => ({
            ...activity,
            content: { ...(activity.content as Extract<LessonActivity["content"], { kind: "retrieval" }>), direction: "recognise", cue: { tl: "fixturewoord", en: null }, audio: recording("c") },
          })),
        ),
      ),
      http.post(ATTEMPTS, () => HttpResponse.json({ ...RIGHT!, slots: [{ slot: 0, verdict: "correct", expected: "fixture meaning", expectedAudio: null }] })),
    );
    const field = await openCard("The meaning in English");
    expect(screen.getByText("fixturewoord")).toHaveAttribute("lang", FIXTURE_LANG);
    expect(field).toHaveAttribute("lang", "en");
    expect(screen.queryByRole("button", { name: "Listen to the word" })).not.toBeInTheDocument();
    await user.type(field, "fixture meaning{Enter}");
    expect(await screen.findByText("fixture meaning", { selector: "dd span" })).toHaveAttribute("lang", "en");
    await user.click(screen.getByRole("button", { name: "Listen to the word" }));
    expect(document.querySelector("audio")).toHaveAttribute("src", recording("c").url);
  });

  it("says that the answer is saved when the server does not check it, and turns Continue on", async () => {
    const user = userEvent.setup();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json({ ...RIGHT!, verdict: "not_checked", ladder: { rung: 0, next: null }, slots: [{ slot: 0, verdict: "not_checked", expected: null, expectedAudio: null }] })));
    const field = await openCard();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Your answer is saved. Answers to this activity are not checked.")).toBeInTheDocument();
    expect(continueButton()).toBeEnabled();
  });

  it("says when the answer could not be checked, and the learner can check it again", async () => {
    const user = userEvent.setup();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json({ detail: "" }, { status: 500 }), { once: true }));
    const field = await openCard();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Your answer could not be checked. Try again in a moment.")).toBeInTheDocument();
    server.use(http.post(ATTEMPTS, () => HttpResponse.json(RIGHT)));
    await user.click(screen.getByRole("button", { name: "Check" }));
    expect(await screen.findByText("fixture answer", { selector: "dd span" })).toBeInTheDocument();
    expect(screen.queryByText("Your answer could not be checked. Try again in a moment.")).not.toBeInTheDocument();
  });

  it("says when a rung of the help could not be loaded", async () => {
    const user = userEvent.setup();
    server.use(http.get(HELP, () => HttpResponse.json({ detail: "" }, { status: 500 })));
    await openCard();
    await user.click(screen.getByRole("button", { name: HINT_NAME }));
    expect(await screen.findByText("The help could not be loaded. Try again in a moment.")).toBeInTheDocument();
  });

  it("has Continue on for a recall card that the run has as done", async () => {
    const done = { ...RUN, currentActivityId: "recall-word", activities: [...RUN.activities, { activityId: "recall-word", done: true, helpRung: 0, lastAttemptUuid: null, verdict: null }] };
    server.use(http.post(RUNS, () => HttpResponse.json(done)));
    render(<AppRoot initialPath={LESSON_PATH} />);
    await screen.findByRole("textbox", { name: "The word" });
    expect(continueButton()).toBeEnabled();
  });

  it("says that the answer cannot be checked when the run could not be started, offers no help, and sends nothing", async () => {
    const user = userEvent.setup();
    const requests = recordRequests();
    server.use(http.post(RUNS, () => HttpResponse.json({ detail: "" }, { status: 501 })));
    render(<AppRoot initialPath={LESSON_PATH} />);
    await user.click(await screen.findByRole("link", { name: "Practise" }));
    await user.click(continueButton());
    await user.click(continueButton());
    const field = screen.getByRole("textbox", { name: "The word" });
    expect(screen.queryByRole("button", { name: HINT_NAME })).not.toBeInTheDocument();
    await user.type(field, "fixture{Enter}");
    expect(await screen.findByText("Your answer cannot be checked, because your place in the lesson is not saved. You can go on to the next activity.")).toBeInTheDocument();
    expect(requests.attempts).toEqual([]);
    expect(continueButton()).toBeEnabled();
  });
});
