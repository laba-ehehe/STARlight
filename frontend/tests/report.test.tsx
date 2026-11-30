import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import * as api from "../src/api/client";
import type { Answer, Feedback, HowNode, Report } from "../src/api/types";
import { ReportPage } from "../src/pages/ReportPage";
import { isWholeAnswer, turnAt, wordAt } from "../src/report/place";

vi.mock("../src/api/client", async (original) => ({
  ...(await original<typeof api>()),
  getReport: vi.fn(),
  endSession: vi.fn(),
  deleteSession: vi.fn(),
}));

const SID = "0123456789ab";
const span = (start_ms: number, end_ms: number) => ({ start_ms, end_ms });
const word = (w: string, start: number) => ({ w, start_ms: start, end_ms: start + 400 });
const how = (text: string, rule: string, s: ReturnType<typeof span>): HowNode => ({
  fact: { pred: "X", args: [], text, span: s }, rule, rule_name: "name",
  because: [{ fact: { pred: "ANSWER", args: ["q1"], text: "(ANSWER q1)" }, observed_by: "M4" }],
});
const main: Answer = {
  turn: "q1.0", prompt: "Tell me about a team.", followup: false, asked_at_ms: 0,
  span: span(42_000, 45_400), audio: "/a0", audio_offset_ms: 40_000,
  transcript: { words: [word("Um,", 42_000), word("we", 43_000), word("won.", 45_000)] },
  segments: [{ label: "result", index: 0, span: span(43_000, 45_400) }],
  descriptors: {
    duration_s: 3.4, word_count: 3, pace_wpm: 120,
    fillers: [{ text: "um", span: span(42_000, 42_400) }],
    long_pauses: [{ text: "2.1 s", span: span(43_400, 45_000) }],
  },
};
const follow: Answer = {
  ...main, turn: "q1.1", followup: true, prompt: "What was the outcome?",
  span: span(60_000, 60_400), audio: "/a1", audio_offset_ms: 59_000,
  transcript: { words: [word("Fine.", 60_000)] }, segments: [], descriptors: undefined,
};
const item = (f: Partial<Feedback>): Feedback => ({
  criterion: "clarity", polarity: "negative", text: "T", tip: null, span: null, turn: null,
  rule_id: "R1", strength: 1, why_not: null, ...f,
});
const report: Report = {
  session: {
    id: SID, created_at: "2026-11-29T20:00:00+00:00", format: "phone", duration_min: 15,
    elapsed_ms: 65_000, status: "done", job_description: { source: "text", text: "" },
    patterns: [item({ polarity: "note", text: "Came up twice.", criterion: "session" })],
    questions: [
      {
        id: "q1", text: "Question one", competency: "teamwork", budget_ms: 1, reason: "",
        answers: [main, follow],
        ratings: { clarity: "needs-work" },
        rating_explanations: {
          clarity: {
            level: "needs-work", rule_id: "R48c", how: how("(RATING q1 clarity)", "R48c", span(42_000, 42_400)),
            why_not: {
              pattern: "", holds: false,
              reasons: [{
                rule: "R48a", condition: "NOT (ISSUE q1 clarity ?_)", reason: "found (ISSUE q1 clarity fillers)",
                all_blocking_how: [how("(ISSUE q1 clarity fillers)", "R14b", span(42_000, 42_400))],
              }],
            },
          },
        },
        feedback: [
          item({
            text: "Many fillers.", tip: "Pause instead.", rule_id: "R14b", span: span(42_000, 42_400),
            markers: [{ text: "filler", span: span(42_000, 42_400) }, { text: "filler", span: span(45_000, 45_400) }],
            how: how("(ISSUE q1 clarity fillers)", "R14b", span(42_000, 42_400)),
          }),
          item({ text: "Vague end.", span: span(60_000, 60_400) }),
          item({ text: "Too short.", span: span(42_000, 60_400) }),
        ],
      },
      { id: "q2", text: "Question two", competency: "conflict", budget_ms: 1, reason: "", answers: [] },
    ],
  },
};

let user: ReturnType<typeof userEvent.setup>;
let play: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  user = userEvent.setup();
  window.location.hash = `#/s/${SID}/report`;
  play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.mocked(api.getReport).mockReset().mockResolvedValue(report);
  vi.mocked(api.endSession).mockReset().mockResolvedValue();
  vi.mocked(api.deleteSession).mockReset().mockResolvedValue();
});
afterEach(cleanup);

async function open() {
  render(<ReportPage sid={SID} />);
  await screen.findByText("Question one");
  return document.querySelectorAll("audio");
}

// ---------------------------------------------------------------- places on the timeline

test("wordAt finds the word being said", () => {
  const words = main.transcript!.words;
  expect([41_000, 42_000, 42_999, 43_000, 99_000].map((t) => wordAt(words, t))).toEqual([
    -1, 0, 0, 1, 2,
  ]);
  expect(wordAt([], 5)).toBe(-1);
});

test("turnAt and isWholeAnswer", () => {
  expect(turnAt([main, follow], 60_100)!.turn).toBe("q1.1");
  expect(turnAt([main, follow], 41_000)!.turn).toBe("q1.0");
  expect(isWholeAnswer(span(42_000, 60_400), [main, follow])).toBe(true);
  expect(isWholeAnswer(span(42_000, 45_400), [main, follow])).toBe(false);
});

// ---------------------------------------------------------------- replay

