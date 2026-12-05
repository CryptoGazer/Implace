/** Thin typed client for the FastAPI backend. Types are generated from its OpenAPI schema. */
import type { components } from "./api-types";

export type Schemas = components["schemas"];
export type AssessRequest = Schemas["AssessRequest"];
export type AssessResult = Schemas["AssessResult"];
export type VaccineAssessment = Schemas["VaccineAssessment"];
export type VaccinationRecord = Schemas["VaccinationRecord"];
export type ExtractResult = Schemas["ExtractResult"];
export type Citation = Schemas["Citation"];
export type AskRequest = Schemas["AskRequest"];
export type AskResult = Schemas["AskResult"];
export type ParseResult = Schemas["ParseResult"];
export type ParsedQuestion = Schemas["ParsedQuestion"];

export const API_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Seconds, from Retry-After (429 on too many sign-in attempts). */
    public retryAfter?: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit): Promise<{ data: T; ms: number }> {
  const started = performance.now();
  // The session cookie (HttpOnly, set by /api/auth/login) goes along; locally the web app and
  // the API are on different ports.
  const res = await fetch(`${API_URL}${path}`, { ...init, credentials: "include" });
  if (!res.ok) {
    const wait = Number(res.headers.get("Retry-After"));
    throw new ApiError(res.status, await res.text(), Number.isFinite(wait) && wait > 0 ? wait : undefined);
  }
  // 204 (sign-out) has no body.
  const data = res.status === 204 ? (undefined as T) : ((await res.json()) as T);
  return { data, ms: performance.now() - started };
}

export function extractBooklet(images: Blob[]) {
  const form = new FormData();
  images.forEach((image, i) => form.append("images", image, `page-${i + 1}.jpg`));
  return request<ExtractResult>("/api/booklet/extract", { method: "POST", body: form });
}

/** Booklet B2 for the demo button; never presented as the reading of a photo. */
export function demoBooklet() {
  return request<ExtractResult>("/api/booklet/demo", { method: "GET" });
}

/** The vaccinations typed from the booklet, one per line (when its photos were not read). */
export function bookletText(text: string, lang: string) {
  return post<ExtractResult>("/api/booklet/text", { text, lang });
}

/** Today in Zurich as YYYY-MM-DD: every assessment is as of the day it runs. */
export function today(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Zurich" }).format(new Date());
}

export function assess(body: AssessRequest) {
  return request<AssessResult>("/api/assess", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function post<T>(path: string, body: unknown) {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function ask(body: AskRequest) {
  return post<AskResult>("/api/ask", body);
}

/** Step one of the assistant: what the question says and which steps follow (`plan`). */
export function parse(body: AskRequest) {
  return post<ParseResult>("/api/parse", body);
}

/** The rules engine for the parsed question; called again after every follow-up answer. */
export function decide(body: AskRequest) {
  return post<AskResult>("/api/decide", body);
}

/** The documents' answer (RAG), fetched once per question. */
export function reference(body: AskRequest) {
  return post<AskResult>("/api/reference", body);
}

export type SessionInfo = Schemas["SessionInfo"];

/** Whether sign-in is on and who is signed in (no cookie, or expired: login is null). */
export function authMe() {
  return request<SessionInfo>("/api/auth/me", { method: "GET" });
}

/** Clears the session cookie; the server keeps nothing about the session. */
export function authLogout() {
  return request<void>("/api/auth/logout", { method: "POST" });
}

/** 401 wrong login or password, 429 too many attempts (ApiError.retryAfter). */
export function authLogin(login: string, password: string) {
  return post<SessionInfo>("/api/auth/login", { login, password });
}

export type VoiceSession = Schemas["VoiceSession"];

/**
 * One dictation with ElevenLabs Scribe: a websocket URL with a single-use token (the key stays on
 * the server). 503 when voice input is not connected: the browser's own recognition takes over.
 */
export function voiceSession(lang: string) {
  return request<VoiceSession>(`/api/voice/token?lang=${encodeURIComponent(lang)}`, { method: "GET" });
}
