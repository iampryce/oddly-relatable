// Stub of @/lib/hooks: useApi returns the SAMPLE DATA in fixtures.mjs for the asked path; nothing calls the API.
export function useApi(path) {
  const data = path ? (globalThis.__API[path] ?? null) : null;
  if (path && data === null) globalThis.__missing.add(path);
  return {data, error: '', loading: false, reload() {}, setData() {}};
}
export function useAction() { return {busy: '', error: '', run: async () => true, setError() {}}; }
