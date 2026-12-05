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

export const API_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit): Promise<{ data: T; ms: number }> {
  const started = performance.now();
  const res = await fetch(`${API_URL}${path}`, init);
  if (!res.ok) throw new ApiError(res.status, await res.text());
  return { data: (await res.json()) as T, ms: performance.now() - started };
}

export function extractBooklet(images: Blob[]) {
  const form = new FormData();
  images.forEach((image, i) => form.append("images", image, `page-${i + 1}.jpg`));
  return request<ExtractResult>("/api/booklet/extract", { method: "POST", body: form });
}

export function assess(body: AssessRequest) {
  return request<AssessResult>("/api/assess", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function ask(body: AskRequest) {
  return request<AskResult>("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
