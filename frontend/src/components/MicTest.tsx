import { useEffect, useRef, useState } from "react";
import { MIC, micMessage } from "../live/recorder";

/** Microphone check with a level meter. */
export function MicTest() {
  const [on, setOn] = useState(false);
  const [level, setLevel] = useState(0);
  const [heard, setHeard] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stop = useRef<() => void>(() => {});
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      stop.current();
    };
  }, []);

  async function start() {
    setError(null);
    setHeard(false);
    try {
      const stream = await navigator.mediaDevices.getUserMedia(MIC);
      if (!alive.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      let frame = 0;
      const draw = () => {
        analyser.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
        const now = Math.min(1, rms * 3);
        setLevel(now);
        if (now > 0.08) setHeard(true);
        frame = requestAnimationFrame(draw);
      };
      draw();
      stop.current = () => {
        cancelAnimationFrame(frame);
        stream.getTracks().forEach((t) => t.stop());
        void context.close();
        stop.current = () => {};
      };
      setOn(true);
    } catch (e) {
      setError(micMessage(e));
    }
  }

  return (
    <div className="mic">
      <button
        type="button"
        className="secondary"
        onClick={() => {
          if (on) {
            stop.current();
            setOn(false);
            setLevel(0);
          } else void start();
        }}
      >
        {on ? "Stop test" : "Test microphone"}
      </button>
      <div
        className="meter"
        role="meter"
        aria-label="Microphone level"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(level * 100)}
      >
        <span style={{ width: `${level * 100}%` }} />
      </div>
      <span className="muted" aria-live="polite">
        {on ? (heard ? "We can hear you." : "Say something …") : ""}
      </span>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
