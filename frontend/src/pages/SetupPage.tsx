import { useState, type FormEvent } from "react";
import { createSession, type Setup } from "../api/client";
import type { Format } from "../api/types";
import { go } from "../App";
import { MicTest } from "../components/MicTest";

const FORMATS: { id: Format; name: string; note: string }[] = [
  { id: "phone", name: "Phone screen", note: "Up to one follow-up per question" },
  { id: "video", name: "One-way video", note: "No follow-ups, audio only here" },
  { id: "panel", name: "Panel", note: "Up to two follow-ups per question" },
];

export function SetupPage() {
  const [setup, setSetup] = useState<Setup>({
    jdText: "",
    jdFile: null,
    format: "phone",
    durationMin: 15,
    role: "",
    company: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (part: Partial<Setup>) => setSetup((s) => ({ ...s, ...part }));
  const questions = Math.max(1, Math.floor((setup.durationMin - 5) / 6));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!setup.jdFile && !setup.jdText.trim()) {
      setError("Paste a job description or choose a file.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      go((await createSession(setup)).id, "plan");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit}>
      <div>
        <h1>Set up a practice interview</h1>
        <p className="muted">
          Questions are chosen from the job description. You answer out loud.
        </p>
      </div>

      <section className="card stack">
        <label className="field">
          <span>Job description</span>
          <textarea
            rows={8}
            maxLength={50_000}
            value={setup.jdText}
            disabled={setup.jdFile !== null}
            placeholder="Paste the posting here"
            onChange={(e) => set({ jdText: e.target.value })}
          />
        </label>
        <div className="row">
          <label className="field">
            <span>or a PDF / text file</span>
            <input
              key={setup.jdFile ? "file" : "none"}
              type="file"
              accept=".pdf,.txt,application/pdf,text/plain"
              hidden={setup.jdFile !== null}
              onChange={(e) => set({ jdFile: e.target.files?.[0] ?? null })}
            />
          </label>
          {setup.jdFile && (
            <span>
              {setup.jdFile.name}{" "}
              <button type="button" className="link" onClick={() => set({ jdFile: null })}>
                Remove
              </button>
            </span>
          )}
        </div>
        <div className="row">
          <label className="field grow">
            <span>Role (optional)</span>
            <input
              value={setup.role}
              maxLength={100}
              placeholder="software engineering intern"
              onChange={(e) => set({ role: e.target.value })}
            />
          </label>
          <label className="field grow">
            <span>Company (optional)</span>
            <input
              value={setup.company}
              maxLength={100}
              onChange={(e) => set({ company: e.target.value })}
            />
          </label>
        </div>
      </section>

      <fieldset className="card">
        <legend>Interview format</legend>
        <div className="choices">
          {FORMATS.map((f) => (
            <label key={f.id} className={setup.format === f.id ? "choice on" : "choice"}>
              <input
                type="radio"
                name="format"
                checked={setup.format === f.id}
                onChange={() => set({ format: f.id })}
              />
              <span>
                <strong>{f.name}</strong>
                <span className="muted">{f.note}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <section className="card stack">
        <label className="field">
          <span>
            Length: <strong>{setup.durationMin} minutes</strong>, {questions}{" "}
            {questions === 1 ? "question" : "questions"}
          </span>
          <input
            type="range"
            min={15}
            max={60}
            step={1}
            value={setup.durationMin}
            onChange={(e) => set({ durationMin: Number(e.target.value) })}
          />
        </label>
        <MicTest />
      </section>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="row">
        <button type="submit" disabled={busy}>
          {busy ? "Planning …" : "Plan my interview"}
        </button>
        <span className="muted">Recordings stay on this computer.</span>
      </div>
    </form>
  );
}
