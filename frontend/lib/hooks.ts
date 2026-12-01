"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { normalizePaginated, normalizeSession } from "@/lib/normalize";
import type { Session } from "@/lib/types";

export interface ResourceState<T> {
  data: T | null;
  loading: boolean;
  refreshing: boolean;
  error: Error | null;
  reload: () => void;
  setData: (value: T | null) => void;
}

export function useResource<T>(
  loader: () => Promise<T>,
  enabled = true,
  key?: unknown,
): ResourceState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [nonce, setNonce] = useState(0);
  const loaderRef = useRef(loader);
  const dataRef = useRef<T | null>(null);
  const requestIdRef = useRef(0);
  loaderRef.current = loader;
  dataRef.current = data;

  const run = useCallback(async () => {
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    const hasData = dataRef.current !== null;
    if (hasData) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const result = await loaderRef.current();
      if (requestId === requestIdRef.current) setData(result);
    } catch (caught) {
      if (requestId === requestIdRef.current) {
        setError(
          caught instanceof Error ? caught : new Error("Unexpected error"),
        );
      }
    } finally {
      if (requestId === requestIdRef.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!enabled) {
      requestIdRef.current += 1;
      setLoading(false);
      setRefreshing(false);
      return;
    }
    void run();
  }, [enabled, key, nonce, run]);

  const reload = useCallback(() => setNonce((value) => value + 1), []);

  return { data, loading, refreshing, error, reload, setData };
}

export function useActiveSessions() {
  const loader = useCallback(
    () =>
      api.get<unknown>("/sessions/active").then((payload) =>
        Array.isArray(payload)
          ? payload.map(normalizeSession)
          : normalizePaginated(payload, normalizeSession).items,
      ),
    [],
  );
  return useResource<Session[]>(loader);
}

export function useDebouncedValue<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
