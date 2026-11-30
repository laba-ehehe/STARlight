import { useEffect, useState } from "react";
import { LivePage } from "./pages/LivePage";
import { PlanPage } from "./pages/PlanPage";
import { ReportPage } from "./pages/ReportPage";
import { SetupPage } from "./pages/SetupPage";

/** Routes: #/  ·  #/s/{id}/plan  ·  #/s/{id}/live  ·  #/s/{id}/report */
export function App() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  const match = /^#\/s\/([0-9a-f]{12})\/(plan|live|report)$/.exec(hash);
  const [, sid, page] = match ?? [];
  return (
    <>
      <header className="top">
        <div className="top-in">
          <a className="brand" href="#/">
            <i aria-hidden="true" />
            <span>
              <b>STAR</b>light
            </span>
          </a>
          <Steps at={sid ? STEPS.findIndex((s) => s.page === page) : 0} />
        </div>
      </header>
      <main>
        {!sid && <SetupPage />}
        {sid && page === "plan" && <PlanPage key={sid} sid={sid} />}
        {sid && page === "live" && <LivePage key={sid} sid={sid} />}
        {sid && page === "report" && <ReportPage key={sid} sid={sid} />}
      </main>
    </>
  );
}

const STEPS = [
  { page: "setup", name: "Set up" },
  { page: "plan", name: "Plan" },
  { page: "live", name: "Interview" },
  { page: "report", name: "Report" },
];

function Steps({ at }: { at: number }) {
  return (
    <ol className="steps" aria-label="Steps">
      {STEPS.map((s, i) => (
        <li
          key={s.page}
          className={i === at ? "here" : i < at ? "past" : ""}
          aria-current={i === at ? "step" : undefined}
        >
          {s.name}
        </li>
      ))}
    </ol>
  );
}

export function go(sid: string | null, page: "plan" | "live" | "report" = "plan"): void {
  window.location.hash = sid ? `#/s/${sid}/${page}` : "#/";
}
