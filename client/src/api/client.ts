// The client for Franca's API. The types in schema.d.ts are generated from contracts/openapi.yaml by
// pnpm --filter @franca/client generate:api, so after the types are regenerated, a changed endpoint causes a type error here.
import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Health = components["schemas"]["Health"];

const BASE_URL = globalThis.location?.origin ?? "http://localhost";
// Over https the cookie is called __Host-franca_csrf, so another computer in the same tailnet cannot set it.
const ANTI_FORGERY_COOKIES = ["__Host-franca_csrf", "franca_csrf"];
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/** The value of the cookie with this name in a list of cookies in the form of document.cookie. A value can contain
 * "=", so the name ends at the first "=". If two cookies have the name, the first one in the list is used. */
export function cookieValue(cookies: string, name: string): string | undefined {
  const prefix = `${name}=`;
  return cookies
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix))
    ?.slice(prefix.length);
}

function readCookie(name: string): string | undefined {
  return cookieValue(typeof document === "undefined" ? "" : document.cookie, name);
}

function antiForgeryToken(): string | undefined {
  for (const name of ANTI_FORGERY_COOKIES) {
    const value = readCookie(name);
    if (value) return value;
  }
  return undefined;
}

// The refusals of the anti-forgery check after which a request is sent again, with the token read again. The server
// refuses before the route runs, so nothing has been changed. A request refused as cross-site is not sent again.
const ANTI_FORGERY_REFUSALS = new Set(["anti-forgery-token-wrong", "anti-forgery-token-missing"]);

/** The answers still on their way to requests that were sent with no anti-forgery cookie. The server gives a new token
 * with each of them, so a token read before they arrive can be replaced by the time the browser sends a change. */
const answersWithNewToken = new Set<Promise<void>>();
// The longest wait for those answers before a change is sent. If one of them comes later and replaces the token, the
// change is refused and sent again (sendWithAntiForgeryToken).
const ANSWER_WAIT_MS = 1000;

/** Sends a request. A request that does not change anything, sent while the browser has no anti-forgery cookie, has its
 * answer kept in answersWithNewToken until it arrives or for ANSWER_WAIT_MS. Changes are not kept there, because a
 * change waits for the token before it is sent, and a change that is still open does not hold up the next one. */
function send(request: Request): Promise<Response> {
  const withoutCookie = SAFE_METHODS.has(request.method) && !antiForgeryToken();
  const answer = globalThis.fetch(request);
  if (withoutCookie) {
    const arrived = answer.then(
      () => undefined,
      () => undefined,
    );
    answersWithNewToken.add(arrived);
    void arrived.then(() => answersWithNewToken.delete(arrived));
    // An answer that takes longer than the wait limit is not waited for again by later changes.
    setTimeout(() => answersWithNewToken.delete(arrived), ANSWER_WAIT_MS);
  }
  return answer;
}

/** The token for a request that changes something, read after the answers with a new token have arrived, or after
 * ANSWER_WAIT_MS. If the browser still has no cookie, the health check is asked for first. A second change started
 * meanwhile waits for the same health check, so the two changes have the same token. */
async function settledAntiForgeryToken(): Promise<string | undefined> {
  if (answersWithNewToken.size > 0) {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const waitLimit = new Promise<void>((resolve) => {
      timer = setTimeout(resolve, ANSWER_WAIT_MS);
    });
    await Promise.race([Promise.all(answersWithNewToken), waitLimit]);
    clearTimeout(timer);
  }
  if (!antiForgeryToken()) await send(new Request(new URL("/api/v1/health", BASE_URL)));
  return antiForgeryToken();
}

async function withAntiForgeryToken(request: Request): Promise<Request> {
  const token = await settledAntiForgeryToken();
  if (!token) return request;
  const headers = new Headers(request.headers);
  headers.set("X-CSRF-Token", token);
  return new Request(request, { headers });
}

async function refusedForToken(response: Response): Promise<boolean> {
  if (response.status !== 403) return false;
  const body: unknown = await response
    .clone()
    .json()
    .catch(() => null);
  return typeof body === "object" && body !== null && "detail" in body && typeof body.detail === "string" && ANTI_FORGERY_REFUSALS.has(body.detail);
}

