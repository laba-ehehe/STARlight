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
        <a className="brand" href="#/">
          <span aria-hidden="true">★</span> STARlight
        </a>
        <span className="muted">Behavioral interview practice</span>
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

export function go(sid: string | null, page: "plan" | "live" | "report" = "plan"): void {
  window.location.hash = sid ? `#/s/${sid}/${page}` : "#/";
}
