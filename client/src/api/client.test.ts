import fc from "fast-check";
import { delay, http, HttpResponse } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { server } from "../mocks/server";
import { ApiError, cookieValue, getHealth, getMe, getPreferences, isNotSignedIn, needsRecentSignIn, type LessonRunStart, signOut, startLessonRun } from "./client";

// A cookie value is made of the characters that RFC 6265 allows (cookie-octet), which include "=".
const cookieOctet = fc.constantFrom(
  ...Array.from({ length: 0x7e - 0x21 + 1 }, (_, i) => String.fromCharCode(0x21 + i)).filter((character) => !'",;\\'.includes(character)),
);
const cookieValueText = fc.string({ unit: cookieOctet, minLength: 1, maxLength: 40, size: "max" });

describe("API client", () => {
  it("reads the health response as described in the contract", async () => {
    server.use(http.get("*/api/v1/health", () => HttpResponse.json({ status: "ok", version: "0.1.0" })));
    await expect(getHealth()).resolves.toEqual({ status: "ok", version: "0.1.0" });
  });

  it("gets a response from the mock API made from the contract", async () => {
    const health = await getHealth();
    expect(typeof health.status).toBe("string");
    expect(typeof health.version).toBe("string");
  });

  it("throws when the server answers with an error", async () => {
    server.use(http.get("*/api/v1/health", () => new HttpResponse(null, { status: 503 })));
    await expect(getHealth()).rejects.toThrow("503");
  });

  it("throws an ApiError with the status for each call, including the health check and the signed-in learner", async () => {
    server.use(
      http.get("*/api/v1/health", () => HttpResponse.json({ detail: "The database is busy. Please try again." }, { status: 503 })),
      http.get("*/api/v1/me", () => HttpResponse.json({ detail: "The database is busy. Please try again." }, { status: 503 })),
    );
    for (const call of [getHealth, getMe]) {
      const error = await call().catch((thrown: unknown) => thrown);
      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ status: 503, detail: "The database is busy. Please try again." });
    }
  });

  it("tells a signed-out answer and a sign-in-again answer from other errors", () => {
    expect(isNotSignedIn(new ApiError(401, "Not signed in"))).toBe(true);
    expect(isNotSignedIn(new ApiError(403, "sign-in-again"))).toBe(false);
    expect(isNotSignedIn(new Error("401"))).toBe(false);
    expect(needsRecentSignIn(new ApiError(403, "sign-in-again"))).toBe(true);
    expect(needsRecentSignIn(new ApiError(403, "Only the owner can invite learners"))).toBe(false);
  });
});

