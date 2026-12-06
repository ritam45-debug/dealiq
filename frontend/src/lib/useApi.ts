"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export type ApiState<T> =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "error"; data?: undefined; error: string }
  | { status: "ready"; data: T; error?: undefined };

export function useApi<T>(path: string | null): ApiState<T> & { retry: () => void } {
  const [state, setState] = useState<ApiState<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);

  useEffect(() => {
    if (!path) return;
    const ctrl = new AbortController();
    setState((s) => (s.status === "ready" ? s : { status: "loading" }));
    api<T>(path, ctrl.signal)
      .then((data) => setState({ status: "ready", data }))
      .catch((e: Error) => {
        if (e.name !== "AbortError") setState({ status: "error", error: e.message });
      });
    return () => ctrl.abort();
  }, [path, attempt]);

  return { ...state, retry };
}
