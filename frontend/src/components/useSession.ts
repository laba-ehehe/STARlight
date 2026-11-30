import { useEffect, useState } from "react";
import { getSession } from "../api/client";
import type { SessionState } from "../api/types";

export function useSession(sid: string) {
  const [session, setSession] = useState<SessionState | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    getSession(sid).then(
      (s) => current && setSession(s),
      (e: Error) => current && setError(e.message),
    );
    return () => {
      current = false;
    };
  }, [sid]);
  return { session, error };
}
