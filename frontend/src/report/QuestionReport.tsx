import { useRef, useState } from "react";
import type { Criterion, Feedback, ReportQuestion, TimeSpan } from "../api/types";
import { How, WhyNot } from "../components/How";
import { clock } from "../live/timer";
import { isWholeAnswer, LEVEL_NAMES, turnAt } from "./place";
import { Replay, type ReplayHandle } from "./Replay";

const CRITERIA: Criterion[] = ["relevance", "clarity", "organization", "examples"];
const LEVELS = ["needs-work", "adequate", "strong"];
const POLARITY = { positive: "Strength", negative: "Improve", note: "Note" } as const;

export function QuestionReport({ question: q }: { question: ReportQuestion }) {
  const players = useRef(new Map<string, ReplayHandle | null>());
  const [open, setOpen] = useState<Criterion | null>(null);
  const feedback = q.feedback ?? [];

  function seek(span: TimeSpan) {
    const turn = turnAt(q.answers, span.start_ms);
    if (turn) players.current.get(turn.turn)?.seek(span.start_ms);
  }
  /** Time inside the recording, as the audio player shows it. */
  function place(span: TimeSpan): string {
    if (isWholeAnswer(span, q.answers)) return "the whole answer";
    const turn = turnAt(q.answers, span.start_ms);
    const at = clock(span.start_ms - (turn?.audio_offset_ms ?? 0));
    return turn?.followup ? `${at} of the follow-up` : at;
  }

  const explained = open ? q.rating_explanations?.[open] : undefined;
  return (
    <section className="card stack">
      <div>
        <p className="tags">
          <span className="tag">{q.competency}</span>
        </p>
        <h2>{q.text}</h2>
      </div>

      <div className="ratings">
        {CRITERIA.map((c) => {
          const level = q.ratings?.[c];
          return (
            <button
              key={c}
              type="button"
              className={open === c ? "rating on" : "rating"}
              aria-expanded={open === c}
              disabled={!q.rating_explanations?.[c]}
              onClick={() => setOpen(open === c ? null : c)}
            >
              <span className="muted">{c}</span>
              <strong className={`level ${level ?? ""}`}>
                {level ? LEVEL_NAMES[level] : "Not rated"}
              </strong>
              {level && (
                <span className="stars" aria-hidden="true">
                  {LEVELS.map((l, i) => (
                    <i key={l} className={i <= LEVELS.indexOf(level) ? "lit" : ""} />
                  ))}
                </span>
              )}
            </button>
          );
        })}
      </div>
      {open && explained && (
        <div className="why">
          <p>
            <strong>
              Why is {open} {LEVEL_NAMES[explained.level].toLowerCase()}?
            </strong>
          </p>
          <How node={explained.how} onSeek={seek} place={place} />
          {explained.why_not && <WhyNot why={explained.why_not} onSeek={seek} place={place} />}
        </div>
      )}

      {q.answers.map((a) => (
        <Replay
          key={a.turn}
          answer={a}
          feedback={feedback}
          ref={(handle) => {
            players.current.set(a.turn, handle);
          }}
        />
      ))}

      <ul className="feedback">
        {feedback.map((f, i) => (
          <FeedbackRow key={i} item={f} seek={seek} place={place} />
        ))}
      </ul>
    </section>
  );
}

export function FeedbackRow({
  item: f,
  seek,
  place,
}: {
  item: Feedback;
  seek?: (span: TimeSpan) => void;
  place?: (span: TimeSpan) => string;
}) {
  return (
    <li className={f.polarity}>
      <p>
        <strong className="kind">{POLARITY[f.polarity]}</strong> {f.text}
      </p>
      {f.tip && <p className="muted">Try this: {f.tip}</p>}
      {seek && place && (
        <p className="moments">
          {(f.markers?.length ? f.markers.map((m) => m.span) : f.span ? [f.span] : []).map(
            (span, i) => (
              <button key={i} type="button" className="link" onClick={() => seek(span)}>
                Play {place(span)}
              </button>
            ),
          )}
        </p>
      )}
      {f.how && (
        <details>
          <summary>Why this feedback?</summary>
          <div className="why">
            <p className="muted">
              Rule {f.rule_id} fired with strength {f.strength.toFixed(2)}.
            </p>
            <How node={f.how} onSeek={seek} place={place} />
            {f.why_not && <WhyNot why={f.why_not} onSeek={seek} place={place} />}
          </div>
        </details>
      )}
    </li>
  );
}