/**
 * A request that changes something sends the anti-forgery token from the franca_csrf cookie in the X-CSRF-Token header
 * (story E02-003). The server gives a new cookie with each answer to a request that had none, so the token is read
 * after those answers have arrived. If the server still refuses the token, for example because another tab replaced
 * the cookie, the request is sent once more with the token read again.
 */
async function sendWithAntiForgeryToken(request: Request): Promise<Response> {
  if (SAFE_METHODS.has(request.method)) return send(request);
  // A request's body can be read once, so a copy is kept for the second try.
  const spare = request.clone();
  const response = await send(await withAntiForgeryToken(request));
  if (!(await refusedForToken(response))) return response;
  return send(await withAntiForgeryToken(spare));
}

const api = createClient<paths>({
  baseUrl: BASE_URL,
  // fetch is looked up on each call, so the mock API in the tests (which replaces fetch) is used.
  fetch: sendWithAntiForgeryToken,
});

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const { data, error, response } = await api.GET("/api/v1/health", { signal });
  if (!data) throw failure(response, error);
  return data;
}

export type Me = components["schemas"]["Me"];

/** The signed-in learner, or null when nobody is signed in on this device. */
export async function getMe(signal?: AbortSignal): Promise<Me | null> {
  const { data, error, response } = await api.GET("/api/v1/me", { signal });
  if (response.status === 401) return null;
  if (!data) throw failure(response, error);
  return data;
}

export type Passkey = components["schemas"]["PasskeyOut"];
/** The options for navigator.credentials, in their JSON form (challenge and ids as base64url text). */
export type PublicKeyOptionsJson = components["schemas"]["PublicKeyOptions"]["publicKey"];
/** The device's answer, in the JSON form of a PublicKeyCredential. */
export type CredentialJson = Record<string, unknown>;

