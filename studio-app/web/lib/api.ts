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
  return answer<T>(res.ok, res.status, res.statusText, await res.text());
}

/** The parsed reply, or the server's own words for what went wrong. */
export function answer<T>(ok: boolean, status: number, statusText: string, text: string): T {
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* a proxy error page */ }
  if (!ok) {
    const d = data?.detail;
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x: any) => x.msg).join('; ') : `${status} ${statusText || 'the upload did not finish'}`);
  }
  return data as T;
}

/** Send a file as the request body and report how much has gone. `fetch` cannot, so this is an XMLHttpRequest. */
export function upload<T = any>(path: string, file: File, onProgress: (sent: number, total: number) => void,
                                onSent?: () => void): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('PUT', `/api${path}`);
    x.withCredentials = true;
    x.setRequestHeader('Content-Type', file.type || 'application/octet-stream');
    x.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded, e.total); };
    x.upload.onload = () => { onProgress(file.size, file.size); onSent?.(); };
    x.onerror = () => reject(new Error('The upload was interrupted. Check your connection and try again.'));
    x.ontimeout = x.onerror;
    x.onabort = () => reject(new Error('The upload was cancelled.'));
    x.onload = () => {
      if (x.status === 401 && typeof window !== 'undefined') window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
      try { resolve(answer<T>(x.status >= 200 && x.status < 300, x.status, x.statusText, x.responseText)); } catch (e) { reject(e); }
    };
    x.send(file);
  });
}
