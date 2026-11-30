import { useEffect, useState } from "react";
import { ApiError, endSession, getReport } from "../api/client";
import type { Criterion, Report } from "../api/types";
import { go } from "../App";

const CRITERIA: Criterion[] = ["relevance", "clarity", "organization", "examples"];
const POLL_MS = 2_000;

/** First version: ratings and feedback. Replay and explanations come next. */
export function ReportPage({ sid }: { sid: string }) {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    let timeout: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const r = await getReport(sid);
        if (!current) return;
        if (r) setReport(r);
        else timeout = setTimeout(poll, POLL_MS);
      } catch (e) {
        if (current) setError(e as Error);
      }
    };
    void poll();
    return () => {
      current = false;
      clearTimeout(timeout);
    };
  }, [sid, attempt]);

  // Only a failed analysis may be started again: /end on a live session would end it.
  const status = error instanceof ApiError ? error.status : null;
  const failed = error instanceof ApiError && status === 500 && error.detail !== null;

  async function retry() {
    setError(null);
    try {
      if (failed) await endSession(sid, 0);
      setAttempt((n) => n + 1);
    } catch (e) {
      setError(e as Error);
    }
  }

  if (error)
    return (
      <div className="stack">
        <p className="error" role="alert">
          {failed ? `The report could not be prepared: ${error.message}` : error.message}
        </p>
        <div className="row">
          {status === 409 ? (
            <button onClick={() => go(sid, "live")}>Back to the interview</button>
          ) : (
            status !== 404 && <button onClick={retry}>Try again</button>
          )}
        </div>
      </div>
    );
  if (!report) return <p className="muted">Preparing your report …</p>;

  return (
    <div className="stack">
      <h1>Your report</h1>
      {report.session.patterns.map((p, i) => (
        <p key={i} className="card">
          {p.text}
        </p>
      ))}
      {report.session.questions
        .filter((q) => q.answers.length > 0)
        .map((q) => (
          <section key={q.id} className="card stack">
            <h2>{q.text}</h2>
            <div className="ratings">
              {CRITERIA.map((c) => (
                <div key={c}>
                  <span className="muted">{c}</span>
                  <strong className={`level ${q.ratings?.[c] ?? ""}`}>
                    {q.ratings?.[c]?.replace("-", " ") ?? "not rated"}
                  </strong>
                </div>
              ))}
            </div>
            <ul className="feedback">
              {q.feedback?.map((f, i) => (
                <li key={i} className={f.polarity}>
                  {f.text}
                  {f.tip && <p className="muted">Try this: {f.tip}</p>}
                </li>
              ))}
            </ul>
          </section>
        ))}
    </div>
  );
}
