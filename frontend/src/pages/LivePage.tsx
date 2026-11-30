import { useEffect, useRef, useState } from "react";
import { ApiError, endSession, finishTurn, uploadChunk } from "../api/client";
import type { Decision, Prompt, SessionState, TurnTimes } from "../api/types";
import { go } from "../App";
import { useSession } from "../components/useSession";
import { micMessage, Recorder } from "../live/recorder";
import { hush, speak } from "../live/speak";
import { clock, SessionTimer } from "../live/timer";

export function LivePage({ sid }: { sid: string }) {
  const { session, error } = useSession(sid);
  if (error) return <p className="error">{error}</p>;
  if (!session) return <p className="muted">Loading …</p>;
  return <Interview session={session} />;
}

/**
 * ready      the prompt is on screen
 * starting   waiting for the microphone
 * recording  the student is answering
 * thinking   uploading the rest, transcribing and choosing what comes next
 * retry      that failed; the recording is kept and can be sent again
 * over       nothing left to ask
 */
type Phase = "ready" | "starting" | "recording" | "thinking" | "retry" | "over";

function Interview({ session }: { session: SessionState }) {
  const sid = session.id;
  const [timer] = useState(
    () => new SessionTimer(session.duration_min * 60_000, session.elapsed_ms),
  );
  const ended = ["processing", "done", "failed"].includes(session.status);
  const [prompt, setPrompt] = useState<Prompt | null>(ended ? null : session.prompt);
  const [phase, setPhase] = useState<Phase>(prompt ? "ready" : "over");
  const [paused, setPaused] = useState(false);
  const [aloud, setAloud] = useState(true);
  const [last, setLast] = useState<Decision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmEnd, setConfirmEnd] = useState(false);
  const [answered, setAnswered] = useState(session.answered.length);
  const recorder = useRef<Recorder | null>(null);
  const askedAt = useRef(session.elapsed_ms);
  const times = useRef<Omit<TurnTimes, "chunks"> | null>(null);
  const offset = useRef(0);
  const alive = useRef(true);

  // The clock runs while a prompt is open and the student has not paused.
  const ticking = (phase === "ready" || phase === "recording") && !paused;
  useEffect(() => {
    if (ticking) timer.start();
    else timer.pause();
  }, [ticking, timer]);

  const [, tick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => tick((n) => n + 1), 250);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      recorder.current?.cancel();
      hush();
    };
  }, []);

  const unsaved = phase === "recording" || phase === "thinking" || phase === "retry";
  useEffect(() => {
    if (!unsaved) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  useEffect(() => {
    if (aloud && prompt) speak(prompt.text);
    else hush();
  }, [aloud, prompt]);

  async function start() {
    if (!prompt) return;
    hush();
    setError(null);
    setPhase("starting");
    const r = new Recorder((seq, data) => uploadChunk(sid, prompt.turn_id, seq, data));
    recorder.current = r;
    try {
      await r.start();
      if (!alive.current) return;
      offset.current = timer.elapsed();
      setPaused(false);
      setPhase("recording");
    } catch (e) {
      r.cancel();
      recorder.current = null;
      setError(micMessage(e));
      setPhase("ready");
    }
  }

  function togglePause() {
    if (paused) recorder.current?.resume();
    else recorder.current?.pause();
    setPaused(!paused);
    if (!paused) hush();
  }

  function done() {
    times.current = {
      asked_at_ms: askedAt.current,
      offset_ms: recorder.current ? offset.current : timer.elapsed(),
      question_elapsed_ms: timer.questionElapsed(),
      session_elapsed_ms: timer.elapsed(),
    };
    void send();
  }

  async function send() {
    if (!prompt || !times.current) return;
    hush();
    setError(null);
    setPaused(false);
    setPhase("thinking");
    const r = recorder.current;
    try {
      const chunks = r ? await r.stop() : 0;
      const body = { ...times.current, chunks };
      let decision: Decision;
      try {
        decision = await finishTurn(sid, prompt.turn_id, body);
      } catch (e) {
        if (!(e instanceof ApiError) || !r || e.missingChunks.length === 0) throw e;
        await r.resend(e.missingChunks);
        decision = await finishTurn(sid, prompt.turn_id, body);
      }
      if (alive.current) advance(decision);
    } catch (e) {
      if (!alive.current) return;
      setError((e as Error).message);
      if (e instanceof ApiError && e.status === 422) {
        // The recording itself is unusable: answer the same prompt again.
        recorder.current = null;
        setPhase("ready");
      } else setPhase("retry");
    }
  }

  function advance(decision: Decision) {
    recorder.current = null;
    setLast(decision);
    setAnswered((n) => n + 1);
    if (decision.prompt && decision.prompt.qid !== prompt?.qid) timer.startQuestion();
    askedAt.current = timer.elapsed();
    setPrompt(decision.prompt);
    setPhase(decision.prompt ? "ready" : "over");
  }

  async function end() {
    setError(null);
    hush();
    recorder.current?.cancel();
    recorder.current = null;
    try {
      await endSession(sid, timer.elapsed());
      go(sid, "report");
    } catch (e) {
      setError((e as Error).message);
      setConfirmEnd(false);
      if (phase === "recording" || phase === "retry") setPhase("ready");
    }
  }

  const question = session.questions.find((q) => q.id === prompt?.qid);
  const number = session.questions.findIndex((q) => q.id === prompt?.qid) + 1;
  const over = question ? timer.isOverBudget(question.budget_ms) : false;

  return (
    <div className="stack">
      <div className="timers">
        <div>
          <span className="muted">Time left</span>
          <strong className={timer.remaining() === 0 ? "late" : ""}>
            {clock(timer.remaining())}
          </strong>
        </div>
        {question && (
          <div>
            <span className="muted">This question</span>
            <strong className={over ? "late" : ""}>
              {clock(timer.questionElapsed())} / {clock(question.budget_ms)}
            </strong>
          </div>
        )}
        <label className="check">
          <input type="checkbox" checked={aloud} onChange={(e) => setAloud(e.target.checked)} />
          Read questions aloud
        </label>
      </div>

      {prompt && (
        <section className="card ask" aria-live="polite">
          <p className="tags">
            <span className="tag">
              Question {number} of {session.questions.length}
            </span>
            {prompt.followup && <span className="tag accent">Follow-up</span>}
          </p>
          <p className="prompt">{prompt.text}</p>
          {question && (
            <div className={over ? "budget late" : "budget"} aria-hidden="true">
              <span
                style={{
                  width: `${Math.min(100, (timer.questionElapsed() / question.budget_ms) * 100)}%`,
                }}
              />
            </div>
          )}
        </section>
      )}

      {phase === "over" && (
        <section className="card ask">
          <p className="prompt">That's the end of the interview.</p>
          <p className="muted">Your report takes up to a minute per answer.</p>
        </section>
      )}

      <p className="state" aria-live="polite">
        {phase === "recording" && !paused && (
          <>
            <span className="dot" aria-hidden="true" /> Recording
          </>
        )}
        {paused && "Paused"}
        {phase === "starting" && "Starting the microphone …"}
        {phase === "thinking" && (
          <>
            <span className="twinkle" aria-hidden="true" /> Thinking …
          </>
        )}
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <div className="row">
        {phase === "ready" && !paused && <button onClick={start}>Start answering</button>}
        {phase === "recording" && <button onClick={done}>Done answering</button>}
        {phase === "retry" && <button onClick={send}>Send the answer again</button>}
        {(phase === "ready" || phase === "recording") && (
          <button className="secondary" onClick={togglePause}>
            {paused ? "Resume" : "Pause"}
          </button>
        )}
        {phase === "ready" && !paused && (
          <button className="secondary" onClick={done}>
            Skip
          </button>
        )}
        {phase === "over" && !ended && <button onClick={end}>Get my report</button>}
        {ended && <button onClick={() => go(sid, "report")}>See the report</button>}
        {phase !== "over" &&
          phase !== "thinking" &&
          phase !== "starting" &&
          answered > 0 &&
          (confirmEnd ? (
            <span className="confirm">
              End now? {phase !== "ready" && "This answer will be lost."}
              <button className="danger" onClick={end}>
                End interview
              </button>
              <button className="secondary" onClick={() => setConfirmEnd(false)}>
                Keep going
              </button>
            </span>
          ) : (
            <button className="link" onClick={() => setConfirmEnd(true)}>
              End interview
            </button>
          ))}
      </div>

      {last && (
        <details className="muted">
          <summary>What STARlight heard last</summary>
          <p>{last.transcript || "(nothing)"}</p>
          <p>
            {last.action === "followup"
              ? `It asked a follow-up because of rule ${last.rule_id}.`
              : `No follow-up: ${last.reason.replace("-", " ")}${
                  last.rule_id ? ` (rule ${last.rule_id})` : ""
                }.`}{" "}
            Decided in {(last.decision_ms / 1000).toFixed(1)} s.
          </p>
        </details>
      )}
    </div>
  );
}
