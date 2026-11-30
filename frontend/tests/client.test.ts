import { afterEach, expect, test, vi } from "vitest";
import { ApiError, createSession, finishTurn, getReport } from "../src/api/client";

function answer(status: number, body: unknown) {
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) =>
    new Response(body === undefined ? null : JSON.stringify(body), { status }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

const failure = (p: Promise<unknown>) => p.then(() => null, (e: ApiError) => e);
const times = { chunks: 2, asked_at_ms: 0, offset_ms: 1, question_elapsed_ms: 2, session_elapsed_ms: 2 };
const setup = {
  jdText: "JD", jdFile: null, format: "panel" as const, durationMin: 30, role: "", company: "",
};

test("createSession sends the form", async () => {
  const fetch = answer(201, { id: "x" });
  await createSession(setup);
  const form = fetch.mock.calls[0]![1]!.body as FormData;
  expect(Object.fromEntries(form)).toMatchObject({
    format: "panel", duration_min: "30", jd_text: "JD",
  });
});

test("a file replaces the pasted text", async () => {
  const fetch = answer(201, { id: "x" });
  await createSession({ ...setup, jdFile: new File(["x"], "jd.pdf") });
  const form = fetch.mock.calls[0]![1]!.body as FormData;
  expect(form.has("jd_text")).toBe(false);
  expect(form.get("jd_file")).toBeInstanceOf(File);
});

test("missing chunks are read from the 409 answer", async () => {
  answer(409, { detail: { message: "chunks are missing", missing: [1] } });
  const e = await failure(finishTurn("s", "q1.0", times));
  expect(e).toMatchObject({ status: 409, message: "chunks are missing", missingChunks: [1] });
});

test("validation errors are readable", async () => {
  answer(422, { detail: [{ msg: "too short" }, { msg: "not a number" }] });
  expect((await failure(createSession(setup)))!.message).toBe("too short; not a number");
});

test("no server", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("failed"); }));
  expect(await failure(getReport("s"))).toMatchObject({ status: 0 });
  answer(502, undefined);
  expect((await failure(getReport("s")))!.message).toContain("Is it running?");
});

test("the report is null while it is being prepared", async () => {
  answer(202, { status: "processing" });
  expect(await getReport("s")).toBeNull();
});

test("a failed analysis keeps its reason", async () => {
  answer(500, { status: "failed", error: "RuntimeError: no model" });
  expect(await failure(getReport("s"))).toMatchObject({
    status: 500, message: "RuntimeError: no model", detail: "RuntimeError: no model",
  });
});