describe("anti-forgery token", () => {
  it("sends the token from the franca_csrf cookie with a request that changes something", async () => {
    document.cookie = "franca_csrf=test-token; path=/";
    let sent: string | null = null;
    server.use(
      http.post("*/api/v1/auth/sign-out", ({ request }) => {
        sent = request.headers.get("X-CSRF-Token");
        return new HttpResponse(null, { status: 204 });
      }),
    );
    await signOut();
    expect(sent).toBe("test-token");
    document.cookie = "franca_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("asks for the health check first when the browser has no token cookie yet", async () => {
    const asked: string[] = [];
    server.use(
      http.get("*/api/v1/health", () => {
        asked.push("health");
        document.cookie = "franca_csrf=fresh-token; path=/";
        return HttpResponse.json({ status: "ok", version: "0.1.0" });
      }),
      http.post("*/api/v1/auth/sign-out", ({ request }) => {
        asked.push(`sign-out ${request.headers.get("X-CSRF-Token")}`);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    await signOut();
    expect(asked).toEqual(["health", "sign-out fresh-token"]);
    document.cookie = "franca_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("sends the cookie's value unchanged for any value made of RFC 6265 cookie-octet characters", async () => {
    const otherCookies = fc.uniqueArray(fc.tuple(fc.stringMatching(/^x[a-z0-9]{0,7}$/), cookieValueText), {
      maxLength: 3,
      size: "max",
      selector: ([name]) => name,
    });
    await fc.assert(
      fc.asyncProperty(cookieValueText, otherCookies, async (token, others) => {
        const names = ["franca_csrf", ...others.map(([name]) => name)];
        for (const [name, value] of others) document.cookie = `${name}=${value}; path=/`;
        document.cookie = `franca_csrf=${token}; path=/`;
        let sent: string | null = null;
        server.use(
          http.post("*/api/v1/auth/sign-out", ({ request }) => {
            sent = request.headers.get("X-CSRF-Token");
            return new HttpResponse(null, { status: 204 });
          }),
        );
        try {
          await signOut();
          expect(sent).toBe(token);
        } finally {
          for (const name of names) document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
        }
      }),
      { numRuns: 50 },
    );
  });
});

// A model of the server's anti-forgery check (server/src/franca/api/anti_forgery.py) in the mock API, with
// document.cookie in place of the browser's cookies. An answer to a request that had no cookie writes a new token, and a
// change is refused when its header differs from the cookie that the browser sends with it.
describe("anti-forgery token while other answers are on their way", () => {
  const TOKEN = "franca_csrf";
  const PREFERENCES = { enMarks: "everywhere", englishSwitch: false, grammarSwitch: false, timeZone: "Europe/Brussels", typoTolerance: "strict" };
  const START: LessonRunStart = { runUuid: "8f0c6a52-3c1e-4b7e-9d43-2a5f0e1b7c90", mode: "learn", deviceKind: "desktop", startedAt: "2026-12-02T09:00:00.000Z" };
  let issued = 0;
  const tokenNow = () => cookieValue(document.cookie, TOKEN);
  const clearToken = () => {
    document.cookie = `${TOKEN}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
  };
  /** What the server does with the answer to a request: a new token when the request had no cookie. */
  const answerGivesToken = (hadToken: boolean) => {
    if (!hadToken) document.cookie = `${TOKEN}=token-${++issued}; path=/`;
  };
  const refusal = (detail: string) => HttpResponse.json({ detail }, { status: 403 });

  afterEach(clearToken);

  it("reads the token for a change after the answers to requests sent without a cookie have arrived", async () => {
    clearToken();
    const asked: string[] = [];
    let preferencesAnswered: Promise<unknown> = Promise.resolve();
    server.use(
      http.get("*/api/v1/health", () => {
        asked.push("health");
        answerGivesToken(tokenNow() !== undefined);
        return HttpResponse.json({ status: "ok", version: "0.1.0" });
      }),
      http.get("*/api/v1/me/preferences", async () => {
        const hadToken = tokenNow() !== undefined;
        await delay(30);
        answerGivesToken(hadToken);
        return HttpResponse.json(PREFERENCES);
      }),
      http.post("*/api/v1/auth/sign-out", async ({ request }) => {
        asked.push("sign-out");
        // The browser takes the cookie when the request goes out, which can be after the slow answer wrote a new token.
        await preferencesAnswered;
        return request.headers.get("X-CSRF-Token") === tokenNow() ? new HttpResponse(null, { status: 204 }) : refusal("anti-forgery-token-wrong");
      }),
    );
    preferencesAnswered = getPreferences();
    // The GET reaches the server, with no cookie, before the change is started.
    await delay(5);
    await expect(signOut()).resolves.toBeUndefined();
    expect(asked).toEqual(["sign-out"]);
  });

  it("waits no more than a second for an answer that does not come", async () => {
    clearToken();
    server.use(
      http.get("*/api/v1/me/preferences", () => new Promise<Response>(() => undefined)),
      http.get("*/api/v1/health", () => {
        answerGivesToken(tokenNow() !== undefined);
        return HttpResponse.json({ status: "ok", version: "0.1.0" });
      }),
      http.post("*/api/v1/auth/sign-out", ({ request }) =>
        request.headers.get("X-CSRF-Token") === tokenNow() ? new HttpResponse(null, { status: 204 }) : refusal("anti-forgery-token-wrong"),
      ),
    );
    void getPreferences().catch(() => undefined);
    const started = Date.now();
    await expect(signOut()).resolves.toBeUndefined();
    expect(Date.now() - started).toBeLessThan(1500);
  });

  it("asks for the health check once when two changes are sent at the same time with no cookie", async () => {
    clearToken();
    let healthChecks = 0;
    server.use(
      http.get("*/api/v1/health", () => {
        healthChecks += 1;
        answerGivesToken(tokenNow() !== undefined);
        return HttpResponse.json({ status: "ok", version: "0.1.0" });
      }),
      http.post("*/api/v1/auth/sign-out", ({ request }) =>
        request.headers.get("X-CSRF-Token") === tokenNow() ? new HttpResponse(null, { status: 204 }) : refusal("anti-forgery-token-wrong"),
      ),
    );
    await Promise.all([signOut(), signOut()]);
    expect(healthChecks).toBe(1);
  });

  it.each(["anti-forgery-token-wrong", "anti-forgery-token-missing"])(
    "sends a change again once, with the same body and the token read again, when the server refuses it with %s",
    async (detail) => {
      document.cookie = `${TOKEN}=first; path=/`;
      const sent: { token: string | null; body: unknown }[] = [];
      server.use(
        http.post("*/api/v1/courses/:language/lessons/:lessonKey/runs", async ({ request }) => {
          sent.push({ token: request.headers.get("X-CSRF-Token"), body: await request.json() });
          if (sent.length === 1) {
            // Another answer replaced the cookie, or the refusal gave a new one.
            document.cookie = `${TOKEN}=second; path=/`;
            return refusal(detail);
          }
          return HttpResponse.json({ runUuid: START.runUuid });
        }),
      );
      await expect(startLessonRun("fx", "fx:lesson:a1-u05-l03", START)).resolves.toEqual({ runUuid: START.runUuid });
      expect(sent).toEqual([
        { token: "first", body: START },
        { token: "second", body: START },
      ]);
    },
  );

  it("sends a change again no more than once, and not after another refusal", async () => {
    document.cookie = `${TOKEN}=first; path=/`;
    for (const [detail, expectedTries] of [
      ["anti-forgery-token-wrong", 2],
      ["cross-site-request", 1],
      ["sign-in-again", 1],
    ] as const) {
      let tries = 0;
      server.use(
        http.post("*/api/v1/auth/sign-out", () => {
          tries += 1;
          return refusal(detail);
        }),
      );
      await expect(signOut()).rejects.toMatchObject({ status: 403, detail });
      expect(tries).toBe(expectedTries);
    }
  });
});

describe("cookieValue", () => {
  // The other names include names that start or end with franca_csrf, such as franca_csrf_old.
  const otherName = fc.oneof(
    fc.stringMatching(/^x[a-z0-9]{0,7}$/),
    fc.stringMatching(/^franca_csrf[a-z0-9_]{1,4}$/),
    fc.stringMatching(/^[a-z]{1,4}franca_csrf$/),
  );
  const otherCookies = fc.uniqueArray(fc.tuple(otherName, cookieValueText), { maxLength: 4, size: "max", selector: ([name]) => name });

  it("finds the value of the named cookie at any place in the list", () => {
    fc.assert(
      fc.property(cookieValueText, otherCookies, fc.nat(), (token, others, place) => {
        const cookies = others.map(([name, value]) => `${name}=${value}`);
        cookies.splice(place % (cookies.length + 1), 0, `franca_csrf=${token}`);
        expect(cookieValue(cookies.join("; "), "franca_csrf")).toBe(token);
      }),
      { numRuns: 200 },
    );
  });
});