/** An answer from the server that is not a success, with the reason the server gave (detail). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(`The server answered ${status}: ${detail}`);
  }
}

/** True when the server answered that nobody is signed in on this device (401). */
export function isNotSignedIn(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

/** True when the step needs a sign-in in the last 15 minutes, and the learner signed in earlier (sign-in-again). */
export function needsRecentSignIn(error: unknown): boolean {
  return error instanceof ApiError && error.detail === "sign-in-again";
}

/** The error for an answer that is not a success. body is the answer's JSON, as openapi-fetch read it. */
function failure(response: Response, body: unknown): ApiError {
  const detail = body && typeof body === "object" && "detail" in body && typeof body.detail === "string" ? body.detail : "";
  return new ApiError(response.status, detail);
}

export async function listPasskeys(signal?: AbortSignal): Promise<Passkey[]> {
  const { data, error, response } = await api.GET("/api/v1/passkeys", { signal });
  if (!data) throw failure(response, error);
  return data.passkeys;
}

export async function getPasskeyRegistrationOptions(): Promise<PublicKeyOptionsJson> {
  const { data, error, response } = await api.POST("/api/v1/passkeys/options");
  if (!data) throw failure(response, error);
  return data.publicKey;
}

export async function addPasskey(credential: CredentialJson, label: string | null): Promise<Passkey> {
  const { data, error, response } = await api.POST("/api/v1/passkeys", { body: { credential, label } });
  if (!data) throw failure(response, error);
  return data;
}

export async function removePasskey(passkeyId: string): Promise<void> {
  const { error, response } = await api.DELETE("/api/v1/passkeys/{passkeyId}", { params: { path: { passkeyId } } });
  if (!response.ok) throw failure(response, error);
}

export async function getPasskeySignInOptions(): Promise<PublicKeyOptionsJson> {
  const { data, error, response } = await api.POST("/api/v1/auth/passkey/options");
  if (!data) throw failure(response, error);
  return data.publicKey;
}

export async function signInWithPasskey(credential: CredentialJson): Promise<Me> {
  const { data, error, response } = await api.POST("/api/v1/auth/passkey", { body: { credential } });
  if (!data) throw failure(response, error);
  return data;
}

export type RecoveryCodeStatus = components["schemas"]["RecoveryCodeStatusOut"];

export async function getRecoveryCodeStatus(signal?: AbortSignal): Promise<RecoveryCodeStatus> {
  const { data, error, response } = await api.GET("/api/v1/recovery-codes", { signal });
  if (!data) throw failure(response, error);
  return data;
}

/** Makes ten new recovery codes. The old ones stop working. */
export async function makeRecoveryCodes(): Promise<string[]> {
  const { data, error, response } = await api.POST("/api/v1/recovery-codes");
  if (!data) throw failure(response, error);
  return data.codes;
}

export async function signInWithRecoveryCode(email: string, code: string): Promise<Me> {
  const { data, error, response } = await api.POST("/api/v1/auth/recovery-code", { body: { email, code } });
  if (!data) throw failure(response, error);
  return data;
}

export type Session = components["schemas"]["SessionOut"];

export async function listSessions(signal?: AbortSignal): Promise<Session[]> {
  const { data, error, response } = await api.GET("/api/v1/sessions", { signal });
  if (!data) throw failure(response, error);
  return data.sessions;
}

export async function signOutDevice(sessionId: number): Promise<void> {
  const { error, response } = await api.DELETE("/api/v1/sessions/{sessionId}", { params: { path: { sessionId } } });
  if (!response.ok) throw failure(response, error);
}

/** Signs out every device except this one, and returns how many were signed out. */
export async function signOutOtherDevices(): Promise<number> {
  const { data, error, response } = await api.POST("/api/v1/sessions/sign-out-others");
  if (!data) throw failure(response, error);
  return data.signedOut;
}

/** Signs out on this device. */
export async function signOut(): Promise<void> {
  const { error, response } = await api.POST("/api/v1/auth/sign-out");
  if (!response.ok) throw failure(response, error);
}

export type Learner = components["schemas"]["LearnerOut"];
export type Invitation = components["schemas"]["InvitationOut"];

/** The owner and the other learners, the owner first (owner only, story E02-008). */
export async function listLearners(signal?: AbortSignal): Promise<Learner[]> {
  const { data, error, response } = await api.GET("/api/v1/learners", { signal });
  if (!data) throw failure(response, error);
  return data.learners;
}

/** Disables a learner, who is then signed out on all their devices and cannot sign in (owner only). */
export async function disableLearner(learnerUuid: string): Promise<void> {
  const { error, response } = await api.POST("/api/v1/learners/{learnerUuid}/disable", { params: { path: { learnerUuid } } });
  if (!response.ok) throw failure(response, error);
}

/** Enables a learner who was disabled. They sign in again on each device (owner only). */
export async function enableLearner(learnerUuid: string): Promise<void> {
  const { error, response } = await api.POST("/api/v1/learners/{learnerUuid}/enable", { params: { path: { learnerUuid } } });
  if (!response.ok) throw failure(response, error);
}

/** The invitations, newest first (owner only). */
export async function listInvitations(signal?: AbortSignal): Promise<Invitation[]> {
  const { data, error, response } = await api.GET("/api/v1/invitations", { signal });
  if (!data) throw failure(response, error);
  return data.invitations;
}

/** Invites a person by the address of their Google account (owner only). */
export async function createInvitation(email: string): Promise<Invitation> {
  const { data, error, response } = await api.POST("/api/v1/invitations", { body: { email } });
  if (!data) throw failure(response, error);
  return data;
}

/** Withdraws an open invitation by its id (owner only). */
export async function withdrawInvitation(invitationId: number): Promise<void> {
  const { error, response } = await api.DELETE("/api/v1/invitations/{invitationId}", { params: { path: { invitationId } } });
  if (!response.ok) throw failure(response, error);
}

// --- The lesson player (story E15-001)

export type Lesson = components["schemas"]["Lesson"];
export type LessonActivity = components["schemas"]["Activity"];
export type LessonRun = components["schemas"]["LessonRun"];
export type LessonRunStart = components["schemas"]["LessonRunStart"];
export type InterfaceText = components["schemas"]["InterfaceText"];
export type Preferences = components["schemas"]["Preferences"];

/** True when the server has the route in its contract but does not have it built yet (501, decision record 0004). */
export function isNotBuiltYet(error: unknown): boolean {
  return error instanceof ApiError && error.status === 501;
}

/** A lesson and its activities, step by step, from the active pack version. */
export async function getLesson(language: string, lessonKey: string, signal?: AbortSignal): Promise<Lesson> {
  const { data, error, response } = await api.GET("/api/v1/courses/{language}/lessons/{lessonKey}", { params: { path: { language, lessonKey } }, signal });
  if (!data) throw failure(response, error);
  return data;
}

/** The pack's names for interface elements and its messages in the course language (story E13-011). */
export async function getInterfaceText(language: string, signal?: AbortSignal): Promise<InterfaceText> {
  const { data, error, response } = await api.GET("/api/v1/courses/{language}/interface-text", { params: { path: { language } }, signal });
  if (!data) throw failure(response, error);
  return data;
}

export type RuleCard = components["schemas"]["RuleCard"];

/** The rule card of a grammar point at its three depths, with the depth that the learner chose for the course (story E15-004). */
export async function getRuleCard(language: string, grammarKey: string, signal?: AbortSignal): Promise<RuleCard> {
  const { data, error, response } = await api.GET("/api/v1/courses/{language}/rule-cards/{grammarKey}", { params: { path: { language, grammarKey } }, signal });
  if (!data) throw failure(response, error);
  // openapi-fetch gives RuleExample.focus, a pair in the contract (prefixItems with two items), as number[]. The
  // client checks the pair before it uses it (focusPieces in RuleCard.tsx).
  return data as RuleCard;
}

/** The learner's display preferences, such as the EN mark setting and the header switch. */
export async function getPreferences(signal?: AbortSignal): Promise<Preferences> {
  const { data, error, response } = await api.GET("/api/v1/me/preferences", { signal });
  if (!data) throw failure(response, error);
  return data;
}

/** Starts a run of the lesson, or picks up the learner's unfinished run of it (story E06-001). */
export async function startLessonRun(language: string, lessonKey: string, start: LessonRunStart): Promise<LessonRun> {
  const { data, error, response } = await api.POST("/api/v1/courses/{language}/lessons/{lessonKey}/runs", {
    params: { path: { language, lessonKey } },
    body: start,
  });
  if (!data) throw failure(response, error);
  return data;
}

// --- Answers and the help ladder in a lesson run (stories E15-005 and E07-008)

export type AttemptIn = components["schemas"]["AttemptIn"];
export type AttemptResult = components["schemas"]["AttemptResult"];
export type Help = components["schemas"]["Help"];

/** Saves an answer in the run and gives the checker's result. An answer sent again with the same UUID gives the same result. */
export async function submitAttempt(runUuid: string, attempt: AttemptIn): Promise<AttemptResult> {
  const { data, error, response } = await api.POST("/api/v1/lesson-runs/{runUuid}/attempts", { params: { path: { runUuid } }, body: attempt });
  if (!data) throw failure(response, error);
  // openapi-fetch gives the span of a remark as number[], and the contract has it as a pair, which the server sends.
  return data as AttemptResult;
}

/** One rung of the help ladder for a gap of an activity: 1 hint, 2 step by step, 3 answer. Nothing is saved. */
export async function getHelp(runUuid: string, activityId: string, rung: 1 | 2 | 3, slot: number, signal?: AbortSignal): Promise<Help> {
  const { data, error, response } = await api.GET("/api/v1/lesson-runs/{runUuid}/activities/{activityId}/help/{rung}", {
    params: { path: { runUuid, activityId, rung }, query: { slot } },
    signal,
  });
  if (!data) throw failure(response, error);
  return data;
}

/** Marks an activity of a run done. Marking it again changes nothing. */
export async function completeActivity(runUuid: string, activityId: string, doneAt: string): Promise<void> {
  const { error, response } = await api.PUT("/api/v1/lesson-runs/{runUuid}/activities/{activityId}/done", {
    params: { path: { runUuid, activityId } },
    body: { doneAt },
  });
  if (!response.ok) throw failure(response, error);
}
