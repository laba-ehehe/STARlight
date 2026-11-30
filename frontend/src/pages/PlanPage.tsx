import { useState } from "react";
import { deleteSession } from "../api/client";
import { go } from "../App";
import { How } from "../components/How";
import { useSession } from "../components/useSession";

export function PlanPage({ sid }: { sid: string }) {
  const { session, error } = useSession(sid);
  const [failure, setFailure] = useState<string | null>(null);
  if (error) return <p className="error">{error}</p>;
  if (!session) return <p className="muted">Loading …</p>;

  const over = ["processing", "done", "failed"].includes(session.status);
  async function discard() {
    try {
      await deleteSession(sid);
      go(null);
    } catch (e) {
      setFailure((e as Error).message);
    }
  }

  return (
    <div className="stack">
      <div>
        <h1>Your interview plan</h1>
        <p className="muted">
          {session.format} format, {session.duration_min} minutes, {session.questions.length}{" "}
          {session.questions.length === 1 ? "question" : "questions"}
        </p>
      </div>
      <ol className="plan">
        {session.questions.map((q) => (
          <li key={q.id} className="card">
            <p className="tags">
              <span className="tag">{q.competency}</span>
              <span className="muted">about {Math.round(q.budget_ms / 60_000)} min</span>
            </p>
            <p className="question">{q.text}</p>
            <p className="muted">Chosen because {q.reason}</p>
            {q.why && (
              <details>
                <summary>How was this chosen?</summary>
                <How node={q.why} />
              </details>
            )}
          </li>
        ))}
      </ol>
      {failure && <p className="error">{failure}</p>}
      <div className="row">
        {over ? (
          <button onClick={() => go(sid, "report")}>See the report</button>
        ) : (
          <button onClick={() => go(sid, "live")}>
            {session.status === "live" ? "Continue the interview" : "Start the interview"}
          </button>
        )}
        {session.status === "planned" && (
          <button className="secondary" onClick={discard}>
            Discard and start over
          </button>
        )}
      </div>
    </div>
  );
}
