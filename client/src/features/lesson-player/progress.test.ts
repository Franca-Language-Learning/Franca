import fc from "fast-check";
import { describe, expect, it } from "vitest";
import type { Lesson, LessonRun } from "../../api/client";
import { contract, responseExample } from "../../mocks/handlers";
import { deviceKind, flatten, startIndex, stepElementKey, stepStates } from "./progress";

const LESSON = responseExample(contract.paths["/api/v1/courses/{language}/lessons/{lessonKey}"]!.get!) as Lesson;
const RUN = responseExample(contract.paths["/api/v1/courses/{language}/lessons/{lessonKey}/runs"]!.post!) as LessonRun;

const activity = (id: string): Lesson["steps"][number]["activities"][number] => ({
  id,
  type: "rule_card",
  position: 0,
  prompt: null,
  items: [],
  productionTargets: [],
  content: { kind: "rule_card", grammarKey: "fx:grammar:fixture" },
});

describe("the activities of a lesson in order", () => {
  it("lists the activities step by step, with the step of each one", () => {
    expect(flatten(LESSON).map(({ step, activity: { id } }) => `${step} ${id}`)).toEqual([
      "input listen-fixture",
      "notice rule-card",
      "practise fill-gap",
      "practise choose-sentence",
      "practise recall-word",
      "your-turn market-role-play",
    ]);
  });
});

describe("where the player opens", () => {
  const activities = flatten(LESSON);

  it("opens at the first activity when nothing is saved", () => {
    expect(startIndex(activities, null)).toBe(0);
  });

  it("opens at the run's current activity when the run is resumed", () => {
    expect(startIndex(activities, RUN)).toBe(2);
  });

  it("opens at the end when the run has every activity done", () => {
    const allDone: LessonRun = {
      ...RUN,
      currentActivityId: null,
      activities: activities.map(({ activity: { id } }) => ({ activityId: id, done: true, helpRung: 0, lastAttemptUuid: null, verdict: null })),
    };
    expect(startIndex(activities, allDone)).toBe(activities.length);
  });

  it("opens at the first activity of a new run, and when the current activity is not in this version of the lesson", () => {
    expect(startIndex(activities, { ...RUN, currentActivityId: null, activities: [] })).toBe(0);
    expect(startIndex(activities, { ...RUN, currentActivityId: "fixture-removed" })).toBe(0);
  });
});

describe("the state of each step", () => {
  const activities = flatten(LESSON);

  it("marks the step of the current activity, the steps with every activity done, and the others", () => {
    const done = new Set(["listen-fixture", "rule-card", "fill-gap"]);
    expect(stepStates(activities, 3, done)).toEqual([
      { step: "input", state: "done", firstIndex: 0 },
      { step: "notice", state: "done", firstIndex: 1 },
      { step: "practise", state: "current", firstIndex: 2 },
      { step: "your-turn", state: "to-do", firstIndex: 5 },
    ]);
  });

  it("has no current step at the end of the lesson", () => {
    const states = stepStates(activities, activities.length, new Set(["listen-fixture"]));
    expect(states.map(({ state }) => state)).toEqual(["done", "to-do", "to-do", "to-do"]);
  });

  it("has one current step at most, and a step is done only when all its activities are", () => {
    const steps = ["warm-up", "input", "notice", "practise", "your-turn", "wrap-up"] as const;
    const lessons = fc
      .array(fc.record({ step: fc.constantFrom(...steps), count: fc.integer({ min: 1, max: 4 }) }), { minLength: 1, maxLength: 6, size: "max" })
      .map((parts) => {
        const seen = new Set<string>();
        const unique = parts.filter(({ step }) => !seen.has(step) && seen.add(step));
        return flatten({
          ...LESSON,
          steps: unique.map(({ step, count }) => ({ step, activities: Array.from({ length: count }, (_, n) => activity(`${step}-${n}`)) })),
        });
      });
    fc.assert(
      fc.property(lessons, fc.nat(), fc.array(fc.boolean(), { maxLength: 24, size: "max" }), (flat, at, doneFlags) => {
        const index = at % (flat.length + 1);
        const done = new Set(flat.filter((_, n) => doneFlags[n]).map(({ activity: { id } }) => id));
        const states = stepStates(flat, index, done);
        expect(states.filter(({ state }) => state === "current").length).toBe(index < flat.length ? 1 : 0);
        for (const { step, state } of states) {
          const all = flat.filter((entry) => entry.step === step).every(({ activity: { id } }) => done.has(id));
          if (state === "done") expect(all).toBe(true);
          if (state === "to-do") expect(all).toBe(false);
        }
      }),
    );
  });
});

describe("the names of the steps", () => {
  it("are the pack's element names step_warm_up to step_wrap_up", () => {
    expect(stepElementKey("warm-up")).toBe("element.step_warm_up");
    expect(stepElementKey("your-turn")).toBe("element.step_your_turn");
  });
});

describe("the kind of device", () => {
  it("is a phone below 600 px, a tablet below 1024 px and a desktop from there", () => {
    expect([320, 599, 600, 1023, 1024, 2560].map(deviceKind)).toEqual(["phone", "phone", "tablet", "tablet", "desktop", "desktop"]);
  });
});
