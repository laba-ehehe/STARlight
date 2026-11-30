// Mirrors backend/schema/session-description.schema.json and the API responses.

export type Format = "phone" | "video" | "panel";
export type Level = "strong" | "adequate" | "needs-work";
export type Criterion = "relevance" | "clarity" | "organization" | "examples";
export type Status = "planned" | "live" | "processing" | "done" | "failed";

export interface TimeSpan {
  start_ms: number;
  end_ms: number;
}

export interface Fact {
  pred: string;
  args: (string | number)[];
  text: string;
  span?: TimeSpan | null;
  certainty?: number;
  source?: string;
}

export interface HowNode {
  fact: Fact;
  rule?: string;
  rule_name?: string;
  strength?: number;
  because?: HowNode[];
  observed_by?: string;
}

export interface Cue {
  competency: string;
  cue: string;
  matched?: string;
  start?: number;
  end?: number;
}

export interface Prompt {
  turn_id: string;
  qid: string;
  text: string;
  followup: boolean;
}

export interface PlannedQuestion {
  id: string;
  text: string;
  competency: string;
  budget_ms: number;
  reason: string;
  why: HowNode | null;
}

export interface SessionState {
  id: string;
  format: Format;
  duration_min: number;
  status: Status;
  error: string | null;
  elapsed_ms: number;
  cues: Cue[];
  questions: PlannedQuestion[];
  answered: string[];
  prompt: Prompt | null;
}

export interface Decision {
  action: "followup" | "next" | "end";
  reason: string;
  text: string | null;
  rule_id: string | null;
  transcript: string;
  transcribe_ms: number;
  decision_ms: number;
  prompt: Prompt | null;
}

export interface TurnTimes {
  chunks: number;
  asked_at_ms: number;
  offset_ms: number;
  question_elapsed_ms: number;
  session_elapsed_ms: number;
}

export interface Word {
  w: string;
  start_ms: number;
  end_ms: number;
  p?: number;
}

export interface TimedEvent {
  text: string;
  span: TimeSpan;
}

export interface Descriptors {
  duration_s?: number;
  word_count?: number;
  pace_wpm?: number;
  filler_rate?: number;
  fillers?: TimedEvent[];
  long_pauses?: TimedEvent[];
  hedges?: TimedEvent[];
  pronoun_ratio?: number;
  action_share?: number;
  conditional_share?: number;
  relevance?: number;
}

export interface Answer {
  turn: string;
  prompt: string;
  followup: boolean;
  asked_at_ms: number;
  span: TimeSpan | null;
  audio: string | null;
  audio_offset_ms: number | null;
  transcript: { words: Word[] } | null;
  segments?: { label: string; index: number; span: TimeSpan; text?: string }[];
  descriptors?: Descriptors;
}

export interface WhyNot {
  pattern: string;
  holds: boolean;
  reasons: {
    rule: string | null;
    rule_name?: string;
    condition?: string;
    reason: string;
    all_blocking_how?: HowNode[];
  }[];
}

export interface Feedback {
  criterion: Criterion | "pacing" | "session";
  polarity: "positive" | "negative" | "note";
  text: string;
  tip: string | null;
  span: TimeSpan | null;
  turn: string | null;
  rule_id: string;
  strength: number;
  how?: HowNode;
  why_not: WhyNot | null;
  markers?: TimedEvent[];
}

export interface ReportQuestion {
  id: string;
  text: string;
  competency: string;
  budget_ms: number;
  reason: string;
  answers: Answer[];
  ratings?: Partial<Record<Criterion, Level>>;
  rating_explanations?: Partial<
    Record<Criterion, { level: Level; rule_id: string; how: HowNode; why_not: WhyNot | null }>
  >;
  feedback?: Feedback[];
  followup_decisions?: {
    after_turn: string;
    action: string;
    text: string | null;
    rule_id: string | null;
    decision_ms?: number;
  }[];
}

export interface Report {
  session: {
    id: string;
    created_at: string;
    format: Format;
    duration_min: number;
    elapsed_ms: number;
    status: Status;
    job_description: { source: string; text: string; cues?: Cue[] };
    questions: ReportQuestion[];
    patterns: Feedback[];
  };
}
