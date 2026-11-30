import type { Decision, Format, Report, SessionState, TurnTimes } from "./types";

/** An error answer of the API, or no answer at all (status 0). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly detail: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** Chunk numbers the server does not have (409 of finishTurn). */
  get missingChunks(): number[] {
    const d = this.detail as { missing?: unknown } | null;
    return Array.isArray(d?.missing) ? (d.missing as number[]) : [];
  }
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, "The STARlight server did not answer. Is it running?");
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  const detail = body?.detail ?? body?.error ?? null;
  throw new ApiError(response.status, messageOf(detail, response), detail);
}

function messageOf(detail: unknown, response: Response): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
  const message = (detail as { message?: string } | null)?.message;
  if (message) return message;
  // The dev proxy answers 5xx without a body when the API is not running.
  return response.status >= 500
    ? "The STARlight server did not answer. Is it running?"
    : `Request failed (${response.status}).`;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export interface Setup {
  jdText: string;
  jdFile: File | null;
  format: Format;
  durationMin: number;
  role: string;
  company: string;
}

export async function createSession(s: Setup): Promise<SessionState> {
  const form = new FormData();
  form.set("format", s.format);
  form.set("duration_min", String(s.durationMin));
  form.set("role", s.role);
  form.set("company", s.company);
  if (s.jdFile) form.set("jd_file", s.jdFile);
  else form.set("jd_text", s.jdText);
  return (await request("/sessions", { method: "POST", body: form })).json();
}

export async function getSession(sid: string): Promise<SessionState> {
  return (await request(`/sessions/${sid}`)).json();
}

export async function deleteSession(sid: string): Promise<void> {
  await request(`/sessions/${sid}`, { method: "DELETE" });
}

export async function uploadChunk(
  sid: string,
  tid: string,
  seq: number,
  data: Blob,
): Promise<void> {
  await request(`/sessions/${sid}/turns/${tid}/chunks/${seq}`, { method: "PUT", body: data });
}

export async function finishTurn(sid: string, tid: string, times: TurnTimes): Promise<Decision> {
  return (await request(`/sessions/${sid}/turns/${tid}/finish`, json("POST", times))).json();
}

export async function endSession(sid: string, sessionElapsedMs: number): Promise<void> {
  await request(`/sessions/${sid}/end`, json("POST", { session_elapsed_ms: sessionElapsedMs }));
}

/** The report, or null while it is being prepared. */
export async function getReport(sid: string): Promise<Report | null> {
  const response = await request(`/sessions/${sid}/report`);
  return response.status === 202 ? null : response.json();
}
