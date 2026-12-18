'use client';
import {useCallback, useEffect, useState} from 'react';
import {api} from './api';

/** Load a route and keep it fresh: every `every` ms (live task updates). */
export function useData<T = any>(path: string | null, every = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const reload = useCallback(async () => {
    if (!path) return;
    try { setData(await api<T>(path)); setError(''); } catch (e: any) { setError(e.message); }
  }, [path]);
  useEffect(() => {
    setData(null);
    reload();
    if (!every) return;
    const t = setInterval(() => { if (!document.hidden) reload(); }, every);
    return () => clearInterval(t);
  }, [reload, every]);
  return {data, error, reload};
}

/** Run an action, showing its error and blocking a double click. */
export function useAction(after?: () => unknown) {
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const run = async (name: string, fn: () => Promise<unknown>) => {
    setBusy(name); setError('');
    try { await fn(); await after?.(); return true; } catch (e: any) { setError(e.message); return false; } finally { setBusy(''); }
  };
  return {busy, error, run};
}

export function usePoll(on: boolean, fn: () => unknown, every = 2000) {
  useEffect(() => {
    if (!on) return;
    const t = setInterval(() => { if (!document.hidden) fn(); }, every);
    return () => clearInterval(t);
  }, [on, fn, every]);
}
