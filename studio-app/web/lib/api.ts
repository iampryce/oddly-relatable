// Client for the studio API (same origin; the session is an httpOnly cookie the browser sends itself).
export async function api<T = any>(path: string, opts: {method?: string; body?: unknown; raw?: Blob} = {}): Promise<T> {
  const json = opts.body !== undefined;
  const res = await fetch(`/api${path}`, {
    method: opts.method || (json || opts.raw ? 'POST' : 'GET'),
    headers: json ? {'Content-Type': 'application/json'} : opts.raw ? {'Content-Type': opts.raw.type || 'application/octet-stream'} : undefined,
    body: json ? JSON.stringify(opts.body) : opts.raw,
    credentials: 'same-origin',
    cache: 'no-store',
  });
  if (res.status === 401 && typeof window !== 'undefined' && !path.startsWith('/auth/')) {
    window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
  }
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* a proxy error page */ }
  if (!res.ok) {
    const d = data?.detail;
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x: any) => x.msg).join('; ') : `${res.status} ${res.statusText}`);
  }
  return data as T;
}
