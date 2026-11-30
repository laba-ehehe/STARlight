import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import * as api from "../src/api/client";
import type { Decision, Prompt, SessionState } from "../src/api/types";
import { LivePage } from "../src/pages/LivePage";
import { installFakeMedia } from "./fakeMedia";

vi.mock("../src/api/client", async (original) => ({
  ...(await original<typeof api>()),
  getSession: vi.fn(),
  uploadChunk: vi.fn(),
  finishTurn: vi.fn(),
  endSession: vi.fn(),
}));

const SID = "0123456789ab";
const q1: Prompt = { turn_id: "q1.0", qid: "q1", text: "Tell me about a team.", followup: false };
const follow: Prompt = { turn_id: "q1.1", qid: "q1", text: "What was the outcome?", followup: true };
const q2: Prompt = { turn_id: "q2.0", qid: "q2", text: "Tell me about a conflict.", followup: false };

const session: SessionState = {
  id: SID, format: "phone", duration_min: 20, status: "planned", error: null, elapsed_ms: 0,
  cues: [], answered: [], prompt: q1,
  questions: ["q1", "q2"].map((id) => ({
    id, text: "", competency: "teamwork", budget_ms: 450_000, reason: "", why: null,
  })),
};
const decide = (action: Decision["action"], prompt: Prompt | null, reason = "gap"): Decision => ({
  action, reason, text: prompt?.text ?? null, rule_id: action === "followup" ? "R7" : null,
  transcript: "I did it", transcribe_ms: 1, decision_ms: 3_100, prompt,
});
const button = (name: string | RegExp) => screen.findByRole("button", { name });

let media: ReturnType<typeof installFakeMedia>;
let user: ReturnType<typeof userEvent.setup>;
beforeEach(() => {
  user = userEvent.setup();
  media = installFakeMedia();
  window.location.hash = "";
  vi.mocked(api.getSession).mockReset().mockResolvedValue(session);
  vi.mocked(api.uploadChunk).mockReset().mockResolvedValue();
  vi.mocked(api.finishTurn).mockReset();
  vi.mocked(api.endSession).mockReset().mockResolvedValue();
});
afterEach(cleanup);

async function answer() {
  await user.click(await button("Start answering"));
  await user.click(await button("Done answering"));
}

test("question → follow-up → next question → end → report", async () => {
  vi.mocked(api.finishTurn)
    .mockResolvedValueOnce(decide("followup", follow))
    .mockResolvedValueOnce(decide("next", q2, "complete"))
    .mockResolvedValueOnce(decide("end", null, "complete"));
  render(<LivePage sid={SID} />);
  expect(await screen.findByText("Question 1 of 2")).toBeTruthy();

  await answer();
  expect(await screen.findByText(follow.text)).toBeTruthy();
  expect(screen.getByText("Follow-up")).toBeTruthy();
  expect(screen.getByText(/because of rule R7/)).toBeTruthy();
  await answer();
  expect(await screen.findByText(q2.text)).toBeTruthy();
  expect(screen.getByText("Question 2 of 2")).toBeTruthy();
  await answer();
  await user.click(await button("Get my report"));
  expect(api.endSession).toHaveBeenCalledWith(SID, expect.any(Number));
  expect(window.location.hash).toBe(`#/s/${SID}/report`);

  const calls = vi.mocked(api.finishTurn).mock.calls;
  expect(calls.map((c) => c[1])).toEqual(["q1.0", "q1.1", "q2.0"]);
  expect(calls.every((c) => c[2].chunks === 1)).toBe(true);
  const t = calls.map((c) => c[2]);
  expect(t[1]!.offset_ms).toBeGreaterThanOrEqual(t[0]!.session_elapsed_ms);
});

test("a blocked microphone is explained and can be tried again", async () => {
  media.getUserMedia.mockRejectedValueOnce(new DOMException("no", "NotAllowedError"));
  render(<LivePage sid={SID} />);
  await user.click(await button("Start answering"));
  expect((await screen.findByRole("alert")).textContent).toContain("blocked the microphone");
  await user.click(await button("Start answering"));
  expect(await button("Done answering")).toBeTruthy();
});

test("a failed request keeps the recording and sends it again", async () => {
  vi.mocked(api.finishTurn)
    .mockRejectedValueOnce(new api.ApiError(0, "no answer"))
    .mockResolvedValueOnce(decide("end", null, "complete"));
  render(<LivePage sid={SID} />);
  await answer();
  await user.click(await button("Send the answer again"));
  expect(await button("Get my report")).toBeTruthy();
  const [first, second] = vi.mocked(api.finishTurn).mock.calls;
  expect(second).toEqual(first);
  expect(api.uploadChunk).toHaveBeenCalledTimes(1);
});

test("missing chunks are sent again without asking", async () => {
  vi.mocked(api.finishTurn)
    .mockRejectedValueOnce(new api.ApiError(409, "missing", { missing: [0] }))
    .mockResolvedValueOnce(decide("end", null, "complete"));
  render(<LivePage sid={SID} />);
  await answer();
  expect(await button("Get my report")).toBeTruthy();
  expect(api.uploadChunk).toHaveBeenCalledTimes(2);
});

test("an unreadable recording asks for the same answer again", async () => {
  vi.mocked(api.finishTurn).mockRejectedValueOnce(new api.ApiError(422, "record again"));
  render(<LivePage sid={SID} />);
  await answer();
  expect((await screen.findByRole("alert")).textContent).toBe("record again");
  expect(await button("Start answering")).toBeTruthy();
});

test("skipping sends no audio", async () => {
  vi.mocked(api.finishTurn).mockResolvedValueOnce(decide("followup", follow));
  render(<LivePage sid={SID} />);
  await user.click(await button("Skip"));
  await screen.findByText(follow.text);
  expect(vi.mocked(api.finishTurn).mock.calls[0]![2].chunks).toBe(0);
  expect(media.getUserMedia).not.toHaveBeenCalled();
});

test("ending needs a confirmation and at least one answer", async () => {
  vi.mocked(api.finishTurn).mockResolvedValueOnce(decide("followup", follow));
  render(<LivePage sid={SID} />);
  await button("Start answering");
  expect(screen.queryByRole("button", { name: "End interview" })).toBeNull();
  await answer();
  await user.click(await button("End interview"));
  expect(api.endSession).not.toHaveBeenCalled();
  await user.click(await button("End interview"));
  expect(api.endSession).toHaveBeenCalled();
});

test("a finished session offers the report", async () => {
  vi.mocked(api.getSession).mockResolvedValue({ ...session, status: "done", prompt: null });
  render(<LivePage sid={SID} />);
  expect(await button("See the report")).toBeTruthy();
});

test("leaving the page releases the microphone", async () => {
  const { unmount } = render(<LivePage sid={SID} />);
  await user.click(await button("Start answering"));
  await button("Done answering");
  unmount();
  expect(media.track.stop).toHaveBeenCalled();
});
