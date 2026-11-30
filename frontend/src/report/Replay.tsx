import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import type { Answer, Feedback, TimeSpan } from "../api/types";
import { clock } from "../live/timer";
import { wordAt, within } from "./place";

export interface ReplayHandle {
  seek(ms: number): void;
}

const LABELS: Record<string, string> = {
  situation: "Situation",
  task: "Task",
  action: "Action",
  result: "Result",
};

/** One recorded turn: audio, timeline with markers, and the transcript in sync. */
export function Replay({
  answer,
  feedback,
  ref,
}: {
  answer: Answer;
  feedback: Feedback[];
  ref?: Ref<ReplayHandle>;
}) {
  const audio = useRef<HTMLAudioElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const offset = answer.audio_offset_ms ?? 0;
  const words = answer.transcript?.words ?? [];
  const [duration, setDuration] = useState(
    Math.max(1, (answer.span?.end_ms ?? offset + 1) - offset),
  );
  const [now, setNow] = useState(-1);
  const [playing, setPlaying] = useState(false);
  const [broken, setBroken] = useState(false);

  // timeupdate fires only about four times a second, so follow the clock while playing.
  useEffect(() => {
    if (!playing) return;
    let frame = requestAnimationFrame(function follow() {
      if (audio.current) setNow(offset + audio.current.currentTime * 1000);
      frame = requestAnimationFrame(follow);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, offset]);

  function seek(ms: number) {
    const player = audio.current;
    if (!player || broken) {
      setNow(ms);
      return;
    }
    player.currentTime = Math.max(0, (ms - offset) / 1000);
    setNow(ms);
    void player.play()?.catch(() => {});
  }
  useImperativeHandle(ref, () => ({
    seek(ms: number) {
      root.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
      seek(ms);
    },
  }));

  const isShort = (s: TimeSpan) => (s.end_ms - s.start_ms) / duration < 0.1;
  const at = (ms: number) => `${Math.min(100, Math.max(0, ((ms - offset) / duration) * 100))}%`;
  const current = now < 0 ? -1 : wordAt(words, now);
  const marks = feedback.flatMap((f) =>
    (f.markers?.length ? f.markers.map((m) => m.span) : f.span ? [f.span] : [])
      .filter((span) => within(span, answer))
      .map((span) => ({ span, f })),
  );
  const d = answer.descriptors;
  const starts = (events?: { span: { start_ms: number } }[]) =>
    new Set(events?.map((e) => e.span.start_ms));
  const fillers = starts(d?.fillers);
  const hedges = starts(d?.hedges);
  const pauses = new Map(d?.long_pauses?.map((p) => [p.span.start_ms, p.text]));

  return (
    <div className="replay" ref={root}>
      <p className="muted">
        {answer.followup ? "Follow-up: " : "Asked: "}
        {answer.prompt}
      </p>
      {answer.audio && !broken && (
        <audio
          ref={audio}
          src={answer.audio}
          controls
          preload="metadata"
          aria-label={`Recording of ${answer.turn}`}
          onLoadedMetadata={(e) => {
            const s = e.currentTarget.duration;
            if (Number.isFinite(s) && s > 0) setDuration(s * 1000);
          }}
          onPlay={(e) => {
            const me = e.currentTarget;
            document.querySelectorAll("audio").forEach((a) => a !== me && a.pause());
            setPlaying(true);
          }}
          onPause={() => setPlaying(false)}
          onEnded={() => setPlaying(false)}
          onSeeked={(e) => setNow(offset + e.currentTarget.currentTime * 1000)}
          onError={() => setBroken(true)}
        />
      )}
      {broken && <p className="error">The recording could not be played.</p>}

      {words.length > 0 && (
        <div className="timeline">
          <div className="segments">
            {answer.segments?.map((s) => (
              <button
                key={s.index}
                type="button"
                className={`segment ${s.label} ${isShort(s.span) ? "short" : ""}`}
                style={{
                  left: at(s.span.start_ms),
                  width: `${((s.span.end_ms - s.span.start_ms) / duration) * 100}%`,
                }}
                title={`${LABELS[s.label] ?? s.label}, ${clock(s.span.start_ms - offset)}`}
                aria-label={`Play ${LABELS[s.label] ?? s.label} at ${clock(s.span.start_ms - offset)}`}
                onClick={() => seek(s.span.start_ms)}
              >
                <span>
                  {isShort(s.span)
                    ? (LABELS[s.label] ?? s.label)[0]
                    : (LABELS[s.label] ?? s.label)}
                </span>
              </button>
            ))}
          </div>
          <div className="marks">
            {marks.map(({ span, f }, i) => (
              <button
                key={i}
                type="button"
                className={`mark ${f.polarity}`}
                style={{ left: at(span.start_ms) }}
                title={`${clock(span.start_ms - offset)} ${f.text}`}
                aria-label={`${clock(span.start_ms - offset)}: ${f.text}`}
                onClick={() => seek(span.start_ms)}
              />
            ))}
            {now >= 0 && <span className="head" style={{ left: at(now) }} />}
          </div>
        </div>
      )}

      <p className="words">
        {words.map((w, i) => {
          const kind = fillers.has(w.start_ms) ? "filler" : hedges.has(w.start_ms) ? "hedge" : "";
          const pause = pauses.get(w.end_ms);
          return (
            <span key={i}>
              <span
                className={`word ${kind} ${i === current ? "now" : ""}`}
                onClick={() => seek(w.start_ms)}
              >
                {w.w}
              </span>{" "}
              {pause && <span className="pause">[{pause} pause] </span>}
            </span>
          );
        })}
        {words.length === 0 && <span className="muted">No speech in this answer.</span>}
      </p>
      {d && words.length > 0 && (
        <p className="muted measures">
          {clock((d.duration_s ?? 0) * 1000)} long, {d.word_count} words, {d.pace_wpm} words per
          minute, {d.fillers?.length ?? 0} fillers, {d.long_pauses?.length ?? 0} long pauses
        </p>
      )}
    </div>
  );
}
