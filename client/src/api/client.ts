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

/** A request that changes something carries the anti-forgery token from the franca_csrf cookie in the X-CSRF-Token
 * header (story E02-003). The server gives the cookie with any answer, so if the browser has none yet, the health
 * check is asked for first. */
async function withAntiForgeryToken(request: Request): Promise<Request> {
  if (SAFE_METHODS.has(request.method)) return request;
  if (!antiForgeryToken()) await globalThis.fetch(new Request(new URL("/api/v1/health", BASE_URL)));
  const token = antiForgeryToken();
  if (!token) return request;
  const headers = new Headers(request.headers);
  headers.set("X-CSRF-Token", token);
  return new Request(request, { headers });
}

const api = createClient<paths>({
  baseUrl: BASE_URL,
  // fetch is looked up on each call, so the mock API in the tests (which replaces fetch) is used.
  fetch: async (request) => globalThis.fetch(await withAntiForgeryToken(request)),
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

/** Marks an activity of a run done. Marking it again changes nothing. */
export async function completeActivity(runUuid: string, activityId: string, doneAt: string): Promise<void> {
  const { error, response } = await api.PUT("/api/v1/lesson-runs/{runUuid}/activities/{activityId}/done", {
    params: { path: { runUuid, activityId } },
    body: { doneAt },
  });
  if (!response.ok) throw failure(response, error);
}
