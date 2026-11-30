import type { Answer, TimeSpan, Word } from "../api/types";

/** Index of the word being said at ms, or of the last one said; -1 before the first. */
export function wordAt(words: Word[], ms: number): number {
  let lo = 0;
  let hi = words.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (words[mid]!.start_ms <= ms) lo = mid + 1;
    else hi = mid;
  }
  return lo - 1;
}

/** The turn a moment of the session timeline lies in. */
export function turnAt(answers: Answer[], ms: number): Answer | undefined {
  return answers.findLast((a) => a.span && a.span.start_ms <= ms) ?? answers.find((a) => a.span);
}

export function within(span: TimeSpan, turn: Answer): boolean {
  return !!turn.span && turn.span.start_ms <= span.start_ms && span.start_ms <= turn.span.end_ms;
}

/** Feedback about the answer as a whole has no single moment to jump to. */
export function isWholeAnswer(span: TimeSpan, answers: Answer[]): boolean {
  const spans = answers.flatMap((a) => (a.span ? [a.span] : []));
  return (
    spans.length > 0 &&
    span.start_ms <= Math.min(...spans.map((s) => s.start_ms)) &&
    span.end_ms >= Math.max(...spans.map((s) => s.end_ms))
  );
}

export const LEVEL_NAMES = {
  strong: "Strong",
  adequate: "Adequate",
  "needs-work": "Needs work",
} as const;
