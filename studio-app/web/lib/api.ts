import {partsOf, pool} from './parts';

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

/** The browser could not reach the bucket (not set up for it, or a network that blocks it): send the file to the studio instead. */
export class DirectUnavailable extends Error {}

function putPart(url: string, blob: Blob, onBytes: (n: number) => void): Promise<string> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('PUT', url);
    x.upload.onprogress = e => onBytes(e.loaded);
    x.onerror = () => reject(new Error('the connection to the file store failed'));
    x.ontimeout = x.onerror;
    x.onload = () => {
      const tag = x.getResponseHeader('ETag');
      if (x.status < 200 || x.status >= 300) reject(new Error(`the file store answered ${x.status}`));
      else if (!tag) reject(new Error('the file store did not say the part arrived (its CORS settings must expose ETag)'));
      else resolve(tag);
    };
    x.send(blob);
  });
}

/**
 * Send a file to the bucket in parts, four at a time, then tell the studio to put it together and check it. Resolves with the
 * new asset, or null when files are kept on the studio's own disk (send it the ordinary way). Throws DirectUnavailable when
 * the bucket cannot be reached from the browser before anything arrived.
 */
export async function uploadDirect(file: File, terms: Record<string, unknown>, onProgress: (sent: number, total: number) => void,
                                   onSent?: () => void): Promise<any | null> {
  const meta = {...terms, filename: file.name, size: file.size, content_type: file.type};
  const begun = await api('/media/upload/start', {body: meta});
  if (!begun.direct) return null;
  const cuts = partsOf(file.size, begun.part_size);
  const sent: number[] = cuts.map(() => 0);
  const etags: string[] = [];
  let finished = 0;
  const report = () => onProgress(sent.reduce((a, b) => a + b, 0), file.size);
  try {
    await pool(cuts.length, 4, async i => {
      for (let attempt = 1; ; attempt++) {
        try {
          etags[i] = await putPart(begun.parts[i].url, file.slice(cuts[i].start, cuts[i].end), n => { sent[i] = n; report(); });
          sent[i] = cuts[i].end - cuts[i].start;
          finished++;
          report();
          return;
        } catch (e) {
          sent[i] = 0;
          report();
          if (finished === 0 && attempt >= 2) throw new DirectUnavailable((e as Error).message);
          if (attempt >= 4) throw e;
          await new Promise(r => setTimeout(r, 1000 * attempt));
        }
      }
    });
  } catch (e) {
    api('/media/upload/abort', {body: {key: begun.key, upload_id: begun.upload_id}}).catch(() => {});
    throw e;
  }
  onProgress(file.size, file.size);
  onSent?.();
  return api('/media/upload/finish', {body: {...meta, key: begun.key, upload_id: begun.upload_id, parts: etags.map((etag, i) => ({number: i + 1, etag}))}});
}
