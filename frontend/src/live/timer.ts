/**
 * The session clock. All times sent to the API are on this timeline, so it stops while
 * the student pauses and while the server is deciding.
 */
export class SessionTimer {
  private accumulated: number;
  private startedAt: number | null = null;
  private questionStart: number;

  constructor(
    readonly durationMs: number,
    elapsedMs = 0,
    private readonly now: () => number = () => performance.now(),
  ) {
    this.accumulated = elapsedMs;
    this.questionStart = elapsedMs;
  }

  get running(): boolean {
    return this.startedAt !== null;
  }

  start(): void {
    this.startedAt ??= this.now();
  }

  pause(): void {
    this.accumulated = this.exact();
    this.startedAt = null;
  }

  elapsed(): number {
    return Math.round(this.exact());
  }

  remaining(): number {
    return Math.max(0, this.durationMs - this.elapsed());
  }

  /** Call when a new question (not a follow-up) is asked. */
  startQuestion(): void {
    this.questionStart = this.exact();
  }

  questionElapsed(): number {
    return Math.round(this.exact() - this.questionStart);
  }

  isOverBudget(budgetMs: number): boolean {
    return this.questionElapsed() > budgetMs;
  }

  private exact(): number {
    return this.accumulated + (this.startedAt === null ? 0 : this.now() - this.startedAt);
  }
}

export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
