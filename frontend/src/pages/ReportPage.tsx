import { useEffect, useState } from "react";
import { ApiError, deleteSession, endSession, getReport } from "../api/client";
import type { Report } from "../api/types";
import { go } from "../App";
import { clock } from "../live/timer";
import { FeedbackRow, QuestionReport } from "../report/QuestionReport";

const POLL_MS = 2_000;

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
  if (!report)
    return (
      <p className="muted" aria-live="polite">
        <span className="twinkle" aria-hidden="true" /> Preparing your report … this takes up to a minute per answer.
      </p>
    );

  return <ReportView report={report} />;
}

function ReportView({ report }: { report: Report }) {
  const s = report.session;
  const answered = s.questions.filter((q) => q.answers.length > 0);
  const skipped = s.questions.filter((q) => q.answers.length === 0);
  return (
    <div className="stack">
      <div>
        <h1>Your report</h1>
        <p className="muted">
          {new Date(s.created_at).toLocaleString()}, {s.format} format, {clock(s.elapsed_ms)} of{" "}
          {s.duration_min} minutes
        </p>
      </div>
      <div className="row">
        <a className="button secondary" href={`/sessions/${s.id}/description.json`} download>
          Download JSON
        </a>
        <a className="button secondary" href={`/sessions/${s.id}/description.xml`} download>
          Download XML
        </a>
        <DeleteSession sid={s.id} />
      </div>
      {s.patterns.length > 0 && (
        <section className="card stack">
          <h2>Across the session</h2>
          <ul className="feedback">
            {s.patterns.map((p, i) => (
              <FeedbackRow key={i} item={p} />
            ))}
          </ul>
        </section>
      )}
      {answered.map((q) => (
        <QuestionReport key={q.id} question={q} />
      ))}
      {skipped.length > 0 && (
        <section className="card">
          <h2>Not reached</h2>
          <ul>
            {skipped.map((q) => (
              <li key={q.id}>{q.text}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function DeleteSession({ sid }: { sid: string }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function remove() {
    try {
      await deleteSession(sid);
      go(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  if (!asking)
    return (
      <button className="link" onClick={() => setAsking(true)}>
        Delete this session
      </button>
    );
  return (
    <span className="confirm">
      Delete the report and the recordings?
      <button className="danger" onClick={remove}>
        Delete
      </button>
      <button className="secondary" onClick={() => setAsking(false)}>
        Keep
      </button>
      {error && <span className="error">{error}</span>}
    </span>
  );
}