test("playing a moment seeks the right recording, relative to its offset", async () => {
  const [first, second] = await open();
  await user.click(screen.getByRole("button", { name: "Play 0:05" }));
  expect(first!.currentTime).toBe(5);                       // 45 000 − 40 000
  await user.click(screen.getByRole("button", { name: "Play 0:01 of the follow-up" }));
  expect(second!.currentTime).toBe(1);                      // 60 000 − 59 000
  expect(play).toHaveBeenCalledTimes(2);
});

test("feedback about everything is called the whole answer", async () => {
  const [first] = await open();
  await user.click(screen.getByRole("button", { name: "Play the whole answer" }));
  expect(first!.currentTime).toBe(2);
});

test("markers, segments and words seek", async () => {
  const [first] = await open();
  const replay = within(first!.closest<HTMLElement>(".replay")!);
  const marks = replay.getAllByRole("button", { name: /Many fillers/ });
  expect(marks).toHaveLength(2);
  await user.click(marks[1]!);
  expect(first!.currentTime).toBe(5);
  await user.click(replay.getByRole("button", { name: "Play Result at 0:03" }));
  expect(first!.currentTime).toBe(3);
  await user.click(replay.getByText("Um,"));
  expect(first!.currentTime).toBe(2);
});

test("the transcript follows the audio and shows fillers and pauses", async () => {
  const [first] = await open();
  first!.currentTime = 3.2;
  act(() => void fireEvent.seeked(first!));
  expect(document.querySelector(".word.now")!.textContent).toBe("we");
  expect(document.querySelector(".word.filler")!.textContent).toBe("Um,");
  expect(screen.getByText(/2.1 s pause/)).toBeTruthy();
});

test("a recording that cannot be played still shows its transcript", async () => {
  const [first] = await open();
  act(() => void fireEvent.error(first!));
  expect(screen.getByText("The recording could not be played.")).toBeTruthy();
  expect(screen.getAllByText("won.").length).toBeGreaterThan(0);
});

// ---------------------------------------------------------------- explanations

test("why this feedback shows the rule and its facts", async () => {
  await open();
  await user.click(screen.getByText("Why this feedback?"));
  const drawer = within(document.querySelector<HTMLElement>("details .why")!);
  expect(drawer.getByText("Rule R14b fired with strength 1.00.")).toBeTruthy();
  expect(drawer.getByText("(ANSWER q1)")).toBeTruthy();
});

test("a rating explains why it is not strong", async () => {
  await open();
  await user.click(screen.getByRole("button", { name: /clarity/ }));
  expect(screen.getByText("Why is clarity needs work?")).toBeTruthy();
  expect(screen.getByText("Not strong because")).toBeTruthy();
  expect(screen.getAllByText("(ISSUE q1 clarity fillers)").length).toBeGreaterThan(0);
  expect((screen.getByRole("button", { name: /relevance/ }) as HTMLButtonElement).disabled).toBe(true);
});

// ---------------------------------------------------------------- page

test("patterns, unanswered questions and downloads", async () => {
  await open();
  expect(screen.getByText("Came up twice.")).toBeTruthy();
  expect(screen.getByText("Not reached")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Download XML" }).getAttribute("href")).toBe(
    `/sessions/${SID}/description.xml`,
  );
});

test("deleting needs a confirmation", async () => {
  await open();
  await user.click(screen.getByRole("button", { name: "Delete this session" }));
  expect(api.deleteSession).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Delete" }));
  expect(api.deleteSession).toHaveBeenCalledWith(SID);
  expect(window.location.hash).toBe("#/");
});

test("it waits while the report is being prepared", async () => {
  vi.useFakeTimers();
  vi.mocked(api.getReport).mockReset().mockResolvedValueOnce(null).mockResolvedValueOnce(report);
  render(<ReportPage sid={SID} />);
  await act(() => vi.advanceTimersByTimeAsync(100));
  expect(screen.getByText(/Preparing your report/)).toBeTruthy();
  await act(() => vi.advanceTimersByTimeAsync(2_000));
  expect(screen.getByText("Question one")).toBeTruthy();
  vi.useRealTimers();
});

test("only a failed analysis is started again", async () => {
  vi.mocked(api.getReport)
    .mockReset()
    .mockRejectedValueOnce(new api.ApiError(500, "no model", "no model"))
    .mockResolvedValueOnce(report);
  render(<ReportPage sid={SID} />);
  await user.click(await screen.findByRole("button", { name: "Try again" }));
  expect(api.endSession).toHaveBeenCalledTimes(1);
  await screen.findByText("Question one");
});

test("a lost connection only asks again", async () => {
  vi.mocked(api.getReport)
    .mockReset()
    .mockRejectedValueOnce(new api.ApiError(0, "no answer"))
    .mockResolvedValueOnce(report);
  render(<ReportPage sid={SID} />);
  await user.click(await screen.findByRole("button", { name: "Try again" }));
  await screen.findByText("Question one");
  expect(api.endSession).not.toHaveBeenCalled();
});

test("a session that is still running leads back to the interview", async () => {
  vi.mocked(api.getReport).mockReset().mockRejectedValueOnce(new api.ApiError(409, "not ended"));
  render(<ReportPage sid={SID} />);
  await user.click(await screen.findByRole("button", { name: "Back to the interview" }));
  expect(window.location.hash).toBe(`#/s/${SID}/live`);
  expect(api.endSession).not.toHaveBeenCalled();
});
