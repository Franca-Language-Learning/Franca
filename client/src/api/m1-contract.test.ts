// The M1 routes in the mock API made from the contract (decision record 0004). The interface lane builds the lesson
// screens against these answers before the server has the routes, so each request here is typed by the generated
// schema.d.ts and answered by the mock. A route or field that is renamed in the contract is a type error here.
import createClient from "openapi-fetch";
import { describe, expect, it } from "vitest";
import type { paths } from "./schema";

const api = createClient<paths>({ baseUrl: globalThis.location.origin, fetch: (request) => globalThis.fetch(request) });
const lesson = { language: "fx", lessonKey: "fx:lesson:a1-u05-l03" };
const run = { runUuid: "6f1c2a4e-8b3d-4c5e-9f7a-1b2c3d4e5f60" };

describe("M1 routes in the mock API", () => {
  it("gives the lesson with its steps and an activity of each kind", async () => {
    const { data } = await api.GET("/api/v1/courses/{language}/lessons/{lessonKey}", { params: { path: lesson } });
    const kinds = data?.steps.flatMap((step) => step.activities.map((activity) => activity.content.kind));
    expect(kinds).toEqual(expect.arrayContaining(["media", "rule_card", "typed", "choice", "retrieval", "later"]));
  });

  it("keeps the fields that are null in the examples", async () => {
    const { data } = await api.GET("/api/v1/courses/{language}/up-next", { params: { path: { language: "fx" } } });
    expect(data?.lesson).toHaveProperty("runUuid", null);
  });

  it("starts a run and saves an answer with the help ladder state", async () => {
    const started = await api.POST("/api/v1/courses/{language}/lessons/{lessonKey}/runs", {
      params: { path: lesson },
      body: { runUuid: run.runUuid, mode: "learn", deviceKind: "desktop", startedAt: "2026-12-01T09:00:00.000Z" },
    });
    expect(started.data?.runUuid).toBe(run.runUuid);
    const answered = await api.POST("/api/v1/lesson-runs/{runUuid}/attempts", {
      params: { path: run },
      body: {
        attemptUuid: "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
        activityId: "fill-gap",
        answers: [{ slot: 0, text: "fixture answer" }],
        inputMode: "typed",
        helpRung: 0,
        startedAt: "2026-12-01T09:07:00.000Z",
        answeredAt: "2026-12-01T09:07:12.000Z",
      },
    });
    expect(answered.data?.ladder).toEqual({ rung: 0, next: 1 });
  });

  it("gives a rung of the help ladder for a lesson activity and for a review card", async () => {
    const review = await api.GET("/api/v1/review-sessions/{sessionUuid}/cards/{cardId}/help/{rung}", {
      params: {
        path: { sessionUuid: "0b8e7d6c-5a4f-4e3d-8c2b-1a0f9e8d7c6b", cardId: 42, rung: 1 },
        query: { exerciseKey: "fx:lesson:a1-u05-l03#fill-gap" },
      },
    });
    expect(review.data?.content.kind).toBe("hint");
    const { data } = await api.GET("/api/v1/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}", {
      params: { path: { ...run, activityId: "fill-gap", rung: 1 } },
    });
    expect(data?.content.kind).toBe("hint");
  });

  it("gives the review queue and the grade of an answer", async () => {
    const queue = await api.GET("/api/v1/courses/{language}/reviews", { params: { path: { language: "fx" } } });
    expect(queue.data?.dueCount).toBeGreaterThan(0);
    const answered = await api.POST("/api/v1/review-sessions/{sessionUuid}/answers", {
      params: { path: { sessionUuid: "0b8e7d6c-5a4f-4e3d-8c2b-1a0f9e8d7c6b" } },
      body: {
        attemptUuid: "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f",
        cardId: 41,
        exerciseKey: "fx:lesson:a1-u05-l03#recall-word",
        answers: [{ slot: 0, text: "fixture word" }],
        inputMode: "typed",
        helpRung: 0,
        deviceKind: "desktop",
        startedAt: "2026-12-02T08:00:00.000Z",
        answeredAt: "2026-12-02T08:00:06.000Z",
      },
    });
    expect(answered.data).toMatchObject({ grade: 3, gradeName: "good", gradeSource: "auto" });
    expect(queue.data?.cards.map((card) => card.content.kind)).toEqual(["retrieval", "typed"]);
  });

  it("answers a change with no content as 204", async () => {
    const { response } = await api.PUT("/api/v1/lesson-runs/{runUuid}/activities/{activityId}/done", {
      params: { path: { ...run, activityId: "rule-card" } },
      body: { doneAt: "2026-12-01T09:06:00.000Z" },
    });
    expect(response.status).toBe(204);
  });
});
