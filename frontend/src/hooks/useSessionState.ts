import { useCallback, useEffect, useState } from "react";

/**
 * useState backed by sessionStorage.
 *
 * Keeps the last value across tab switches, refreshes, and browser back within
 * the same browser tab. Never use this for secrets such as passwords.
 */
export function useSessionState<T>(
  key: string,
  initial: T,
): [T, (value: T | ((prev: T) => T)) => void] {
  const [state, setState] = useState<T>(() => {
    try {
      const raw = window.sessionStorage.getItem(key);
      return raw === null ? initial : (JSON.parse(raw) as T);
    } catch {
      return initial;
    }
  });

  useEffect(() => {
    try {
      if (state === null || state === undefined) {
        window.sessionStorage.removeItem(key);
      } else {
        window.sessionStorage.setItem(key, JSON.stringify(state));
      }
    } catch {
      // Quota exceeded or storage unavailable: keep in-memory state only.
    }
  }, [key, state]);

  const set = useCallback((value: T | ((prev: T) => T)) => {
    setState((prev) =>
      typeof value === "function" ? (value as (prev: T) => T)(prev) : value,
    );
  }, []);

  return [state, set];
}
