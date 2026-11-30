import { expect, test } from "vitest";
import { clock, SessionTimer } from "../src/live/timer";

function make(elapsed = 0) {
  let now = 1_000;
  const timer = new SessionTimer(60_000, elapsed, () => now);
  return { timer, pass: (ms: number) => (now += ms) };
}

test("counts only while running", () => {
  const { timer, pass } = make();
  pass(5_000);
  expect(timer.elapsed()).toBe(0);
  timer.start();
  pass(2_000);
  timer.pause();
  pass(9_000);
  timer.start();
  pass(500);
  expect(timer.elapsed()).toBe(2_500);
  expect(timer.remaining()).toBe(57_500);
});

test("starting or pausing twice changes nothing", () => {
  const { timer, pass } = make();
  timer.start();
  pass(1_000);
  timer.start();
  pass(1_000);
  timer.pause();
  timer.pause();
  expect(timer.elapsed()).toBe(2_000);
});

test("continues from a stored time and times each question", () => {
  const { timer, pass } = make(30_000);
  timer.start();
  pass(4_000);
  expect(timer.elapsed()).toBe(34_000);
  expect(timer.questionElapsed()).toBe(4_000);
  timer.startQuestion();
  pass(3_000);
  expect(timer.questionElapsed()).toBe(3_000);
  expect(timer.isOverBudget(2_999)).toBe(true);
  expect(timer.isOverBudget(3_000)).toBe(false);
});

test("remaining never goes below zero", () => {
  const { timer, pass } = make();
  timer.start();
  pass(99_000);
  expect(timer.remaining()).toBe(0);
});

test("clock", () => {
  expect([0, 999, 61_000, 600_000, -5].map(clock)).toEqual([
    "0:00", "0:00", "1:01", "10:00", "0:00",
  ]);
});
